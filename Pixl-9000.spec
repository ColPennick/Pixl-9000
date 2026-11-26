# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

# Cogs are loaded by string name via load_extension, so PyInstaller cannot detect them.
a = Analysis(
    ['src/pixl9000/__main__.py'],
    pathex=['src'],
    binaries=[],
    datas=[(name, '.') for name in ('system_prompt.txt', 'offline_replies.txt', 'empty_prompt_replies.txt', 'bot_guide.txt')],
    hiddenimports=collect_submodules('pixl9000'),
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
    name='Pixl-9000',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
