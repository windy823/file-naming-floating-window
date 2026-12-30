# -*- mode: python ; coding: utf-8 -*-
# 精简版 · 目录版（onedir）：启动不向临时目录解压，实测比单文件快 5~7 倍。
import os

HERE = os.path.abspath(SPECPATH)
ICON = os.path.join(HERE, 'icon.ico')

a = Analysis(
    ['文件命名悬浮窗_精简.pyw'],
    pathex=[],
    binaries=[],
    datas=[(ICON, ".")],
    hiddenimports=['PIL', 'PIL.Image', 'PIL.ImageOps', 'PIL.ImageSequence',
                   'PIL.ImageTk'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['torch', 'torchvision', 'torchaudio', 'cv2', 'scipy', 'onnxruntime',
              'pandas', 'matplotlib', 'sklearn', 'skimage', 'numpy',
              'pymupdf', 'fitz',
              'unittest', 'doctest', 'pydoc', 'pydoc_data', 'test', 'lib2to3',
              'email', 'http', 'xml', 'xmlrpc', 'sqlite3', 'asyncio',
              'multiprocessing', 'concurrent', 'distutils', 'setuptools',
              'pkg_resources', 'wsgiref', 'ftplib', 'imaplib', 'smtplib',
              'poplib', 'nntplib', 'telnetlib', 'curses', 'turtle', 'turtledemo',
              'tkinter.test', 'idlelib', 'ensurepip', 'venv',
              'PIL.ImageQt', 'PIL.ImageShow', 'PIL.PdfParser'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='文件命名悬浮窗_精简',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='文件命名悬浮窗_精简_快速版',
)
