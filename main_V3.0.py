import sys
import os
import importlib
import subprocess
import threading
import venv
import concurrent.futures
import shutil
import tempfile
import uuid
from datetime import datetime
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen
import time
import json
import asyncio

APP_VERSION = "1.0.0"
DEVELOPER_CREDIT = "Developer: Md. Tipu Sultan, +88 01828-539177"
APP_DIR = os.path.dirname(
    os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__)
)


def get_app_data_dir():
    portable_data_dir = os.path.join(APP_DIR, "data")
    try:
        os.makedirs(portable_data_dir, exist_ok=True)
        with tempfile.TemporaryFile(dir=portable_data_dir):
            pass
        return portable_data_dir
    except OSError:
        fallback_data_dir = os.path.join(
            os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
            "MTS Universal Downloader",
            "data",
        )
        os.makedirs(fallback_data_dir, exist_ok=True)
        return fallback_data_dir


APP_DATA_DIR = get_app_data_dir()

def ensure_module(module_name, package_name=None):
    package_name = package_name or module_name
    try:
        return importlib.import_module(module_name)
    except ImportError:
        if sys.prefix != sys.base_prefix:
            print(f"Installing missing module in the active virtual environment: {package_name}")
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", package_name]
            )
            importlib.invalidate_caches()
            return importlib.import_module(module_name)

        if getattr(sys, "frozen", False):
            raise RuntimeError(
                f"Required module {package_name!r} is missing from the packaged app."
            )

        app_data = os.environ.get(
            "LOCALAPPDATA", os.path.expanduser("~")
        )
        environment_dir = os.path.join(
            app_data, "MTS Universal Downloader", "venv"
        )
        environment_python = os.path.join(
            environment_dir, "Scripts", "python.exe"
        )
        if not os.path.isfile(environment_python):
            print(f"Creating an isolated Python environment: {environment_dir}")
            os.makedirs(os.path.dirname(environment_dir), exist_ok=True)
            venv.EnvBuilder(with_pip=True).create(environment_dir)

        print(
            "Installing required modules in the isolated environment: "
            "requests, yt-dlp, PyQt5, Telethon, imageio-ffmpeg"
        )
        subprocess.check_call(
            [
                environment_python,
                "-m",
                "pip",
                "install",
                "requests",
                "yt-dlp",
                "PyQt5",
                "Telethon",
                "imageio-ffmpeg",
            ]
        )
        script_path = os.path.abspath(sys.argv[0])
        if not os.path.isfile(script_path):
            raise RuntimeError(
                "Cannot relaunch the application from its script path: "
                f"{script_path}"
            )
        environment = os.environ.copy()
        exit_code = subprocess.call(
            [environment_python, script_path, *sys.argv[1:]],
            cwd=os.getcwd(),
            env=environment,
        )
        raise SystemExit(exit_code)

try:
    requests = ensure_module("requests", "requests")
    yt_dlp = ensure_module("yt_dlp", "yt-dlp")
    imageio_ffmpeg = ensure_module("imageio_ffmpeg", "imageio-ffmpeg")
    _telethon = ensure_module("telethon", "Telethon")
    _qt_widgets = ensure_module("PyQt5.QtWidgets", "PyQt5")
    _qt_core = ensure_module("PyQt5.QtCore", "PyQt5")
except (ImportError, subprocess.CalledProcessError, RuntimeError) as exc:
    raise SystemExit(
        f"A required module could not be installed or imported: {exc}"
    ) from exc

QApplication = _qt_widgets.QApplication
QWidget = _qt_widgets.QWidget
QLabel = _qt_widgets.QLabel
QLineEdit = _qt_widgets.QLineEdit
QPushButton = _qt_widgets.QPushButton
QVBoxLayout = _qt_widgets.QVBoxLayout
QHBoxLayout = _qt_widgets.QHBoxLayout
QProgressBar = _qt_widgets.QProgressBar
QFileDialog = _qt_widgets.QFileDialog
QRadioButton = _qt_widgets.QRadioButton
QButtonGroup = _qt_widgets.QButtonGroup
QMessageBox = _qt_widgets.QMessageBox
QComboBox = _qt_widgets.QComboBox
QListWidget = _qt_widgets.QListWidget
QThread = _qt_core.QThread
pyqtSignal = _qt_core.pyqtSignal
from app_updates import check_for_update, download_verified_installer, launch_installer

from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QLineEdit, QPushButton,
    QVBoxLayout, QHBoxLayout, QFileDialog, QRadioButton, QButtonGroup, 
    QMessageBox, QComboBox, QInputDialog, QTreeWidget, QTreeWidgetItem, 
    QHeaderView, QSpinBox, QDialog, QDialogButtonBox, QFormLayout
)
from PyQt5.QtCore import QThread, pyqtSignal, Qt, QSettings, QTimer

# ==========================================
# CONFIG & METADATA
# ==========================================
TELEGRAM_API_ID = 32141952
TELEGRAM_API_HASH = "ffdeca0a1484b278e1498fbc41f7e6ae"
SESSION_NAME = os.path.join(APP_DATA_DIR, "mts_telegram_session")
VERSION = "v2.5 (Fast DL Native)"
DEVELOPER_CREDIT = "Developed by Md. Tipu Sultan, +8801828539177"
YTDLP_DOMAINS = ("youtube.com", "youtu.be", "facebook.com", "fb.watch", "tiktok.com")
# ==========================================

TRANSLATIONS = {
    "en": {
        "title": f"MTS Universal Downloader {VERSION}",
        "url_placeholder": "https://... (Youtube, FB, Telegram, Direct File)",
        "type_lbl": "Type:",
        "video": "Video",
        "audio": "Audio",
        "playlist": "Playlist",
        "browse": "Browse",
        "btn_add": "Add to Queue",
        "max_concurrent": "Max Concurrent Downloads:",
        "btn_open_folder": "Open Folder",
        "col_name": "File Name",
        "col_size": "Size",
        "col_progress": "Progress",
        "col_speed": "Speed",
        "col_status": "Status",
        "col_actions": "Actions",
        "status_queued": "Queued",
        "status_downloading": "Downloading",
        "status_paused": "Paused",
        "status_done": "Complete",
        "status_error": "Error",
        "status_cancelled": "Cancelled",
        "err_invalid_url": "Please provide a valid download URL!",
        "already_exists_done": "This URL has already been completely downloaded!",
        "already_exists_active": "This URL is already in the download list!"
    },
    "bn": {
        "title": f"MTS Universal Downloader {VERSION}",
        "url_placeholder": "https://... (Youtube, FB, Telegram, Direct File)",
        "type_lbl": "টাইপ:",
        "video": "ভিডিও",
        "audio": "অডিও",
        "playlist": "প্লেলিস্ট",
        "browse": "ব্রাউজ",
        "btn_add": "Queue-এ যোগ করুন",
        "max_concurrent": "একসাথে সর্বোচ্চ ডাউনলোড:",
        "btn_open_folder": "ফোল্ডার খুলুন",
        "col_name": "ফাইলের নাম",
        "col_size": "সাইজ",
        "col_progress": "অগ্রগতি",
        "col_speed": "স্পিড",
        "col_status": "স্ট্যাটাস",
        "col_actions": "অ্যাকশন",
        "status_queued": "Queued",
        "status_downloading": "Downloading",
        "status_paused": "Paused",
        "status_done": "Complete",
        "status_error": "Error",
        "status_cancelled": "Cancelled",
        "err_invalid_url": "দয়া করে একটি সঠিক লিঙ্ক প্রদান করুন!",
        "already_exists_done": "এই লিঙ্কটি ইতিমধ্যেই সম্পূর্ণ ডাউনলোড হয়েছে!",
        "already_exists_active": "এই লিঙ্কটি ইতিমধ্যেই ডাউনলোড তালিকায় রয়েছে!"
    }
}


def get_app_setting(key, default=""):
    settings_path = os.path.join(APP_DATA_DIR, "settings.ini")
    settings = QSettings(settings_path, QSettings.IniFormat)
    return str(settings.value(key, default)).strip()


def get_license_api_url():
    api_url = (
        os.environ.get("MTS_LICENSE_API_URL")
        or get_app_setting("license_api_url")
    ).strip().rstrip("/")
    if not api_url:
        return ""
    parsed_url = urlsplit(api_url)
    if parsed_url.username or parsed_url.password:
        raise ValueError("The licensing API URL must not include credentials.")
    if parsed_url.scheme == "https" and parsed_url.netloc:
        return api_url
    if (
        parsed_url.scheme == "http"
        and parsed_url.hostname in ("localhost", "127.0.0.1", "::1")
        and parsed_url.port
    ):
        return api_url
    raise ValueError("The licensing API URL must use HTTPS.")


def get_installation_id():
    settings_path = os.path.join(APP_DATA_DIR, "settings.ini")
    settings = QSettings(settings_path, QSettings.IniFormat)
    device_id = str(settings.value("license_device_id", "")).strip()
    if not device_id:
        device_id = uuid.uuid4().hex
        settings.setValue("license_device_id", device_id)
        settings.sync()
        if settings.status() != QSettings.NoError:
            raise OSError("Could not persist the device identifier in settings.ini.")
    return device_id


def parse_session_expiry(value):
    if not isinstance(value, str):
        raise ValueError("The licensing server response omitted the session expiry.")
    try:
        expiry = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("The licensing server returned an invalid session expiry.") from error
    if expiry.utcoffset() is None:
        raise ValueError("The licensing server session expiry must include a timezone.")
    return expiry.timestamp()


class LicenseLoginDialog(QDialog):
    def __init__(self, api_url, device_id):
        super().__init__()
        self.api_url = api_url
        self.device_id = device_id
        self.access_token = None
        self.session_expires_at = None
        self.setWindowTitle("MTS Universal Downloader - Sign in")
        self.setMinimumWidth(360)

        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("Email address")
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Password")
        self.password_input.setEchoMode(QLineEdit.Password)

        form = QFormLayout()
        form.addRow("Email:", self.email_input)
        form.addRow("Password:", self.password_input)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Log in")
        buttons.accepted.connect(self.attempt_login)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.password_input.returnPressed.connect(self.attempt_login)

    def attempt_login(self):
        email = self.email_input.text().strip()
        password = self.password_input.text()
        if not email or not password:
            QMessageBox.warning(self, "Sign in", "Enter your email address and password.")
            return
        try:
            response = requests.post(
                f"{self.api_url}/v1/login",
                json={
                    "email": email,
                    "password": password,
                    "device_id": self.device_id,
                },
                timeout=(5, 15),
                allow_redirects=False,
            )
        except requests.RequestException as error:
            QMessageBox.warning(
                self,
                "Sign in failed",
                f"Could not reach the licensing server: {error}",
            )
            return

        try:
            result = response.json()
        except ValueError:
            result = {}
        if not isinstance(result, dict):
            result = {}
        if response.status_code != 200:
            detail = result.get("detail", "The licensing server returned an invalid response.")
            QMessageBox.warning(self, "Sign in failed", detail)
            return
        access_token = result.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            QMessageBox.warning(
                self,
                "Sign in failed",
                "The licensing server response did not contain a login token.",
            )
            return
        try:
            session_expires_at = parse_session_expiry(result.get("token_expires_at"))
        except ValueError as error:
            QMessageBox.warning(self, "Sign in failed", str(error))
            return
        if session_expires_at <= time.time():
            QMessageBox.warning(
                self,
                "Sign in failed",
                "The licensing server returned an expired login session.",
            )
            return
        self.access_token = access_token
        self.session_expires_at = session_expires_at
        self.password_input.clear()
        self.accept()


class LicenseMonitor(QThread):
    revoked_signal = pyqtSignal(str)
    connection_error_signal = pyqtSignal(str)

    def __init__(self, api_url, access_token, session_expires_at):
        super().__init__()
        self.api_url = api_url
        self.access_token = access_token
        self.session_expires_at = session_expires_at

    def run(self):
        connection_error_reported = False
        while not self.isInterruptionRequested():
            for _ in range(60):
                if self.isInterruptionRequested():
                    return
                self.msleep(1000)
            try:
                response = requests.post(
                    f"{self.api_url}/v1/validate",
                    headers={"Authorization": f"Bearer {self.access_token}"},
                    timeout=(5, 10),
                    allow_redirects=False,
                )
                if response.status_code in (401, 403):
                    try:
                        result = response.json()
                    except ValueError:
                        result = {}
                    if not isinstance(result, dict):
                        result = {}
                    self.revoked_signal.emit(
                        result.get("detail", "This account is no longer valid.")
                    )
                    return
                response.raise_for_status()
                try:
                    result = response.json()
                except ValueError as error:
                    raise ValueError("The licensing server returned invalid JSON.") from error
                if not isinstance(result, dict):
                    raise ValueError("The licensing server returned an invalid response.")
                if result.get("valid") is not True:
                    self.revoked_signal.emit("This account is no longer valid.")
                    return
                session_expires_at = parse_session_expiry(
                    result.get("token_expires_at")
                )
                if session_expires_at <= time.time():
                    self.revoked_signal.emit("The login session has expired.")
                    return
                self.session_expires_at = session_expires_at
                connection_error_reported = False
            except (requests.RequestException, ValueError) as error:
                if time.time() >= self.session_expires_at:
                    self.revoked_signal.emit(
                        "Could not validate this account before the login session expired."
                    )
                    return
                if not connection_error_reported:
                    self.connection_error_signal.emit(str(error))
                    connection_error_reported = True


class SingleTaskWorker(QThread):
    progress_signal = pyqtSignal(str, str, int, str, str) # task_id, status, percent, speed_text, size_text
    finished_signal = pyqtSignal(str, bool, str) # task_id, success, message
    auth_request_signal = pyqtSignal(str, str) # title, message
    title_signal = pyqtSignal(str, str) # task_id, title

    def __init__(self, task_id, url, folder, mode="video", is_playlist=False, custom_filename=None):
        super().__init__()
        self.task_id = task_id
        self.url = url
        self.folder = folder
        self.mode = mode
        self.is_playlist = is_playlist
        self.custom_filename = custom_filename
        self.last_reported_title = None
        self.is_paused = False
        self.is_cancelled = False
        self.user_input_response = None
        self.loop = None

    def set_user_input(self, val):
        self.user_input_response = val

    def pause(self):
        self.is_paused = True

    def resume(self):
        self.is_paused = False

    def cancel(self):
        self.is_cancelled = True

    def run(self):
        if "t.me/" in self.url:
            self.download_telegram()
        elif any(domain in self.url.lower() for domain in YTDLP_DOMAINS):
            self.download_ytdlp()
        else:
            self.download_direct()

    def download_telegram(self):
        clean_url = self.url.split('?')[0]
        os.makedirs(self.folder, exist_ok=True)
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)

        async def get_input(p_title, p_msg):
            self.auth_request_signal.emit(p_title, p_msg)
            while self.user_input_response is None:
                if self.is_cancelled:
                    return ""
                await asyncio.sleep(0.2)
            val = self.user_input_response
            self.user_input_response = None
            return val

        async def main_tg():
            from telethon import TelegramClient

            client = TelegramClient(SESSION_NAME, TELEGRAM_API_ID, TELEGRAM_API_HASH)
            try:
                await client.start(
                    phone=lambda: get_input("Telegram Auth", "Enter phone (+880...):"),
                    code_callback=lambda: get_input("Telegram Code", "Enter OTP Code:"),
                    password=lambda: get_input("Telegram 2FA", "Enter Password:")
                )

                if self.is_cancelled:
                    self.finished_signal.emit(self.task_id, False, "Cancelled")
                    return

                parts = clean_url.strip('/').split('/')
                message_id = int(parts[-1])
                channel_ref = parts[-2]

                if channel_ref == 'c' and len(parts) >= 3:
                    channel_ref = int("-100" + parts[-3])
                elif channel_ref.isdigit():
                    channel_ref = int(channel_ref)

                msg = await client.get_messages(channel_ref, ids=message_id)
                if not (msg and msg.media):
                    self.finished_signal.emit(self.task_id, False, "Media not found")
                    return

                filename = self.custom_filename or f"Telegram_{message_id}.mp4"
                total_bytes = 0

                if hasattr(msg.media, 'document') and msg.media.document:
                    total_bytes = msg.media.document.size
                    if not self.custom_filename:
                        for attr in msg.media.document.attributes:
                            if hasattr(attr, 'file_name') and attr.file_name:
                                filename = attr.file_name
                                break

                target_file = os.path.join(self.folder, filename)

                if os.path.exists(target_file) and total_bytes > 0 and os.path.getsize(target_file) == total_bytes:
                    self.progress_signal.emit(self.task_id, "Complete", 100, "0 KB/s", f"{total_bytes/(1024*1024):.1f} MB")
                    self.finished_signal.emit(self.task_id, True, "Already Downloaded")
                    return

                start_time = time.time()
                last_check = 0

                def callback(downloaded, total):
                    nonlocal last_check
                    if self.is_cancelled:
                        raise asyncio.CancelledError()

                    while self.is_paused:
                        self.msleep(100)
                        if self.is_cancelled:
                            raise asyncio.CancelledError()

                    now = time.time()
                    if now - last_check > 0.3 or downloaded == total:
                        last_check = now
                        elapsed = max(now - start_time, 0.001)
                        percent = int((downloaded / total) * 100) if total > 0 else 0
                        speed = (downloaded / elapsed) / (1024 * 1024)
                        size_str = f"{downloaded/(1024*1024):.1f}/{total/(1024*1024):.1f} MB"
                        
                        status = "Paused" if self.is_paused else "Downloading"
                        self.progress_signal.emit(self.task_id, status, percent, f"{speed:.2f} MB/s", size_str)

                with open(target_file, 'r+b' if os.path.exists(target_file) else 'w+b') as f:
                    saved_path = await client.download_media(
                        msg, file=f, progress_callback=callback
                    )

                if self.is_cancelled:
                    self.finished_signal.emit(self.task_id, False, "Cancelled")
                else:
                    self.finished_signal.emit(self.task_id, True, target_file)

            except asyncio.CancelledError:
                self.finished_signal.emit(self.task_id, False, "Cancelled")
            except Exception as ex:
                self.finished_signal.emit(self.task_id, False, str(ex))
            finally:
                if client.is_connected():
                    await client.disconnect()

        try:
            self.loop.run_until_complete(main_tg())
        except (asyncio.CancelledError, Exception):
            if self.is_cancelled:
                self.finished_signal.emit(self.task_id, False, "Cancelled")
        finally:
            if self.loop and not self.loop.is_closed():
                self.loop.close()

    def download_ytdlp(self):
        def progress_hook(d):
            if self.is_cancelled:
                raise Exception("CANCELLED_BY_USER")

            info = d.get("info_dict") or {}
            title = info.get("title")
            if title and not self.custom_filename and title != self.last_reported_title:
                self.last_reported_title = title
                self.title_signal.emit(self.task_id, title)

            while self.is_paused:
                self.msleep(200)
                if self.is_cancelled:
                    raise Exception("CANCELLED_BY_USER")

            if d['status'] == 'downloading':
                total = d.get('total_bytes') or d.get('total_bytes_estimate', 0)
                downloaded = d.get('downloaded_bytes', 0)
                speed = d.get('speed', 0) or 0
                percent = int((downloaded / total) * 100) if total > 0 else 0
                
                speed_str = f"{(speed/(1024*1024)):.2f} MB/s"
                size_str = f"{downloaded/(1024*1024):.1f}/{total/(1024*1024):.1f} MB" if total > 0 else "Downloading..."

                status = "Paused" if self.is_paused else "Downloading"
                self.progress_signal.emit(self.task_id, status, percent, speed_str, size_str)

        class QuietLogger:
            def debug(self, msg): pass
            def warning(self, msg): pass
            def error(self, msg): pass

        outtmpl_name = f"{self.custom_filename}.%(ext)s" if self.custom_filename else '%(title)s.%(ext)s'
        
        ydl_opts = {
            'outtmpl': os.path.join(self.folder, outtmpl_name),
            'progress_hooks': [progress_hook],
            'concurrent_fragment_downloads': 4,
            'ffmpeg_location': shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe(),
            'noplaylist': not self.is_playlist,
            'quiet': True,
            'no_warnings': True,
            'logger': QuietLogger(),
            'continuedl': True,
            'part': True,
        }
        if self.mode == "audio":
            ydl_opts['format'] = 'bestaudio/best'

        try:
            os.makedirs(self.folder, exist_ok=True)
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([self.url])
            self.finished_signal.emit(self.task_id, True, "Completed")
        except Exception as e:
            if "CANCELLED_BY_USER" in str(e):
                self.finished_signal.emit(self.task_id, False, "Cancelled")
            else:
                self.finished_signal.emit(self.task_id, False, str(e))

    def download_direct(self):
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
        try:
            os.makedirs(self.folder, exist_ok=True)
            filename = self.custom_filename or self.url.split("/")[-1].split("?")[0] or f"file_{int(time.time())}.bin"
            save_path = os.path.join(self.folder, filename)

            try:
                with requests.head(
                    self.url, headers=headers, timeout=10, allow_redirects=True
                ) as response:
                    response.raise_for_status()
                    total_bytes = int(response.headers.get("content-length", 0))
            except requests.RequestException:
                total_bytes = 0

            existing_bytes = os.path.getsize(save_path) if os.path.exists(save_path) else 0
            if total_bytes > 0 and existing_bytes == total_bytes:
                self.progress_signal.emit(
                    self.task_id, "Complete", 100, "0 KB/s",
                    f"{total_bytes / (1024 * 1024):.1f} MB"
                )
                self.finished_signal.emit(self.task_id, True, "Already Downloaded")
                return

            probe_headers = dict(headers, Range="bytes=0-0")
            try:
                with requests.get(
                    self.url, headers=probe_headers, timeout=(10, 30),
                    allow_redirects=True, stream=True
                ) as response:
                    content_range = response.headers.get("Content-Range", "")
                    if response.status_code == 206 and "/" in content_range:
                        total_bytes = int(content_range.rsplit("/", 1)[1])
                        supports_ranges = total_bytes > 0
                    else:
                        supports_ranges = False
            except (requests.RequestException, ValueError):
                supports_ranges = False

            if supports_ranges and total_bytes >= 4 * 1024 * 1024:
                start_offset = min(existing_bytes, total_bytes)
                if start_offset == total_bytes:
                    self.finished_signal.emit(self.task_id, True, "Already Downloaded")
                    return

                remaining = total_bytes - start_offset
                worker_count = min(4, max(1, remaining // (1024 * 1024)))
                segment_size = (remaining + worker_count - 1) // worker_count
                ranges = [
                    (start, min(start + segment_size - 1, total_bytes - 1))
                    for start in range(start_offset, total_bytes, segment_size)
                ]
                started_at = time.time()
                progress_lock = threading.Lock()
                file_lock = threading.Lock()
                downloaded = start_offset

                try:
                    with open(save_path, "r+b" if os.path.exists(save_path) else "w+b") as output:
                        output.truncate(total_bytes)

                        def fetch_range(byte_range):
                            nonlocal downloaded
                            range_start, range_end = byte_range
                            range_headers = dict(
                                headers, Range=f"bytes={range_start}-{range_end}"
                            )
                            received = 0
                            with requests.get(
                                self.url, headers=range_headers, timeout=(10, 30),
                                allow_redirects=True, stream=True
                            ) as response:
                                response.raise_for_status()
                                expected_range = f"bytes {range_start}-{range_end}/"
                                if response.status_code != 206 or not response.headers.get(
                                    "Content-Range", ""
                                ).startswith(expected_range):
                                    raise requests.RequestException(
                                        "Server stopped honoring byte-range requests."
                                    )
                                for chunk in response.iter_content(chunk_size=512 * 1024):
                                    if self.is_cancelled:
                                        raise InterruptedError("Cancelled")
                                    while self.is_paused and not self.is_cancelled:
                                        self.msleep(100)
                                    if self.is_cancelled:
                                        raise InterruptedError("Cancelled")
                                    if not chunk:
                                        continue
                                    with file_lock:
                                        output.seek(range_start + received)
                                        output.write(chunk)
                                    received += len(chunk)
                                    with progress_lock:
                                        downloaded += len(chunk)
                                        now = time.time()
                                        elapsed = max(now - started_at, 0.001)
                                        speed = (downloaded - start_offset) / elapsed / (1024 * 1024)
                                        percent = int(downloaded * 100 / total_bytes)
                                        status = "Paused" if self.is_paused else "Downloading"
                                        self.progress_signal.emit(
                                            self.task_id, status, percent,
                                            f"{speed:.2f} MB/s",
                                            f"{downloaded / (1024 * 1024):.1f}/"
                                            f"{total_bytes / (1024 * 1024):.1f} MB"
                                        )
                                if received != range_end - range_start + 1:
                                    raise requests.RequestException(
                                        "Server returned an incomplete byte range."
                                    )

                        with concurrent.futures.ThreadPoolExecutor(
                            max_workers=worker_count
                        ) as executor:
                            futures = [executor.submit(fetch_range, byte_range) for byte_range in ranges]
                            try:
                                for future in futures:
                                    future.result()
                            except Exception:
                                for future in futures:
                                    future.cancel()
                                raise
                except Exception:
                    if os.path.exists(save_path):
                        with open(save_path, "r+b") as output:
                            output.truncate(start_offset)
                    raise
            else:
                downloaded = existing_bytes
                request_headers = dict(headers)
                if downloaded:
                    request_headers["Range"] = f"bytes={downloaded}-"
                with requests.get(
                    self.url, stream=True, headers=request_headers, timeout=(10, 30),
                    allow_redirects=True
                ) as response:
                    if downloaded and response.status_code == 206:
                        content_range = response.headers.get("Content-Range", "")
                        if not content_range.startswith(f"bytes {downloaded}-"):
                            raise requests.RequestException(
                                "Server returned an unexpected resume range."
                            )
                    else:
                        downloaded = 0
                    response.raise_for_status()
                    if downloaded == 0:
                        mode = "wb"
                    else:
                        mode = "ab"
                    total_header = response.headers.get("Content-Length")
                    if total_header and (not total_bytes or response.status_code != 206):
                        total_bytes = int(total_header) + downloaded

                    started_at = time.time()
                    last_update = started_at
                    with open(save_path, mode) as output:
                        for chunk in response.iter_content(chunk_size=512 * 1024):
                            if self.is_cancelled:
                                break
                            while self.is_paused and not self.is_cancelled:
                                self.msleep(100)
                            if self.is_cancelled:
                                break
                            if not chunk:
                                continue
                            output.write(chunk)
                            downloaded += len(chunk)
                            now = time.time()
                            if now - last_update >= 0.3:
                                elapsed = max(now - started_at, 0.001)
                                speed = (downloaded - existing_bytes) / elapsed / (1024 * 1024)
                                percent = int(downloaded * 100 / total_bytes) if total_bytes else 0
                                size_text = (
                                    f"{downloaded / (1024 * 1024):.1f}/"
                                    f"{total_bytes / (1024 * 1024):.1f} MB"
                                    if total_bytes else f"{downloaded / (1024 * 1024):.1f} MB"
                                )
                                status = "Paused" if self.is_paused else "Downloading"
                                self.progress_signal.emit(
                                    self.task_id, status, percent,
                                    f"{speed:.2f} MB/s", size_text
                                )
                                last_update = now

            if self.is_cancelled:
                self.finished_signal.emit(self.task_id, False, "Cancelled")
            else:
                self.finished_signal.emit(self.task_id, True, save_path)
        except Exception as e:
            message = "Cancelled" if self.is_cancelled else str(e)
            self.finished_signal.emit(self.task_id, False, message)


class ItemActionWidget(QWidget):
    def __init__(self, task_id, parent_app):
        super().__init__()
        self.task_id = task_id
        self.parent_app = parent_app

        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        flat_btn_style = """
            QPushButton {
                background-color: transparent;
                border: none;
                font-size: 13px;
                padding: 1px;
            }
            QPushButton:hover {
                font-size: 15px;
            }
        """

        self.btn_pause = QPushButton("⏸")
        self.btn_pause.setToolTip("Pause")
        self.btn_pause.setStyleSheet(flat_btn_style + "color: #FFB300;")
        self.btn_pause.clicked.connect(lambda: self.parent_app.pause_task(self.task_id))

        self.btn_resume = QPushButton("▶")
        self.btn_resume.setToolTip("Resume / Play")
        self.btn_resume.setStyleSheet(flat_btn_style + "color: #00E676;")
        self.btn_resume.clicked.connect(lambda: self.parent_app.resume_task(self.task_id))

        self.btn_rename = QPushButton("✏️")
        self.btn_rename.setToolTip("Rename File")
        self.btn_rename.setStyleSheet(flat_btn_style + "color: #00E5FF;")
        self.btn_rename.clicked.connect(lambda: self.parent_app.rename_task(self.task_id))

        self.btn_retry = QPushButton("🔄")
        self.btn_retry.setToolTip("Retry")
        self.btn_retry.setStyleSheet(flat_btn_style + "color: #2979FF;")
        self.btn_retry.clicked.connect(lambda: self.parent_app.retry_task(self.task_id))

        self.btn_cancel = QPushButton("⏹")
        self.btn_cancel.setToolTip("Stop / Cancel")
        self.btn_cancel.setStyleSheet(flat_btn_style + "color: #FF1744;")
        self.btn_cancel.clicked.connect(lambda: self.parent_app.cancel_task(self.task_id))

        self.btn_delete = QPushButton("🗑️")
        self.btn_delete.setToolTip("Delete Item")
        self.btn_delete.setStyleSheet(flat_btn_style + "color: #E0E0E0;")
        self.btn_delete.clicked.connect(lambda: self.parent_app.delete_task(self.task_id))

        layout.addWidget(self.btn_pause)
        layout.addWidget(self.btn_resume)
        layout.addWidget(self.btn_rename)
        layout.addWidget(self.btn_retry)
        layout.addWidget(self.btn_cancel)
        layout.addWidget(self.btn_delete)
        layout.addStretch()

        self.setLayout(layout)


class MTSUniversalDownloder(QWidget):
    def __init__(self):
        super().__init__()
        settings_path = os.path.join(APP_DATA_DIR, "settings.ini")
        self.settings = QSettings(settings_path, QSettings.IniFormat)
        if not os.path.exists(settings_path):
            legacy_settings = QSettings("MTS", "UniversalDownloader")
            legacy_settings.sync()
            for key in legacy_settings.allKeys():
                self.settings.setValue(key, legacy_settings.value(key))
            self.settings.sync()
        self.current_lang = "en"
        self.tasks = {}
        self.workers = {}
        self.task_counter = 0
        self.license_monitor = None

        self.init_ui()
        self.load_tasks_from_settings()

    def init_ui(self):
        self.setWindowTitle(f"MTS Universal Downloader {VERSION}")
        self.resize(880, 560)
        self.setStyleSheet("""
            QWidget { background-color: #121212; color: #FFFFFF; font-family: 'Segoe UI', Arial; }
            QLabel { font-size: 13px; }
            QLineEdit { background-color: #1E1E1E; border: 1px solid #00FFCC; border-radius: 5px; padding: 6px; color: #00FFCC; font-size: 13px; }
            QPushButton { background-color: #007ACC; color: white; border: none; padding: 7px 12px; border-radius: 4px; font-weight: bold; }
            QPushButton:hover { background-color: #0098FF; }
            QRadioButton { color: #CCCCCC; font-size: 13px; }
            QTreeWidget { background-color: #1A1A1A; border: 1px solid #333; color: #EEE; font-size: 12px; }
            QHeaderView::section { background-color: #252526; color: #00FFCC; padding: 5px; font-weight: bold; border: 1px solid #333; }
            QProgressBar { background-color: #252526; border: 1px solid #444; border-radius: 3px; color: #FFFFFF; text-align: center; }
            QProgressBar::chunk { background-color: #00C853; border-radius: 2px; }
            QSpinBox { background-color: #2D2D30; color: #00FFCC; border: 1px solid #00FFCC; padding: 3px; font-weight: bold; border-radius: 3px; }
            QComboBox { background-color: #2D2D30; color: #00FFCC; border: 1px solid #00FFCC; padding: 3px; border-radius: 3px; }
        """)

        layout = QVBoxLayout()
        layout.setSpacing(10)

        header_box = QHBoxLayout()
        self.title_lbl = QLabel(f"MTS Universal Downloader <span style='font-size:12px; color:#FFCC00;'>{VERSION}</span>")
        self.title_lbl.setStyleSheet("font-size: 18px; font-weight: bold; color: #00FFCC;")

        self.lang_combo = QComboBox()
        self.lang_combo.addItems(["English", "বাংলা"])
        self.lang_combo.currentIndexChanged.connect(self.on_language_change)

        header_box.addWidget(self.title_lbl)
        header_box.addStretch()
        header_box.addWidget(self.lang_combo)
        layout.addLayout(header_box)

        url_box = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.returnPressed.connect(self.add_task_to_queue)

        self.btn_add = QPushButton()
        self.btn_add.setStyleSheet("background-color: #00C853; font-size: 13px;")
        self.btn_add.clicked.connect(self.add_task_to_queue)

        url_box.addWidget(self.url_input, 4)
        url_box.addWidget(self.btn_add, 1)
        layout.addLayout(url_box)

        opts_box = QHBoxLayout()
        self.type_lbl = QLabel()
        self.btn_video = QRadioButton()
        self.btn_audio = QRadioButton()
        self.btn_video.setChecked(True)
        self.btn_group = QButtonGroup()
        self.btn_group.addButton(self.btn_video)
        self.btn_group.addButton(self.btn_audio)

        self.chk_playlist = QRadioButton()

        opts_box.addWidget(self.type_lbl)
        opts_box.addWidget(self.btn_video)
        opts_box.addWidget(self.btn_audio)
        opts_box.addWidget(self.chk_playlist)
        opts_box.addStretch()

        self.max_lbl = QLabel()
        self.max_spin = QSpinBox()
        self.max_spin.setRange(1, 5)
        self.max_spin.setValue(2)
        self.max_spin.valueChanged.connect(self.process_queue)

        opts_box.addWidget(self.max_lbl)
        opts_box.addWidget(self.max_spin)
        layout.addLayout(opts_box)

        folder_box = QHBoxLayout()
        self.folder_input = QLineEdit()
        default_folder = os.path.join(os.path.expanduser("~"), "Downloads", "MTS Universal Downloader")
        self.folder_input.setText(self.settings.value("download_folder", default_folder))

        self.btn_browse = QPushButton()
        self.btn_browse.clicked.connect(self.browse_folder)

        folder_box.addWidget(self.folder_input, 4)
        folder_box.addWidget(self.btn_browse, 1)
        layout.addLayout(folder_box)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(6)
        
        header = self.tree.header()
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        header.setSectionResizeMode(1, QHeaderView.Fixed)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        header.setSectionResizeMode(3, QHeaderView.Fixed)
        header.setSectionResizeMode(4, QHeaderView.Fixed)
        header.setSectionResizeMode(5, QHeaderView.Fixed)

        self.tree.setColumnWidth(0, 220)
        self.tree.setColumnWidth(1, 110)
        self.tree.setColumnWidth(2, 110)
        self.tree.setColumnWidth(3, 100)
        self.tree.setColumnWidth(4, 150)
        self.tree.setColumnWidth(5, 140)

        layout.addWidget(self.tree)

        ctrl_box = QHBoxLayout()
        self.btn_open_folder = QPushButton()
        self.btn_open_folder.clicked.connect(self.open_current_folder)

        ctrl_box.addStretch()
        ctrl_box.addWidget(self.btn_open_folder)
        layout.addLayout(ctrl_box)

        self.credit_lbl = QLabel(DEVELOPER_CREDIT)
        self.credit_lbl.setAlignment(Qt.AlignCenter)
        self.credit_lbl.setStyleSheet("color: #888888; font-size: 11px;")
        layout.addWidget(self.credit_lbl)

        self.setLayout(layout)
        self.update_ui_language()

    def on_language_change(self, index):
        self.current_lang = "en" if index == 0 else "bn"
        self.update_ui_language()

    def update_ui_language(self):
        t = TRANSLATIONS[self.current_lang]
        self.url_input.setPlaceholderText(t["url_placeholder"])
        self.btn_add.setText(t["btn_add"])
        self.type_lbl.setText(t["type_lbl"])
        self.btn_video.setText(t["video"])
        self.btn_audio.setText(t["audio"])
        self.chk_playlist.setText(t["playlist"])
        self.max_lbl.setText(t["max_concurrent"])
        self.btn_browse.setText(t["browse"])
        self.btn_open_folder.setText(t["btn_open_folder"])

        self.tree.setHeaderLabels([
            t["col_name"], t["col_size"], t["col_progress"], t["col_speed"], t["col_status"], t["col_actions"]
        ])

    def create_progress_bar(self, item):
        progress_bar = QProgressBar()
        progress_bar.setRange(0, 100)
        progress_bar.setValue(0)
        progress_bar.setFormat("%p%")
        self.tree.setItemWidget(item, 2, progress_bar)
        return progress_bar

    def browse_folder(self):
        selected_folder = QFileDialog.getExistingDirectory(self, "Select Download Directory")
        if selected_folder:
            self.folder_input.setText(selected_folder)
            self.settings.setValue("download_folder", selected_folder)

    def extract_filename_from_url(self, url):
        clean_url = url.split('?')[0].rstrip('/')
        if "t.me/" in url:
            parts = clean_url.split('/')
            return f"Telegram_Msg_{parts[-1]}"
        
        filename = clean_url.split('/')[-1]
        if not filename or filename.startswith("http") or len(filename) < 2:
            filename = f"Media_File_{self.task_counter}"
            
        if len(filename) > 25:
            filename = filename[:22] + "..."
        return filename

    def add_task_to_queue(self):
        t = TRANSLATIONS[self.current_lang]
        url = self.url_input.text().strip()
        folder = self.folder_input.text().strip()

        if not url:
            QMessageBox.warning(self, "Error", t["err_invalid_url"])
            return

        for t_id, task in self.tasks.items():
            if task["url"] == url:
                if task["status"] == "Complete":
                    QMessageBox.information(self, "Info", t["already_exists_done"])
                    self.url_input.clear()
                    return
                elif task["status"] in ["Downloading", "Queued", "Paused"]:
                    QMessageBox.information(self, "Info", t["already_exists_active"])
                    self.url_input.clear()
                    return
                elif task["status"] in ["Retrying", "Cancelled", "Error"]:
                    self.retry_task(t_id)
                    self.url_input.clear()
                    return

        self.task_counter += 1
        task_id = f"task_{self.task_counter}"

        display_name = self.extract_filename_from_url(url)

        item = QTreeWidgetItem(self.tree)
        item.setText(0, display_name)
        item.setText(1, "0 MB")
        item.setText(3, "0 KB/s")
        item.setText(4, t["status_queued"])
        item.setData(0, Qt.UserRole, task_id)

        progress_bar = self.create_progress_bar(item)
        action_widget = ItemActionWidget(task_id, self)
        self.tree.setItemWidget(item, 5, action_widget)

        self.tasks[task_id] = {
            "id": task_id,
            "url": url,
            "folder": folder,
            "mode": "video" if self.btn_video.isChecked() else "audio",
            "is_playlist": self.chk_playlist.isChecked(),
            "display_name": display_name,
            "custom_filename": (
                None if any(domain in url.lower() for domain in YTDLP_DOMAINS)
                else display_name
            ),
            "status": "Queued",
            "item": item,
            "progress_bar": progress_bar
        }

        self.url_input.clear()
        self.save_tasks_to_settings()
        self.process_queue()

    def process_queue(self):
        max_concurrent = self.max_spin.value()
        active_count = sum(1 for worker in self.workers.values() if worker.isRunning())

        if active_count >= max_concurrent:
            return

        for task_id, task in self.tasks.items():
            if task["status"] in ["Queued", "Paused"]:
                if active_count >= max_concurrent:
                    break

                task["status"] = "Downloading"
                task["item"].setText(4, TRANSLATIONS[self.current_lang]["status_downloading"])

                worker = SingleTaskWorker(
                    task_id, task["url"], task["folder"], task["mode"],
                    task["is_playlist"], task.get("custom_filename")
                )
                worker.progress_signal.connect(self.on_task_progress)
                worker.finished_signal.connect(self.on_task_finished)
                worker.auth_request_signal.connect(self.handle_auth_request)
                worker.title_signal.connect(self.on_task_title)

                self.workers[task_id] = worker
                worker.start()
                active_count += 1

    def handle_auth_request(self, title, message):
        sender_worker = self.sender()
        text, ok = QInputDialog.getText(self, title, message, QLineEdit.Password if "Password" in title else QLineEdit.Normal)
        if ok and text and sender_worker:
            sender_worker.set_user_input(text)
        elif sender_worker:
            sender_worker.set_user_input("")

    def on_task_progress(self, task_id, status, percent, speed, size):
        if task_id in self.tasks:
            item = self.tasks[task_id]["item"]
            item.setText(1, size)
            self.tasks[task_id]["progress_bar"].setValue(max(0, min(100, percent)))
            item.setText(3, speed)
            item.setText(4, status)

    def on_task_title(self, task_id, title):
        task = self.tasks.get(task_id)
        if task and not task.get("custom_filename"):
            task["display_name"] = title
            task["item"].setText(0, title)
            self.save_tasks_to_settings()

    def on_task_finished(self, task_id, success, msg):
        if task_id in self.tasks:
            item = self.tasks[task_id]["item"]
            if success:
                self.tasks[task_id]["progress_bar"].setValue(100)
                item.setText(3, "0 KB/s")
                item.setText(4, TRANSLATIONS[self.current_lang]["status_done"])
                self.tasks[task_id]["status"] = "Complete"
            else:
                if self.tasks[task_id]["status"] != "Cancelled":
                    item.setText(4, TRANSLATIONS[self.current_lang]["status_error"])
                    item.setToolTip(4, msg or "Download failed. Use Retry to try again.")
                    self.tasks[task_id]["status"] = "Error"

        if task_id in self.workers:
            worker = self.workers[task_id]
            if worker.isRunning():
                worker.quit()
                worker.wait(1000)
            del self.workers[task_id]

        self.save_tasks_to_settings()
        QTimer.singleShot(2000, self.process_queue)

    def pause_task(self, task_id):
        if task_id in self.workers:
            self.workers[task_id].pause()
            self.tasks[task_id]["status"] = "Paused"
            self.tasks[task_id]["item"].setText(4, TRANSLATIONS[self.current_lang]["status_paused"])
            self.save_tasks_to_settings()

    def resume_task(self, task_id):
        if task_id in self.workers:
            self.workers[task_id].resume()
            self.tasks[task_id]["status"] = "Downloading"
        elif task_id in self.tasks and self.tasks[task_id]["status"] in ["Paused", "Cancelled", "Retrying", "Error", "Queued"]:
            self.retry_task(task_id)

    def rename_task(self, task_id):
        if task_id in self.tasks:
            current_name = self.tasks[task_id]["item"].text(0)
            new_name, ok = QInputDialog.getText(self, "Rename File", "Enter new file name:", QLineEdit.Normal, current_name)
            if ok and new_name.strip():
                self.tasks[task_id]["item"].setText(0, new_name.strip())
                self.tasks[task_id]["display_name"] = new_name.strip()
                self.tasks[task_id]["custom_filename"] = new_name.strip()
                self.save_tasks_to_settings()

    def retry_task(self, task_id):
        if task_id in self.tasks:
            if task_id in self.workers:
                worker = self.workers[task_id]
                worker.cancel()
                if worker.isRunning():
                    worker.quit()
                    worker.wait(1000)
                del self.workers[task_id]

            self.tasks[task_id]["status"] = "Queued"
            self.tasks[task_id]["item"].setText(4, TRANSLATIONS[self.current_lang]["status_queued"])
            self.save_tasks_to_settings()
            self.process_queue()

    def cancel_task(self, task_id):
        if task_id in self.workers:
            self.workers[task_id].cancel()
        if task_id in self.tasks:
            self.tasks[task_id]["status"] = "Cancelled"
            self.tasks[task_id]["item"].setText(4, TRANSLATIONS[self.current_lang]["status_cancelled"])
            self.save_tasks_to_settings()

    def delete_task(self, task_id):
        if task_id in self.workers:
            worker = self.workers[task_id]
            worker.cancel()
            if worker.isRunning():
                worker.quit()
                worker.wait(1000)
            del self.workers[task_id]

        if task_id in self.tasks:
            item = self.tasks[task_id]["item"]
            index = self.tree.indexOfTopLevelItem(item)
            if index != -1:
                self.tree.takeTopLevelItem(index)
            del self.tasks[task_id]

        self.save_tasks_to_settings()
        self.process_queue()

    def open_current_folder(self):
        folder = self.folder_input.text().strip()
        os.makedirs(folder, exist_ok=True)
        if os.name == 'nt':
            os.startfile(folder)
        elif sys.platform == 'darwin':
            os.system(f'open "{folder}"')
        else:
            os.system(f'xdg-open "{folder}"')

    def save_tasks_to_settings(self):
        saved_list = []
        for t_id, task in self.tasks.items():
            saved_list.append({
                "id": task["id"],
                "url": task["url"],
                "folder": task["folder"],
                "mode": task["mode"],
                "is_playlist": task["is_playlist"],
                "display_name": task.get("display_name", ""),
                "custom_filename": task.get("custom_filename"),
                "status": task["status"] if task["status"] != "Downloading" else "Queued"
            })
        self.settings.setValue("saved_tasks_json", json.dumps(saved_list))

    def load_tasks_from_settings(self):
        raw_data = self.settings.value("saved_tasks_json", "[]")
        try:
            tasks_data = json.loads(raw_data)
            t = TRANSLATIONS[self.current_lang]
            for task_data in tasks_data:
                self.task_counter += 1
                task_id = f"task_{self.task_counter}"
                
                display_name = task_data.get("display_name") or self.extract_filename_from_url(task_data["url"])
                status = task_data.get("status", "Queued")
                if status == "Retrying":
                    status = "Error"
                if "custom_filename" in task_data:
                    custom_filename = task_data["custom_filename"]
                elif any(domain in task_data["url"].lower() for domain in YTDLP_DOMAINS):
                    url_name = self.extract_filename_from_url(task_data["url"])
                    custom_filename = display_name if display_name != url_name else None
                else:
                    custom_filename = display_name

                item = QTreeWidgetItem(self.tree)
                item.setText(0, display_name)
                item.setText(1, "0 MB")
                item.setText(3, "0 KB/s")
                item.setText(4, t.get(f"status_{status.lower()}", status))
                if status == "Error":
                    item.setToolTip(4, "Previous download failed. Use Retry to try again.")
                item.setData(0, Qt.UserRole, task_id)

                progress_bar = self.create_progress_bar(item)
                action_widget = ItemActionWidget(task_id, self)
                self.tree.setItemWidget(item, 5, action_widget)

                self.tasks[task_id] = {
                    "id": task_id,
                    "url": task_data["url"],
                    "folder": task_data["folder"],
                    "mode": task_data["mode"],
                    "is_playlist": task_data["is_playlist"],
                    "display_name": display_name,
                    "custom_filename": custom_filename,
                    "status": status,
                    "item": item,
                    "progress_bar": progress_bar
                }
        except Exception as e:
            print(f"Error loading tasks: {e}")

    def closeEvent(self, event):
        if self.license_monitor and self.license_monitor.isRunning():
            self.license_monitor.requestInterruption()
            self.license_monitor.wait(2000)
        self.save_tasks_to_settings()
        for task_id, worker in list(self.workers.items()):
            if worker.isRunning():
                worker.cancel()
                worker.quit()
                worker.wait(2000)
        event.accept()

    def on_license_revoked(self, message):
        QMessageBox.critical(self, "License no longer valid", message)
        self.close()

    def on_license_connection_error(self, message):
        QMessageBox.warning(
            self,
            "License server unavailable",
            "The app will keep running and retry validation. "
            f"If the session expires before the server is reachable, sign in again.\n\n{message}",
        )


def cleanup_previous_update():
    settings_path = os.path.join(APP_DATA_DIR, "settings.ini")
    settings = QSettings(settings_path, QSettings.IniFormat)
    installer_path = str(settings.value("pending_update_installer", "")).strip()
    if not installer_path:
        return
    expected_directory = os.path.abspath(tempfile.gettempdir())
    actual_path = os.path.abspath(installer_path)
    if (
        os.path.dirname(actual_path) != expected_directory
        or not os.path.basename(actual_path).startswith("mts-downloader-update-")
        or not actual_path.lower().endswith(".exe")
    ):
        settings.remove("pending_update_installer")
        settings.sync()
        return
    try:
        if os.path.exists(actual_path):
            os.remove(actual_path)
    except OSError as error:
        QMessageBox.warning(
            None,
            "Update cleanup",
            f"Could not remove the previous installer: {error}",
        )
    else:
        settings.remove("pending_update_installer")
        settings.sync()


def maybe_install_update():
    if not getattr(sys, "frozen", False) or os.name != "nt":
        return False
    manifest_url = (
        os.environ.get("MTS_UPDATE_MANIFEST_URL")
        or get_app_setting("update_manifest_url")
    ).strip()
    if not manifest_url:
        return False
    try:
        release = check_for_update(manifest_url, APP_VERSION)
        if not release:
            return False
        installer_path = download_verified_installer(release)
        try:
            launch_installer(installer_path)
        except OSError:
            os.remove(installer_path)
            raise
        settings_path = os.path.join(APP_DATA_DIR, "settings.ini")
        settings = QSettings(settings_path, QSettings.IniFormat)
        settings.setValue("pending_update_installer", installer_path)
        settings.sync()
        return True
    except (requests.RequestException, ValueError, OSError) as error:
        QMessageBox.warning(
            None,
            "Automatic update failed",
            f"The update could not be verified or installed. The current version will start.\n\n{error}",
        )
        return False


if __name__ == "__main__":
    app = QApplication(sys.argv)
    QTimer.singleShot(10_000, cleanup_previous_update)
    if maybe_install_update():
        sys.exit(0)

    try:
        license_api_url = get_license_api_url()
    except ValueError as error:
        QMessageBox.critical(None, "Licensing configuration", str(error))
        sys.exit(1)
    if not license_api_url:
        QMessageBox.critical(
            None,
            "Licensing configuration",
            "Set MTS_LICENSE_API_URL to the licensing server's HTTPS base URL.",
        )
        sys.exit(1)

    try:
        device_id = get_installation_id()
    except OSError as error:
        QMessageBox.critical(
            None,
            "Device registration",
            f"Could not save this installation's device identifier: {error}",
        )
        sys.exit(1)

    login_dialog = LicenseLoginDialog(license_api_url, device_id)
    if login_dialog.exec_() != QDialog.Accepted:
        sys.exit(0)
    if not login_dialog.access_token or login_dialog.session_expires_at is None:
        QMessageBox.critical(None, "Sign in failed", "The login session was not established.")
        sys.exit(1)

    window = MTSUniversalDownloder()
    license_monitor = LicenseMonitor(
        license_api_url,
        login_dialog.access_token,
        login_dialog.session_expires_at,
    )
    window.license_monitor = license_monitor
    license_monitor.revoked_signal.connect(window.on_license_revoked)
    license_monitor.connection_error_signal.connect(window.on_license_connection_error)
    license_monitor.start()
    window.show()
    sys.exit(app.exec_())