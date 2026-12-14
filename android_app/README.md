# MTS Universal Downloader for Android

This is a separate Android app; the existing PyQt5 desktop program cannot run
on Android. It provides a touch-friendly download queue, video/audio selection,
playlist downloads, direct HTTP(S) downloads, and Telegram post downloads. It
targets Android 10+ on ARM64 and ARMv7 devices, with D-pad navigation for TV
remotes and a Leanback launcher entry.

## Build

Build from this directory on Ubuntu or WSL Ubuntu with Java 17 and the standard
Buildozer prerequisites installed. Install Buildozer for the current user, not
inside a virtual environment; python-for-android uses pip's `--user` option:

```sh
python3 -m pip install --user --break-system-packages buildozer
export PATH="$HOME/.local/bin:$PATH"
PIP_BREAK_SYSTEM_PACKAGES=1 bash build_android.sh
```

The APK is written under `bin/`. Install a debug APK with
`adb install -r bin/*.apk`, or copy it to an Android device and allow
installation from that source. Buildozer downloads the Android SDK/NDK the
first time and may take a while. If WSL needs an HTTP proxy, export `http_proxy`
and `https_proxy` before running the build script.

## Android behavior

Completed files are exported through Android's Downloads MediaStore to
`Download/MTS Universal Downloader`; the app stores queue data and the Telegram
session in its private app data. Telegram requires the user's own API ID, API
hash, and phone number, entered in Telegram setup. Credentials and session data
are not bundled in the APK.

The queue is saved locally. If Android stops the app, queued tasks reappear on
the next launch; direct and yt-dlp downloads continue from partial files when
the source supports resuming. Keep the app open during long downloads for the
most reliable operation.

The Android build intentionally does not bundle a desktop FFmpeg executable.
Video downloads therefore select a single progressive stream where possible
instead of merging separate audio/video streams. Audio downloads keep the
source audio codec/container rather than transcoding. Availability and
resolution depend on the source service.
