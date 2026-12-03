# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec file for DragonMIDI - macOS .app bundle.

Icon: assets/dragonmidi.icns (generated from assets/dragonmidi.png by the CI
      workflow; not committed - create locally with the iconutil steps in
      .github/workflows/build-mac.yml if building manually).

No Info.plist usage-description keys are needed for the keystroke output path
(macOS Accessibility access is a TCC prompt tied to the app appearing in
System Settings > Privacy & Security > Accessibility, not an Info.plist key).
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
        (os.path.join(REPO_ROOT, 'assets/dragonmidi.png'), '.'),
        (os.path.join(REPO_ROOT, 'assets/dragonmidi.icns'), '.'),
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
        'pynput.keyboard._darwin',
        'pynput.mouse._darwin',
    ],
    collect_all=['PySide6', 'websockets'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='DragonMIDI',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    argv_emulation=False,
    target_arch=None,
    # CI sets MACOS_SIGNING_IDENTITY (Developer ID Application); PyInstaller then
    # signs every collected binary and the bundle with hardened runtime +
    # timestamp. Unset (local builds) = ad-hoc signing, as before.
    codesign_identity=os.environ.get('MACOS_SIGNING_IDENTITY') or None,
    entitlements_file=os.path.join(REPO_ROOT, 'assets/entitlements.plist'),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='DragonMIDI',
)

app = BUNDLE(
    coll,
    name='DragonMIDI.app',
    icon=os.path.join(REPO_ROOT, 'assets/dragonmidi.icns'),
    bundle_identifier='com.frontierstageworks.dragonmidi',
    info_plist={
        'NSHighResolutionCapable': True,
        'CFBundleShortVersionString': '0.1.0',
        'LSMinimumSystemVersion': '12.0',
    },
)
