from __future__ import annotations

import json
import mimetypes
import os
import queue
import shutil
import threading
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.behaviors import FocusBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.progressbar import ProgressBar
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from download_core import (
    DownloadCancelled,
    classify_url,
    download_direct,
    download_media,
    download_telegram,
)


APP_TITLE = "MTS Universal Downloader"
DOWNLOAD_FOLDER = "Download/MTS Universal Downloader"


class FocusButton(FocusBehavior, Button):
    def on_focus(self, _instance, focused):
        if focused:
            if not hasattr(self, "_unfocused_color"):
                self._unfocused_color = list(self.background_color)
            self.background_color = (0.0, 0.62, 0.68, 1)
        elif hasattr(self, "_unfocused_color"):
            self.background_color = self._unfocused_color


class FocusSpinner(FocusBehavior, Spinner):
    def on_focus(self, _instance, focused):
        if focused:
            if not hasattr(self, "_unfocused_color"):
                self._unfocused_color = list(self.background_color)
            self.background_color = (0.0, 0.62, 0.68, 1)
        elif hasattr(self, "_unfocused_color"):
            self.background_color = self._unfocused_color


class DownloaderApp(App):
    title = APP_TITLE

    def build(self):
        self._startup_message = ""
        self.tasks: list[dict] = []
        self.rows: dict[str, dict] = {}
        self.futures: dict[str, Future] = {}
        self.controls: dict[str, tuple[threading.Event, threading.Event]] = {}
        self.telegram_lock = threading.Lock()
        self.executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="mts-download")
        self.state_path = Path(self.user_data_dir) / "queue.json"
        self.work_root = Path(self.user_data_dir) / "downloads"
        self.work_root.mkdir(parents=True, exist_ok=True)
        self.settings_path = Path(self.user_data_dir) / "settings.json"
        self.settings = self._load_json(self.settings_path, {})
        if not isinstance(self.settings, dict):
            self.settings = {}
            self._show_message("Saved settings are invalid; Telegram setup must be entered again.")
        self.max_concurrent = 2
        self._load_tasks()

        root = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        root.bind(size=self._adapt_layout)

        header = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        title = Label(
            text="[b]MTS Universal Downloader[/b]",
            markup=True,
            font_size="20sp",
            halign="left",
            valign="middle",
        )
        title.bind(size=lambda label, size: setattr(label, "text_size", size))
        self.telegram_button = FocusButton(text="Telegram setup", size_hint_x=None, width=dp(145))
        self.telegram_button.bind(on_release=self._show_telegram_settings)
        header.add_widget(title)
        header.add_widget(self.telegram_button)
        root.add_widget(header)

        self.url_input = TextInput(
            hint_text="Paste a video, Telegram, or direct download link",
            multiline=False,
            size_hint_y=None,
            height=dp(54),
            write_tab=False,
        )
        self.url_input.bind(on_text_validate=self._add_task)
        root.add_widget(self.url_input)

        options = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        self.mode_spinner = FocusSpinner(
            text="Video",
            values=("Video", "Audio"),
            size_hint_x=None,
            width=dp(110),
        )
        self.playlist_spinner = FocusSpinner(
            text="Single item",
            values=("Single item", "Playlist"),
            size_hint_x=None,
            width=dp(140),
        )
        self.concurrent_spinner = FocusSpinner(
            text="2 downloads",
            values=("1 download", "2 downloads", "3 downloads", "4 downloads"),
            size_hint_x=None,
            width=dp(145),
        )
        self.concurrent_spinner.bind(text=self._change_concurrency)
        options.add_widget(self.mode_spinner)
        options.add_widget(self.playlist_spinner)
        options.add_widget(self.concurrent_spinner)
        options.add_widget(Label(text=""))
        root.add_widget(options)

        actions = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        self.add_button = FocusButton(
            text="Add to queue", background_color=(0.05, 0.55, 0.4, 1)
        )
        self.add_button.bind(on_release=self._add_task)
        actions.add_widget(self.add_button)
        root.add_widget(actions)

        self.message = Label(
            text="Files are saved to Downloads/MTS Universal Downloader.",
            size_hint_y=None,
            height=dp(30),
            halign="left",
            valign="middle",
            color=(0.7, 0.8, 0.84, 1),
        )
        self.message.bind(size=lambda label, size: setattr(label, "text_size", size))
        if self._startup_message:
            self.message.text = self._startup_message
        root.add_widget(self.message)

        self.task_list = BoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None)
        self.task_list.bind(minimum_height=self.task_list.setter("height"))
        scroll = ScrollView(do_scroll_x=False)
        self.scroll_view = scroll
        scroll.add_widget(self.task_list)
        root.add_widget(scroll)

        Window.bind(on_key_down=self._on_tv_key)
        self._refresh_tasks()
        Clock.schedule_once(lambda _dt: self._process_queue(), 0.5)
        return root

    def on_pause(self):
        self._persist_tasks()
        return True

    def on_stop(self):
        self._persist_tasks()
        for cancel_event, resume_event in self.controls.values():
            cancel_event.set()
            resume_event.set()
        self.executor.shutdown(wait=False, cancel_futures=True)

    def _adapt_layout(self, _widget, size):
        if not hasattr(self, "mode_spinner"):
            return
        width = size[0]
        if width < dp(520):
            self.telegram_button.width = dp(118)
            self.telegram_button.text = "Telegram"
            self.concurrent_spinner.width = dp(110)
        else:
            self.telegram_button.width = dp(145)
            self.telegram_button.text = "Telegram setup"
            self.concurrent_spinner.width = dp(145)

    def _focus_targets(self):
        targets = [
            self.url_input,
            self.mode_spinner,
            self.playlist_spinner,
            self.concurrent_spinner,
            self.add_button,
            self.telegram_button,
        ]
        for row in self.rows.values():
            targets.extend((row["pause"], row["cancel"], row["retry"], row["remove"]))
        return [widget for widget in targets if not getattr(widget, "disabled", False)]

    def _on_tv_key(self, _window, key, *_args):
        targets = self._focus_targets()
        if not targets:
            return False
        focused = next((index for index, widget in enumerate(targets) if widget.focus), -1)
        if key in (273, 274, 275, 276, 19, 20, 21, 22):
            if focused < 0:
                targets[0].focus = True
                return True
            if targets[focused] is self.url_input and key in (275, 276):
                return False
            if isinstance(targets[focused], FocusSpinner) and key in (275, 276, 21, 22):
                spinner = targets[focused]
                values = list(spinner.values)
                if values:
                    current = values.index(spinner.text) if spinner.text in values else 0
                    step = 1 if key in (275, 22) else -1
                    spinner.text = values[(current + step) % len(values)]
                    return True
            step = -1 if key in (273, 276, 19, 21) else 1
            next_index = (focused + step) % len(targets)
            targets[focused].focus = False
            target = targets[next_index]
            target.focus = True
            if any(
                target is row[name]
                for row in self.rows.values()
                for name in ("pause", "cancel", "retry", "remove")
            ):
                self.scroll_view.scroll_to(target, padding=dp(8), animate=True)
            return True
        if key in (13, 32, 23, 66):
            if focused < 0:
                return False
            target = targets[focused]
            if target is self.url_input:
                if key not in (13, 66):
                    return False
                self._add_task()
            elif isinstance(target, FocusSpinner):
                values = list(target.values)
                if values:
                    current = values.index(target.text) if target.text in values else 0
                    target.text = values[(current + 1) % len(values)]
            elif isinstance(target, Button) and not target.disabled:
                target.trigger_action(duration=0)
            else:
                return False
            return True
        return False

    def _load_json(self, path: Path, default):
        try:
            with path.open(encoding="utf-8") as file:
                return json.load(file)
        except FileNotFoundError:
            return default
        except (OSError, json.JSONDecodeError) as exc:
            self._show_message(f"Could not read {path.name}: {exc}")
            return default

    def _load_tasks(self):
        items = self._load_json(self.state_path, [])
        if not isinstance(items, list):
            self._show_message("Saved queue data is invalid; starting with an empty queue.")
            return
        for item in items:
            if not isinstance(item, dict) or not item.get("url") or not item.get("id"):
                continue
            task = dict(item)
            if task.get("status") in {"Downloading", "Paused"}:
                task["status"] = "Queued"
            task.setdefault("mode", "video")
            task.setdefault("playlist", False)
            task.setdefault("status", "Queued")
            task.setdefault("progress", 0)
            task.setdefault("detail", "")
            self.tasks.append(task)

    def _persist_tasks(self):
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        persisted = []
        for task in self.tasks:
            saved = {
                key: task.get(key)
                for key in ("id", "url", "mode", "playlist", "status", "progress", "detail", "files")
            }
            if saved["status"] in {"Downloading", "Paused"}:
                saved["status"] = "Queued"
            persisted.append(saved)
        temporary = self.state_path.with_suffix(".tmp")
        try:
            with temporary.open("w", encoding="utf-8") as file:
                json.dump(persisted, file, ensure_ascii=False, indent=2)
            temporary.replace(self.state_path)
        except OSError as exc:
            self._show_message(f"Could not save queue: {exc}")

    def _refresh_tasks(self):
        self.task_list.clear_widgets()
        self.rows.clear()
        if not self.tasks:
            self.task_list.add_widget(
                Label(
                    text="Your download queue is empty.",
                    size_hint_y=None,
                    height=dp(60),
                    color=(0.6, 0.68, 0.72, 1),
                )
            )
            return

        for task in self.tasks:
            card = BoxLayout(
                orientation="vertical",
                padding=dp(8),
                spacing=dp(5),
                size_hint_y=None,
                height=dp(156),
            )
            card.canvas.before.clear()
            title = Label(
                text=task["url"],
                size_hint_y=None,
                height=dp(38),
                halign="left",
                valign="middle",
                shorten=True,
                shorten_from="right",
            )
            title.bind(size=lambda label, size: setattr(label, "text_size", size))
            status = Label(
                text=self._task_status(task),
                size_hint_y=None,
                height=dp(26),
                halign="left",
                valign="middle",
            )
            status.bind(size=lambda label, size: setattr(label, "text_size", size))
            bar = ProgressBar(max=100, value=task.get("progress", 0), size_hint_y=None, height=dp(12))
            buttons = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(5))
            pause = FocusButton(text="Resume" if task["status"] == "Paused" else "Pause")
            cancel = FocusButton(text="Cancel")
            retry = FocusButton(text="Retry")
            remove = FocusButton(text="Remove")
            task_id = task["id"]
            pause.bind(on_release=lambda _button, tid=task_id: self._toggle_pause(tid))
            cancel.bind(on_release=lambda _button, tid=task_id: self._cancel_task(tid))
            retry.bind(on_release=lambda _button, tid=task_id: self._retry_task(tid))
            remove.bind(on_release=lambda _button, tid=task_id: self._remove_task(tid))
            for button in (pause, cancel, retry, remove):
                buttons.add_widget(button)
            card.add_widget(title)
            card.add_widget(status)
            card.add_widget(bar)
            card.add_widget(buttons)
            self.task_list.add_widget(card)
            self.rows[task_id] = {
                "status": status,
                "bar": bar,
                "pause": pause,
                "cancel": cancel,
                "retry": retry,
                "remove": remove,
            }
            self._update_row(task)

    def _task_status(self, task: dict) -> str:
        detail = task.get("detail", "")
        if task["status"] == "Complete":
            files = task.get("files", [])
            return "Complete" + (": " + ", ".join(files[:2]) if files else "")
        return task["status"] + (f" — {detail}" if detail else "")

    def _update_row(self, task: dict):
        row = self.rows.get(task["id"])
        if not row:
            return
        row["status"].text = self._task_status(task)[:220]
        row["bar"].value = task.get("progress", 0)
        status = task["status"]
        row["pause"].text = "Resume" if status == "Paused" else "Pause"
        row["pause"].disabled = status not in {"Downloading", "Paused"}
        row["cancel"].disabled = status not in {"Queued", "Downloading", "Paused"}
        row["retry"].disabled = status not in {"Error", "Cancelled"}

    def _show_message(self, message: str):
        if hasattr(self, "message"):
            self.message.text = message[:250]
        else:
            self._startup_message = message[:250]

    def _add_task(self, *_args):
        url = self.url_input.text.strip()
        if not url:
            self._show_message("Paste a download link first.")
            return
        try:
            classify_url(url)
        except ValueError as exc:
            self._show_message(str(exc))
            return

        existing = next((task for task in self.tasks if task["url"] == url), None)
        if existing and existing["status"] in {"Queued", "Downloading", "Paused", "Complete"}:
            self._show_message("That link is already in your queue.")
            return

        task = {
            "id": uuid.uuid4().hex,
            "url": url,
            "mode": "audio" if self.mode_spinner.text == "Audio" else "video",
            "playlist": self.playlist_spinner.text == "Playlist",
            "status": "Queued",
            "progress": 0,
            "detail": "",
        }
        self.tasks.append(task)
        self.url_input.text = ""
        self._persist_tasks()
        self._refresh_tasks()
        self._show_message("Added to queue.")
        self._process_queue()

    def _change_concurrency(self, _spinner, text):
        self.max_concurrent = int(text.split()[0])
        self._process_queue()

    def _process_queue(self):
        active = sum(not future.done() for future in self.futures.values())
        for task in self.tasks:
            if active >= self.max_concurrent:
                break
            if task["status"] != "Queued":
                continue
            task["status"] = "Downloading"
            task["detail"] = ""
            cancel_event = threading.Event()
            resume_event = threading.Event()
            resume_event.set()
            self.controls[task["id"]] = (cancel_event, resume_event)
            future = self.executor.submit(self._run_task, dict(task), cancel_event, resume_event)
            self.futures[task["id"]] = future
            future.add_done_callback(
                lambda result, tid=task["id"]: Clock.schedule_once(
                    lambda _dt: self._complete_task(tid, result), 0
                )
            )
            active += 1
            self._update_row(task)
        self._persist_tasks()

    def _run_task(
        self,
        task: dict,
        cancel_event: threading.Event,
        resume_event: threading.Event,
    ) -> list[str]:
        kind = classify_url(task["url"])
        work_dir = self.work_root / task["id"]
        callback = lambda current, total, speed: Clock.schedule_once(
            lambda _dt: self._update_progress(
                task["id"], current, total, speed
            ),
            0,
        )
        if kind == "direct":
            files = download_direct(
                task["url"], work_dir, cancel_event, resume_event, callback
            )
        elif kind == "media":
            files = download_media(
                task["url"],
                work_dir,
                task["mode"],
                task["playlist"],
                cancel_event,
                resume_event,
                callback,
            )
        else:
            api_id = self.settings.get("telegram_api_id")
            api_hash = self.settings.get("telegram_api_hash", "").strip()
            phone = self.settings.get("telegram_phone", "").strip()
            if not api_id or not api_hash or not phone:
                raise ValueError("Set your Telegram API ID, API hash, and phone in Telegram setup.")
            with self.telegram_lock:
                files = download_telegram(
                    task["url"],
                    work_dir,
                    Path(self.user_data_dir) / "telegram_session",
                    int(api_id),
                    api_hash,
                    phone,
                    cancel_event,
                    resume_event,
                    callback,
                    self._request_auth,
                )

        exported = []
        for file in files:
            if cancel_event.is_set():
                raise DownloadCancelled("Download cancelled.")
            exported.append(self._export_to_downloads(file))
        return exported

    def _update_progress(self, task_id: str, current: int, total: int, speed: float):
        task = next((item for item in self.tasks if item["id"] == task_id), None)
        if not task:
            return
        if total > 0:
            task["progress"] = min(99, int(current * 100 / total))
            size = f"{current / (1024 * 1024):.1f}/{total / (1024 * 1024):.1f} MB"
        else:
            size = f"{current / (1024 * 1024):.1f} MB"
        rate = f"{speed / (1024 * 1024):.2f} MB/s" if speed else ""
        task["detail"] = " · ".join(part for part in (size, rate) if part)
        self._update_row(task)

    def _complete_task(self, task_id: str, future: Future):
        self.futures.pop(task_id, None)
        self.controls.pop(task_id, None)
        task = next((item for item in self.tasks if item["id"] == task_id), None)
        if not task:
            shutil.rmtree(self.work_root / task_id, ignore_errors=True)
            self._process_queue()
            return
        try:
            task["files"] = future.result()
            task["status"] = "Complete"
            task["progress"] = 100
            task["detail"] = ""
            shutil.rmtree(self.work_root / task_id, ignore_errors=True)
            self._show_message("Download saved to Downloads/MTS Universal Downloader.")
        except DownloadCancelled:
            task["status"] = "Cancelled"
            task["detail"] = ""
        except Exception as exc:
            task["status"] = "Error"
            task["detail"] = str(exc)[:180]
            self._show_message(f"Download failed: {exc}")
        self._update_row(task)
        self._persist_tasks()
        self._process_queue()

    def _toggle_pause(self, task_id: str):
        task = next((item for item in self.tasks if item["id"] == task_id), None)
        events = self.controls.get(task_id)
        if not task or not events:
            return
        _cancel, resume = events
        if task["status"] == "Paused":
            resume.set()
            task["status"] = "Downloading"
        else:
            resume.clear()
            task["status"] = "Paused"
        self._update_row(task)
        self._persist_tasks()

    def _cancel_task(self, task_id: str):
        task = next((item for item in self.tasks if item["id"] == task_id), None)
        if not task:
            return
        events = self.controls.get(task_id)
        if events:
            events[0].set()
            events[1].set()
        else:
            task["status"] = "Cancelled"
            self._update_row(task)
            self._persist_tasks()
            self._process_queue()

    def _retry_task(self, task_id: str):
        task = next((item for item in self.tasks if item["id"] == task_id), None)
        if task and task["status"] in {"Error", "Cancelled"}:
            task["status"] = "Queued"
            task["detail"] = ""
            self._update_row(task)
            self._persist_tasks()
            self._process_queue()

    def _remove_task(self, task_id: str):
        events = self.controls.get(task_id)
        if events:
            events[0].set()
            events[1].set()
        self.tasks = [task for task in self.tasks if task["id"] != task_id]
        self._persist_tasks()
        self._refresh_tasks()
        self._process_queue()

    def _request_auth(self, prompt: str) -> str:
        answer: queue.Queue[str] = queue.Queue(maxsize=1)
        Clock.schedule_once(lambda _dt: self._show_auth_prompt(prompt, answer), 0)
        try:
            return answer.get(timeout=300)
        except queue.Empty:
            return ""

    def _show_auth_prompt(self, prompt: str, answer: queue.Queue):
        content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        content.add_widget(Label(text=prompt, size_hint_y=None, height=dp(44)))
        entry = TextInput(multiline=False, password="password" in prompt.lower())
        content.add_widget(entry)
        buttons = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        popup = Popup(title="Telegram sign in", content=content, size_hint=(0.9, None), height=dp(210))
        responded = {"value": False}

        def finish(value: str):
            if not responded["value"]:
                responded["value"] = True
                answer.put(value)
            popup.dismiss()

        submit = FocusButton(text="Continue")
        submit.bind(on_release=lambda _button: finish(entry.text.strip()))
        cancel = FocusButton(text="Cancel")
        cancel.bind(on_release=lambda _button: finish(""))
        buttons.add_widget(submit)
        buttons.add_widget(cancel)
        content.add_widget(buttons)
        popup.bind(on_dismiss=lambda *_: finish(""))
        popup.open()
        entry.focus = True

    def _show_telegram_settings(self, *_args):
        content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        api_id = TextInput(
            text=str(self.settings.get("telegram_api_id", "")),
            hint_text="Telegram API ID",
            multiline=False,
            input_filter="int",
        )
        api_hash = TextInput(
            text=self.settings.get("telegram_api_hash", ""),
            hint_text="Telegram API hash",
            multiline=False,
            password=True,
        )
        phone = TextInput(
            text=self.settings.get("telegram_phone", ""),
            hint_text="Phone number with country code",
            multiline=False,
        )
        for entry in (api_id, api_hash, phone):
            entry.size_hint_y = None
            entry.height = dp(46)
            content.add_widget(entry)
        content.add_widget(
            Label(
                text="Create your API credentials at my.telegram.org. They stay on this device.",
                size_hint_y=None,
                height=dp(44),
                font_size="12sp",
            )
        )
        buttons = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        popup = Popup(
            title="Telegram setup",
            content=content,
            size_hint=(0.92, None),
            height=dp(300),
        )
        save = FocusButton(text="Save")
        cancel = FocusButton(text="Cancel")

        def save_settings(_button):
            if not api_id.text.strip().isdigit() or not api_hash.text.strip() or not phone.text.strip():
                self._show_message("Enter a valid API ID, API hash, and phone number.")
                return
            self.settings = {
                "telegram_api_id": int(api_id.text.strip()),
                "telegram_api_hash": api_hash.text.strip(),
                "telegram_phone": phone.text.strip(),
            }
            try:
                self.settings_path.parent.mkdir(parents=True, exist_ok=True)
                temporary = self.settings_path.with_suffix(".tmp")
                with temporary.open("w", encoding="utf-8") as file:
                    json.dump(self.settings, file)
                temporary.replace(self.settings_path)
            except OSError as exc:
                self._show_message(f"Could not save Telegram settings: {exc}")
                return
            popup.dismiss()
            self._show_message("Telegram settings saved on this device.")

        save.bind(on_release=save_settings)
        cancel.bind(on_release=popup.dismiss)
        buttons.add_widget(save)
        buttons.add_widget(cancel)
        content.add_widget(buttons)
        popup.open()
        api_id.focus = True

    def _export_to_downloads(self, source: Path) -> str:
        if not source.is_file():
            raise FileNotFoundError(f"Downloaded file is missing: {source.name}")
        if os.environ.get("ANDROID_ARGUMENT"):
            return self._export_with_media_store(source)

        destination_dir = Path.home() / "Downloads" / APP_TITLE
        destination_dir.mkdir(parents=True, exist_ok=True)
        destination = destination_dir / source.name
        shutil.copy2(source, destination)
        return destination.name

    def _export_with_media_store(self, source: Path) -> str:
        from jnius import autoclass
        from android import mActivity

        ContentValues = autoclass("android.content.ContentValues")
        MediaStore = autoclass("android.provider.MediaStore")
        values = ContentValues()
        mime_type = mimetypes.guess_type(source.name)[0] or "application/octet-stream"
        values.put(MediaStore.MediaColumns.DISPLAY_NAME, source.name)
        values.put(MediaStore.MediaColumns.MIME_TYPE, mime_type)
        values.put(MediaStore.MediaColumns.RELATIVE_PATH, DOWNLOAD_FOLDER + "/")
        resolver = mActivity.getContentResolver()
        uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
        if uri is None:
            raise IOError("Android could not create the file in Downloads.")
        output = None
        try:
            output = resolver.openOutputStream(uri)
            if output is None:
                raise IOError("Android could not open the Downloads file.")
            with source.open("rb") as input_file:
                while True:
                    chunk = input_file.read(512 * 1024)
                    if not chunk:
                        break
                    output.write(bytearray(chunk))
            output.flush()
        except Exception:
            resolver.delete(uri, None, None)
            raise
        finally:
            if output is not None:
                output.close()
        return source.name


if __name__ == "__main__":
    DownloaderApp().run()
