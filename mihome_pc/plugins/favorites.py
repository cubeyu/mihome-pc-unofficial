"""Local favorites (pinned devices) plugin."""

from ..kernel import ApiProblem, Plugin


class FavoritesPlugin(Plugin):
    id = "favorites"
    name = "常用设备"
    version = "1.0.0"
    description = "本机收藏的设备列表与切换。"
    requires = ("core",)

    def setup(self, api):
        api.get("/api/favorites", self.list)
        api.post("/api/favorites/toggle", self.toggle)

    def list(self, request):
        return request.provider.favorites()

    def toggle(self, request):
        did = request.body.get("did")
        if not did:
            raise ApiProblem(400, {"error": "did required"})
        return request.provider.toggle_favorite(str(did))
