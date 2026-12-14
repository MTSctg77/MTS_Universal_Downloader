import sys
import os
import time
import asyncio
import requests
import yt_dlp
from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QLineEdit, QPushButton,
    QVBoxLayout, QHBoxLayout, QFileDialog, QRadioButton, QButtonGroup, 
    QMessageBox, QComboBox, QInputDialog, QTreeWidget, QTreeWidgetItem, 
    QHeaderView, QSpinBox
)
from PyQt5.QtCore import QThread, pyqtSignal, Qt, QSettings, QTimer

# ==========================================
# CONFIG & METADATA
# ==========================================
TELEGRAM_API_ID = 32141952
TELEGRAM_API_HASH = "ffdeca0a1484b278e1498fbc41f7e6ae"
SESSION_NAME = "mts_telegram_session"
VERSION = "v2.2"
DEVELOPER_CREDIT = "Developed by Md. Tipu Sultan, +8801828539177"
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
        "status_error": "Error (Retrying...)",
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
        "status_error": "Error (Retrying...)",
        "status_cancelled": "Cancelled",
        "err_invalid_url": "দয়া করে একটি সঠিক লিঙ্ক প্রদান করুন!",
        "already_exists_done": "এই লিঙ্কটি ইতিমধ্যেই সম্পূর্ণ ডাউনলোড হয়েছে!",
        "already_exists_active": "এই লিঙ্কটি ইতিমধ্যেই ডাউনলোড তালিকায় রয়েছে!"
    }
}


class SingleTaskWorker(QThread):
    progress_signal = pyqtSignal(str, str, int, str, str) # task_id, status, percent, speed_text, size_text
    finished_signal = pyqtSignal(str, bool, str) # task_id, success, message
    auth_request_signal = pyqtSignal(str, str) # title, message

    def __init__(self, task_id, url, folder, mode="video", is_playlist=False):
        super().__init__()
        self.task_id = task_id
        self.url = url
        self.folder = folder
        self.mode = mode
        self.is_playlist = is_playlist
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
        elif any(d in self.url.lower() for d in ["youtube.com", "youtu.be", "facebook.com", "fb.watch", "tiktok.com"]):
            self.download_ytdlp()
        else:
            self.download_direct()

    def download_telegram(self):
        clean_url = self.url.split('?')[0]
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

                filename = f"Telegram_{message_id}.mp4"
                total_bytes = 0

                if hasattr(msg.media, 'document') and msg.media.document:
                    total_bytes = msg.media.document.size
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

                saved_path = await client.download_media(msg, file=target_file, progress_callback=callback)

                if self.is_cancelled:
                    self.finished_signal.emit(self.task_id, False, "Cancelled")
                else:
                    self.finished_signal.emit(self.task_id, True, saved_path)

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

        ydl_opts = {
            'outtmpl': os.path.join(self.folder, '%(title)s.%(ext)s'),
            'progress_hooks': [progress_hook],
            'noplaylist': not self.is_playlist,
            'quiet': True,
            'no_warnings': True,
            'logger': QuietLogger(),
            'continuedl': True,
        }
        if self.mode == "audio":
            ydl_opts['format'] = 'bestaudio/best'

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([self.url])
            self.finished_signal.emit(self.task_id, True, "Completed")
        except Exception as e:
            if "CANCELLED_BY_USER" in str(e):
                self.finished_signal.emit(self.task_id, False, "Cancelled")
            else:
                self.finished_signal.emit(self.task_id, False, str(e))

    def download_direct(self):
        headers = {'User-Agent': 'Mozilla/5.0'}
        try:
            filename = self.url.split("/")[-1].split("?")[0] or f"file_{int(time.time())}.bin"
            save_path = os.path.join(self.folder, filename)

            res_head = requests.head(self.url, headers=headers, timeout=10)
            total_bytes = int(res_head.headers.get('content-length', 0))

            downloaded = 0
            req_headers = headers.copy()

            if os.path.exists(save_path):
                downloaded = os.path.getsize(save_path)
                if total_bytes > 0 and downloaded == total_bytes:
                    self.progress_signal.emit(self.task_id, "Complete", 100, "0 KB/s", f"{total_bytes/(1024*1024):.1f} MB")
                    self.finished_signal.emit(self.task_id, True, "Already Downloaded")
                    return
                req_headers['Range'] = f"bytes={downloaded}-"

            res = requests.get(self.url, stream=True, headers=req_headers, timeout=20)
            mode = "ab" if downloaded > 0 else "wb"

            start_time = time.time()
                
            with open(save_path, mode) as f:
                for chunk in res.iter_content(chunk_size=1024 * 256):
                    if self.is_cancelled:
                        break
                    
                    while self.is_paused:
                        self.msleep(100)
                        if self.is_cancelled:
                            break

                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        now = time.time()
                        elapsed = max(now - start_time, 0.001)

                        percent = int((downloaded / total_bytes) * 100) if total_bytes > 0 else 0
                        speed = (downloaded / elapsed) / (1024 * 1024)
                        size_str = f"{downloaded/(1024*1024):.1f}/{total_bytes/(1024*1024):.1f} MB" if total_bytes > 0 else f"{downloaded/(1024*1024):.1f} MB"
                        
                        status = "Paused" if self.is_paused else "Downloading"
                        self.progress_signal.emit(self.task_id, status, percent, f"{speed:.2f} MB/s", size_str)

            if self.is_cancelled:
                self.finished_signal.emit(self.task_id, False, "Cancelled")
            else:
                self.finished_signal.emit(self.task_id, True, save_path)
        except Exception as e:
            self.finished_signal.emit(self.task_id, False, str(e))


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
        self.settings = QSettings("MTS", "UniversalDownloader")
        self.current_lang = "en"
        self.tasks = {}
        self.workers = {}
        self.task_counter = 0

        self.init_ui()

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

        self.tree.setColumnWidth(0, 260)
        self.tree.setColumnWidth(1, 110)
        self.tree.setColumnWidth(2, 70)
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
                elif task["status"] in ["Retrying", "Cancelled"]:
                    self.retry_task(t_id)
                    self.url_input.clear()
                    return

        self.task_counter += 1
        task_id = f"task_{self.task_counter}"

        display_name = self.extract_filename_from_url(url)

        item = QTreeWidgetItem(self.tree)
        item.setText(0, display_name)
        item.setText(1, "0 MB")
        item.setText(2, "0%")
        item.setText(3, "0 KB/s")
        item.setText(4, t["status_queued"])
        item.setData(0, Qt.UserRole, task_id)

        action_widget = ItemActionWidget(task_id, self)
        self.tree.setItemWidget(item, 5, action_widget)

        self.tasks[task_id] = {
            "id": task_id,
            "url": url,
            "folder": folder,
            "mode": "video" if self.btn_video.isChecked() else "audio",
            "is_playlist": self.chk_playlist.isChecked(),
            "status": "Queued",
            "item": item
        }

        self.url_input.clear()
        self.process_queue()

    def process_queue(self):
        max_concurrent = self.max_spin.value()
        active_count = sum(1 for worker in self.workers.values() if worker.isRunning())

        if active_count >= max_concurrent:
            return

        for task_id, task in self.tasks.items():
            if task["status"] in ["Queued", "Retrying"]:
                if active_count >= max_concurrent:
                    break

                task["status"] = "Downloading"
                task["item"].setText(4, TRANSLATIONS[self.current_lang]["status_downloading"])

                worker = SingleTaskWorker(
                    task_id, task["url"], task["folder"], task["mode"], task["is_playlist"]
                )
                worker.progress_signal.connect(self.on_task_progress)
                worker.finished_signal.connect(self.on_task_finished)
                worker.auth_request_signal.connect(self.handle_auth_request)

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
            item.setText(2, f"{percent}%")
            item.setText(3, speed)
            item.setText(4, status)

    def on_task_finished(self, task_id, success, msg):
        if task_id in self.tasks:
            item = self.tasks[task_id]["item"]
            if success:
                item.setText(2, "100%")
                item.setText(3, "0 KB/s")
                item.setText(4, TRANSLATIONS[self.current_lang]["status_done"])
                self.tasks[task_id]["status"] = "Complete"
            else:
                if self.tasks[task_id]["status"] != "Cancelled":
                    item.setText(4, TRANSLATIONS[self.current_lang]["status_error"])
                    self.tasks[task_id]["status"] = "Retrying"

        if task_id in self.workers:
            worker = self.workers[task_id]
            if worker.isRunning():
                worker.quit()
                worker.wait(1000)
            del self.workers[task_id]

        QTimer.singleShot(3000, self.process_queue)

    def pause_task(self, task_id):
        if task_id in self.workers:
            self.workers[task_id].pause()
            self.tasks[task_id]["status"] = "Paused"
            self.tasks[task_id]["item"].setText(4, TRANSLATIONS[self.current_lang]["status_paused"])

    def resume_task(self, task_id):
        if task_id in self.workers:
            self.workers[task_id].resume()
            self.tasks[task_id]["status"] = "Downloading"
        elif task_id in self.tasks and self.tasks[task_id]["status"] in ["Paused", "Cancelled", "Retrying"]:
            self.retry_task(task_id)

    def rename_task(self, task_id):
        if task_id in self.tasks:
            current_name = self.tasks[task_id]["item"].text(0)
            new_name, ok = QInputDialog.getText(self, "Rename File", "Enter new file name:", QLineEdit.Normal, current_name)
            if ok and new_name.strip():
                self.tasks[task_id]["item"].setText(0, new_name.strip())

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
            self.process_queue()

    def cancel_task(self, task_id):
        if task_id in self.workers:
            self.workers[task_id].cancel()
        if task_id in self.tasks:
            self.tasks[task_id]["status"] = "Cancelled"
            self.tasks[task_id]["item"].setText(4, TRANSLATIONS[self.current_lang]["status_cancelled"])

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

    def closeEvent(self, event):
        """অ্যাপ বন্ধ করার সময়ে সমস্ত রানিং থ্রেড নিরাপদভাবে শেষ করা"""
        for task_id, worker in list(self.workers.items()):
            if worker.isRunning():
                worker.cancel()
                worker.quit()
                worker.wait(2000)
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MTSUniversalDownloder()
    window.show()
    sys.exit(app.exec_())