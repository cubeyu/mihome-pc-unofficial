"""A deliberately small plugin registry: no dependencies, Python 3.8 only.

Plugins own cohesive HTTP capabilities.  They declare their dependencies,
receive a tiny registration context in ``setup``, and register handlers for
``GET``/``POST`` paths.  The kernel resolves order, rejects cycles/duplicates
and keeps one immutable route table per running server.

Request handlers receive a :class:`Request` and return either a JSON payload
or a :class:`JsonResponse` / :class:`RawResponse`.  ``ApiProblem`` carries a
specific HTTP error that the HTTP layer renders with the usual JSON envelope.

The older ``Provider`` classes stay in ``web.server`` as the data/service
adapter for these plugins; keeping that boundary is what lets the rc.1 API
and its 637 tests continue to work unchanged while features become plugins.
"""

import contextlib
from collections import OrderedDict


class PluginError(RuntimeError):
    """Registration/resolution problem in the plugin graph."""


class ApiProblem(Exception):
    """A controlled API error (status + JSON payload)."""

    def __init__(self, status, payload):
        Exception.__init__(self, payload.get("error", "api error")
                           if isinstance(payload, dict) else "api error")
        self.status = status
        self.payload = payload


class JsonResponse:
    """A JSON payload with an explicit status (anything else is 200)."""

    __slots__ = ("payload", "status")

    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status


class RawResponse:
    """A pre-encoded response body (used for the QR image)."""

    __slots__ = ("body", "content_type", "status")

    def __init__(self, body, content_type="application/octet-stream", status=200):
        self.body = body
        self.content_type = content_type
        self.status = status


class Request:
    """Data a plugin needs for one local HTTP request.

    ``handler`` is the HTTP handler object.  It is deliberately exposed for
    the two legacy seams that are still tied to the HTTP class: QR image
    bytes and logout (which resets the in-flight login).  Everything else
    should go through ``provider`` / ``query`` / ``body``.
    """

    __slots__ = ("handler", "method", "path", "query", "body", "route_plugin")

    def __init__(self, handler, method, path, query=None, body=None):
        self.handler = handler
        self.method = method
        self.path = path
        self.query = {} if query is None else query
        self.body = {} if body is None else body
        self.route_plugin = ""

    @property
    def provider(self):
        return self.handler.provider

    @property
    def credentials_path(self):
        return self.handler.credentials_path

    @property
    def login_flow(self):
        return self.handler.login_flow


class Plugin:
    """Base class for a capability plugin.

    ``requires`` are plugin ids, not imports.  Override :meth:`setup` and call
    ``api.get`` / ``api.post``.  Optional :meth:`teardown` releases resources
    in reverse dependency order when the server closes.
    """

    id = ""
    name = ""
    version = "1.0.0"
    description = ""
    requires = ()

    def setup(self, api):
        raise NotImplementedError

    def teardown(self, api):
        return None


class PluginContext:
    """Registration object received by a plugin's ``setup``."""

    __slots__ = ("_registry", "plugin")

    def __init__(self, registry, plugin):
        self._registry = registry
        self.plugin = plugin

    def get(self, path, handler):
        self._registry._add_route("GET", path, self.plugin, handler)

    def post(self, path, handler):
        self._registry._add_route("POST", path, self.plugin, handler)


class _Route:
    __slots__ = ("method", "path", "plugin", "handler")

    def __init__(self, method, path, plugin, handler):
        self.method = method
        self.path = path
        self.plugin = plugin
        self.handler = handler


class PluginRegistry:
    """Ordered, dependency-aware registry + immutable route table when started."""

    def __init__(self, plugins=None):
        self._plugins = OrderedDict()
        self._contexts = OrderedDict()
        self._order = []
        self._routes = {}
        self._started = False
        for plugin in plugins or ():
            self.register(plugin)

    def register(self, plugin):
        plugin_id = str(getattr(plugin, "id", "") or "")
        if not plugin_id:
            raise PluginError("plugin needs a non-empty id")
        if not isinstance(getattr(plugin, "name", ""), str) or not plugin.name:
            raise PluginError("plugin %s needs a name" % plugin_id)
        if plugin_id in self._plugins:
            raise PluginError("duplicate plugin id: %s" % plugin_id)
        if self._started:
            raise PluginError("cannot register after start: %s" % plugin_id)
        self._plugins[plugin_id] = plugin
        return plugin

    def resolve(self):
        """Return a deterministic dependency order or raise PluginError."""
        state = {}              # 0 unseen, 1 visiting, 2 done
        order = []

        def visit(plugin_id, chain):
            mark = state.get(plugin_id, 0)
            if mark == 2:
                return
            if mark == 1:
                raise PluginError("plugin dependency cycle: %s"
                                  % " -> ".join(chain + [plugin_id]))
            plugin = self._plugins.get(plugin_id)
            if plugin is None:
                if chain:
                    raise PluginError("plugin %s requires missing plugin %s"
                                      % (chain[-1], plugin_id))
                raise PluginError("missing plugin: %s" % plugin_id)
            state[plugin_id] = 1
            for dep in getattr(plugin, "requires", ()) or ():
                visit(dep, chain + [plugin_id])
            state[plugin_id] = 2
            order.append(plugin)

        for plugin_id in self._plugins:
            visit(plugin_id, [])
        return order

    def _add_route(self, method, path, plugin, handler):
        if self._started and path in self._routes:
            raise PluginError("duplicate route %s %s" % (method, path))
        key = (method, path)
        if key in self._routes:
            other = self._routes[key]
            raise PluginError("duplicate route %s %s (plugins %s and %s)"
                              % (method, path, other.plugin, plugin.id))
        if not callable(handler):
            raise PluginError("route %s %s handler is not callable"
                              % (method, path))
        self._routes[key] = _Route(method, path, plugin.id, handler)

    def start(self):
        if self._started:
            return self
        order = self.resolve()
        order_ids = [p.id for p in order]
        try:
            for plugin in order:
                context = PluginContext(self, plugin)
                self._contexts[plugin.id] = context
                plugin.setup(context)
        except Exception:
            # setup may have registered routes for earlier plugins; leave the
            # registry unusable rather than partially live.
            self._routes = {}
            self._contexts = OrderedDict()
            raise
        self._order = order_ids
        self._started = True
        return self

    def shutdown(self):
        for plugin_id in reversed(self._order):
            plugin = self._plugins[plugin_id]
            context = self._contexts.get(plugin_id)
            with contextlib.suppress(Exception):
                plugin.teardown(context)
        self._order = []
        self._contexts = OrderedDict()
        self._routes = {}
        self._started = False

    @property
    def started(self):
        return self._started

    def plugin_ids(self):
        return [plugin.id for plugin in self.resolve()]

    def route(self, method, path):
        return self._routes.get((str(method).upper(), path))

    def routes(self):
        return [self._routes[key] for key in sorted(self._routes)]

    def manifest(self):
        routes = {}
        for (method, path), route in self._routes.items():
            routes.setdefault(route.plugin, []).append("%s %s" % (method, path))
        result = []
        for plugin in self.resolve():
            result.append({
                "id": plugin.id,
                "name": plugin.name,
                "version": plugin.version,
                "description": getattr(plugin, "description", ""),
                "requires": list(getattr(plugin, "requires", ()) or ()),
                "enabled": self._started,
                "routes": sorted(routes.get(plugin.id, [])),
            })
        return result
