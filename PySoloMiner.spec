# PyInstaller spec (Windows, single-file exe).   Build:  pyinstaller --noconfirm PySoloMiner.spec

a = Analysis(
    ["main.py"],
    datas=[("pysolominer.py", "."), ("assets", "assets")],
    # modules used by pysolominer.py, which is exec'd at runtime and so not auto-detected
    hiddenimports=["argparse", "hashlib", "json", "re", "select", "socket", "struct",
                   "collections", "datetime"],
    excludes=["tkinter"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="PySoloMiner",
          console=False, icon="assets/icon.ico")
