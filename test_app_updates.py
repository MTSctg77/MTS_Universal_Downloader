import hashlib
import os
import tempfile
import unittest
from unittest.mock import patch

import app_updates


class FakeResponse:
    def __init__(self, payload=None, content=b"", status_code=200, headers=None):
        self.payload = payload
        self.content = content
        self.status_code = status_code
        self.ok = status_code < 400
        self.is_redirect = 300 <= status_code < 400
        self.headers = headers or {}
        self.closed = False

    def json(self):
        if self.payload is None:
            raise ValueError("not JSON")
        return self.payload

    def raise_for_status(self):
        if not self.ok:
            raise app_updates.requests.HTTPError(f"HTTP {self.status_code}")

    def iter_content(self, chunk_size):
        yield self.content

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def close(self):
        self.closed = True


class UpdateTests(unittest.TestCase):
    def test_unconfigured_manifest_disables_updates(self):
        self.assertIsNone(app_updates.check_for_update("", "1.0.0"))

    def test_manifest_only_returns_newer_verified_release_details(self):
        body = b"setup contents"
        manifest = {
            "version": "1.2.0",
            "installer_url": "https://updates.example.com/setup.exe",
            "sha256": hashlib.sha256(body).hexdigest(),
        }
        with patch.object(app_updates.requests, "get", return_value=FakeResponse(manifest)):
            release = app_updates.check_for_update(
                "https://updates.example.com/latest.json", "1.1.9"
            )
        self.assertEqual(release.version, "1.2.0")
        self.assertEqual(release.sha256, hashlib.sha256(body).hexdigest())

    def test_manifest_rejects_plain_http(self):
        with self.assertRaisesRegex(ValueError, "must use HTTPS"):
            app_updates.check_for_update("http://updates.example.com/latest.json", "1.0.0")

    def test_manifest_supports_https_release_redirects(self):
        manifest = {
            "version": "1.2.0",
            "installer_url": "https://updates.example.com/setup.exe",
            "sha256": hashlib.sha256(b"setup").hexdigest(),
        }
        redirect = FakeResponse(
            status_code=302,
            headers={"Location": "https://cdn.example.com/latest.json"},
        )
        final = FakeResponse(manifest)
        with patch.object(
            app_updates.requests, "get", side_effect=[redirect, final]
        ) as get:
            release = app_updates.check_for_update(
                "https://updates.example.com/latest.json", "1.0.0"
            )
        self.assertEqual(release.version, "1.2.0")
        self.assertTrue(redirect.closed)
        self.assertEqual(get.call_args_list[1].args[0], "https://cdn.example.com/latest.json")

    def test_manifest_rejects_redirects_to_plain_http(self):
        redirect = FakeResponse(
            status_code=302,
            headers={"Location": "http://updates.example.com/latest.json"},
        )
        with patch.object(app_updates.requests, "get", return_value=redirect):
            with self.assertRaisesRegex(ValueError, "must use HTTPS"):
                app_updates.check_for_update(
                    "https://updates.example.com/latest.json", "1.0.0"
                )
        self.assertTrue(redirect.closed)

    def test_installer_digest_is_checked_before_returning_file(self):
        body = b"installer payload"
        release = app_updates.UpdateRelease(
            "1.0.1",
            "https://updates.example.com/setup.exe",
            hashlib.sha256(b"different installer").hexdigest(),
        )
        with patch.object(
            app_updates.requests, "get", return_value=FakeResponse(content=body)
        ):
            with self.assertRaisesRegex(ValueError, "SHA-256 does not match"):
                app_updates.download_verified_installer(release)

    def test_installer_digest_success_returns_verified_file(self):
        body = b"installer payload"
        release = app_updates.UpdateRelease(
            "1.0.1",
            "https://updates.example.com/setup.exe",
            hashlib.sha256(body).hexdigest(),
        )
        with patch.object(
            app_updates.requests, "get", return_value=FakeResponse(content=body)
        ):
            path = app_updates.download_verified_installer(release)
        try:
            with open(path, "rb") as installer:
                self.assertEqual(installer.read(), body)
        finally:
            os.remove(path)

    @unittest.skipUnless(os.name == "nt", "The installer launcher is Windows-only.")
    def test_installer_launch_uses_silent_inno_setup_flags(self):
        with patch.object(app_updates.subprocess, "Popen") as start_installer:
            app_updates.launch_installer(r"C:\Temp\setup.exe")
        arguments = start_installer.call_args.args[0]
        self.assertEqual(arguments[0], r"C:\Temp\setup.exe")
        self.assertIn("/VERYSILENT", arguments)
        self.assertIn("/CLOSEAPPLICATIONS", arguments)


if __name__ == "__main__":
    unittest.main()
