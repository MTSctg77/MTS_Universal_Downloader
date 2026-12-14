import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

import license_backend.app as license_api
from license_backend.app import LicenseError, LicenseStore


class LicenseStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.now = [1_800_000_000.0]
        self.store = LicenseStore(
            Path(self.temp_dir.name) / "licenses.sqlite3",
            clock=lambda: self.now[0],
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_account(self, **kwargs):
        values = {
            "email": "user@example.com",
            "password": "correct horse battery staple",
            "plan": "monthly",
            "device_limit": 1,
        }
        values.update(kwargs)
        return self.store.create_account(**values)

    def test_monthly_term_starts_at_first_login_and_expires(self):
        self.create_account()
        self.assertIsNone(self.store.get_account("user@example.com")["valid_until"])

        result = self.store.authenticate("USER@example.com", "correct horse battery staple", "device-000000000001")
        expected_expiry = datetime.fromtimestamp(
            self.now[0], timezone.utc
        ) + timedelta(days=30)
        self.assertEqual(
            result["account"]["valid_until"],
            expected_expiry.isoformat(),
        )
        self.assertTrue(self.store.validate_token(result["access_token"])["valid"])

        self.now[0] += 30 * 24 * 60 * 60 + 1
        with self.assertRaisesRegex(LicenseError, "subscription has expired"):
            self.store.authenticate(
                "user@example.com",
                "correct horse battery staple",
                "device-000000000001",
            )

    def test_device_limit_requires_admin_to_release_a_device(self):
        self.create_account()
        self.store.authenticate("user@example.com", "correct horse battery staple", "device-000000000001")

        with self.assertRaisesRegex(LicenseError, "device limit has been reached"):
            self.store.authenticate("user@example.com", "correct horse battery staple", "device-000000000002")

        self.store.deactivate_device("user@example.com", "device-000000000001")
        self.store.authenticate("user@example.com", "correct horse battery staple", "device-000000000002")
        with self.assertRaisesRegex(LicenseError, "active device limit"):
            self.store.activate_device("user@example.com", "device-000000000001")
        self.store.deactivate_device("user@example.com", "device-000000000002")
        self.store.activate_device("user@example.com", "device-000000000001")
        self.assertEqual(
            [device["active"] for device in self.store.list_devices("user@example.com")],
            [True, False],
        )

    def test_password_change_invalidates_existing_sessions(self):
        self.create_account()
        old_session = self.store.authenticate(
            "user@example.com", "correct horse battery staple", "device-000000000001"
        )
        self.store.update_account(
            "user@example.com", {"password": "new secure password"}
        )
        with self.assertRaisesRegex(LicenseError, "login session has expired"):
            self.store.validate_token(old_session["access_token"])
        self.store.authenticate(
            "user@example.com", "new secure password", "device-000000000001"
        )

    def test_lifetime_plan_has_no_expiry(self):
        account = self.create_account(plan="lifetime")
        self.assertIsNone(account["valid_until"])
        self.store.authenticate(
            "user@example.com", "correct horse battery staple", "device-000000000001"
        )
        self.now[0] += 100 * 365 * 24 * 60 * 60
        self.assertIsNone(self.store.get_account("user@example.com")["valid_until"])
        self.assertTrue(
            self.store.authenticate(
                "user@example.com",
                "correct horse battery staple",
                "device-000000000001",
            )["access_token"]
        )


class LicenseApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_store = license_api.store
        self.original_admin_token = os.environ.get("MTS_LICENSE_ADMIN_TOKEN")
        os.environ["MTS_LICENSE_ADMIN_TOKEN"] = "test-admin-token"
        license_api.store = LicenseStore(Path(self.temp_dir.name) / "api.sqlite3")
        self.client = TestClient(license_api.app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        license_api.store = self.original_store
        if self.original_admin_token is None:
            os.environ.pop("MTS_LICENSE_ADMIN_TOKEN", None)
        else:
            os.environ["MTS_LICENSE_ADMIN_TOKEN"] = self.original_admin_token
        self.temp_dir.cleanup()

    def test_admin_login_device_limit_and_live_validation(self):
        account = {
            "email": "user@example.com",
            "password": "correct horse battery staple",
            "plan": "monthly",
            "device_limit": 1,
        }
        self.assertEqual(
            self.client.post("/admin/accounts", json=account).status_code,
            401,
        )
        admin_headers = {"X-Admin-Token": "test-admin-token"}
        response = self.client.post(
            "/admin/accounts", json=account, headers=admin_headers
        )
        self.assertEqual(response.status_code, 200, response.text)

        device_id = "device-000000000001"
        login = self.client.post(
            "/v1/login",
            json={
                "email": "user@example.com",
                "password": account["password"],
                "device_id": device_id,
            },
        )
        self.assertEqual(login.status_code, 200, login.text)
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        self.assertTrue(self.client.post("/v1/validate", headers=headers).json()["valid"])

        second_login = self.client.post(
            "/v1/login",
            json={
                "email": "user@example.com",
                "password": account["password"],
                "device_id": "device-000000000002",
            },
        )
        self.assertEqual(second_login.status_code, 403)

        device_path = "/admin/accounts/user@example.com/devices"
        revoke_first = self.client.delete(
            f"{device_path}/device-000000000001", headers=admin_headers
        )
        self.assertEqual(revoke_first.status_code, 200, revoke_first.text)
        second_login = self.client.post(
            "/v1/login",
            json={
                "email": "user@example.com",
                "password": account["password"],
                "device_id": "device-000000000002",
            },
        )
        self.assertEqual(second_login.status_code, 200, second_login.text)
        activation_denied = self.client.post(
            f"{device_path}/device-000000000001/activate",
            headers=admin_headers,
        )
        self.assertEqual(activation_denied.status_code, 409)
        revoke_second = self.client.delete(
            f"{device_path}/device-000000000002", headers=admin_headers
        )
        self.assertEqual(revoke_second.status_code, 200, revoke_second.text)
        activation = self.client.post(
            f"{device_path}/device-000000000001/activate",
            headers=admin_headers,
        )
        self.assertEqual(activation.status_code, 200, activation.text)
        first_device_login = self.client.post(
            "/v1/login",
            json={
                "email": "user@example.com",
                "password": account["password"],
                "device_id": device_id,
            },
        )
        self.assertEqual(first_device_login.status_code, 200, first_device_login.text)
        active_token_headers = {
            "Authorization": f"Bearer {first_device_login.json()['access_token']}"
        }

        update = self.client.patch(
            "/admin/accounts/user@example.com",
            json={"enabled": False},
            headers=admin_headers,
        )
        self.assertEqual(update.status_code, 200, update.text)
        self.assertEqual(
            self.client.post("/v1/validate", headers=active_token_headers).status_code,
            401,
        )


if __name__ == "__main__":
    unittest.main()
