"""Message center plugin."""

from ..kernel import ApiProblem, Plugin


class MessagesPlugin(Plugin):
    id = "messages"
    name = "消息中心"
    version = "1.0.0"
    description = "未读数、消息列表、设备历史、标记已读和删除。"
    requires = ("core",)

    def setup(self, api):
        api.get("/api/messages/unread", self.unread)
        api.get("/api/messages/device", self.device)
        api.get("/api/messages", self.messages)
        api.post("/api/messages/read", self.read)
        api.post("/api/messages/delete", self.delete)

    def unread(self, request):
        return {"unread": request.provider.unread_count()}

    def device(self, request):
        did = request.query.get("did")
        if not did:
            raise ApiProblem(400, {"error": "did required"})
        try:
            limit = int(request.query.get("limit") or 20)
        except ValueError:
            limit = 20
        return request.provider.device_messages(did, limit=limit)

    def messages(self, request):
        provider = request.provider
        if request.query.get("refresh"):
            return provider.refresh_messages()
        return provider.messages()

    def read(self, request):
        return request.provider.mark_messages_read()

    def delete(self, request):
        msg_id = request.body.get("msg_id") or request.body.get("id")
        if not msg_id:
            raise ApiProblem(400, {"error": "msg_id required"})
        return request.provider.delete_message(str(msg_id))
