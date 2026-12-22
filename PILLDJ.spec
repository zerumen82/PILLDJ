# -*- mode: python ; coding: utf-8 -*-
import json
from pathlib import Path
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
)

root = Path(SPECPATH)
identity = json.loads((root / 'branding.json').read_text(encoding='utf-8'))
resources = [(str(root / 'config.json'), '.'), (str(root / 'branding.json'), '.')]
resources += [(str(path), 'controllers/mappings') for path in (root / 'controllers/mappings').glob('*.json')]
resources += [(str(path), 'themes') for path in (root / 'themes').glob('*.qss')]
resources += [(str(path), 'themes/assets') for path in (root / 'themes/assets').iterdir() if path.suffix.lower() in ('.png', '.svg', '.ico')]
resources += [(str(root / 'utils/stems_worker.py'), 'utils')]
windows_identity = VSVersionInfo(
    ffi=FixedFileInfo(filevers=tuple(identity['binary_version']), prodvers=tuple(identity['binary_version'])),
    kids=[
        StringFileInfo([StringTable('040904B0', [
            StringStruct('ProductName', identity['name']),
            StringStruct('FileVersion', '.'.join(map(str, identity['binary_version']))),
            StringStruct('ProductVersion', '.'.join(map(str, identity['binary_version']))),
            StringStruct('FileDescription', identity['name']),
            StringStruct('InternalName', identity['name']),
            StringStruct('OriginalFilename', identity['name'] + '.exe'),
        ])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])]),
    ],
)

a = Analysis(
    [str(root / 'main.py')],
    pathex=[str(root)],
    binaries=[],
    datas=resources,
    hiddenimports=['mido.backends.rtmidi', 'rtmidi'],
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
    name=identity['name'],
    icon=str(root / identity['icon_ico']),
    version=windows_identity,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
