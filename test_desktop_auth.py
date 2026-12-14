import importlib.util
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

spec = importlib.util.spec_from_file_location(
    "downloader", Path(__file__).with_name("main_V3.0.py")
)
downloader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(downloader)


class LoginResponse:
    status_code = 200

    @staticmethod
    def json():
        expiry = datetime.now(timezone.utc) + timedelta(minutes=30)
        return {
            "access_token": "test-token",
            "token_expires_at": expiry.isoformat(),
        }


class DesktopFeatureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.application = downloader.QApplication.instance() or downloader.QApplication([])

    def test_login_dialog_sends_credentials_and_keeps_returned_token(self):
        dialog = downloader.LicenseLoginDialog(
            "https://license.example.com", "device-000000000001"
        )
        dialog.email_input.setText("user@example.com")
        dialog.password_input.setText("correct horse battery staple")
        with patch.object(
            downloader.requests, "post", return_value=LoginResponse()
        ) as send_login:
            dialog.attempt_login()

        payload = send_login.call_args.kwargs["json"]
        self.assertEqual(payload["email"], "user@example.com")
        self.assertEqual(payload["password"], "correct horse battery staple")
        self.assertEqual(payload["device_id"], "device-000000000001")
        self.assertFalse(send_login.call_args.kwargs["allow_redirects"])
        self.assertEqual(dialog.access_token, "test-token")
        self.assertGreater(dialog.session_expires_at, datetime.now(timezone.utc).timestamp())

    def test_device_identifier_is_saved_between_launches(self):
        original_app_data_dir = downloader.APP_DATA_DIR
        with tempfile.TemporaryDirectory() as temp_dir:
            downloader.APP_DATA_DIR = temp_dir
            try:
                first_id = downloader.get_installation_id()
                self.assertEqual(downloader.get_installation_id(), first_id)
            finally:
                downloader.APP_DATA_DIR = original_app_data_dir

    def test_video_filename_uses_media_title_and_manual_name_still_overrides(self):
        templates = []

        class FakeYoutubeDL:
            def __init__(self, options):
                self.options = options
                templates.append(options["outtmpl"])

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def download(self, urls):
                self.options["progress_hooks"][0](
                    {
                        "status": "downloading",
                        "info_dict": {"title": "Video title"},
                        "total_bytes": 100,
                        "downloaded_bytes": 50,
                        "speed": 10,
                    }
                )

        class FakeYoutubeDLModule:
            YoutubeDL = FakeYoutubeDL

        title_updates = []
        with patch.object(downloader, "yt_dlp", FakeYoutubeDLModule):
            worker = downloader.SingleTaskWorker(
                "title-task",
                "https://youtube.com/watch?v=1",
                r"C:\Downloads",
            )
            worker.title_signal.connect(
                lambda task_id, title: title_updates.append((task_id, title))
            )
            worker.download_ytdlp()

            renamed_worker = downloader.SingleTaskWorker(
                "renamed-task",
                "https://youtube.com/watch?v=2",
                r"C:\Downloads",
                custom_filename="my custom name",
            )
            renamed_worker.download_ytdlp()

        self.assertTrue(templates[0].endswith("%(title)s.%(ext)s"))
        self.assertTrue(templates[1].endswith("my custom name.%(ext)s"))
        self.assertEqual(title_updates, [("title-task", "Video title")])

    def test_queue_title_updates_unrenamed_rows_only(self):
        class Row:
            value = "URL-derived name"

            def setText(self, column, value):
                self.value = value

        class AppStub:
            def __init__(self, custom_filename):
                self.row = Row()
                self.tasks = {
                    "task": {
                        "custom_filename": custom_filename,
                        "display_name": "URL-derived name",
                        "item": self.row,
                    }
                }
                self.saved = False

            def save_tasks_to_settings(self):
                self.saved = True

        unrenamed = AppStub(None)
        downloader.MTSUniversalDownloder.on_task_title(
            unrenamed, "task", "Actual video title"
        )
        self.assertEqual(unrenamed.row.value, "Actual video title")
        self.assertTrue(unrenamed.saved)

        renamed = AppStub("chosen name")
        downloader.MTSUniversalDownloder.on_task_title(
            renamed, "task", "Actual video title"
        )
        self.assertEqual(renamed.row.value, "URL-derived name")
        self.assertFalse(renamed.saved)


if __name__ == "__main__":
    unittest.main()
