# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller build specification for SortSense.
Packages SortSense as a standalone one-folder desktop application for Windows and Linux.
Excludes extraneous global packages (torch, pandas, scipy, etc.) to keep build fast and lean.
"""

import importlib.util
import re
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

# Additional project assets
extra_datas = [
    ('assets', 'assets'),
    ('app/web', 'app/web'),
    ('LICENSE', '.'),
    ('THIRD_PARTY_NOTICES.md', '.'),
    ('README.md', '.'),
    ('PRIVACY.md', '.'),
] + collect_data_files('pypdfium2_raw') + collect_data_files('pypdfium2')

# Hidden imports to ensure dynamic modules are discovered
hidden_imports = (
    collect_submodules('watchdog')
    + collect_submodules('app.intent')
    + [
        'pypdf',
        'pypdfium2',
        'tesserocr',
        'PIL',
        'pydantic',
        'pydantic_core',
        'watchdog.observers.read_directory_changes',
        # loaded by name
        'uvicorn.loops.asyncio',
        'uvicorn.protocols.http.h11_impl',
        'uvicorn.lifespan.off',
        'python_multipart',
        'webview.platforms.winforms' if sys.platform == 'win32' else 'webview.platforms.qt',
    ]
)

# Optional AI client: bundled only when it was installed (pip install -r requirements-ai.txt)
if importlib.util.find_spec('ollama') is not None:
    hidden_imports += collect_submodules('ollama') + ['httpx', 'httpcore']

# Exclude unnecessary dev/server/ML dependencies from global environment
excludes = [
    'pytest',
    '_pytest',
    'unittest',
    'tkinter',
    'PyQt5',
    'PyQt6',
    'PySide2',
    'webview.platforms.android',
    'webview.platforms.cef',
    'webview.platforms.cocoa',
    'webview.platforms.gtk',
    'torch',
    'torchvision',
    'torchaudio',
    'scipy',
    'pandas',
    'matplotlib',
    'IPython',
    'ipykernel',
    'jupyter',
    'notebook',
    'sklearn',
    'cv2',
    'tensorboard',
    'lxml',
    'numpy',
]

a = Analysis(
    ['sortsense.py'],
    pathex=['.'],
    binaries=[],
    datas=extra_datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# Qt brings its whole toolkit; the web view needs only a part of it
UNUSED_QT = re.compile(
    r'PySide6/Qt/(qml/|translations/(?!qtwebengine_locales/en-US)|resources/qtwebengine_devtools'
    r'|lib/libQt6(3D|Quick3D|QuickControls2|QuickDialogs2|Labs|Graphs|Charts|DataVis|VirtualKeyboard|ShaderTools)'
    r'|plugins/(platforminputcontexts/libqtvirtualkeyboard|virtualkeyboard|qmltooling|renderers|sceneparsers|geometryloaders))')
a.binaries = [f for f in a.binaries if not UNUSED_QT.match(f[0].replace('\\', '/'))]
if sys.platform == 'linux':
    # The C++ library of an older Ubuntu breaks the graphics driver of a newer one, so the system's own is used
    a.binaries = [f for f in a.binaries if not re.match(r'(libstdc\+\+|libgcc_s)\.so', f[0])]
a.datas = [f for f in a.datas if not UNUSED_QT.match(f[0].replace('\\', '/'))]
# Looks that are still being tried out on localhost
a.datas = [f for f in a.datas if not f[0].replace('\\', '/').startswith(('app/web/next/', 'app/web/mix/'))]

pyz = PYZ(
    a.pure,
    a.zipped_data,
    cipher=block_cipher,
)

version_info = None
if sys.platform == 'win32':  # shown under Properties > Details
    from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                     VarFileInfo, VarStruct, VSVersionInfo)
    version = re.search(r'"([\d.]+)"', Path('app/__init__.py').read_text(encoding='utf-8')).group(1)
    numbers = (*map(int, version.split('.')), 0)
    version_info = VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[StringFileInfo([StringTable('040904B0', [
            StringStruct('CompanyName', 'SortSense Team'),
            StringStruct('FileDescription', 'SortSense'),
            StringStruct('FileVersion', version),
            StringStruct('InternalName', 'SortSense'),
            StringStruct('LegalCopyright', 'MIT License'),
            StringStruct('OriginalFilename', 'SortSense.exe'),
            StringStruct('ProductName', 'SortSense'),
            StringStruct('ProductVersion', version)])]),
            VarFileInfo([VarStruct('Translation', [0x0409, 1200])])])

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='SortSense',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,  # Windowed GUI application (no black terminal popup)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='assets/icon.ico',
    version=version_info,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='SortSense',
)
