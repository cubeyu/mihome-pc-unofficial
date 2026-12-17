"""Fetch Xiaomi's app-level UI configs.

These configs are third-party data (the same family as the local model
catalog), so they are never bundled.  The app fetches them on demand into the
local catalog directory and falls back to the plain device card when they are
unavailable.
"""
import json
import urllib.parse
import urllib.request

CARD_CONFIG_NAME = "card_control_miotspec_config"
CARD_CONFIG_VERSION = "7"
CARD_CONFIG_LANG = "en"


def _root(base_url):
    root = str(base_url or "https://api.mijia.tech/app").rstrip("/")
    if root.endswith("/app"):
        root = root[:-4]
    return root


def fetch_action_config(base_url, timeout=8.0):
    """Download ``card_control_miotspec_config`` and return its entry list."""
    data = json.dumps({
        "lang": CARD_CONFIG_LANG,
        "name": CARD_CONFIG_NAME,
        "version": CARD_CONFIG_VERSION,
    }, separators=(",", ":"))
    url = (_root(base_url) + "/app/service/getappconfig?"
           + urllib.parse.urlencode({"data": data}))
    request = urllib.request.Request(
        url, headers={"User-Agent": "MiHome/11.9.705"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict) or payload.get("code") != 0:
        raise RuntimeError(str((payload or {}).get("message") or "config failed"))
    result = payload.get("result") or {}
    content = result.get("content") or "[]"
    entries = json.loads(content)
    if not isinstance(entries, list):
        raise ValueError("unexpected card config shape")
    return entries
