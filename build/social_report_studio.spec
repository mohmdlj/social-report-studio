# -*- mode: python ; coding: utf-8 -*-
# PyInstaller --onedir spec for Social Report Studio (Windows)
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

datas = [
    ("../frontend", "frontend"),
]
datas += collect_data_files("tzdata")
datas += collect_data_files("arabic_reshaper")
datas += collect_data_files("docx")
datas += collect_data_files("pptx")
datas += collect_data_files("playwright")

hiddenimports = (
    collect_submodules("uvicorn")
    + collect_submodules("fastapi")
    + collect_submodules("starlette")
    + collect_submodules("webview")
    + [
        "clr_loader",
        "pythonnet",
        "lxml._elementpath",
        "bs4",
        "openpyxl",
        "xlsxwriter",
        "matplotlib.backends.backend_agg",
        "arabic_reshaper",
        "bidi.algorithm",
        "playwright.sync_api",
    ]
)

a = Analysis(
    ["../app_main.py"],
    pathex=[".."],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "IPython", "jupyter"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SocialReportStudio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    icon="../frontend/assets/icon.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="SocialReportStudio",
)
