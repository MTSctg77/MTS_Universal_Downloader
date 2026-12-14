from __future__ import annotations

import os
import queue
import threading
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.gridlayout import GridLayout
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

DOWNLOAD_FOLDER_NAME = "MTS Universal Downloader"


def _register_bengali_font() -> str:
    base_dir = Path(__file__).resolve().parent
    project_dir = base_dir.parent

    search_dirs = [
        base_dir,
        project_dir,
        base_dir / "fonts",
        project_dir / "fonts",
        Path(r"C:\Windows\Fonts"),
        Path(os.path.expanduser(r"~\AppData\Local\Microsoft\Windows\Fonts")),
        Path("/usr/share/fonts"),
        Path(os.path.expanduser("~/.local/share/fonts")),
    ]

    priority_names = [
        "notoserifbengali-regular.ttf",
        "notoserifbengali.ttf",
        "tirobangla-regular.ttf",
        "tirobangla.ttf",
    ]
    fallback_names = [
        "notosansbengali-regular.ttf",
        "nirmala.ttf",
        "nirmalaui.ttf",
        "vrinda.ttf",
        "kalpurush.ttf",
        "solaimanlipi.ttf",
    ]

    found_files: list[Path] = []
    for folder in search_dirs:
        if not folder.exists() or not folder.is_dir():
            continue
        try:
            for root, _dirs, files in os.walk(folder):
                for fname in files:
                    low = fname.lower()
                    if low.endswith((".ttf", ".otf")) and (
                        "noto" in low or "tiro" in low or "bengali" in low or "nirmala" in low or "vrinda" in low
                    ):
                        found_files.append(Path(root) / fname)
        except Exception:
            continue

    def _pick_match(candidates: list[str]) -> Path | None:
        for cname in candidates:
            for fpath in found_files:
                if fpath.name.lower() == cname:
                    return fpath
        for cname in candidates:
            stem = cname.split(".")[0]
            for fpath in found_files:
                if stem in fpath.name.lower().replace(" ", "").replace("-", ""):
                    return fpath
        return None

    chosen = _pick_match(priority_names) or _pick_match(fallback_names)
    if chosen and chosen.exists():
        try:
            LabelBase.register(name="Roboto", fn_regular=str(chosen), fn_bold=str(chosen))
            return str(chosen)
        except Exception:
            pass
    return "Default"


ACTIVE_FONT = _register_bengali_font()

TRANSLATIONS = {
    "en": {
        "app_title": "MTS Universal Downloader",
        "subtitle": "Media, Direct & Telegram Downloader",
        "theme_dark": "Dark",
        "theme_light": "Light",
        "lang_btn": "বাংলা",
        "url_hint": "Paste video, Telegram, or direct download link...",
        "type_label": "Type:",
        "type_auto": "Auto",
        "type_video": "Video",
        "type_direct": "Direct",
        "type_telegram": "Telegram",
        "mode_label": "Mode:",
        "mode_single": "Single",
        "mode_playlist": "Playlist",
        "conc_label": "Parallel:",
        "opt_audio": "Audio Only",
        "opt_high_q": "Best Quality",
        "opt_auto_retry": "Auto Retry",
        "add_btn": "+ Add to Queue",
        "clear_done": "Clear Done",
        "queue_header": "Download Queue",
        "items_count": "{count} item(s)",
        "status_queued": "Queued",
        "status_downloading": "Downloading ({pct}%)",
        "status_done": "Completed",
        "status_paused": "Paused",
        "status_cancelled": "Cancelled",
        "status_failed": "Failed",
        "pause": "Pause",
        "resume": "Resume",
        "cancel": "Cancel",
        "retry": "Retry",
        "remove": "Remove",
        "tg_btn": "Telegram",
        "tg_title": "Telegram Session Setup",
        "tg_api_id": "API ID",
        "tg_api_hash": "API Hash",
        "tg_phone": "Phone (+880...)",
        "tg_code": "Login Code (if asked)",
        "save_close": "Save & Close",
        "warn_empty_url": "Please enter a valid download link first.",
        "folder_label": "Save to:",
    },
    "bn": {
        "app_title": "MTS ইউনিভার্সাল ডাউনলোডার",
        "subtitle": "মিডিয়া, ডাইরেক্ট ও টেলিগ্রাম ডাউনলোডার",
        "theme_dark": "ডার্ক",
        "theme_light": "লাইট",
        "lang_btn": "English",
        "url_hint": "ভিডিও, টেলিগ্রাম বা ডাইরেক্ট লিংক পেস্ট করুন...",
        "type_label": "ধরন:",
        "type_auto": "অটো",
        "type_video": "ভিডিও",
        "type_direct": "ডাইরেক্ট",
        "type_telegram": "টেলিগ্রাম",
        "mode_label": "মোড:",
        "mode_single": "সিঙ্গেল",
        "mode_playlist": "প্লেলিস্ট",
        "conc_label": "একসাথে:",
        "opt_audio": "শুধু অডিও",
        "opt_high_q": "সেরা কোয়ালিটি",
        "opt_auto_retry": "অটো রিট্রাই",
        "add_btn": "+ কিউতে যুক্ত করুন",
        "clear_done": "সম্পন্ন মুছুন",
        "queue_header": "ডাউনলোড কিউ",
        "items_count": "{count}টি আইটেম",
        "status_queued": "অপেক্ষমাণ",
        "status_downloading": "ডাউনলোড ({pct}%)",
        "status_done": "সম্পন্ন",
        "status_paused": "বিরতি",
        "status_cancelled": "বাতিল",
        "status_failed": "ব্যর্থ",
        "pause": "পজ",
        "resume": "রিজিউম",
        "cancel": "বাতিল",
        "retry": "আবার চেষ্টা",
        "remove": "সরান",
        "tg_btn": "টেলিগ্রাম",
        "tg_title": "টেলিগ্রাম সেশন সেটআপ",
        "tg_api_id": "API ID",
        "tg_api_hash": "API Hash",
        "tg_phone": "ফোন নম্বর (+880...)",
        "tg_code": "লগইন কোড (প্রয়োজনে)",
        "save_close": "সেভ ও বন্ধ করুন",
        "warn_empty_url": "অনুগ্রহ করে আগে একটি ডাউনলোড লিংক দিন।",
        "folder_label": "সেভ ফোল্ডার:",
    },
}

THEMES = {
    "dark": {
        "bg": (0.06, 0.07, 0.09, 1),
        "card": (0.11, 0.13, 0.16, 1),
        "card_alt": (0.14, 0.16, 0.20, 1),
        "border": (0.22, 0.25, 0.31, 1),
        "text": (0.95, 0.96, 0.98, 1),
        "subtext": (0.64, 0.68, 0.74, 1),
        "input_bg": (0.16, 0.18, 0.22, 1),
        "primary": (0.10, 0.47, 0.95, 1),
        "success": (0.11, 0.62, 0.38, 1),
        "warning": (0.85, 0.55, 0.10, 1),
        "danger": (0.82, 0.24, 0.24, 1),
    },
    "light": {
        "bg": (0.95, 0.96, 0.98, 1),
        "card": (1.00, 1.00, 1.00, 1),
        "card_alt": (0.92, 0.94, 0.97, 1),
        "border": (0.80, 0.83, 0.88, 1),
        "text": (0.07, 0.09, 0.12, 1),
        "subtext": (0.40, 0.44, 0.50, 1),
        "input_bg": (0.96, 0.97, 0.99, 1),
        "primary": (0.09, 0.47, 0.95, 1),
        "success": (0.09, 0.56, 0.34, 1),
        "warning": (0.80, 0.48, 0.05, 1),
        "danger": (0.78, 0.20, 0.20, 1),
    },
}


class StyledCard(BoxLayout):
    def __init__(self, bg_color=(0.11, 0.13, 0.16, 1), border_color=(0.22, 0.25, 0.31, 1), radius=dp(12), **kwargs):
        super().__init__(**kwargs)
        self._bg_color = bg_color
        self._border_color = border_color
        self._radius = radius
        with self.canvas.before:
            self._c_bg = Color(*self._bg_color)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[self._radius])
            self._c_bd = Color(*self._border_color)
            self._line = Line(rounded_rectangle=(self.x, self.y, self.width, self.height, self._radius), width=1.1)
        self.bind(pos=self._update_canvas, size=self._update_canvas)

    def set_colors(self, bg_color, border_color):
        self._bg_color = bg_color
        self._border_color = border_color
        self._c_bg.rgba = self._bg_color
        self._c_bd.rgba = self._border_color
        self._update_canvas()

    def _update_canvas(self, *args):
        self._rect.pos = self.pos
        self._rect.size = self.size
        self._line.rounded_rectangle = (self.x, self.y, self.width, self.height, self._radius)


class FlatButton(Button):
    def __init__(self, bg_color=(0.10, 0.47, 0.95, 1), text_color=(1, 1, 1, 1), radius=dp(8), **kwargs):
        kwargs.setdefault("background_normal", "")
        kwargs.setdefault("background_down", "")
        kwargs.setdefault("background_color", (0, 0, 0, 0))
        super().__init__(**kwargs)
        self._bg_color = bg_color
        self.color = text_color
        self._radius = radius
        with self.canvas.before:
            self._c_bg = Color(*self._bg_color)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[self._radius])
        self.bind(pos=self._update_canvas, size=self._update_canvas)

    def set_style(self, bg_color, text_color=(1, 1, 1, 1)):
        self._bg_color = bg_color
        self.color = text_color
        self._c_bg.rgba = self._bg_color

    def _update_canvas(self, *args):
        self._rect.pos = self.pos
        self._rect.size = self.size
        self._rect.radius = [self._radius]


def get_default_download_dir() -> str:
    home_downloads = Path.home() / "Downloads" / DOWNLOAD_FOLDER_NAME
    try:
        home_downloads.mkdir(parents=True, exist_ok=True)
        return str(home_downloads)
    except Exception:
        fallback = Path.cwd() / "downloads"
        fallback.mkdir(parents=True, exist_ok=True)
        return str(fallback)


class DownloadItemCard(StyledCard):
    def __init__(self, task: dict, app_ref: "DownloaderApp", **kwargs):
        super().__init__(
            orientation="vertical",
            size_hint_y=None,
            height=dp(122),
            padding=dp(12),
            spacing=dp(6),
            **kwargs,
        )
        self.task = task
        self.app_ref = app_ref

        top_row = BoxLayout(size_hint_y=None, height=dp(24), spacing=dp(8))
        self.url_label = Label(
            text=task["url"],
            halign="left",
            valign="middle",
            shorten=True,
            shorten_from="right",
            bold=True,
            font_size=dp(12.5),
        )
        self.url_label.bind(size=lambda inst, val: setattr(inst, "text_size", val))

        self.status_label = Label(
            text="",
            size_hint_x=None,
            width=dp(145),
            halign="right",
            valign="middle",
            font_size=dp(12),
        )
        self.status_label.bind(size=lambda inst, val: setattr(inst, "text_size", val))

        top_row.add_widget(self.url_label)
        top_row.add_widget(self.status_label)

        self.progress_bar = ProgressBar(max=100, value=task.get("progress", 0), size_hint_y=None, height=dp(8))

        self.detail_label = Label(
            text=task.get("detail", ""),
            halign="left",
            valign="middle",
            shorten=True,
            shorten_from="right",
            size_hint_y=None,
            height=dp(20),
            font_size=dp(11.5),
        )
        self.detail_label.bind(size=lambda inst, val: setattr(inst, "text_size", val))

        btn_row = BoxLayout(size_hint_y=None, height=dp(32), spacing=dp(8))
        self.btn_pause = FlatButton(text="", size_hint_x=1, font_size=dp(12))
        self.btn_cancel = FlatButton(text="", size_hint_x=1, font_size=dp(12))
        self.btn_retry = FlatButton(text="", size_hint_x=1, font_size=dp(12))
        self.btn_remove = FlatButton(text="", size_hint_x=1, font_size=dp(12))

        self.btn_pause.bind(on_release=lambda *_: self.app_ref.toggle_pause(task["id"]))
        self.btn_cancel.bind(on_release=lambda *_: self.app_ref.cancel_task(task["id"]))
        self.btn_retry.bind(on_release=lambda *_: self.app_ref.retry_task(task["id"]))
        self.btn_remove.bind(on_release=lambda *_: self.app_ref.remove_task(task["id"]))

        btn_row.add_widget(self.btn_pause)
        btn_row.add_widget(self.btn_cancel)
        btn_row.add_widget(self.btn_retry)
        btn_row.add_widget(self.btn_remove)

        self.add_widget(top_row)
        self.add_widget(self.progress_bar)
        self.add_widget(self.detail_label)
        self.add_widget(btn_row)
        self.refresh_ui()

    def refresh_ui(self):
        t = self.app_ref.tr
        th = self.app_ref.theme_colors
        status = self.task.get("status", "queued")
        pct = int(self.task.get("progress", 0))

        self.set_colors(th["card_alt"], th["border"])
        self.url_label.color = th["text"]
        self.detail_label.color = th["subtext"]
        self.progress_bar.value = pct

        status_map = {
            "queued": (t("status_queued"), th["subtext"]),
            "downloading": (t("status_downloading", pct=pct), th["primary"]),
            "done": (t("status_done"), th["success"]),
            "paused": (t("status_paused"), th["warning"]),
            "cancelled": (t("status_cancelled"), th["subtext"]),
            "failed": (t("status_failed"), th["danger"]),
        }
        st_text, st_color = status_map.get(status, (status, th["subtext"]))
        self.status_label.text = st_text
        self.status_label.color = st_color
        self.detail_label.text = str(self.task.get("detail", ""))

        self.btn_pause.text = t("resume") if status == "paused" else t("pause")
        self.btn_cancel.text = t("cancel")
        self.btn_retry.text = t("retry")
        self.btn_remove.text = t("remove")

        self.btn_pause.set_style(th["warning"], (1, 1, 1, 1))
        self.btn_cancel.set_style(th["danger"], (1, 1, 1, 1))
        self.btn_retry.set_style(th["primary"], (1, 1, 1, 1))
        self.btn_remove.set_style(th["card"], th["text"])


class DownloaderApp(App):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.lang = "bn"
        self.theme_name = "dark"
        self.max_concurrent = 3
        self.tasks: list[dict] = []
        self.task_cards: dict[str, DownloadItemCard] = {}
        self.executor = ThreadPoolExecutor(max_workers=self.max_concurrent)
        self.ui_queue: queue.Queue = queue.Queue()
        self.download_dir = get_default_download_dir()
        self.tg_config = {"api_id": "", "api_hash": "", "phone": "", "code": ""}

    @property
    def theme_colors(self) -> dict:
        return THEMES.get(self.theme_name, THEMES["dark"])

    def tr(self, key: str, **kwargs) -> str:
        text = TRANSLATIONS.get(self.lang, TRANSLATIONS["en"]).get(key, key)
        return text.format(**kwargs) if kwargs else text

    def build(self):
        if os.name == "nt":
            Window.size = (520, 800)
        self.title = self.tr("app_title")

        self.root_box = StyledCard(
            orientation="vertical",
            padding=dp(14),
            spacing=dp(10),
            radius=dp(0),
        )

        header = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(8))
        title_col = BoxLayout(orientation="vertical", spacing=dp(2))
        self.lbl_title = Label(
            text=self.tr("app_title"),
            bold=True,
            font_size=dp(15),
            halign="left",
            valign="middle",
        )
        self.lbl_title.bind(size=lambda inst, val: setattr(inst, "text_size", val))

        self.lbl_subtitle = Label(
            text=self.tr("subtitle"),
            font_size=dp(11),
            halign="left",
            valign="middle",
        )
        self.lbl_subtitle.bind(size=lambda inst, val: setattr(inst, "text_size", val))

        title_col.add_widget(self.lbl_title)
        title_col.add_widget(self.lbl_subtitle)

        self.btn_lang = FlatButton(text=self.tr("lang_btn"), size_hint_x=None, width=dp(82), font_size=dp(12))
        self.btn_lang.bind(on_release=self.toggle_language)

        self.btn_theme = FlatButton(text="", size_hint_x=None, width=dp(74), font_size=dp(12))
        self.btn_theme.bind(on_release=self.toggle_theme)

        self.btn_tg = FlatButton(text=self.tr("tg_btn"), size_hint_x=None, width=dp(86), font_size=dp(12))
        self.btn_tg.bind(on_release=self.open_telegram_popup)

        header.add_widget(title_col)
        header.add_widget(self.btn_lang)
        header.add_widget(self.btn_theme)
        header.add_widget(self.btn_tg)

        input_card = StyledCard(
            orientation="vertical",
            size_hint_y=None,
            height=dp(228),
            padding=dp(12),
            spacing=dp(9),
        )

        self.url_input = TextInput(
            hint_text=self.tr("url_hint"),
            multiline=False,
            size_hint_y=None,
            height=dp(40),
            padding=[dp(10), dp(10)],
            font_size=dp(12.5),
        )

        dropdown_row = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(6))

        self.lbl_type = Label(
            text=self.tr("type_label"),
            size_hint_x=None,
            width=dp(52),
            font_size=dp(12),
            halign="left",
            valign="middle",
        )
        self.lbl_type.bind(size=lambda inst, val: setattr(inst, "text_size", val))
        self.spinner_type = Spinner(text="", values=[], size_hint_x=1, font_size=dp(11.5), background_normal="")

        self.lbl_mode = Label(
            text=self.tr("mode_label"),
            size_hint_x=None,
            width=dp(50),
            font_size=dp(12),
            halign="left",
            valign="middle",
        )
        self.lbl_mode.bind(size=lambda inst, val: setattr(inst, "text_size", val))
        self.spinner_mode = Spinner(text="", values=[], size_hint_x=1, font_size=dp(11.5), background_normal="")

        self.lbl_conc = Label(
            text=self.tr("conc_label"),
            size_hint_x=None,
            width=dp(64),
            font_size=dp(12),
            halign="left",
            valign="middle",
        )
        self.lbl_conc.bind(size=lambda inst, val: setattr(inst, "text_size", val))
        self.spinner_conc = Spinner(
            text=str(self.max_concurrent),
            values=["1", "2", "3", "4", "5"],
            size_hint_x=None,
            width=dp(54),
            font_size=dp(12),
            background_normal="",
        )
        self.spinner_conc.bind(text=self._on_concurrency_change)

        dropdown_row.add_widget(self.lbl_type)
        dropdown_row.add_widget(self.spinner_type)
        dropdown_row.add_widget(self.lbl_mode)
        dropdown_row.add_widget(self.spinner_mode)
        dropdown_row.add_widget(self.lbl_conc)
        dropdown_row.add_widget(self.spinner_conc)

        checkbox_row = GridLayout(cols=3, size_hint_y=None, height=dp(34), spacing=dp(6))

        self.chk_audio = CheckBox(active=False, size_hint_x=None, width=dp(28))
        self.lbl_audio = Label(text=self.tr("opt_audio"), font_size=dp(11.5), halign="left", valign="middle")
        self.lbl_audio.bind(size=lambda inst, val: setattr(inst, "text_size", val))
        box_audio = BoxLayout(spacing=dp(2))
        box_audio.add_widget(self.chk_audio)
        box_audio.add_widget(self.lbl_audio)

        self.chk_quality = CheckBox(active=True, size_hint_x=None, width=dp(28))
        self.lbl_quality = Label(text=self.tr("opt_high_q"), font_size=dp(11.5), halign="left", valign="middle")
        self.lbl_quality.bind(size=lambda inst, val: setattr(inst, "text_size", val))
        box_quality = BoxLayout(spacing=dp(2))
        box_quality.add_widget(self.chk_quality)
        box_quality.add_widget(self.lbl_quality)

        self.chk_retry = CheckBox(active=True, size_hint_x=None, width=dp(28))
        self.lbl_retry = Label(text=self.tr("opt_auto_retry"), font_size=dp(11.5), halign="left", valign="middle")
        self.lbl_retry.bind(size=lambda inst, val: setattr(inst, "text_size", val))
        box_retry = BoxLayout(spacing=dp(2))
        box_retry.add_widget(self.chk_retry)
        box_retry.add_widget(self.lbl_retry)

        checkbox_row.add_widget(box_audio)
        checkbox_row.add_widget(box_quality)
        checkbox_row.add_widget(box_retry)

        action_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        self.btn_add = FlatButton(text=self.tr("add_btn"), font_size=dp(12.5), bold=True)
        self.btn_add.bind(on_release=self.add_to_queue)

        self.btn_clear_done = FlatButton(
            text=self.tr("clear_done"),
            size_hint_x=None,
            width=dp(135),
            font_size=dp(12),
        )
        self.btn_clear_done.bind(on_release=self.clear_completed)

        action_row.add_widget(self.btn_add)
        action_row.add_widget(self.btn_clear_done)

        self.lbl_folder = Label(
            text=f"{self.tr('folder_label')} {self.download_dir}",
            size_hint_y=None,
            height=dp(20),
            font_size=dp(11),
            shorten=True,
            shorten_from="left",
            halign="left",
            valign="middle",
        )
        self.lbl_folder.bind(size=lambda inst, val: setattr(inst, "text_size", val))

        input_card.add_widget(self.url_input)
        input_card.add_widget(dropdown_row)
        input_card.add_widget(checkbox_row)
        input_card.add_widget(action_row)
        input_card.add_widget(self.lbl_folder)

        queue_header = BoxLayout(size_hint_y=None, height=dp(28))
        self.lbl_queue_title = Label(
            text=self.tr("queue_header"),
            bold=True,
            font_size=dp(13.5),
            halign="left",
            valign="middle",
        )
        self.lbl_queue_title.bind(size=lambda inst, val: setattr(inst, "text_size", val))

        self.lbl_queue_count = Label(
            text=self.tr("items_count", count=0),
            size_hint_x=None,
            width=dp(125),
            font_size=dp(12),
            halign="right",
            valign="middle",
        )
        self.lbl_queue_count.bind(size=lambda inst, val: setattr(inst, "text_size", val))

        queue_header.add_widget(self.lbl_queue_title)
        queue_header.add_widget(self.lbl_queue_count)

        self.scroll = ScrollView(do_scroll_x=False)
        self.queue_list = GridLayout(cols=1, spacing=dp(8), size_hint_y=None, padding=[0, 0, 0, dp(8)])
        self.queue_list.bind(minimum_height=self.queue_list.setter("height"))
        self.scroll.add_widget(self.queue_list)

        self.root_box.add_widget(header)
        self.root_box.add_widget(input_card)
        self.root_box.add_widget(queue_header)
        self.root_box.add_widget(self.scroll)

        self._sync_dropdown_values()
        self.apply_theme_and_language()
        Clock.schedule_interval(self._process_ui_queue, 0.15)
        return self.root_box

    def _on_concurrency_change(self, _spinner, value: str):
        try:
            count = max(1, min(5, int(value)))
        except ValueError:
            count = 3
        if count == self.max_concurrent:
            return
        self.max_concurrent = count
        old_executor = self.executor
        self.executor = ThreadPoolExecutor(max_workers=self.max_concurrent)
        old_executor.shutdown(wait=False)
        for task in self.tasks:
            if task.get("status") == "queued":
                self._start_task(task)

    def _sync_dropdown_values(self):
        type_vals = [
            self.tr("type_auto"),
            self.tr("type_video"),
            self.tr("type_direct"),
            self.tr("type_telegram"),
        ]
        prev_type_idx = (
            self.spinner_type.values.index(self.spinner_type.text)
            if self.spinner_type.text in self.spinner_type.values
            else 0
        )
        self.spinner_type.values = type_vals
        self.spinner_type.text = type_vals[prev_type_idx]

        mode_vals = [self.tr("mode_single"), self.tr("mode_playlist")]
        prev_mode_idx = (
            self.spinner_mode.values.index(self.spinner_mode.text)
            if self.spinner_mode.text in self.spinner_mode.values
            else 0
        )
        self.spinner_mode.values = mode_vals
        self.spinner_mode.text = mode_vals[prev_mode_idx]

    def toggle_language(self, *_):
        self.lang = "bn" if self.lang == "en" else "en"
        self._sync_dropdown_values()
        self.apply_theme_and_language()

    def toggle_theme(self, *_):
        self.theme_name = "light" if self.theme_name == "dark" else "dark"
        self.apply_theme_and_language()

    def apply_theme_and_language(self):
        th = self.theme_colors
        self.title = self.tr("app_title")
        self.root_box.set_colors(th["bg"], th["bg"])

        self.lbl_title.text = self.tr("app_title")
        self.lbl_title.color = th["text"]
        self.lbl_subtitle.text = self.tr("subtitle")
        self.lbl_subtitle.color = th["subtext"]

        self.btn_lang.text = self.tr("lang_btn")
        self.btn_lang.set_style(th["card_alt"], th["text"])

        self.btn_theme.text = self.tr("theme_light") if self.theme_name == "dark" else self.tr("theme_dark")
        self.btn_theme.set_style(th["card_alt"], th["text"])

        self.btn_tg.text = self.tr("tg_btn")
        self.btn_tg.set_style(th["primary"], (1, 1, 1, 1))

        self.url_input.hint_text = self.tr("url_hint")
        self.url_input.background_color = th["input_bg"]
        self.url_input.foreground_color = th["text"]
        self.url_input.cursor_color = th["primary"]

        self.lbl_type.text = self.tr("type_label")
        self.lbl_type.color = th["subtext"]
        self.lbl_mode.text = self.tr("mode_label")
        self.lbl_mode.color = th["subtext"]
        self.lbl_conc.text = self.tr("conc_label")
        self.lbl_conc.color = th["subtext"]

        for sp in (self.spinner_type, self.spinner_mode, self.spinner_conc):
            sp.background_color = th["card_alt"]
            sp.color = th["text"]

        self.lbl_audio.text = self.tr("opt_audio")
        self.lbl_audio.color = th["text"]
        self.lbl_quality.text = self.tr("opt_high_q")
        self.lbl_quality.color = th["text"]
        self.lbl_retry.text = self.tr("opt_auto_retry")
        self.lbl_retry.color = th["text"]

        self.btn_add.text = self.tr("add_btn")
        self.btn_add.set_style(th["success"], (1, 1, 1, 1))

        self.btn_clear_done.text = self.tr("clear_done")
        self.btn_clear_done.set_style(th["card_alt"], th["text"])

        self.lbl_folder.text = f"{self.tr('folder_label')} {self.download_dir}"
        self.lbl_folder.color = th["subtext"]

        self.lbl_queue_title.text = self.tr("queue_header")
        self.lbl_queue_title.color = th["text"]
        self.lbl_queue_count.text = self.tr("items_count", count=len(self.tasks))
        self.lbl_queue_count.color = th["subtext"]

        for card in self.task_cards.values():
            card.refresh_ui()

    def _selected_type_key(self) -> str:
        idx = (
            self.spinner_type.values.index(self.spinner_type.text)
            if self.spinner_type.text in self.spinner_type.values
            else 0
        )
        return ["auto", "video", "direct", "telegram"][idx]

    def add_to_queue(self, *_):
        raw_url = (self.url_input.text or "").strip()
        if not raw_url:
            self.lbl_folder.text = self.tr("warn_empty_url")
            self.lbl_folder.color = self.theme_colors["danger"]
            return

        selected_type = self._selected_type_key()
        try:
            resolved_type = classify_url(raw_url) if selected_type == "auto" else selected_type
        except Exception:
            resolved_type = "video"

        task = {
            "id": str(uuid.uuid4()),
            "url": raw_url,
            "type": resolved_type,
            "playlist": self.spinner_mode.values.index(self.spinner_mode.text) == 1,
            "audio_only": bool(self.chk_audio.active),
            "best_quality": bool(self.chk_quality.active),
            "auto_retry": bool(self.chk_retry.active),
            "status": "queued",
            "progress": 0,
            "detail": f"{str(resolved_type).upper()} • {self.download_dir}",
            "pause_event": threading.Event(),
            "cancel_event": threading.Event(),
            "future": None,
        }
        task["pause_event"].set()

        self.tasks.append(task)
        card = DownloadItemCard(task, self)
        self.task_cards[task["id"]] = card
        self.queue_list.add_widget(card, index=0)
        self.url_input.text = ""
        self.lbl_queue_count.text = self.tr("items_count", count=len(self.tasks))
        self.lbl_folder.text = f"{self.tr('folder_label')} {self.download_dir}"
        self.lbl_folder.color = self.theme_colors["subtext"]

        self._start_task(task)

    def _start_task(self, task: dict):
        task["status"] = "downloading"
        task["cancel_event"].clear()
        task["pause_event"].set()
        self._push_ui_update(task["id"])
        future: Future = self.executor.submit(self._run_download_worker, task)
        task["future"] = future

    def _run_download_worker(self, task: dict):
        max_attempts = 2 if task.get("auto_retry") else 1
        attempt = 0

        while attempt < max_attempts:
            attempt += 1
            if task["cancel_event"].is_set():
                task["status"] = "cancelled"
                task["detail"] = self.tr("status_cancelled")
                self._push_ui_update(task["id"])
                return

            def progress_hook(data):
                task["pause_event"].wait()
                if task["cancel_event"].is_set():
                    raise DownloadCancelled("Cancelled by user")
                if isinstance(data, dict):
                    total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
                    downloaded = data.get("downloaded_bytes") or 0
                    if total and total > 0:
                        task["progress"] = min(100, int((downloaded / total) * 100))
                    msg = data.get("filename") or data.get("status") or ""
                    if msg:
                        task["detail"] = os.path.basename(str(msg))
                    self._push_ui_update(task["id"])

            try:
                out_dir = Path(self.download_dir)
                out_dir.mkdir(parents=True, exist_ok=True)
                url = task["url"]
                kind = task["type"]

                if kind == "telegram":
                    result = download_telegram(url, str(out_dir), self.tg_config, progress_hook)
                elif kind == "direct":
                    result = download_direct(url, str(out_dir), progress_hook)
                else:
                    result = download_media(
                        url,
                        str(out_dir),
                        audio_only=task["audio_only"],
                        playlist=task["playlist"],
                        progress_hook=progress_hook,
                    )

                task["progress"] = 100
                task["status"] = "done"
                task["detail"] = str(result) if isinstance(result, str) and result else str(out_dir)
                self._push_ui_update(task["id"])
                return

            except DownloadCancelled:
                task["status"] = "cancelled"
                task["detail"] = self.tr("status_cancelled")
                self._push_ui_update(task["id"])
                return

            except Exception as exc:
                err_msg = f"{type(exc).__name__}: {exc}"
                if attempt < max_attempts and not task["cancel_event"].is_set():
                    task["detail"] = f"Retry {attempt}/{max_attempts - 1} — {err_msg}"
                    self._push_ui_update(task["id"])
                    continue
                task["status"] = "failed"
                task["detail"] = err_msg
                self._push_ui_update(task["id"])
                return

    def toggle_pause(self, task_id: str):
        task = next((x for x in self.tasks if x["id"] == task_id), None)
        if not task:
            return
        if task["status"] == "downloading":
            task["pause_event"].clear()
            task["status"] = "paused"
        elif task["status"] == "paused":
            task["status"] = "downloading"
            task["pause_event"].set()
        self._push_ui_update(task_id)

    def cancel_task(self, task_id: str):
        task = next((x for x in self.tasks if x["id"] == task_id), None)
        if not task:
            return
        task["cancel_event"].set()
        task["pause_event"].set()
        task["status"] = "cancelled"
        self._push_ui_update(task_id)

    def retry_task(self, task_id: str):
        task = next((x for x in self.tasks if x["id"] == task_id), None)
        if not task:
            return
        task["progress"] = 0
        task["detail"] = ""
        self._start_task(task)

    def remove_task(self, task_id: str):
        self.cancel_task(task_id)
        self.tasks = [x for x in self.tasks if x["id"] != task_id]
        card = self.task_cards.pop(task_id, None)
        if card and card.parent:
            card.parent.remove_widget(card)
        self.lbl_queue_count.text = self.tr("items_count", count=len(self.tasks))

    def clear_completed(self, *_):
        keep = []
        for task in self.tasks:
            if task["status"] in ("done", "cancelled"):
                card = self.task_cards.pop(task["id"], None)
                if card and card.parent:
                    card.parent.remove_widget(card)
            else:
                keep.append(task)
        self.tasks = keep
        self.lbl_queue_count.text = self.tr("items_count", count=len(self.tasks))

    def open_telegram_popup(self, *_):
        th = self.theme_colors
        content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))

        in_id = TextInput(text=self.tg_config.get("api_id", ""), hint_text=self.tr("tg_api_id"), multiline=False)
        in_hash = TextInput(text=self.tg_config.get("api_hash", ""), hint_text=self.tr("tg_api_hash"), multiline=False)
        in_phone = TextInput(text=self.tg_config.get("phone", ""), hint_text=self.tr("tg_phone"), multiline=False)
        in_code = TextInput(text=self.tg_config.get("code", ""), hint_text=self.tr("tg_code"), multiline=False)

        for inp in (in_id, in_hash, in_phone, in_code):
            inp.background_color = th["input_bg"]
            inp.foreground_color = th["text"]
            content.add_widget(inp)

        btn_save = FlatButton(text=self.tr("save_close"), size_hint_y=None, height=dp(38))
        content.add_widget(btn_save)

        popup = Popup(title=self.tr("tg_title"), content=content, size_hint=(0.9, 0.65))

        def _save(*_):
            self.tg_config = {
                "api_id": in_id.text.strip(),
                "api_hash": in_hash.text.strip(),
                "phone": in_phone.text.strip(),
                "code": in_code.text.strip(),
            }
            popup.dismiss()

        btn_save.bind(on_release=_save)
        popup.open()

    def _push_ui_update(self, task_id: str):
        self.ui_queue.put(task_id)

    def _process_ui_queue(self, *_):
        while not self.ui_queue.empty():
            task_id = self.ui_queue.get_nowait()
            card = self.task_cards.get(task_id)
            if card:
                card.refresh_ui()

    def on_stop(self):
        for task in self.tasks:
            task["cancel_event"].set()
            task["pause_event"].set()
        self.executor.shutdown(wait=False)


if __name__ == "__main__":
    DownloaderApp().run()