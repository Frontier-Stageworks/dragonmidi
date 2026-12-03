# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec file for DragonMIDI - Windows.
"""

import os

block_cipher = None
# SPECPATH is injected by PyInstaller as this spec file's own directory.
# Explicit, since dragonmidi is an editable install and PyInstaller's static
# analysis does not reliably follow the editable-install redirect on its own -
# without this, the build succeeds but the frozen app fails at runtime with
# "No module named 'dragonmidi'".
REPO_ROOT = os.path.join(SPECPATH, "..")
# frontier_control_core (docs/high-level-design.md's Frontier Control Core
# integration) is the same kind of editable sibling-repo install, for the
# same reason - needed only for a local/dev build against the editable
# path; a CI/release build pins a tagged VCS install instead
# (docs/repository-structure.md's own distribution-mechanism split in
# ~/github/control-core), which PyInstaller's static analysis finds in
# site-packages normally, with no pathex entry needed.
CONTROL_CORE_SRC = os.path.join(SPECPATH, "..", "..", "control-core", "src")

a = Analysis(
    ['pyinstaller_entry.py'],
    pathex=[REPO_ROOT, CONTROL_CORE_SRC],
    binaries=[],
    datas=[
        (os.path.join(REPO_ROOT, 'assets/dragonmidi.ico'), '.'),
        (os.path.join(REPO_ROOT, 'assets/dragonmidi.png'), '.'),
        # Phase 4 (Controller Identity & Catalog): the bundled Controller
        # Profile YAML catalog now lives in frontier_control_core itself
        # (CTLID-CAT-001), not dragonmidi/controllers (deleted) - bundled
        # as non-code package data, which PyInstaller's static analysis
        # does not pick up on its own and must be listed explicitly, same
        # as dragonmidi's own assets above.
        (os.path.join(CONTROL_CORE_SRC, 'frontier_control_core', 'controllers'), 'frontier_control_core/controllers'),
    ],
    hiddenimports=[
        'mido.backends.rtmidi',
        'pynput.keyboard._win32',
        'pynput.mouse._win32',
    ],
    collect_all=['PySide6', 'websockets'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='DragonMIDI',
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
    icon=os.path.join(REPO_ROOT, 'assets/dragonmidi.ico'),
)
