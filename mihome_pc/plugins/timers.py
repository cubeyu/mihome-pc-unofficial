"""Timer (timer-backed automation) plugin."""

from ..kernel import ApiProblem, Plugin


def _parse_actions(body):
    from ..web.server import _parse_actions as parse
    return parse(body)


class TimersPlugin(Plugin):
    id = "timers"
    name = "定时与预约"
    version = "1.0.0"
    description = "定时任务的新建、改时间和删除（底层仍是自动化场景）。"
    requires = ("core",)

    def setup(self, api):
        api.post("/api/timer/create", self.create)
        api.post("/api/timer/update", self.update)
        api.post("/api/timer/delete", self.delete)

    @staticmethod
    def _scene_id(body):
        return body.get("scene_id") or body.get("id")

    def create(self, request):
        body = request.body
        hour, minute = body.get("hour"), body.get("minute")
        specs, error = _parse_actions(body)
        if hour is None or minute is None:
            raise ApiProblem(400, {"error": "hour/minute required"})
        if error or not specs:
            raise ApiProblem(400, {"error": error or "did or actions required"})
        try:
            hour, minute = int(hour), int(minute)
        except (TypeError, ValueError):
            raise ApiProblem(400, {"error": "hour/minute must be integers"})
        repeat = body.get("repeat") or "daily"
        if repeat not in ("daily", "workday", "holiday", "weekly"):
            raise ApiProblem(400, {"error": "unknown repeat"})
        days = body.get("days") or []
        if repeat == "weekly" and not days:
            raise ApiProblem(400, {"error": "days required for weekly"})
        name = body.get("name") or ""
        return request.provider.create_timer(
            None, hour, minute, name=name, actions=specs,
            repeat=repeat, days=days)

    def update(self, request):
        body = request.body
        scene_id = self._scene_id(body)
        if not scene_id:
            raise ApiProblem(400, {"error": "scene_id required"})
        hour, minute = body.get("hour"), body.get("minute")
        if hour is not None and minute is not None:
            try:
                hour, minute = int(hour), int(minute)
            except (TypeError, ValueError):
                raise ApiProblem(400, {"error": "hour/minute must be integers"})
        else:
            hour = minute = None
        return request.provider.update_timer(
            str(scene_id), name=body.get("name") or None,
            hour=hour, minute=minute)

    def delete(self, request):
        scene_id = self._scene_id(request.body)
        if not scene_id:
            raise ApiProblem(400, {"error": "scene_id required"})
        return request.provider.delete_timer(str(scene_id))
