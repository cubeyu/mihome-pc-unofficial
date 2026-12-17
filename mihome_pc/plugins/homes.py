"""Homes, rooms and members plugin."""

from ..kernel import ApiProblem, Plugin


class HomesPlugin(Plugin):
    id = "homes"
    name = "家庭与房间"
    version = "1.0.0"
    description = "家庭列表/选择/创建/删除/改名、成员列表、房间增删改和设备搬家。"
    requires = ("core",)

    def setup(self, api):
        api.get("/api/homes", self.homes)
        api.get("/api/members", self.members)
        api.post("/api/home/select", self.select)
        api.post("/api/home/create", self.create)
        api.post("/api/home/delete", self.delete)
        api.post("/api/home/rename", self.rename)
        api.post("/api/room/add", self.room_add)
        api.post("/api/room/delete", self.room_delete)
        api.post("/api/room/move", self.room_move)
        api.post("/api/room/rename", self.room_rename)

    def homes(self, request):
        return request.provider.homes()

    def members(self, request):
        return request.provider.members()

    @staticmethod
    def _id(body):
        return body.get("id") or body.get("home_id")

    def select(self, request):
        home_id = self._id(request.body)
        if not home_id:
            raise ApiProblem(400, {"error": "home id required"})
        return request.provider.select_home(str(home_id))

    def create(self, request):
        name = request.body.get("name")
        if name is None:
            raise ApiProblem(400, {"error": "name required"})
        return request.provider.create_home(name)

    def delete(self, request):
        home_id = self._id(request.body)
        if not home_id:
            raise ApiProblem(400, {"error": "home id required"})
        return request.provider.delete_home(str(home_id))

    def rename(self, request):
        body = request.body
        name = body.get("name")
        if name is None:
            raise ApiProblem(400, {"error": "name required"})
        return request.provider.rename_home(name, home_id=self._id(body))

    def room_add(self, request):
        name = request.body.get("name")
        if name is None:
            raise ApiProblem(400, {"error": "name required"})
        return request.provider.add_room(name)

    @staticmethod
    def _room_id(body):
        return body.get("room_id") or body.get("id")

    def room_delete(self, request):
        room_id = self._room_id(request.body)
        if not room_id:
            raise ApiProblem(400, {"error": "room_id required"})
        return request.provider.delete_room(room_id)

    def room_move(self, request):
        body = request.body
        did, room_id = body.get("did"), self._room_id(body)
        if not did or not room_id:
            raise ApiProblem(400, {"error": "did/room_id required"})
        return request.provider.move_device(str(did), room_id)

    def room_rename(self, request):
        body = request.body
        room_id, name = self._room_id(body), body.get("name")
        if not room_id or name is None:
            raise ApiProblem(400, {"error": "room_id/name required"})
        return request.provider.rename_room(room_id, name)
