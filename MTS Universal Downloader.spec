# -*- mode: python ; coding: utf-8 -*-

import os

import imageio_ffmpeg
from PyInstaller.utils.hooks import collect_all, collect_submodules

project_dir = SPECPATH
datas = []
binaries = [
    (imageio_ffmpeg.get_ffmpeg_exe(), os.path.join("imageio_ffmpeg", "binaries"))
]
hiddenimports = collect_submodules("imageio_ffmpeg")

for package in ("requests", "yt_dlp", "telethon"):
    package_datas, package_binaries, package_hiddenimports = collect_all(package)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hiddenimports

a = Analysis(
    [os.path.join(project_dir, "main_V3.0.py")],
    pathex=[project_dir],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="MTS Universal Downloader",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
