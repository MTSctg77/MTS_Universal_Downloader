import hashlib
import os
import re
import subprocess
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit
from typing import Any, cast

import requests

VERSION_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")
SHA256_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")
CHUNK_SIZE = 1024 * 1024


@dataclass(frozen=True)
class UpdateRelease:
    version: str
    installer_url: str
    sha256: str


def _validate_download_url(url: str) -> None:
    parsed = urlsplit(url)
    if parsed.username or parsed.password:
        raise ValueError("Update URLs must not contain credentials.")
    if parsed.scheme == "https" and parsed.netloc:
        return
    if (
        parsed.scheme == "http"
        and parsed.hostname in ("localhost", "127.0.0.1", "::1")
        and parsed.port
    ):
        return
    raise ValueError("Update manifest and installer URLs must use HTTPS.")


def _parse_version(version: object) -> tuple[int, ...]:
    if not isinstance(version, str) or not VERSION_PATTERN.fullmatch(version):
        raise ValueError("Update version must use major.minor.patch format.")
    major, minor, patch = version.split(".")
    return int(major), int(minor), int(patch)


def _get_update_response(url: str, timeout, stream=False):
    initial = urlsplit(url)
    allow_local_http = (
        initial.scheme == "http"
        and initial.hostname in ("localhost", "127.0.0.1", "::1")
    )
    for _ in range(6):
        _validate_download_url(url)
        if not allow_local_http and urlsplit(url).scheme != "https":
            raise ValueError("Update redirects must remain on HTTPS.")
        response = requests.get(
            url,
            timeout=timeout,
            allow_redirects=False,
            stream=stream,
        )
        if response.status_code not in (301, 302, 303, 307, 308):
            return response
        location = response.headers.get("Location")
        response.close()
        if not location:
            raise ValueError("Update redirect did not include a destination.")
        url = urljoin(url, location)
    raise ValueError("Update request exceeded the redirect limit.")


def check_for_update(
    manifest_url: str, current_version: str
) -> UpdateRelease | None:
    if not manifest_url:
        return None
    _validate_download_url(manifest_url)
    response = _get_update_response(manifest_url, timeout=(5, 15))
    if not response.ok:
        response.raise_for_status()
    try:
        response_body: Any = response.json()
    except ValueError as error:
        raise ValueError("Update manifest is not valid JSON.") from error
    if not isinstance(response_body, dict):
        raise ValueError("Update manifest must be a JSON object.")
    manifest = cast(dict[str, object], response_body)

    latest = manifest.get("version")
    if not isinstance(latest, str):
        raise ValueError("Update manifest is missing a valid version.")
    if _parse_version(latest) <= _parse_version(current_version):
        return None

    installer_url = manifest.get("installer_url")
    checksum = manifest.get("sha256")
    if not isinstance(installer_url, str):
        raise ValueError("Update manifest is missing installer_url.")
    _validate_download_url(installer_url)
    if not isinstance(checksum, str) or not SHA256_PATTERN.fullmatch(checksum):
        raise ValueError("Update manifest must contain a valid SHA-256 checksum.")
    return UpdateRelease(latest, installer_url, checksum.lower())


def download_verified_installer(release: UpdateRelease) -> str:
    _validate_download_url(release.installer_url)
    path = None
    verified = False
    try:
        with tempfile.NamedTemporaryFile(
            prefix="mts-downloader-update-", suffix=".exe", delete=False
        ) as installer:
            path = installer.name
            digest = hashlib.sha256()
            response = _get_update_response(
                release.installer_url,
                timeout=(5, 60),
                stream=True,
            )
            with response:
                if not response.ok:
                    response.raise_for_status()
                chunks: Iterator[bytes] = response.iter_content(chunk_size=CHUNK_SIZE)
                for chunk in chunks:
                    if chunk:
                        installer.write(chunk)
                        digest.update(chunk)
        if digest.hexdigest() != release.sha256:
            raise ValueError("Downloaded installer SHA-256 does not match the manifest.")
        verified = True
        return path
    finally:
        if not verified and path and os.path.exists(path):
            os.remove(path)


def launch_installer(installer_path: str) -> subprocess.Popen[bytes]:
    if os.name != "nt":
        raise OSError("Automatic installer updates are supported on Windows only.")
    return subprocess.Popen(
        [
            installer_path,
            "/VERYSILENT",
            "/SUPPRESSMSGBOXES",
            "/NORESTART",
            "/CLOSEAPPLICATIONS",
        ],
        close_fds=True,
    )
