[app]
title = MTS Universal Downloader
package.name = mtsuniversaldownloader
package.domain = com.mts
source.dir = .
source.include_exts = py,json,xml
source.exclude_dirs = tests, __pycache__
version = 1.0.0
orientation = portrait,landscape
fullscreen = 0
android.permissions = INTERNET
android.api = 35
android.minapi = 29
android.ndk = 28c
android.skip_update = True
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.allow_backup = False
android.extra_manifest_xml = manifest_features.xml
android.manifest.intent_filters = leanback_intent_filters.xml
p4a.bootstrap = sdl2
p4a.branch = develop
requirements = python3,kivy==2.3.1,requests,yt-dlp,Telethon,pyaes==1.6.1

[buildozer]
log_level = 2
warn_on_root = 0
