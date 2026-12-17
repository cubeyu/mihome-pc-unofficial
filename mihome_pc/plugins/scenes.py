"""Scene cards, manual/automated scenes and icons plugin."""

from ..kernel import ApiProblem, Plugin


def _parse_actions(body):
    from ..web.server import _parse_actions as parse
    return parse(body)


class ScenesPlugin(Plugin):
    id = "scenes"
    name = "场景与自动化"
    version = "1.0.0"
    description = "场景列表/刷新/图标、排序、执行、启停、新建/编辑和自动化克隆。"
    requires = ("core",)

    def setup(self, api):
        api.get("/api/scenes", self.scenes)
        api.get("/api/scene/icons", self.icons)
        api.post("/api/scene/reorder", self.reorder)
        api.post("/api/scene/icon", self.set_icon)
        api.post("/api/scene/move", self.move)
        api.post("/api/automation/clone", self.clone)
        api.post("/api/scene/update", self.update)
        api.post("/api/scene/create", self.create)
        api.post("/api/scene/status", self.status)
        api.post("/api/scene/run", self.run)

    def scenes(self, request):
        provider = request.provider
        if request.query.get("refresh"):
            return provider.refresh_scenes()
        return provider.scenes()

    def icons(self, request):
        return request.provider.scene_icons()

    @staticmethod
    def _scene_id(body):
        return body.get("scene_id") or body.get("id")

    def reorder(self, request):
        ids = request.body.get("scene_ids") or request.body.get("ids")
        if not isinstance(ids, list) or not ids:
            raise ApiProblem(400, {"error": "scene_ids required"})
        return request.provider.reorder_scenes(ids)

    def set_icon(self, request):
        scene_id = self._scene_id(request.body)
        if not scene_id:
            raise ApiProblem(400, {"error": "scene_id required"})
        return request.provider.set_scene_icon(
            str(scene_id), request.body.get("icon_url") or "")

    def move(self, request):
        body = request.body
        scene_id, direction = self._scene_id(body), body.get("direction")
        if not scene_id or direction not in ("up", "down"):
            raise ApiProblem(400, {
                "error": "scene_id and direction(up|down) required"})
        return request.provider.move_scene(str(scene_id), direction)

    def clone(self, request):
        body = request.body
        scene_id, name = self._scene_id(body), body.get("name")
        if not scene_id or not name:
            raise ApiProblem(400, {"error": "scene_id/name required"})
        specs, error = _parse_actions(body)
        if error:
            raise ApiProblem(400, {"error": error})
        return request.provider.clone_automation(
            str(scene_id), name, actions=specs or None)

    def update(self, request):
        body = request.body
        scene_id = self._scene_id(body)
        if not scene_id:
            raise ApiProblem(400, {"error": "scene_id required"})
        specs, error = _parse_actions(body)
        if error:
            raise ApiProblem(400, {"error": error})
        return request.provider.update_scene(
            str(scene_id), name=body.get("name"), actions=specs or None,
            icon_url=body.get("icon_url"))

    def create(self, request):
        body = request.body
        name = body.get("name")
        specs, error = _parse_actions(body)
        if not name:
            raise ApiProblem(400, {"error": "name required"})
        if error or not specs:
            raise ApiProblem(400, {"error": error or "did or actions required"})
        return request.provider.create_scene(
            name, actions=specs, icon_url=body.get("icon_url"))

    def status(self, request):
        scene_id = self._scene_id(request.body)
        if not scene_id:
            raise ApiProblem(400, {"error": "scene_id required"})
        return request.provider.set_scene_status(
            str(scene_id), bool(request.body.get("enable")))

    def run(self, request):
        scene_id = self._scene_id(request.body)
        if not scene_id:
            raise ApiProblem(400, {"error": "scene_id required"})
        return request.provider.run_scene(str(scene_id))
