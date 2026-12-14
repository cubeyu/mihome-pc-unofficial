"""Official card-config quick action extraction (offline)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mihome_pc.domain import quick  # noqa: E402
from mihome_pc.web import server as web_server  # noqa: E402


def control(service, name, address, widget, writable=True, **extra):
    item = {
        "service": service, "name": name, "address": address,
        "label": name, "widget": widget, "writable": writable,
    }
    item.update(extra)
    return item


class TestQuick(unittest.TestCase):
    def test_device_type_from_urn(self):
        self.assertEqual(
            quick.device_type(
                "urn:miot-spec-v2:device:air-conditioner:0000A004:xiaomi-h51h00:1"),
            "air-conditioner")
        self.assertEqual(quick.device_type("xiaomi.airc.h51h00"), "")

    def test_card_items_match_type_and_skip_disabled_urn(self):
        entries = [
            {"types": ["light"],
             "disable_type": ["urn:miot-spec-v2:device:light:0000A001:hoto-lamp02:1"],
             "card_items": [{"cardType": 1, "prop_key": "p:light:on"}]},
            {"types": ["air-conditioner"],
             "card_items": [{"cardType": 1,
                             "prop_key": "p:air-conditioner:on"}]},
        ]
        items = quick.select_card_items(
            entries, "urn:miot-spec-v2:device:air-conditioner:0000A004:x:1")
        self.assertEqual(items[0]["prop_key"], "p:air-conditioner:on")
        self.assertEqual(quick.select_card_items(
            entries, "urn:miot-spec-v2:device:light:0000A001:hoto-lamp02:1"),
            [])

    def test_action_priority_and_limit(self):
        device = {
            "controls": [
                control("air-conditioner", "on", "2.1", "switch"),
                control("air-conditioner", "mode", "2.2", "buttons",
                        options=[["cool", "Cool"]]),
                control("air-conditioner", "target-temperature", "2.4", "slider",
                        range=[16, 31, 0.5]),
                control("air-conditioner", "uv", "2.9", "switch"),
                control("environment", "temperature", "3.1", "value",
                        writable=False),
            ],
        }
        items = [
            {"cardType": 3, "prop_key": "p:air-conditioner:mode"},
            {"cardType": 4, "prop_key": "p:air-conditioner:target-temperature"},
            {"cardType": 1, "prop_key": "p:air-conditioner:on"},
            {"cardType": 101, "prop_key": "p:air-conditioner:uv"},
            {"cardType": 7, "prop_key": "p:environment:temperature"},
        ]
        actions = quick.build_actions(items, device)
        self.assertEqual(
            [(item["address"], item["kind"]) for item in actions],
            [("2.1", "toggle"), ("2.2", "enum"), ("2.4", "number")])

    def test_malformed_card_type_does_not_break_other_actions(self):
        device = {
            "controls": [control("light", "on", "2.1", "switch")],
        }
        items = [
            {"cardType": "not-a-number", "prop_key": "p:light:on"},
            {"cardType": [], "prop_key": "p:light:on"},
            {"cardType": 1, "prop_key": "p:light:on"},
        ]
        actions = quick.build_actions(items, device)
        self.assertEqual(len(actions), 1)
        self.assertEqual(actions[0]["kind"], "toggle")

    def test_status_only_card(self):
        device = {
            "controls": [
                control("washer", "status", "2.2", "value", writable=False),
                control("washer", "mode", "2.3", "select",
                        options=[["daily", "Daily"]]),
            ],
        }
        items = [
            {"cardType": 8, "prop_key": "p:washer:status"},
            {"cardType": 8, "prop_key": "p:washer:mode"},
        ]
        actions = quick.build_actions(items, device)
        self.assertEqual([item["kind"] for item in actions],
                         ["status", "status"])
        self.assertEqual([item["address"] for item in actions],
                         ["2.2", "2.3"])

    def test_slider_volume_and_skip_unusable_action(self):
        device = {
            "controls": [
                control("speaker", "volume", "2.1", "slider", range=[0, 100, 1]),
                control("speaker", "mute", "2.2", "switch"),
                control("play-control", "playing-state", "3.1", "value",
                        writable=False),
            ],
        }
        items = [
            {"cardType": 4, "prop_key": "p:speaker:volume"},
            {"cardType": 2, "prop_key": "p:speaker:mute"},
            {"cardType": 2,
             "prop_key": "p:play-control:playing-state,a:play-control:play"},
        ]
        actions = quick.build_actions(items, device)
        self.assertEqual(
            [(item["address"], item["kind"]) for item in actions],
            [("2.1", "number"), ("2.2", "toggle")])


class StubClient:
    base_url = "https://stub.invalid"


class TestProviderQuickActions(unittest.TestCase):
    def test_provider_maps_action_refs_by_did(self):
        provider = web_server.CloudProvider(None, client=StubClient())
        provider._card_config_entries = lambda force=False: [{
            "types": ["light"],
            "card_items": [{"cardType": 1, "prop_key": "p:light:on"}],
        }]
        provider.devices = lambda: [{
            "did": "light-1",
            "urn": "urn:miot-spec-v2:device:light:0000A001:x:1",
            "controls": [control("light", "on", "2.1", "switch")],
        }]
        result = provider.quick_actions()
        self.assertEqual(result["actions"]["light-1"][0]["kind"], "toggle")


if __name__ == "__main__":
    unittest.main()
