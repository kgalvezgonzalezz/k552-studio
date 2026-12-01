# PyInstaller: genera dist\K552Studio\K552Studio.exe (carpeta, sin consola).
# Uso: pyinstaller installer\K552Studio.spec --distpath dist --workpath build
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    datas=[
        (os.path.join(ROOT, "web"), "web"),
        (os.path.join(ROOT, "k552", "factory_keymap.bin"), "k552"),
    ],
    excludes=["tkinter", "unittest", "pydoc", "lib2to3", "test"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="K552Studio",
    icon=os.path.join(ROOT, "web", "icon.ico"),
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="K552Studio", upx=False)
