"""Multi-home selection, filtering and management (offline)."""
import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mihome_pc.domain import model                       # noqa: E402
from mihome_pc.web import server as web_server            # noqa: E402
from mihome_pc.xiaomi import auth, spec as spec_mod       # noqa: E402

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "fixtures", "specs")


class HomeClient:
    base_url = "https://stub.invalid"

    def __init__(self):
        self.homes_payload = {"homelist": [
            {"id": "h1", "name": "家 A", "uid": "u1", "shareflag": 0,
             "permit_level": 10, "dids": ["did-a"],
             "roomlist": [{"id": "r1", "name": "客厅",
                           "dids": ["did-a", "did-b"]}]},
            {"id": "h2", "name": "家 B", "uid": "u1", "shareflag": 0,
             "permit_level": 10, "dids": [],
             "roomlist": [{"id": "r2", "name": "卧室",
                           "dids": ["did-c"]}]},
            {"id": "h3", "name": "共享家", "uid": "u2", "shareflag": 1,
             "permit_level": 1, "dids": [],
             "roomlist": [{"id": "r3", "name": "书房",
                           "dids": ["did-d"]}]},
        ]}
        self.devices_payload = {"list": [
            {"did": did, "model": "xiaomi.tv.fsv1", "name": did,
             "isOnline": True}
            for did in ("did-a", "did-b", "did-c", "did-d")
        ]}
        self.props_calls = []
        self.create_calls = []
        self.delete_calls = []
        self.rename_calls = []

    def homes(self):
        return self.homes_payload

    def devices(self, home_id=None, start_did=None, limit=200):
        return self.devices_payload

    def props(self, items, datasource=1):
        self.props_calls.append(list(items))
        return [{"did": did, "siid": siid, "piid": piid, "code": 0,
                 "value": siid * 100 + piid, "updateTime": 100}
                for did, siid, piid in items]

    def create_home(self, name, room_names=None):
        self.create_calls.append((name, room_names))
        return 123456

    def delete_home(self, home_id, home_owner):
        self.delete_calls.append((str(home_id), str(home_owner)))
        return {"affect": 1}

    def rename_home(self, home_id, home_owner, name, **kwargs):
        self.rename_calls.append((str(home_id), str(home_owner), name))
        return {"id": str(home_id)}


class HomeCase(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.original_data_dir = web_server._data_dir
        web_server._data_dir = lambda: self.folder.name
        self.addCleanup(setattr, web_server, "_data_dir", self.original_data_dir)
        with open(os.path.join(FIXTURES, "television_fsv1.json"),
                  encoding="utf-8") as handle:
            parsed = spec_mod.parse_spec(json.load(handle))
        self.client = HomeClient()
        self.credentials = auth.Credentials(user_id="u1", c_user_id="cu",
                                            service_token="token",
                                            ssecurity="", device_id="dev")
        self.provider = web_server.CloudProvider(self.credentials,
                                                 client=self.client)
        self.provider._views = {
            did: model.DeviceView(did, "xiaomi.tv.fsv1", did, True, parsed)
            for did in ("did-a", "did-b", "did-c", "did-d")
        }
        self.provider._devices = list(self.client.devices_payload["list"])
        self.provider._devices_at = time.time()

    def test_devices_are_filtered_by_selected_home(self):
        devices = self.provider.devices()
        self.assertEqual({item["did"] for item in devices},
                         {"did-a", "did-b"})
        self.assertEqual(self.provider.select_home("h2")["home_id"], "h2")
        devices = self.provider.devices()
        self.assertEqual({item["did"] for item in devices}, {"did-c"})

    def test_home_metadata_counts_and_permissions(self):
        payload = self.provider.homes()
        self.assertEqual(payload["current"], "h1")
        by_id = {item["id"]: item for item in payload["homes"]}
        self.assertEqual(by_id["h1"]["device_count"], 2)
        self.assertTrue(by_id["h1"]["can_delete"])
        self.assertTrue(by_id["h2"]["can_rename"])
        self.assertFalse(by_id["h3"]["can_rename"])
        self.assertFalse(by_id["h3"]["can_delete"])

    def test_selected_home_survives_a_new_provider(self):
        self.provider.select_home("h2")
        again = web_server.CloudProvider(self.credentials, client=self.client)
        again._views = self.provider._views
        again._devices = self.provider._devices
        again._devices_at = self.provider._devices_at
        self.assertEqual(again.homes()["current"], "h2")

    def test_batch_states_only_cover_the_selected_home(self):
        self.provider.select_home("h2")
        result = self.provider.refresh_states()
        self.assertEqual(len(self.client.props_calls), 1)
        dids = {item[0] for item in self.client.props_calls[0]}
        self.assertEqual(dids, {"did-c"})
        self.assertIn("did-c", result)
        self.assertNotIn("did-a", result)

    def test_create_delete_and_rename_home(self):
        result = self.provider.create_home("新家")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["home_id"], "123456")
        self.assertEqual(self.client.create_calls, [("新家", None)])

        result = self.provider.rename_home("改名", home_id="h2")
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.client.rename_calls[-1], ("h2", "u1", "改名"))

        self.provider.select_home("h2")
        result = self.provider.delete_home("h2")
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.client.delete_calls[-1], ("h2", "u1"))
        self.assertEqual(self.provider.homes()["current"], "h1")

    def test_shared_home_cannot_be_deleted(self):
        result = self.provider.delete_home("h3")
        self.assertFalse(result["ok"])
        self.assertEqual(self.client.delete_calls, [])


if __name__ == "__main__":
    unittest.main()
