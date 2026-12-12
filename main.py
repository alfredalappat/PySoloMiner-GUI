"""PySoloMiner entry point.

Normal start     -> opens the GUI.
`--engine ...`   -> runs the unmodified pysolominer.py CLI with the given arguments. The GUI
                    launches itself in this mode as its background mining process, which also
                    works inside a packaged app where no separate Python interpreter exists.
"""
import os
import sys
from pathlib import Path

BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
HOME = Path.home() / ".pysolominer"


def run_engine(argv):
    HOME.mkdir(parents=True, exist_ok=True)
    for name, fd in (("stdout", 1), ("stderr", 2)):        # windowed apps have no stdout/stderr
        try:
            setattr(sys, name, open(fd, "w", buffering=1, encoding="utf-8",
                                    errors="replace", closefd=False))
        except OSError:
            setattr(sys, name, open(os.devnull, "w"))
    if os.name == "nt":      # the engine runs os.system("") on Windows, which flashes a console
        _system = os.system
        os.system = lambda cmd: 0 if not cmd else _system(cmd)
    src = BASE / "pysolominer.py"
    # Pretend the script lives in ~/.pysolominer so log.txt is written there, not inside the app.
    fake = str(HOME / "pysolominer.py")
    sys.argv = [fake] + argv
    exec(compile(src.read_text(encoding="utf-8"), str(src), "exec"),
         {"__name__": "__main__", "__file__": fake})


def run_gui():
    from PySide6.QtCore import QLockFile
    from PySide6.QtWidgets import QApplication, QMessageBox

    from gui import APP_NAME, CONFIG_DIR, Window, QSS, app_icon

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyleSheet(QSS)
    app.setWindowIcon(app_icon())

    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(CONFIG_DIR / "app.lock"))      # one GUI (and so one miner) at a time
    if not lock.tryLock(200):
        QMessageBox.information(None, APP_NAME, "PySoloMiner is already running.")
        return 0

    win = Window()
    win.show()
    code = app.exec()
    lock.unlock()
    return code


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--engine":
        run_engine(sys.argv[2:])
    else:
        sys.exit(run_gui())
