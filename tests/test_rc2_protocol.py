"""Protocol corrections verified against Mi Home 11.10.703 / live CN tests."""
import json
import os
import sys
import unittest
from urllib.parse import parse_qs, urlsplit
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mihome_pc.web import server as web_server  # noqa: E402
from mihome_pc.xiaomi import appconfig, auth, cloud, plugin, sign  # noqa: E402
from test_device_info import StubClient  # noqa: E402


class CredentialSidTests(unittest.TestCase):
    def test_old_credentials_default_to_legacy_sid(self):
        old = json.loads(json.dumps(
            auth.Credentials(user_id="1", service_token="t").to_dict()))
        old.pop("sid", None)
        loaded = auth.Credentials.from_dict(old)
        self.assertEqual(loaded.sid, auth.SID_MIHOME)
        self.assertEqual(loaded.sid, "xiaomiio")

    def test_new_sid_round_trips(self):
        c = auth.Credentials(user_id="1", service_token="t", sid=auth.SID_CN)
        again = auth.Credentials.from_dict(c.to_dict())
        self.assertEqual(again.sid, "mijia")

    def test_session_uses_credential_sid(self):
        session = web_server._session(
            auth.Credentials(user_id="1", service_token="t", sid=auth.SID_CN))
        self.assertEqual(session.sid, "mijia")
        legacy = web_server._session(auth.Credentials(user_id="1"))
        self.assertEqual(legacy.sid, "xiaomiio")


class HostAndAlgorithmTests(unittest.TestCase):
    def _session(self, sid):
        return cloud.Session(user_id="1", c_user_id="c", service_token="t",
                             ssecurity="SS", device_id="d", sid=sid)

    def test_mijia_session_defaults_to_cn_mijia_host_aes(self):
        client = cloud.CloudClient(self._session("mijia"))
        self.assertEqual(client.base_url, cloud.BASE_MIJIA_TECH)
        self.assertIn(client.algorithm, (sign.ALGORITHM_AES, "ENCRYPT-AES"))

    def test_legacy_session_keeps_old_host_rc4(self):
        client = cloud.CloudClient(self._session("xiaomiio"))
        self.assertEqual(client.algorithm, sign.ALGORITHM_RC4)
        self.assertTrue(client.base_url.startswith("https://api.io.mi.com"))

    def test_core_paths_are_rewritten_only_on_mijia_host(self):
        client = cloud.CloudClient(self._session("mijia"))
        self.assertEqual(client._url("/miotspec/prop/get"),
                         "https://core.api.mijia.tech/app/miotspec/prop/get")
        self.assertEqual(client._url("/v2/home/home_device_list"),
                         "https://core.api.mijia.tech/app/v2/home/home_device_list")
        self.assertEqual(client._url("/some/other/path"),
                         "https://api.mijia.tech/app/some/other/path")
        fake = cloud.CloudClient(self._session("mijia"),
                                 base_url="http://127.0.0.1:9/app")
        self.assertEqual(fake._url("/miotspec/prop/get"),
                         "http://127.0.0.1:9/app/miotspec/prop/get")

    def test_core_list_is_the_observed_36_paths(self):
        self.assertEqual(len(cloud.CORE_ROUTE_PATHS), 36)

    def test_new_provider_defaults_follow_credential_sid(self):
        new = web_server.CloudProvider(auth.Credentials(
            user_id="1", c_user_id="c", service_token="t", ssecurity="SS",
            device_id="d", sid=auth.SID_CN))
        self.assertEqual(new.client.base_url, cloud.BASE_MIJIA_TECH)
        self.assertEqual(new.client.algorithm, sign.ALGORITHM_AES)
        old = web_server.CloudProvider(auth.Credentials(
            user_id="1", c_user_id="c", service_token="t", ssecurity="SS",
            device_id="d"))
        self.assertEqual(old.client.base_url, cloud.BASE_IO)
        self.assertEqual(old.client.algorithm, sign.ALGORITHM_RC4)

    def test_new_login_requests_cn_sid_even_with_legacy_default_preserved(self):
        class CapturingQr:
            def __init__(self, qr_size=240, sid="xiaomiio"):
                self.qr_size = qr_size
                self.sid = sid

        with mock.patch.object(auth, "QrLogin", CapturingQr):
            login = web_server._new_login()
        self.assertEqual(login.qr_size, 400)
        self.assertEqual(login.sid, auth.SID_CN)


class PluginRequestTests(unittest.TestCase):
    def test_latest_plugin_request_shape(self):
        body = plugin._request_body("yeelink.light.mbulb3")
        latest = body["latest_req"]
        self.assertEqual(latest["api_version"], 10120)
        self.assertEqual(latest["app_platform"], "Android")
        self.assertEqual(latest["region"], "CN")
        self.assertNotIn("app_type", latest)
        self.assertEqual(body["backup_req"]["api_level"], 111)
        self.assertEqual(body["backup_req"]["app_platform"], "phone")

    def test_latest_info_wins_over_zero_legacy_plugin(self):
        class Client:
            def post(self, path, body):
                self.path = path
                return {
                    "latest_info": [{"model": "m", "plugin_id": 1003923,
                                     "plugin_package_id": 1015837, "version": 17}],
                    "backup_info": [{"model": "m", "plugin_id": 0}],
                }

        client = Client()
        info = plugin.fetch_plugin_info(client, "m")
        self.assertEqual(info["plugin_id"], 1003923)
        self.assertEqual(client.path, "/v2/plugin/fetch_plugin")


class AppConfigRequestTests(unittest.TestCase):
    def test_action_config_uses_lang_and_new_cn_default(self):
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b'{"code":0,"result":{"content":"[]"}}'

        with mock.patch.object(appconfig.urllib.request, "urlopen",
                               return_value=Response()) as opened:
            entries = appconfig.fetch_action_config(None)
        self.assertEqual(entries, [])
        url = opened.call_args[0][0].full_url
        parts = urlsplit(url)
        self.assertEqual(parts.netloc, "api.mijia.tech")
        data = json.loads(parse_qs(parts.query)["data"][0])
        self.assertEqual(data["lang"], "en")
        self.assertNotIn("language", data)

    def test_snapshot_env_can_use_new_sid_without_changing_old_default(self):
        self.assertEqual(auth.SID_CN, "mijia")
        self.assertEqual(auth.SID_MIHOME, "xiaomiio")
        self.assertEqual(auth.QrLogin().sid, "xiaomiio")
        self.assertEqual(auth.QrLogin(sid=auth.SID_CN).sid, "mijia")


class StateReadPolicyTests(unittest.TestCase):
    """Actual CN acceptance exposed the cost of datasource=2 polling.

    11.10.703 semantics: ds=2 waits for the device; AC/dishwasher/pet-waterer
    answered -704083036 (Connect device timeout) after ~6s.  ds=1 returned
    their cached state in 0.2-0.9s.  Routine reads must use ds=1; ds=2 stays
    opt-in for explicit probes.
    """

    class _Client:
        def __init__(self):
            self.calls = []

        def props(self, items, datasource=1):
            self.calls.append((list(items), datasource))
            return [{"did": "d", "siid": 2, "piid": 1,
                     "code": 0, "value": True}]

    class _View:
        def poll_items(self):
            return [("d", 2, 1)]

    def test_refresh_state_uses_fast_cache_datasource(self):
        client = self._Client()
        provider = web_server.CloudProvider(None, client=client)
        provider._views["d"] = self._View()
        state = provider.refresh_state("d")
        self.assertEqual(state, {"2.1": True})
        self.assertEqual(client.calls[0][1], 1)

    def test_refresh_states_uses_fast_cache_datasource(self):
        client = self._Client()
        provider = web_server.CloudProvider(None, client=client)
        provider._views["d"] = self._View()
        with mock.patch.object(provider, "_home_device_records",
                               return_value=[{"did": "d"}]):
            result = provider.refresh_states()
        self.assertEqual(result["d"]["state"], {"2.1": True})
        self.assertEqual(client.calls[0][1], 1)

    def test_device_info_does_not_block_on_tcp_presence(self):
        class LocalStub(StubClient):
            def devices(self, home_id=None, start_did=None, limit=200):
                payload = super().devices(home_id, start_did, limit)
                payload["list"][0]["localip"] = "192.0.2.10"
                return payload

        provider = web_server.CloudProvider(None, client=LocalStub())
        with mock.patch.object(provider, "presence",
                               side_effect=AssertionError("must not probe")):
            info = provider.device_info("d1")
        self.assertFalse(info["presence"]["checked"])
        self.assertEqual(info["presence"]["ip"], "192.0.2.10")

    def test_clicking_a_device_uses_already_cached_state(self):
        class RichView:
            did = "d"
            model = "m"
            remote = None

            def poll_items(self):
                return [("d", 2, 1)]

            def to_dict(self):
                return {"did": "d", "groups": [], "status_list": []}

        client = self._Client()
        provider = web_server.CloudProvider(None, client=client)
        provider._views["d"] = RichView()
        provider._states["d"] = {(2, 1): True}
        payload = provider.view("d")
        self.assertEqual(payload["state"], {"2.1": True})
        self.assertEqual(client.calls, [])


class FrontendRefreshPolicyTests(unittest.TestCase):
    def test_event_first_and_visible_only_low_frequency_fallback(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        path = os.path.join(root, "mihome_pc", "static", "app.js")
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        start = source.index("function startPolling()")
        poll = source[start:source.index("function stopPolling()", start)]
        self.assertIn("document.hidden", poll)
        self.assertIn("}, 10000);", poll)
        self.assertNotIn("}, 5000);", poll)
        opening = source[source.index("function openDevice(did)"):
                          source.index("function goHome()")]
        self.assertIn("refreshOnce(did);", opening,
                      "opening a device is an explicit refresh event")
        fast = source[source.index("function fastPoll(view)"):
                      source.index("function refreshOnce(did)")]
        self.assertIn("if (document.hidden) { return; }", fast)


if __name__ == "__main__":
    unittest.main()
