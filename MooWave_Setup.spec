# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['d:/BOTWAVEVY/installer.py'],
    pathex=[],
    binaries=[],
    datas=[('d:/BOTWAVEVY/dist/MooWave.exe', '.'), ('d:/BOTWAVEVY/assets/moowave.ico', 'assets'), ('d:/BOTWAVEVY/assets/moowave_96.png', 'assets')],
    hiddenimports=[],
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
    name='MooWave_Setup',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['d:/BOTWAVEVY/assets/moowave.ico'],
)
