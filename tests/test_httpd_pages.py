"""HTTP server behavior testable on the host: byte-safe Content-Length
(the emoji-pages truncation bug), secret stripping, settings deep-merge,
multipart upload parsing, full-send loop."""

import json
import os
import socket
import sys
import tempfile
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LIB = os.path.join(_ROOT, "ESP32-CAMmicropythonProjectV10Final", "lib")
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

import esp32cam.httpd as httpd  # noqa: E402


class FakeClientSocket:
    def __init__(self):
        self.sent = b""

    def send(self, data):
        self.sent += bytes(data)
        return len(data)


class TestByteSafeContentLength(unittest.TestCase):
    """The old senders used len(str); the pages contain emoji, so the tail
    of every HTML page was cut off."""

    def test_content_length_helper_counts_bytes(self):
        text = "ok \U0001F4F7 done"
        self.assertEqual(httpd.HTTPServer._content_length(text),
                         len(text.encode("utf-8")))

    def test_send_html_counts_bytes(self):
        server = httpd.HTTPServer()
        sock = FakeClientSocket()
        emoji_html = "<html>📸 done</html>"
        server._send_html(sock, emoji_html)
        header, _, body = sock.sent.partition(b"\r\n\r\n")
        self.assertIn(b"Content-Length: %d" % len(body), header)
        self.assertEqual(body, emoji_html.encode("utf-8"))
        self.assertTrue(body.rstrip().endswith(b"</html>"))

    def test_send_json_counts_bytes(self):
        server = httpd.HTTPServer()
        sock = FakeClientSocket()
        server._send_json(sock, {"msg": "🔋 3.7V"})
        header, _, body = sock.sent.partition(b"\r\n\r\n")
        self.assertIn(b"Content-Length: %d" % len(body), header)

    def test_send_response_counts_bytes(self):
        server = httpd.HTTPServer()
        sock = FakeClientSocket()
        server._send_response(sock, 503, "Camera ⛔ unavailable")
        header, _, body = sock.sent.partition(b"\r\n\r\n")
        self.assertIn(b"HTTP/1.0 503 Service Unavailable", header)
        self.assertIn(b"Content-Length: %d" % len(body), header)

    def test_settings_page_sent_complete(self):
        # end-to-end: the real settings page (contains emoji) must arrive
        # with a Content-Length matching its encoded size
        server = httpd.HTTPServer()
        sock = FakeClientSocket()
        html = server._settings_page_html()
        server._send_html(sock, html)
        header, _, body = sock.sent.partition(b"\r\n\r\n")
        self.assertIn(b"Content-Length: %d" % len(body), header)
        self.assertEqual(len(body), len(html.encode("utf-8")))
        self.assertTrue(body.rstrip().endswith(b"</html>"))


class TestSecretStripping(unittest.TestCase):
    def test_strips_passwords(self):
        data = {
            "wifi": {"sta": {"ssid": "home", "password": "hunter2"},
                     "ap": {"ssid": "x", "password": "ap-pass"}},
            "mqtt": {"user": "bob", "password": "mq-pass"},
            "app": {"mode": "streamer"},
        }
        out = httpd.HTTPServer._strip_secrets(data)
        self.assertEqual(out["wifi"]["sta"]["password"], "")
        self.assertEqual(out["wifi"]["ap"]["password"], "")
        self.assertEqual(out["mqtt"]["password"], "")
        self.assertEqual(out["wifi"]["sta"]["ssid"], "home")   # kept
        self.assertEqual(out["mqtt"]["user"], "bob")           # kept

    def test_tolerates_missing_sections(self):
        out = httpd.HTTPServer._strip_secrets({"app": {}})
        self.assertEqual(out, {"app": {}})


class TestBodyTextRecovery(unittest.TestCase):
    def test_utf8_survives_latin1_roundtrip(self):
        server = httpd.HTTPServer()
        body = '{"wifi": {"sta": {"password": "pässwörd"}}}'
        wire = body.encode("utf-8").decode("latin-1")  # what the server sees
        self.assertEqual(server._decode_body_text(wire), body)


class TestSettingsMerge(unittest.TestCase):
    def test_merge_keeps_unsent_keys(self):
        server = httpd.HTTPServer()
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = os.path.join(tmp, "config.json")
            with open(cfg_path, "w") as fh:
                json.dump({"mqtt": {"enabled": True, "client_id": "fixed",
                                    "broker": "old.local"},
                           "webhook": {"enabled": True, "url": "keep.me"},
                           "doorbell": {"wake_gpio": 12},
                           "tank_monitor": {"trig_pin": 12}},
                          fh)
            real_open = open

            def fake_open(path, *a, **kw):
                if path == "/config.json":
                    path = cfg_path
                return real_open(path, *a, **kw)

            import builtins
            builtins.open, saved = fake_open, builtins.open
            try:
                server._merge_settings({"mqtt": {"broker": "new.local"}})
            finally:
                builtins.open = saved
            with open(cfg_path) as fh:
                merged = json.load(fh)
        self.assertEqual(merged["mqtt"]["broker"], "new.local")
        # everything the form does not send survived (the old code wiped it)
        self.assertTrue(merged["mqtt"]["enabled"])
        self.assertEqual(merged["mqtt"]["client_id"], "fixed")
        self.assertTrue(merged["webhook"]["enabled"])
        self.assertEqual(merged["webhook"]["url"], "keep.me")
        self.assertEqual(merged["doorbell"]["wake_gpio"], 12)
        self.assertEqual(merged["tank_monitor"]["trig_pin"], 12)

    def test_empty_password_keeps_stored_password(self):
        server = httpd.HTTPServer()
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = os.path.join(tmp, "config.json")
            with open(cfg_path, "w") as fh:
                json.dump({"wifi": {"sta": {"ssid": "home",
                                            "password": "secret"}}}, fh)
            real_open = open

            def fake_open(path, *a, **kw):
                if path == "/config.json":
                    path = cfg_path
                return real_open(path, *a, **kw)

            import builtins
            builtins.open, saved = fake_open, builtins.open
            try:
                server._merge_settings({"wifi": {"sta": {"ssid": "new",
                                                         "password": ""}}})
            finally:
                builtins.open = saved
            with open(cfg_path) as fh:
                merged = json.load(fh)
        self.assertEqual(merged["wifi"]["sta"]["ssid"], "new")
        self.assertEqual(merged["wifi"]["sta"]["password"], "secret")


class TestUploadParsing(unittest.TestCase):
    def _request(self, filename, content):
        body = (b"--BOUNDARY\r\n"
                b'Content-Disposition: form-data; name="file"; filename="'
                + filename.encode() + b'"\r\n'
                b"Content-Type: application/octet-stream\r\n"
                b"\r\n" + content + b"\r\n--BOUNDARY--\r\n")
        return ("POST /api/upload HTTP/1.1\r\nHost: x\r\n"
                "Content-Length: %d\r\n"
                "Content-Type: multipart/form-data; boundary=BOUNDARY\r\n\r\n"
                % len(body)).encode() + body

    def test_upload_writes_exact_binary_bytes(self):
        # the old handler decoded/wrote in text mode: binaries corrupted
        import tempfile
        content = bytes(range(256)) + b"\x00\xffJPEG"
        request = self._request("snap.jpg", content).decode("latin-1")

        server = httpd.HTTPServer()
        sock = FakeClientSocket()
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "snap.jpg")
            real_open = open

            def fake_open(path, *a, **kw):
                if path == "/snap.jpg":
                    path = target
                return real_open(path, *a, **kw)

            import builtins
            builtins.open, saved = fake_open, builtins.open
            try:
                server._handle_api_upload(sock, request)
            finally:
                builtins.open = saved
            with open(target, "rb") as fh:
                stored = fh.read()
        self.assertIn(b'"status": "ok"', sock.sent)
        self.assertEqual(stored, content)

    def test_upload_without_filename_does_not_crash(self):
        # the old handler raised UnboundLocalError here
        server = httpd.HTTPServer()
        sock = FakeClientSocket()
        request = ("POST /api/upload HTTP/1.1\r\n"
                   "Content-Type: multipart/form-data; boundary=B\r\n\r\n"
                   "--B\r\n"
                   "Content-Disposition: form-data; name=\"field\"\r\n"
                   "\r\nvalue\r\n--B--\r\n")
        server._handle_api_upload(sock, request)
        self.assertIn(b"error", sock.sent)

    def test_upload_rejects_path_traversal(self):
        server = httpd.HTTPServer()
        sock = FakeClientSocket()
        request = self._request("../../main.py", b"evil").decode("latin-1")
        server._handle_api_upload(sock, request)
        self.assertIn(b"Invalid filename", sock.sent)


class TestSendAll(unittest.TestCase):
    def test_large_payload_arrives_complete(self):
        a, b = socket.socketpair()
        a.settimeout(2)
        b.settimeout(2)
        payload = b"\xa5" * 60000
        httpd.HTTPServer._send_all(a, payload)
        a.close()
        received = b""
        while True:
            chunk = b.recv(8192)
            if not chunk:
                break
            received += chunk
        b.close()
        self.assertEqual(received, payload)


if __name__ == "__main__":
    unittest.main()
