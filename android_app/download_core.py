from __future__ import annotations

import asyncio
import math
import mimetypes
import os
import re
import threading
import time
from pathlib import Path
from typing import Callable
from urllib.parse import unquote, urlsplit


ProgressCallback = Callable[[int, int, float], None]
AuthCallback = Callable[[str], str]


class DownloadCancelled(Exception):
    pass


def sanitize_filename(filename: str) -> str:
    filename = unquote(filename).strip()
    filename = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", filename)
    filename = filename.rstrip(" .")
    return filename[:180] or "download"


def classify_url(url: str) -> str:
    parsed = urlsplit(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Enter a valid http:// or https:// link.")
    if parsed.hostname and parsed.hostname.lower() in {"t.me", "telegram.me"}:
        return "telegram"
    if parsed.hostname and parsed.hostname.lower().startswith("www."):
        host = parsed.hostname[4:].lower()
    else:
        host = (parsed.hostname or "").lower()
    if any(host == domain or host.endswith("." + domain) for domain in (
        "youtube.com", "youtu.be", "facebook.com", "fb.watch", "tiktok.com",
        "instagram.com", "twitter.com", "x.com", "vimeo.com",
    )):
        return "media"
    return "direct"


def _wait_until_resumed(
    pause_event: threading.Event,
    cancel_event: threading.Event,
    stop_event: threading.Event | None = None,
) -> None:
    while not pause_event.wait(0.2):
        if cancel_event.is_set() or (stop_event and stop_event.is_set()):
            raise DownloadCancelled("Download cancelled.")
    if cancel_event.is_set() or (stop_event and stop_event.is_set()):
        raise DownloadCancelled("Download cancelled.")


def download_direct(
    url: str,
    work_dir: Path,
    cancel_event: threading.Event,
    pause_event: threading.Event,
    progress: ProgressCallback,
    concurrency: int = 4,
) -> list[Path]:
    import requests

    work_dir.mkdir(parents=True, exist_ok=True)
    name = sanitize_filename(Path(urlsplit(url).path).name or "download.bin")
    target = work_dir / name
    partial = work_dir / (name + ".part")
    headers = {"User-Agent": "MTS Universal Downloader/1.0"}

    if target.is_file():
        return [target]

    total = 0
    supports_ranges = False
    try:
        with requests.get(
            url,
            headers={**headers, "Range": "bytes=0-0"},
            timeout=(10, 30),
            allow_redirects=True,
            stream=True,
        ) as response:
            response.raise_for_status()
            content_range = response.headers.get("Content-Range", "")
            match = re.fullmatch(r"bytes 0-0/(\d+)", content_range)
            if response.status_code == 206 and match:
                total = int(match.group(1))
                supports_ranges = total > 0
            else:
                total = int(response.headers.get("Content-Length", "0") or 0)
    except requests.RequestException:
        total = 0

    existing = partial.stat().st_size if partial.exists() else 0
    started_at = time.monotonic()
    initial_downloaded = existing
    if supports_ranges and total >= 4 * 1024 * 1024:
        existing = min(existing, total)
        initial_downloaded = existing
        remaining = total - existing
        worker_count = min(max(1, concurrency), max(1, math.ceil(remaining / (1024 * 1024))))
        segment_size = math.ceil(remaining / worker_count)
        ranges = [
            (start, min(start + segment_size - 1, total - 1))
            for start in range(existing, total, segment_size)
        ]
        progress_lock = threading.Lock()
        file_lock = threading.Lock()
        downloaded = existing
        stop_event = threading.Event()

        with partial.open("r+b" if partial.exists() else "w+b") as output:
            output.truncate(total)

            def fetch_range(byte_range: tuple[int, int]) -> None:
                nonlocal downloaded
                start, end = byte_range
                received = 0
                with requests.get(
                    url,
                    headers={**headers, "Range": f"bytes={start}-{end}"},
                    timeout=(10, 30),
                    allow_redirects=True,
                    stream=True,
                ) as response:
                    response.raise_for_status()
                    expected = f"bytes {start}-{end}/"
                    if response.status_code != 206 or not response.headers.get(
                        "Content-Range", ""
                    ).startswith(expected):
                        raise requests.RequestException(
                            "The server did not honor the requested download range."
                        )
                    for chunk in response.iter_content(chunk_size=512 * 1024):
                        _wait_until_resumed(pause_event, cancel_event, stop_event)
                        if not chunk:
                            continue
                        with file_lock:
                            output.seek(start + received)
                            output.write(chunk)
                        received += len(chunk)
                        with progress_lock:
                            downloaded += len(chunk)
                            elapsed = max(time.monotonic() - started_at, 0.001)
                            speed = (downloaded - initial_downloaded) / elapsed
                            progress(downloaded, total, speed)
                if received != end - start + 1:
                    raise requests.RequestException("The server returned an incomplete range.")

            try:
                from concurrent.futures import ThreadPoolExecutor, as_completed

                with ThreadPoolExecutor(max_workers=worker_count) as executor:
                    futures = [executor.submit(fetch_range, byte_range) for byte_range in ranges]
                    try:
                        for future in as_completed(futures):
                            future.result()
                    except Exception:
                        stop_event.set()
                        for future in futures:
                            future.cancel()
                        raise
            except Exception:
                output.truncate(existing)
                raise
        if partial.stat().st_size != total:
            raise IOError("The downloaded file size does not match the server response.")
    else:
        headers_for_request = dict(headers)
        if existing:
            headers_for_request["Range"] = f"bytes={existing}-"
        with requests.get(
            url,
            headers=headers_for_request,
            timeout=(10, 30),
            allow_redirects=True,
            stream=True,
        ) as response:
            if existing and response.status_code == 206:
                content_range = response.headers.get("Content-Range", "")
                if not content_range.startswith(f"bytes {existing}-"):
                    raise requests.RequestException("The server returned an unexpected resume range.")
                mode = "ab"
            else:
                existing = 0
                initial_downloaded = 0
                mode = "wb"
            response.raise_for_status()
            response_total = int(response.headers.get("Content-Length", "0") or 0)
            total = response_total + existing if response_total else total
            downloaded = existing
            with partial.open(mode) as output:
                for chunk in response.iter_content(chunk_size=512 * 1024):
                    _wait_until_resumed(pause_event, cancel_event)
                    if not chunk:
                        continue
                    output.write(chunk)
                    downloaded += len(chunk)
                    elapsed = max(time.monotonic() - started_at, 0.001)
                    speed = (downloaded - initial_downloaded) / elapsed
                    progress(downloaded, total, speed)

    if cancel_event.is_set():
        raise DownloadCancelled("Download cancelled.")
    partial.replace(target)
    return [target]


def download_media(
    url: str,
    work_dir: Path,
    mode: str,
    playlist: bool,
    cancel_event: threading.Event,
    pause_event: threading.Event,
    progress: ProgressCallback,
) -> list[Path]:
    import yt_dlp

    work_dir.mkdir(parents=True, exist_ok=True)

    def progress_hook(data: dict) -> None:
        if cancel_event.is_set():
            raise DownloadCancelled("Download cancelled.")
        _wait_until_resumed(pause_event, cancel_event)
        if data.get("status") == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            downloaded = data.get("downloaded_bytes") or 0
            progress(downloaded, total, data.get("speed") or 0)

    options = {
        "outtmpl": str(work_dir / "%(title).180B-%(id)s.%(ext)s"),
        "noplaylist": not playlist,
        "continuedl": True,
        "part": True,
        "concurrent_fragment_downloads": 4,
        "progress_hooks": [progress_hook],
        "quiet": True,
        "no_warnings": True,
        "format": "bestaudio/best" if mode == "audio" else "best[ext=mp4]/best",
    }

    try:
        with yt_dlp.YoutubeDL(options) as downloader:
            downloader.download([url])
    except Exception as exc:
        if cancel_event.is_set():
            raise DownloadCancelled("Download cancelled.") from exc
        raise

    completed = sorted(
        path for path in work_dir.iterdir()
        if path.is_file() and not path.name.endswith((".part", ".ytdl", ".tmp"))
    )
    if not completed:
        raise IOError("The media downloader finished without producing a file.")
    return completed


def parse_telegram_message(url: str) -> tuple[str | int, int]:
    parts = [part for part in urlsplit(url).path.split("/") if part]
    if parts and parts[0] == "s":
        parts.pop(0)
    if len(parts) == 3 and parts[0] == "c":
        channel, message = parts[1], parts[2]
        peer: str | int = int("-100" + channel)
    elif len(parts) >= 2:
        peer = parts[-2]
        message = parts[-1]
        if peer.isdigit():
            peer = int(peer)
    else:
        raise ValueError("Use a Telegram post link such as https://t.me/channel/123.")
    if not message.isdigit():
        raise ValueError("The Telegram link does not contain a valid message ID.")
    return peer, int(message)


def download_telegram(
    url: str,
    work_dir: Path,
    session_path: Path,
    api_id: int,
    api_hash: str,
    phone: str,
    cancel_event: threading.Event,
    pause_event: threading.Event,
    progress: ProgressCallback,
    request_auth: AuthCallback,
) -> list[Path]:
    from telethon import TelegramClient

    peer, message_id = parse_telegram_message(url)
    work_dir.mkdir(parents=True, exist_ok=True)

    async def run() -> list[Path]:
        client = TelegramClient(str(session_path), api_id, api_hash)
        try:
            await client.start(
                phone=phone,
                code_callback=lambda: request_auth("Enter the Telegram login code"),
                password=lambda: request_auth("Enter your Telegram 2-step password"),
            )
            if cancel_event.is_set():
                raise DownloadCancelled("Download cancelled.")
            message = await client.get_messages(peer, ids=message_id)
            if not message or not message.media:
                raise ValueError("No downloadable media was found in that Telegram post.")
            name = message.file.name if message.file and message.file.name else ""
            if not name:
                extension = mimetypes.guess_extension(
                    message.file.mime_type if message.file else ""
                ) or ".bin"
                name = f"Telegram_{message_id}{extension}"
            target = work_dir / sanitize_filename(name)

            def on_progress(downloaded: int, total: int) -> None:
                nonlocal last_progress_at, last_progress_bytes
                if cancel_event.is_set():
                    raise DownloadCancelled("Download cancelled.")
                _wait_until_resumed(pause_event, cancel_event)
                now = time.monotonic()
                elapsed = max(now - last_progress_at, 0.001)
                speed = max(0, downloaded - last_progress_bytes) / elapsed
                last_progress_at = now
                last_progress_bytes = downloaded
                progress(downloaded, total, speed)

            last_progress_at = time.monotonic()
            last_progress_bytes = 0
            result = await client.download_media(
                message, file=str(target), progress_callback=on_progress
            )
            if not result:
                raise IOError("Telegram did not return a downloaded file.")
            return [Path(result)]
        finally:
            if client.is_connected():
                await client.disconnect()

    return asyncio.run(run())

