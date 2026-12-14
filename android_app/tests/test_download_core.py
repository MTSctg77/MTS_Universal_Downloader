import tempfile
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from download_core import (
    classify_url,
    download_direct,
    parse_telegram_message,
    sanitize_filename,
)


PAYLOAD = bytes(range(256)) * 20_000


class RangeHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        byte_range = self.headers.get("Range")
        if byte_range:
            start_text, end_text = byte_range.removeprefix("bytes=").split("-", 1)
            start = int(start_text)
            end = min(int(end_text), len(PAYLOAD) - 1) if end_text else len(PAYLOAD) - 1
            body = PAYLOAD[start : end + 1]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(PAYLOAD)}")
        else:
            body = PAYLOAD
            self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format, *_args):
        pass


class DownloadCoreTests(unittest.TestCase):
    def test_classifies_supported_link_types_and_rejects_invalid_urls(self):
        self.assertEqual(classify_url("https://youtu.be/example"), "media")
        self.assertEqual(classify_url("https://t.me/channel/12"), "telegram")
        self.assertEqual(classify_url("https://files.example.test/video.mp4"), "direct")
        with self.assertRaises(ValueError):
            classify_url("not a URL")

    def test_parses_public_and_private_telegram_post_links(self):
        self.assertEqual(parse_telegram_message("https://t.me/channel/12"), ("channel", 12))
        self.assertEqual(parse_telegram_message("https://t.me/c/12345/678?single"), (-10012345, 678))

    def test_sanitizes_download_names(self):
        self.assertEqual(sanitize_filename("  ../bad:name?.mp4  "), ".._bad_name_.mp4")
        self.assertEqual(sanitize_filename(""), "download")

    def test_parallel_range_download_resumes_partial_file(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), RangeHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as temporary:
                work_dir = Path(temporary)
                partial = work_dir / "media.bin.part"
                partial.write_bytes(PAYLOAD[:123_456])
                progress = []
                pause_event = threading.Event()
                pause_event.set()
                result = download_direct(
                    f"http://127.0.0.1:{server.server_port}/media.bin",
                    work_dir,
                    threading.Event(),
                    pause_event,
                    lambda current, total, speed: progress.append((current, total, speed)),
                )
                self.assertEqual(result[0].read_bytes(), PAYLOAD)
                self.assertTrue(progress)
                self.assertTrue(all(total == len(PAYLOAD) for _, total, _ in progress))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
