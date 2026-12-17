"""Core plugin: read-only metadata and plugin manifest."""

from ..kernel import Plugin


class CorePlugin(Plugin):
    id = "core"
    name = "内核与元数据"
    version = "1.0.0"
    description = "版本/数据目录/插件清单；其它内置插件依赖它。"

    def setup(self, api):
        api.get("/api/meta", self.meta)
        api.get("/api/plugins", self.plugins)

    def meta(self, request):
        return request.provider.meta()

    def plugins(self, request):
        manifest = request.handler.server.plugins.manifest()
        return {"plugins": manifest, "count": len(manifest)}
