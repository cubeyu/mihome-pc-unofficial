"""Message centre: the flat list the UI renders.

``/v2/message/v2/typelist`` returns the newest message per type (that is why
the list is short); each record already carries a title, an optional body, a
device id and a timestamp.  Everything the UI needs is derived here so it can
be tested without a network.
"""
__all__ = ["normalise", "TYPE_LABELS"]

# Observed on a real account (2026-11-21): 6 = device alerts (cooking done,
# washing done, filter expired), 13 = scene/automation notices (run failed).
# Unknown types keep their number instead of being silently mislabelled.
TYPE_LABELS = {
    6: "\u8bbe\u5907\u6d88\u606f",
    11: "\u8bbe\u5907\u79bb\u7ebf",
    13: "\u573a\u666f\u901a\u77e5",
}


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _message(record, devices, home_of=None, home_lookup=None):
    kind = _int(record.get("type"))
    did = str(record.get("did") or "")
    params = record.get("params") if isinstance(record.get("params"), dict) else {}
    body = params.get("body") if isinstance(params.get("body"), dict) else {}
    room_extra = (body.get("homeRoomExtra")
                  if isinstance(body.get("homeRoomExtra"), dict) else {})
    home_id = body.get("home_id") or record.get("home_id") or 0
    home_owner = body.get("owner_uid") or record.get("home_owner") or 0
    home_name = room_extra.get("homeName") or ""
    ref = (home_of or {}).get(did) if did and home_of else None
    if ref:
        home_id = home_id or ref.get("id") or 0
        home_owner = home_owner or ref.get("owner_uid") or 0
        home_name = home_name or ref.get("name") or ""
    if home_id and home_lookup:
        ref = home_lookup.get(str(home_id))
        if ref:
            home_name = ref.get("name") or home_name
            home_owner = home_owner or ref.get("owner_uid") or 0
    home_id_text = (str(home_id) if home_id not in (None, 0, "", "0") else "")
    return {
        "id": str(record.get("msg_id") or ""),
        "type": kind,
        "type_label": TYPE_LABELS.get(kind, "\u6d88\u606f"),
        "title": record.get("title") or "",
        "content": record.get("content") or "",
        "did": did,
        "device": devices.get(did, "") if did else "",
        "time": _int(record.get("ctime")),
        "is_new": bool(_int(record.get("is_new"))),
        "image": record.get("img_url") or "",
        "home_id": home_id_text,
        "home_name": home_name,
        "home_owner": _int(home_owner),
    }


def normalise(payload, devices=None, home_of=None, home_lookup=None):
    """``{"messages": [...], "unread": n}`` newest first.

    ``devices`` maps did -> display name so the row can say which device it is.
    ``home_of`` maps did -> {id, name, owner_uid}; ``home_lookup`` maps a
    home id -> {name, owner_uid}.  The cloud puts the real home under
    ``params.body.home_id`` (the top-level field is often 0), so both the
    record and these fallbacks are consulted for family grouping.
    """
    data = payload if isinstance(payload, dict) else {}
    names = devices or {}
    messages = [_message(record, names, home_of=home_of,
                         home_lookup=home_lookup)
                for record in data.get("messages") or ()
                if isinstance(record, dict) and record.get("msg_id")]
    messages.sort(key=lambda item: item["time"], reverse=True)
    # 按类型汇总，供页面上的筛选小标签用（多的排前面）
    counts = {}
    labels = {}
    for item in messages:
        counts[item["type"]] = counts.get(item["type"], 0) + 1
        labels[item["type"]] = item["type_label"]
    types = [{"type": kind, "label": labels[kind], "count": count}
             for kind, count in sorted(counts.items(),
                                       key=lambda pair: (-pair[1], pair[0]))]
    return {"messages": messages,
            "types": types,
            "unread": sum(1 for item in messages if item["is_new"])}
