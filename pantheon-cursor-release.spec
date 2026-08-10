from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules


package_root = Path(SPECPATH).resolve()
backend_src = package_root / "backend" / "src"

a = Analysis(
    [str(package_root / "release_launcher.py")],
    pathex=[str(backend_src)],
    binaries=[],
    datas=collect_data_files("certifi"),
    hiddenimports=collect_submodules("uvicorn"),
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
    name="pantheon-cursor-release",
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
