import sys
import os
import importlib
import subprocess
import threading
import venv
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen

APP_VERSION = "1.0.0"
DEVELOPER_CREDIT = "Developer: Md. Tipu Sultan, +88 01828-539177"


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

        print("Installing required modules in the isolated environment: yt-dlp, PyQt5")
        subprocess.check_call(
            [
                environment_python,
                "-m",
                "pip",
                "install",
                "yt-dlp",
                "PyQt5",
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
    yt_dlp = ensure_module("yt_dlp", "yt-dlp")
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

# ভাষা ডিকশনারি (translations)
TRANSLATIONS = {

    "en": {
        "title": f"MTS Universal Downloader v{APP_VERSION}",
        "url_lbl": "Enter Download Link (URL):",
        "url_placeholder": "https://... (Youtube, FB, Direct File, Zip, App Link)",
        "type_lbl": "Select Type:",
        "video": "Video",
        "audio": "Audio (MP3)",
        "playlist": "Download Full Playlist",
        "browse": "Browse",
        "add_url": "Add URL",
        "concurrent_downloads": "Simultaneous downloads:",
        "play": "Play",
        "pause": "Pause",
        "resume": "Resume",
        "stop": "Stop",
        "waiting": "Waiting",
        "downloading": "Downloading",
        "paused": "Paused",
        "stopping": "Stopping",
        "stopped": "Stopped",
        "completed": "Completed",
        "retrying": "Retrying",
        "queue_empty": "Add a URL, then press Play.",
        "status_ready": "Status: Ready",
        "status_connecting": "Status: Connecting...",
        "status_downloading": "Downloading...",
        "status_processing": "Processing completion...",
        "status_done": "Status: Download Complete!",
        "status_error": "Status: Error Occurred",
        "success_msg": "Download completed successfully!",
        "file_saved": "File saved at:\n",
        "err_invalid_url_title": "Invalid Input",
        "err_invalid_url": "Please provide a valid download URL!",
        "err_invalid_folder_title": "Invalid Folder",
        "err_invalid_folder": "The specified download folder does not exist!",
        "success_title": "Success",
        "error_title": "Error",
        "download_failed": "Download failed:\n"
    },
    "bn": {
        "title": f"MTS Universal Downloader v{APP_VERSION}",
        "url_lbl": "ডাউনলোড লিংক (URL) দিন:",
        "url_placeholder": "https://... (Youtube, FB, Direct File, Zip, App Link)",
        "type_lbl": "টাইপ সিলেক্ট করুন:",
        "video": "ভিডিও (Video)",
        "audio": "অডিও (MP3)",
        "playlist": "পুরো প্লেলিস্ট (Playlist) ডাউনলোড করুন",
        "browse": "ব্রাউজ করুন",
        "add_url": "লিংক যোগ করুন",
        "concurrent_downloads": "একসাথে ডাউনলোড:",
        "play": "চালু",
        "pause": "বিরতি",
        "resume": "আবার শুরু",
        "stop": "বন্ধ",
        "waiting": "অপেক্ষমাণ",
        "downloading": "ডাউনলোড হচ্ছে",
        "paused": "বিরতিতে",
        "stopping": "বন্ধ হচ্ছে",
        "stopped": "বন্ধ",
        "completed": "সম্পন্ন",
        "retrying": "আবার চেষ্টা হচ্ছে",
        "queue_empty": "লিংক যোগ করে চালু চাপুন।",
        "status_ready": "স্ট্যাটাস: রেডি",
        "status_connecting": "স্ট্যাটাস: সংযোগ তৈরি হচ্ছে...",
        "status_downloading": "ডাউনলোড হচ্ছে...",
        "status_processing": "প্রসেসিং সম্পন্ন হচ্ছে...",
        "status_done": "স্ট্যাটাস: ডাউনলোড সম্পন্ন!",
        "status_error": "স্ট্যাটাস: ত্রুটি ঘটেছে",
        "success_msg": "ডাউনলোড সফলভাবে সম্পন্ন হয়েছে!",
        "file_saved": "ফাইল সেভ হয়েছে:\n",
        "err_invalid_url_title": "ভুল ইনপুট",
        "err_invalid_url": "দয়া করে একটি সঠিক ডাউনলোড লিংক প্রদান করুন!",
        "err_invalid_folder_title": "ফোল্ডার ভুল",
        "err_invalid_folder": "নির্দিষ্ট ডাউনলোডের ফোল্ডারটি পাওয়া যায়নি!",
        "success_title": "সফল",
        "error_title": "এরর",
        "download_failed": "ডাউনলোড ব্যর্থ হয়েছে:\n"
    }
}


class DownloadThread(QThread):
    progress_signal = pyqtSignal(int, int, str)
    finished_signal = pyqtSignal(int, object)

    def __init__(
        self, url, download_folder, mode="video", is_playlist=False,
        lang="bn", queue_index=0
    ):
        super().__init__()
        self.url = url
        self.download_folder = download_folder
        self.mode = mode
        self.is_playlist = is_playlist
        self.lang = lang
        self.queue_index = queue_index
        self._resume_event = threading.Event()
        self._resume_event.set()
        self._stop_event = threading.Event()
        self.outcome = "stopped"
        self.error_message = ""

    def pause(self):
        self._resume_event.clear()

    def resume(self):
        self._resume_event.set()

    def request_stop(self):
        self._stop_event.set()
        self._resume_event.set()

    def check_control(self):
        while not self._resume_event.wait(0.1):
            if self._stop_event.is_set():
                raise InterruptedError("Download stopped by user")
        if self._stop_event.is_set():
            raise InterruptedError("Download stopped by user")

    def run(self):
        try:
            self.run_download()
        finally:
            self.finished_signal.emit(self.queue_index, self)

    def run_download(self):
        t = TRANSLATIONS[self.lang]
        attempt = 0
        while not self._stop_event.is_set():
            try:
                self.check_control()
                if (
                    "youtube.com" in self.url
                    or "youtu.be" in self.url
                    or "facebook.com" in self.url
                    or "fb.watch" in self.url
                ):
                    self.download_with_ytdlp()
                else:
                    self.download_direct_file()
                self.outcome = "completed"
                return
            except InterruptedError:
                self.outcome = "stopped"
                return
            except Exception as exc:
                attempt += 1
                self.error_message = str(exc)
                self.progress_signal.emit(
                    self.queue_index, 0,
                    f"{t['retrying']} ({attempt}): {self.error_message}"
                )
                for _ in range(3):
                    try:
                        self.check_control()
                    except InterruptedError:
                        self.outcome = "stopped"
                        return
                    self._stop_event.wait(1)
        self.outcome = "stopped"

    def download_with_ytdlp(self):
        t = TRANSLATIONS[self.lang]

        def progress_hook(d):
            self.check_control()
            if d['status'] == 'downloading':
                total = d.get('total_bytes') or d.get('total_bytes_estimate', 0)
                downloaded = d.get('downloaded_bytes', 0)
                if total > 0:
                    percent = int((downloaded / total) * 100)
                    speed = d.get('_speed_str', 'N/A')
                    self.progress_signal.emit(
                        self.queue_index, percent,
                        f"{t['downloading']} {percent}% ({speed})"
                    )
            elif d['status'] == 'finished':
                self.progress_signal.emit(
                    self.queue_index, 100, t['status_processing']
                )

        ydl_opts = {
            'outtmpl': os.path.join(self.download_folder, '%(title)s.%(ext)s'),
            'progress_hooks': [progress_hook],
            'noplaylist': not self.is_playlist,
            'socket_timeout': 15,
            'continuedl': True,
        }

        if self.mode == "audio":
            ydl_opts.update({
                'format': 'bestaudio/best',
                'postprocessors': [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': '192',
                }],
            })
        else:
            ydl_opts.update({
                'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
            })

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            result = ydl.download([self.url])
        if result:
            raise RuntimeError(f"yt-dlp exited with status {result}")

    def download_direct_file(self):
        t = TRANSLATIONS[self.lang]

        filename = os.path.basename(unquote(urlsplit(self.url).path).replace("\\", "/"))
        filename = "".join(
            "_" if char in '<>:"/\\|?*' else char for char in filename
        )
        if not filename:
            filename = "downloaded_file"

        save_path = os.path.join(self.download_folder, filename)
        partial_path = save_path + ".part"

        downloaded = 0
        with urlopen(self.url, timeout=15) as response:
            total_size = int(response.headers.get("Content-Length", 0))
            with open(partial_path, "wb") as f:
                while True:
                    self.check_control()
                    chunk = response.read(8192)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total_size > 0:
                        percent = int((downloaded / total_size) * 100)
                        self.progress_signal.emit(
                            self.queue_index, percent,
                            f"{t['downloading']} {percent}%"
                        )
        self.check_control()
        os.replace(partial_path, save_path)


class MTSUniversalDownloder(QWidget):
    def __init__(self):
        super().__init__()
        self.current_lang = "bn"
        self.queue = []
        self.active_workers = {}
        self.queue_running = False
        self.queue_paused = False
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle(f"MTS Universal Downloader {APP_VERSION}")
        self.setMinimumSize(650, 620)
        self.setStyleSheet("""
            QWidget {
                background-color: #121212;
                color: #FFFFFF;
                font-family: 'Segoe UI', Arial;
            }
            QLabel {
                font-size: 13px;
            }
            QLineEdit {
                background-color: #1E1E1E;
                border: 1px solid #00FFCC;
                border-radius: 5px;
                padding: 8px;
                color: #00FFCC;
                font-size: 13px;
            }
            QPushButton {
                background-color: #007ACC;
                color: white;
                border: none;
                padding: 8px 15px;
                border-radius: 5px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #0098FF;
            }
            QRadioButton {
                color: #CCCCCC;
                font-size: 13px;
            }
            QRadioButton::indicator:checked {
                background-color: #00FFCC;
                border: 2px solid #00FFCC;
                border-radius: 6px;
            }
            QProgressBar {
                border: 1px solid #333;
                border-radius: 5px;
                text-align: center;
                background-color: #1E1E1E;
            }
            QProgressBar::chunk {
                background-color: #00FFCC;
                width: 10px;
            }
            QComboBox {
                background-color: #2D2D30;
                color: #00FFCC;
                border: 1px solid #00FFCC;
                padding: 4px;
                border-radius: 4px;
                font-weight: bold;
            }
        """)

        layout = QVBoxLayout()
        layout.setSpacing(10)

        # হেডার ও ল্যাঙ্গুয়েজ সুইচ বোতাম
        header_box = QHBoxLayout()
        self.title_lbl = QLabel(f"MTS Universal Downloader v{APP_VERSION}")
        self.title_lbl.setStyleSheet("font-size: 20px; font-weight: bold; color: #00FFCC;")
        
        self.lang_combo = QComboBox()
        self.lang_combo.addItems(["বাংলা", "English"])
        self.lang_combo.currentIndexChanged.connect(self.on_language_change)

        header_box.addWidget(self.title_lbl)
        header_box.addStretch()
        header_box.addWidget(self.lang_combo)
        layout.addLayout(header_box)

        # ইউআরএল ইনপুট
        url_box = QVBoxLayout()
        self.url_lbl = QLabel()
        self.url_input = QLineEdit()
        self.url_input.returnPressed.connect(self.add_url)
        url_box.addWidget(self.url_lbl)
        url_controls = QHBoxLayout()
        url_controls.addWidget(self.url_input)
        self.btn_add_url = QPushButton()
        self.btn_add_url.clicked.connect(self.add_url)
        url_controls.addWidget(self.btn_add_url)
        url_box.addLayout(url_controls)
        layout.addLayout(url_box)

        # ভিডিও / অডিও সিলেক্ট
        mode_box = QHBoxLayout()
        self.type_lbl = QLabel()
        
        self.btn_video = QRadioButton()
        self.btn_audio = QRadioButton()
        self.btn_video.setChecked(True)

        self.btn_group = QButtonGroup()
        self.btn_group.addButton(self.btn_video)
        self.btn_group.addButton(self.btn_audio)

        mode_box.addWidget(self.type_lbl)
        mode_box.addWidget(self.btn_video)
        mode_box.addWidget(self.btn_audio)
        mode_box.addStretch()
        layout.addLayout(mode_box)

        # প্লেলিস্ট মোড
        self.chk_playlist = QRadioButton()
        layout.addWidget(self.chk_playlist)

        # ফোল্ডার চয়েস
        folder_box = QHBoxLayout()
        self.folder_input = QLineEdit()
        self.folder_input.setText(os.path.join(os.path.expanduser("~"), "Downloads"))
        
        self.btn_browse = QPushButton()
        self.btn_browse.clicked.connect(self.browse_folder)
        self.concurrency_lbl = QLabel()
        self.concurrency_combo = QComboBox()
        self.concurrency_combo.addItems(["1", "2", "3", "4", "5"])

        folder_box.addWidget(self.folder_input)
        folder_box.addWidget(self.btn_browse)
        folder_box.addWidget(self.concurrency_lbl)
        folder_box.addWidget(self.concurrency_combo)
        layout.addLayout(folder_box)

        # ডাউনলোড বাটন
        self.queue_list = QListWidget()
        layout.addWidget(self.queue_list, 1)

        controls_box = QHBoxLayout()
        self.btn_play = QPushButton()
        self.btn_pause = QPushButton()
        self.btn_resume = QPushButton()
        self.btn_stop = QPushButton()
        self.btn_play.clicked.connect(self.start_queue)
        self.btn_pause.clicked.connect(self.pause_queue)
        self.btn_resume.clicked.connect(self.resume_queue)
        self.btn_stop.clicked.connect(self.stop_queue)
        for button in (
            self.btn_play, self.btn_pause, self.btn_resume, self.btn_stop
        ):
            controls_box.addWidget(button)
        layout.addLayout(controls_box)

        # প্রোগ্রেস বার
        self.status_lbl = QLabel()
        self.status_lbl.setStyleSheet("color: #AAAAAA;")
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)

        layout.addWidget(self.status_lbl)
        layout.addWidget(self.progress_bar)

        self.credit_lbl = QLabel(
            f"{DEVELOPER_CREDIT} | Version {APP_VERSION}"
        )
        self.credit_lbl.setStyleSheet("color: #888888; font-size: 11px;")
        layout.addWidget(self.credit_lbl)

        self.setLayout(layout)
        self.update_ui_language()
        self.update_controls()

    def on_language_change(self, index):
        self.current_lang = "bn" if index == 0 else "en"
        self.update_ui_language()

    def update_ui_language(self):
        t = TRANSLATIONS[self.current_lang]
        self.title_lbl.setText(t["title"])
        self.url_lbl.setText(t["url_lbl"])
        self.url_input.setPlaceholderText(t["url_placeholder"])
        self.type_lbl.setText(t["type_lbl"])
        self.btn_video.setText(t["video"])
        self.btn_audio.setText(t["audio"])
        self.chk_playlist.setText(t["playlist"])
        self.btn_browse.setText(t["browse"])
        self.btn_add_url.setText(t["add_url"])
        self.concurrency_lbl.setText(t["concurrent_downloads"])
        self.btn_play.setText(t["play"])
        self.btn_pause.setText(t["pause"])
        self.btn_resume.setText(t["resume"])
        self.btn_stop.setText(t["stop"])
        self.status_lbl.setText(
            t["queue_empty"] if not self.queue else t["status_ready"]
        )
        for index, item in enumerate(self.queue):
            self.update_queue_item(index, item["status"])

    def browse_folder(self):
        selected_folder = QFileDialog.getExistingDirectory(self, "Select Download Directory")
        if selected_folder:
            self.folder_input.setText(selected_folder)

    def add_url(self):
        t = TRANSLATIONS[self.current_lang]
        url = self.url_input.text().strip()
        if not url:
            QMessageBox.warning(
                self, t["err_invalid_url_title"], t["err_invalid_url"]
            )
            return

        item = {
            "url": url,
            "mode": "video" if self.btn_video.isChecked() else "audio",
            "is_playlist": self.chk_playlist.isChecked(),
            "status": "waiting",
        }
        self.queue.append(item)
        self.queue_list.addItem(f"{url}  |  {item['status']}")
        self.update_queue_item(len(self.queue) - 1, "waiting")
        self.url_input.clear()
        self.status_lbl.setText(t["status_ready"])
        if self.queue_running and not self.queue_paused:
            self.dispatch_downloads()
        self.update_controls()

    def update_queue_item(self, index, status):
        if index < len(self.queue):
            self.queue[index]["status"] = status
            display_status = TRANSLATIONS[self.current_lang].get(status, status)
            self.queue_list.item(index).setText(
                f"{self.queue[index]['url']}  |  {display_status}"
            )

    def update_queue_progress(self, index, message):
        if index < len(self.queue):
            self.queue_list.item(index).setText(
                f"{self.queue[index]['url']}  |  {message}"
            )

    def update_controls(self):
        self.btn_play.setEnabled(not self.queue_running)
        self.btn_pause.setEnabled(self.queue_running and not self.queue_paused)
        self.btn_resume.setEnabled(self.queue_running and self.queue_paused)
        self.btn_stop.setEnabled(self.queue_running)

    def start_queue(self):
        t = TRANSLATIONS[self.current_lang]
        if not self.queue:
            self.status_lbl.setText(t["queue_empty"])
            return

        folder = self.folder_input.text().strip()
        if not os.path.isdir(folder):
            QMessageBox.warning(
                self,
                t["err_invalid_folder_title"],
                t["err_invalid_folder"],
            )
            return

        for index, item in enumerate(self.queue):
            if item["status"] == "stopped":
                self.update_queue_item(index, "waiting")
        if not any(item["status"] == "waiting" for item in self.queue):
            self.status_lbl.setText(t["status_done"])
            return

        self.queue_running = True
        self.queue_paused = False
        self.dispatch_downloads()
        self.update_controls()

    def pause_queue(self):
        self.queue_paused = True
        t = TRANSLATIONS[self.current_lang]
        for index, worker in self.active_workers.items():
            worker.pause()
            self.update_queue_item(index, "paused")
        self.status_lbl.setText(t["paused"])
        self.update_controls()

    def resume_queue(self):
        self.queue_paused = False
        for worker in self.active_workers.values():
            worker.resume()
        self.dispatch_downloads()
        self.update_controls()

    def stop_queue(self):
        self.queue_running = False
        self.queue_paused = False
        t = TRANSLATIONS[self.current_lang]
        active_indices = set(self.active_workers)
        for index, worker in self.active_workers.items():
            self.update_queue_item(index, "stopping")
            worker.request_stop()
        for index, item in enumerate(self.queue):
            if item["status"] == "waiting" and index not in active_indices:
                self.update_queue_item(index, "stopped")
        self.status_lbl.setText(t["stopped"])
        self.update_controls()

    def dispatch_downloads(self):
        if not self.queue_running or self.queue_paused:
            return

        folder = self.folder_input.text().strip()
        max_active = int(self.concurrency_combo.currentText())
        for index, item in enumerate(self.queue):
            if len(self.active_workers) >= max_active:
                break
            if item["status"] != "waiting":
                continue
            worker = DownloadThread(
                item["url"],
                folder,
                item["mode"],
                item["is_playlist"],
                self.current_lang,
                index,
            )
            worker.progress_signal.connect(self.update_progress)
            worker.finished_signal.connect(self.worker_finished)
            self.active_workers[index] = worker
            self.update_queue_item(index, "downloading")
            worker.start()
        self.update_controls()

    def update_progress(self, index, percent, message):
        self.progress_bar.setValue(percent)
        self.status_lbl.setText(message)
        self.update_queue_progress(index, message)

    def worker_finished(self, index, worker):
        t = TRANSLATIONS[self.current_lang]
        if worker.outcome == "completed":
            self.update_queue_item(index, "completed")
            self.progress_bar.setValue(100)
            self.status_lbl.setText(t["status_done"])
        else:
            self.update_queue_item(index, "stopped")
            if self.queue_running:
                self.status_lbl.setText(t["status_error"])
        self.active_workers.pop(index, None)
        worker.deleteLater()
        if self.queue_running and not self.queue_paused:
            self.dispatch_downloads()
            if not self.active_workers and not any(
                item["status"] == "waiting" for item in self.queue
            ):
                self.queue_running = False
        self.update_controls()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MTSUniversalDownloder()
    window.show()
    sys.exit(app.exec_())