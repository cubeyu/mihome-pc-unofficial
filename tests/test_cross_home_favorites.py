"""The common page aggregates local stars across every home."""
import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mihome_pc.plugins.devices import DevicesPlugin  # noqa: E402
from mihome_pc.web import server as web_server  # noqa: E402


class _HomeProviderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.original_data_dir = web_server._data_dir
        web_server._data_dir = lambda: self.tmp.name
        self.addCleanup(setattr, web_server, "_data_dir", self.original_data_dir)
        with open(os.path.join(self.tmp.name, "favorites.json"), "w",
                  encoding="utf-8") as handle:
            json.dump({"dids": ["d2", "d1", "d3"]}, handle)
        self.homes = [
            {"id": "h1", "name": "\u4e00\u53f7\u5bb6\u5ead", "dids": ["d1"],
             "roomlist": [{"id": "r1", "name": "\u5ba2\u5385",
                           "dids": ["d1", "d4"]}]},
            {"id": "h2", "name": "\u4e8c\u53f7\u5bb6\u5ead", "dids": [],
             "roomlist": [{"id": "r2", "name": "\u5367\u5ba4",
                           "dids": ["d2", "d3"]}]},
        ]
        self.records = [
            {"did": did, "model": "m", "name": did, "isOnline": True,
             "spec_type": "urn:test"}
            for did in ("d1", "d2", "d3", "d4")
        ]
        self.client = object()

    def provider(self):
        provider = web_server.CloudProvider(None, client=self.client)
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(provider, "_home_records",
                          return_value=self.homes).start()
        mock.patch.object(provider, "_load_devices",
                          return_value=self.records).start()
        def fake_view(did, refresh=True):
            self.assertFalse(refresh, "favorite payload must not block on cloud")
            return {"did": did, "model": "m", "name": did, "online": True,
                    "state": {}, "state_seen": {}, "groups": [],
                    "status_list": []}
        mock.patch.object(provider, "view", side_effect=fake_view).start()
        return provider

    def test_aggregates_favorites_from_multiple_homes(self):
        provider = self.provider()
        result = provider.favorite_devices()
        self.assertEqual([d["did"] for d in result], ["d2", "d1", "d3"])
        by_did = {d["did"]: d for d in result}
        self.assertEqual(by_did["d1"]["home_id"], "h1")
        self.assertEqual(by_did["d1"]["home_name"], "\u4e00\u53f7\u5bb6\u5ead")
        self.assertEqual(by_did["d1"]["room"], "\u5ba2\u5385")
        self.assertEqual(by_did["d2"]["home_name"], "\u4e8c\u53f7\u5bb6\u5ead")
        self.assertEqual(by_did["d2"]["room"], "\u5367\u5ba4")
        self.assertEqual([d["favorite_order"] for d in result], [0, 1, 2])
        self.assertTrue(all(d["pinned"] for d in result))
        self.assertNotIn("d4", by_did)

    def test_devices_response_carries_cross_home_favorite_list(self):
        class Provider:
            def rooms(self):
                return {"rooms": []}
            def devices(self):
                return [{"did": "d1", "pinned": True}]
            def homes(self):
                return {"homes": [], "current": "h1"}
            def favorite_devices(self):
                return [{"did": "d2", "home_name": "\u4e8c\u53f7\u5bb6\u5ead"}]

        payload = DevicesPlugin().list(SimpleNamespace(provider=Provider()))
        self.assertEqual(payload["devices"], [{"did": "d1", "pinned": True}])
        self.assertEqual(payload["favorite_devices"][0]["did"], "d2")

    def test_refresh_states_includes_off_home_favorite_once(self):
        provider = self.provider()
        class FakePropsClient:
            def __init__(self):
                self.calls = []
            def props(self, items, datasource=1):
                self.calls.append(list(items))
                return [{"did": did, "siid": siid, "piid": piid,
                         "code": 0, "value": did + ".value"}
                        for did, siid, piid in items]
        provider.client = FakePropsClient()
        class View:
            def __init__(self, did):
                self.did = did
            def poll_items(self):
                return [(self.did, 2, 1)]
        provider._views = {"d1": View("d1"), "d2": View("d2"),
                           "d3": View("d3"), "d4": View("d4")}
        provider._home_device_records = lambda: [self.records[0]]
        result = provider.refresh_states()
        self.assertEqual(len(provider.client.calls), 1)
        called = [item[0] for item in provider.client.calls[0]]
        self.assertEqual(called.count("d1"), 1)
        self.assertIn("d2", called)
        self.assertIn("d3", called)
        self.assertNotIn("d4", called)
        self.assertEqual(result["d2"]["state"]["2.1"], "d2.value")


class _FrontendTests(unittest.TestCase):
    def test_common_home_filter_and_explanation_exist(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "mihome_pc", "static", "index.html"),
                  encoding="utf-8") as handle:
            html = handle.read()
        with open(os.path.join(root, "mihome_pc", "static", "app.js"),
                  encoding="utf-8") as handle:
            js = handle.read()
        self.assertIn('id="common-home-chips"', html)
        self.assertIn('id="common-hint"', html)
        self.assertIn("\u6240\u6709\u5bb6\u5ead", html)
        self.assertIn("favoriteHomeGroups", js)
        self.assertIn("state.commonHomeFilter", js)
        self.assertIn("device.home_name", js)
        self.assertIn("state.favoriteDevices", js)


if __name__ == "__main__":
    unittest.main()
