"""Expired serviceToken handling, pinned against a real local socket.

The Mi Home gateway reports an expired serviceToken as HTTP 426 with the plain
body ``{"code": 0, "message": "SERVICETOKEN_EXPIRED"}``.  ``code`` is 0, so the
old client treated the error itself as a successful result: home/device lists
silently became empty while the UI still said "logged in".  These tests cover
the detection, the one-shot renewal + retry, and the provider's persistence.
"""
import base64
import json
import os
import sys
import tempfile
import threading
import unittest

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mihome_pc.web import server as web_server             # noqa: E402
from mihome_pc.xiaomi import auth, cloud                 # noqa: E402

SSECURITY = base64.b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
EXPIRED = {"code": 0, "message": "SERVICETOKEN_EXPIRED"}


class _GatewayServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, *args, **kwargs):
        ThreadingHTTPServer.__init__(self, *args, **kwargs)
        self.calls = []
        self.responder = None


class _ReplyHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        cookie = self.headers.get("Cookie") or ""
        self.server.calls.append({"path": self.path, "cookie": cookie})
        status, payload = self.server.responder(self.path, cookie)
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class _ServerCase(unittest.TestCase):
    def setUp(self):
        self.server = _GatewayServer(("127.0.0.1", 0), _ReplyHandler)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.daemon = True
        self.thread.start()
        self.addCleanup(self._stop)
        host, port = self.server.server_address
        self.base_url = "http://%s:%d/app" % (host, port)

    def _stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)


def _session(token="old"):
    return cloud.Session(user_id="42", c_user_id="cu", service_token=token,
                         ssecurity=SSECURITY, device_id="dev1")


class ClientTokenExpiryCase(_ServerCase):
    def test_426_renews_once_and_retries(self):
        def responder(path, cookie):
            if "serviceToken=old" in cookie:
                return 426, EXPIRED
            return 200, {"code": 0, "result": {"homelist": [{"name": "home"}]}}

        self.server.responder = responder
        session = _session()
        renewals = []

        def refresh():
            renewals.append(session.service_token)
            session.service_token = "new"

        client = cloud.CloudClient(session, base_url=self.base_url,
                                   token_refresher=refresh)
        self.assertEqual(client.homes(), {"homelist": [{"name": "home"}]})
        self.assertEqual(renewals, ["old"])
        self.assertEqual(len(self.server.calls), 2)
        self.assertIn("serviceToken=old", self.server.calls[0]["cookie"])
        self.assertIn("serviceToken=new", self.server.calls[1]["cookie"])

    def test_426_without_refresher_raises_AuthError(self):
        self.server.responder = lambda path, cookie: (426, EXPIRED)
        client = cloud.CloudClient(_session(), base_url=self.base_url)
        with self.assertRaises(cloud.AuthError) as caught:
            client.homes()
        self.assertEqual(caught.exception.code, 426)
        self.assertEqual(len(self.server.calls), 1)

    def test_failed_refresh_becomes_AuthError_with_no_retry(self):
        self.server.responder = lambda path, cookie: (426, EXPIRED)

        def refresh():
            raise RuntimeError("passToken rejected")

        client = cloud.CloudClient(_session(), base_url=self.base_url,
                                   token_refresher=refresh)
        with self.assertRaises(cloud.AuthError) as caught:
            client.homes()
        self.assertIn("passToken rejected", str(caught.exception))
        self.assertEqual(len(self.server.calls), 1)

    def test_refresh_that_keeps_the_old_token_retries_only_once(self):
        self.server.responder = lambda path, cookie: (426, EXPIRED)
        renewals = []

        def refresh():
            renewals.append(1)

        client = cloud.CloudClient(_session(), base_url=self.base_url,
                                   token_refresher=refresh)
        with self.assertRaises(cloud.AuthError):
            client.homes()
        self.assertEqual(renewals, [1])
        self.assertEqual(len(self.server.calls), 2)


class ProviderTokenExpiryCase(_ServerCase):
    def test_provider_renews_persists_and_retries(self):
        directory = tempfile.mkdtemp(prefix="mihome-token-")
        self.addCleanup(lambda: _remove_tree(directory))
        path = os.path.join(directory, "credentials.json")
        credentials = auth.Credentials(
            user_id="42", c_user_id="cu", service_token="old",
            ssecurity=SSECURITY, pass_token="pass", device_id="dev1")
        auth.save_credentials(credentials, path)
        seen = []

        def refresher(current):
            seen.append(current.service_token)
            fresh = auth.Credentials.from_dict(current.to_dict())
            fresh.service_token = "new"
            return fresh

        provider = web_server.CloudProvider(
            credentials, credentials_path=path, refresher=refresher)
        provider.client.base_url = self.base_url

        def responder(path, cookie):
            if "serviceToken=old" in cookie:
                return 426, EXPIRED
            return 200, {"code": 0, "result": {"list": [
                {"did": "1", "model": "test.model"}]}}

        self.server.responder = responder
        self.assertEqual(provider._load_devices(force=True),
                         [{"did": "1", "model": "test.model"}])
        self.assertEqual(seen, ["old"])
        self.assertEqual(provider.credentials.service_token, "new")
        self.assertEqual(provider.client.session.service_token, "new")
        self.assertEqual(auth.load_credentials(path).service_token, "new")

    def test_provider_adopts_a_newer_credentials_file(self):
        directory = tempfile.mkdtemp(prefix="mihome-token-")
        self.addCleanup(lambda: _remove_tree(directory))
        path = os.path.join(directory, "credentials.json")
        old = auth.Credentials(user_id="42", c_user_id="cu", service_token="old",
                               ssecurity=SSECURITY, pass_token="pass",
                               device_id="dev1")
        auth.save_credentials(old, path)
        seen = []
        provider = web_server.CloudProvider(
            old, credentials_path=path,
            refresher=lambda current: seen.append(current) or current)
        provider.client.base_url = self.base_url
        newer = auth.Credentials.from_dict(old.to_dict())
        newer.service_token = "new"
        auth.save_credentials(newer, path)
        self.server.responder = lambda path, cookie: (
            (426, EXPIRED) if "serviceToken=old" in cookie
            else (200, {"code": 0, "result": {"list": []}}))
        self.assertEqual(provider._load_devices(force=True), [])
        self.assertEqual(seen, [])
        self.assertEqual(provider.client.session.service_token, "new")


def _remove_tree(path):
    for name in os.listdir(path):
        os.remove(os.path.join(path, name))
    os.rmdir(path)


if __name__ == "__main__":
    unittest.main()
