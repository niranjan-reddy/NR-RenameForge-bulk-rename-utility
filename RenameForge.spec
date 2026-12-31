# PyInstaller onedir build; legal documents are stored together as package data.
from pathlib import Path

root = Path(SPECPATH).resolve()
datas = [
    (str(root / "EULA.md"), "renameforge/legal"),
    (str(root / "LICENSE"), "renameforge/legal"),
    (str(root / "src/renameforge/desktop/styles.qss"), "renameforge/desktop"),
]

a = Analysis(
    [str(root / "src/renameforge/main.py")],
    pathex=[str(root / "src")],
    binaries=[],
    datas=datas,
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
    [],
    exclude_binaries=True,
    name="RenameForge",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="RenameForge",
)