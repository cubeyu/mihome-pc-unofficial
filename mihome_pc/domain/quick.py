"""Official device-card quick operations.

Xiaomi's app ships a per-MIoT-type card definition in
``card_control_miotspec_config``: each entry selects a device type, lists
``card_items`` (cardType + prop key) and sometimes operations.  We do not
ship that third-party config; the provider fetches it into the local catalog
directory and this module only turns it into references to controls that are
already present in our device payload.
"""
__all__ = ["device_type", "select_card_items", "build_actions"]

# cardType -> how the UI should present it.  These values come from
# ``OooOOO0.OooO00o`` in the Mi Home APK:
#   1/2/101 toggle, 3 multi-button, 4 plus/minus, 5/11 slider,
#   7/8 read-only text.
_ACTION_PRIORITY = {1: 0, 3: 1, 4: 2, 2: 3, 5: 4, 11: 5, 12: 6, 101: 7}
_STATUS_TYPES = (7, 8)
_MAX_ACTIONS = 3


def device_type(urn):
    """Return the device type segment of a MIoT spec URN."""
    parts = str(urn or "").split(":")
    if len(parts) > 3 and parts[0] == "urn":
        return parts[3]
    return ""


def _excluded(entry, urn):
    for value in entry.get("disable_type") or ():
        value = str(value or "")
        if value and (urn == value or urn.startswith(value + ":")):
            return True
    return False


def select_card_items(entries, urn):
    """Pick the first card definition matching the device's type and URN."""
    kind = device_type(urn)
    if not kind or not isinstance(entries, list):
        return []
    urn = str(urn or "")
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        if kind not in (entry.get("types") or ()):
            continue
        if _excluded(entry, urn):
            continue
        items = entry.get("card_items") or []
        if items:
            return items
    return []


def _lookup(device, service, name):
    for key in ("controls", "status_list"):
        for control in device.get(key) or ():
            if control.get("service") == service and control.get("name") == name:
                return control
    return None


def _property_key(value):
    """``p:service:property`` (possibly one item of a comma-separated key)."""
    for part in str(value or "").split(","):
        part = part.strip()
        if not part.startswith("p:"):
            continue
        bits = part.split(":", 2)
        if len(bits) == 3 and bits[1] and bits[2]:
            return bits[1], bits[2]
    return None


def _kind(card_type, control):
    widget = control.get("widget") or ""
    if card_type in _STATUS_TYPES:
        return "status"
    if not control.get("writable"):
        return None
    if card_type in (1, 2, 101):
        if widget == "switch":
            return "toggle"
        if widget in ("select", "buttons"):
            return "enum"
        if widget == "slider":
            return "slider"
        if widget in ("stepper", "number"):
            return "number"
        return None
    if card_type == 3:
        if widget in ("select", "buttons"):
            return "enum"
        if widget == "slider":
            return "slider"
        if widget in ("stepper", "number"):
            return "number"
        if widget == "switch":
            return "toggle"
        return None
    if card_type == 4:
        return "number" if control.get("range") else None
    if card_type in (5, 11):
        if widget in ("slider", "stepper", "number"):
            return "slider"
        return "slider" if control.get("range") else None
    if card_type == 12:
        if widget in ("select", "buttons"):
            return "enum"
        if widget in ("stepper", "number"):
            return "number"
        return "slider" if control.get("range") else None
    return None


def build_actions(card_items, device):
    """Return compact action references for the device's quick card.

    Only references (address/kind) are returned; the device payload already
    carries the controls, ranges, units and enum labels used by the UI.
    Devices whose official card is status-only (washer, dishwasher, …) get a
    small status readout instead of fake buttons.
    """
    if not isinstance(card_items, list) or not isinstance(device, dict):
        return []
    actions = []
    statuses = []
    seen = set()

    for index, item in enumerate(card_items):
        if not isinstance(item, dict):
            continue
        try:
            card_type = int(item.get("cardType") or 0)
        except (TypeError, ValueError):
            # The config is downloaded at runtime; one malformed entry must not
            # disable every other quick card or turn the API into a 500.
            continue
        if card_type in (6, 14, 17, 18, 20):
            continue
        key = _property_key(item.get("prop_key"))
        if key is None:
            continue
        control = _lookup(device, key[0], key[1])
        if control is None:
            continue
        address = str(control.get("address") or "")
        if not address or address in seen:
            continue
        kind = _kind(card_type, control)
        if kind is None:
            continue
        ref = {
            "address": address,
            "kind": kind,
            "card_type": card_type,
            "_index": index,
            "label": control.get("label") or control.get("name") or "",
            "service_label": control.get("service_label") or control.get("service") or "",
        }
        seen.add(address)
        if kind == "status":
            statuses.append(ref)
        else:
            actions.append(ref)

    actions.sort(key=lambda item: (
        _ACTION_PRIORITY.get(item["card_type"], 99), item["_index"]))
    result = actions[:_MAX_ACTIONS]
    limit = _MAX_ACTIONS if actions else 2
    for ref in statuses:
        if len(result) >= limit:
            break
        result.append(ref)
    counts = {}
    for ref in result:
        counts[ref["label"]] = counts.get(ref["label"], 0) + 1
    for ref in result:
        if counts.get(ref["label"], 0) > 1 and ref.get("service_label"):
            service = ref["service_label"]
            if service != ref["label"]:
                ref["label"] = service + " \u00b7 " + ref["label"]
    for ref in result:
        ref.pop("_index", None)
        ref.pop("service_label", None)
    return result
