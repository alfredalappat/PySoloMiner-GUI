"""PySoloMiner GUI - controls the unmodified pysolominer.py CLI engine as a background process."""
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QMessageBox, QPlainTextEdit, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

APP_NAME = "PySoloMiner"
APP_VERSION = "1.0.0"
BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
CONFIG_DIR = Path.home() / ".pysolominer"
CONFIG_FILE = CONFIG_DIR / "config.json"
DEFAULTS = {"address": "", "url": "", "worker": "", "password": "x"}

# --- edit these two before building ---
DONATE_ADDRESS = "bc1qjqmgkuu4qefgwpdq24dvmz60pvjnn7egvc4zke"
GITHUB_URL = "https://github.com/alfredalappat"

ADDR_RE = re.compile(r"^(bc1|[13])[a-zA-HJ-NP-Z0-9]{25,62}$")          # same check as the engine
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
STAT_RE = re.compile(r"^ {2}(Status|Pool|Uptime|Hashrate|Pool difficulty|Network difficulty|"
                     r"Accepted difficulty|Best share|Shares accepted|Shares rejected|"
                     r"Block height|Blocks found) {2,}(.*)$")
LOG_RE = re.compile(r"^\d\d:\d\d:\d\d\s+(\w+)\s+(.*)$")

STATES = {                                   # state -> (pill text, tone)
    "stopped": ("Stopped", "idle"),
    "connecting": ("Connecting\u2026", "warn"),
    "connected": ("Connected", "ok"),
    "lost": ("Connection lost, retrying", "bad"),
    "error": ("Error, see log", "bad"),
}

QSS = """
* { font-family: "Segoe UI", "SF Pro Text", "Inter", "Ubuntu", sans-serif; font-size: 13px; color: #ede9fe; }
QMainWindow, #root { background: #14101f; }
#sidebar { background: #1e1730; border-right: 1px solid #2e2548; }
#logo { font-size: 17px; font-weight: 700; color: #a78bfa; }
#muted, #tileTitle { color: #9b8fc0; font-size: 12px; }
#h1 { font-size: 22px; font-weight: 700; }
#card { background: #1e1730; border: 1px solid #2e2548; border-radius: 14px; }
#tileValue { font-size: 22px; font-weight: 700; }
#big { font-size: 64px; font-weight: 700; color: #a78bfa; }
#unit { font-size: 20px; font-weight: 600; color: #9b8fc0; padding-bottom: 12px; }
#pill { padding: 6px 14px; border-radius: 14px; font-weight: 600; }
#pill[tone="idle"] { background: #2a2142; color: #9b8fc0; }
#pill[tone="ok"] { background: #17301f; color: #86efac; }
#pill[tone="warn"] { background: #3a2f10; color: #fcd34d; }
#pill[tone="bad"] { background: #3a1620; color: #fca5a5; }
QPushButton#nav { text-align: left; padding: 10px 14px; border: none; border-radius: 12px;
                  color: #9b8fc0; background: transparent; font-weight: 600; }
QPushButton#nav:hover { background: #251c3d; }
QPushButton#nav:checked { background: #2c2150; color: #a78bfa; }
QPushButton#primary { background: #a78bfa; color: #14101f; border: none; border-radius: 12px;
                      padding: 13px 0; font-weight: 700; font-size: 14px; }
QPushButton#primary:hover { background: #b9a2fc; }
QPushButton#primary:disabled { background: #2c2150; color: #6d628f; }
QPushButton#ghost { background: transparent; border: 1px solid #2e2548; border-radius: 12px;
                    padding: 13px 0; font-weight: 600; font-size: 14px; }
QPushButton#ghost:hover { background: #251c3d; }
QPushButton#ghost:disabled { color: #6d628f; }
QLineEdit { background: #14101f; border: 1px solid #2e2548; border-radius: 10px; padding: 9px 12px;
            selection-background-color: #a78bfa; }
QLineEdit:focus { border-color: #a78bfa; }
QLineEdit:disabled { color: #6d628f; }
QPlainTextEdit#log { background: #14101f; border: 1px solid #2e2548; border-radius: 12px; padding: 6px;
                     font-family: Consolas, "SF Mono", Menlo, monospace; font-size: 12px; color: #9b8fc0; }
#h2 { font-size: 17px; font-weight: 700; color: #a78bfa; }
#warn { background: #2a2210; border: 1px solid #5b4a1a; border-radius: 14px; }
#warnTitle { font-size: 15px; font-weight: 700; color: #fcd34d; }
#scroll, #scroll > QWidget > QWidget { background: #14101f; border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: #2e2548; border-radius: 5px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


def polish(w):
    w.style().unpolish(w)
    w.style().polish(w)


def label(text, name=None):
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    return l


def card():
    f = QFrame()
    f.setObjectName("card")
    return f


def eye_icon(slashed):
    pm = QPixmap(40, 40)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor("#9b8fc0"))
    pen.setWidth(3)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    p.drawEllipse(4, 11, 32, 18)
    p.drawEllipse(15, 15, 10, 10)
    if slashed:
        p.drawLine(6, 34, 34, 6)
    p.end()
    return QIcon(pm)


def add_eye(e):
    """Show/hide toggle inside a password field."""
    act = e.addAction(eye_icon(False), QLineEdit.TrailingPosition)
    act.setCheckable(True)
    act.setToolTip("Show password")

    def toggle(on):
        e.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password)
        act.setIcon(eye_icon(on))
        act.setToolTip("Hide password" if on else "Show password")
    act.toggled.connect(toggle)


def kill_tree(p):
    """Force-stop the engine and anything it started (a one-file exe runs as a process tree)."""
    if sys.platform == "win32" and p.processId():
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.processId())],
                       capture_output=True, creationflags=0x08000000)
    p.kill()


def engine_cmd(args):
    """The engine always runs as `main.py --engine ...` (the frozen app re-launches itself)."""
    if getattr(sys, "frozen", False):
        return sys.executable, ["--engine"] + args
    return sys.executable, [str(Path(__file__).resolve().parent / "main.py"), "--engine"] + args


def normalize_url(url):
    return url.replace("stratum+tcp://", "").replace("tcp://", "").strip().strip("/")


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(940, 700)
        self.setMinimumSize(860, 650)
        self.proc = None
        self.buf = ""
        self.stopping = False
        self.fatal = ""
        self.info = {}

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._sidebar())
        self.pages = QStackedWidget()
        self.pages.addWidget(self._dashboard())
        for page in (self._config(), self._donate(), self._about()):
            self.pages.addWidget(page)
        lay.addWidget(self.pages, 1)

        self.load_config(silent=True)
        self.set_state("stopped")

    # ------------------------------------------------------------ layout
    def _sidebar(self):
        bar = QFrame()
        bar.setObjectName("sidebar")
        bar.setFixedWidth(200)
        v = QVBoxLayout(bar)
        v.setContentsMargins(14, 20, 14, 16)
        v.setSpacing(6)
        head = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(QPixmap(str(BASE / "assets" / "icon.png")).scaledToWidth(
            30, Qt.SmoothTransformation))
        head.addWidget(icon)
        head.addWidget(label(APP_NAME, "logo"))
        head.addStretch()
        v.addLayout(head)
        v.addSpacing(18)
        group = QButtonGroup(self)
        self.nav = []
        for i, name in enumerate(("Dashboard", "Configuration", "Donate", "About")):
            b = QPushButton(name)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=i: self.pages.setCurrentIndex(i))
            group.addButton(b)
            v.addWidget(b)
            self.nav.append(b)
        self.nav[0].setChecked(True)
        v.addStretch()
        v.addWidget(label("v" + APP_VERSION, "muted"))
        return bar

    def _tile(self, title):
        f = card()
        l = QVBoxLayout(f)
        l.setContentsMargins(16, 12, 16, 12)
        l.setSpacing(2)
        value = label("-", "tileValue")
        l.addWidget(label(title, "tileTitle"))
        l.addWidget(value)
        return f, value

    def _dashboard(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(28, 24, 28, 24)
        v.setSpacing(14)

        top = QHBoxLayout()
        top.addWidget(label("Dashboard", "h1"))
        top.addStretch()
        self.pill = label("", "pill")
        top.addWidget(self.pill)
        v.addLayout(top)

        hero = card()
        hl = QVBoxLayout(hero)
        hl.setContentsMargins(24, 16, 24, 16)
        hl.setSpacing(0)
        hl.addWidget(label("Hashrate", "tileTitle"))
        row = QHBoxLayout()
        self.rate = label("0.00", "big")
        self.unit = label("H/s", "unit")
        row.addWidget(self.rate)
        row.addWidget(self.unit, 0, Qt.AlignBottom)
        row.addStretch()
        hl.addLayout(row)
        self.sub = label("", "muted")
        hl.addWidget(self.sub)
        v.addWidget(hero)

        tiles = QHBoxLayout()
        tiles.setSpacing(12)
        self.t_best = self._tile("Best difficulty")
        self.t_acc = self._tile("Accepted shares")
        self.t_rej = self._tile("Rejected shares")
        self.t_up = self._tile("Uptime")
        for f, _ in (self.t_best, self.t_acc, self.t_rej, self.t_up):
            tiles.addWidget(f)
        v.addLayout(tiles)

        self.log = QPlainTextEdit()
        self.log.setObjectName("log")
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(300)
        self.log.setPlaceholderText("Engine messages and errors appear here.")
        v.addWidget(self.log, 1)

        btns = QHBoxLayout()
        btns.setSpacing(12)
        self.btn_start = QPushButton("Start mining")
        self.btn_start.setObjectName("primary")
        self.btn_start.clicked.connect(self.start_mining)
        self.btn_stop = QPushButton("Stop")
        self.btn_stop.setObjectName("ghost")
        self.btn_stop.clicked.connect(lambda: self.stop_mining())
        for b in (self.btn_start, self.btn_stop):
            b.setCursor(Qt.PointingHandCursor)
        btns.addWidget(self.btn_start, 2)
        btns.addWidget(self.btn_stop, 1)
        v.addLayout(btns)
        return w

    def _config(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(28, 24, 28, 24)
        v.setSpacing(14)
        v.addWidget(label("Configuration", "h1"))
        f = card()
        form = QFormLayout(f)
        form.setContentsMargins(24, 22, 24, 22)
        form.setVerticalSpacing(14)
        form.setHorizontalSpacing(18)
        self.fields = {}
        spec = (("address", "Bitcoin payout address", "bc1q\u2026"),
                ("url", "Pool URL (host:port)", "stratum.ckpool.org:3333"),
                ("worker", "Worker name", "rig1 (optional)"),
                ("password", "Pool password", "x"))
        for key, title, hint in spec:
            e = QLineEdit()
            e.setPlaceholderText(hint)
            if key == "password":
                e.setEchoMode(QLineEdit.Password)
                add_eye(e)
            self.fields[key] = e
            form.addRow(label(title, "muted"), e)
        v.addWidget(f)

        warn = QFrame()
        warn.setObjectName("warn")
        wl = QVBoxLayout(warn)
        wl.setContentsMargins(22, 16, 22, 16)
        wl.setSpacing(6)
        wl.addWidget(label("Double-check your Bitcoin address", "warnTitle"))
        note = label("Rewards are sent to this address, and Bitcoin payments can't be reversed "
                     "or recovered if it's wrong.")
        note.setTextFormat(Qt.RichText)
        note.setWordWrap(True)
        wl.addWidget(note)
        v.addWidget(warn)
        row = QHBoxLayout()
        row.setSpacing(12)
        for text, fn, name in (("Save", self.save_config, "primary"),
                               ("Load", self.load_config, "ghost"),
                               ("Reset", self.reset_config, "ghost")):
            b = QPushButton(text)
            b.setObjectName(name)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, fn=fn: fn())
            row.addWidget(b)
        v.addLayout(row)
        self.cfg_msg = label("", "muted")
        v.addWidget(self.cfg_msg)
        v.addWidget(label("Settings are stored in " + str(CONFIG_FILE), "muted"))
        v.addStretch()
        return w

    def _donate(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(28, 24, 28, 24)
        v.setSpacing(14)
        v.addWidget(label("Donate", "h1"))
        f = card()
        l = QVBoxLayout(f)
        l.setContentsMargins(24, 22, 24, 22)
        l.setSpacing(12)
        l.addWidget(label("Support PySoloMiner", "h2"))
        t = label("PySoloMiner is free and open source, built in spare time. If it proves useful, "
                  "or you find a block with it, a small Bitcoin donation helps keep the project "
                  "going and pays for new features. Every satoshi is appreciated, and so is a "
                  "star on GitHub.")
        t.setWordWrap(True)
        l.addWidget(t)

        l.addSpacing(10)
        qr = QLabel()
        qr.setFixedSize(204, 204)
        qr.setStyleSheet("background: #ffffff; border-radius: 12px; padding: 10px;")
        qr.setAlignment(Qt.AlignCenter)
        pm = QPixmap(str(BASE / "assets" / "qr.png"))
        if pm.isNull():
            qr.setText("Add assets/qr.png")
            qr.setObjectName("muted")
        else:
            qr.setPixmap(pm.scaled(184, 184, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        l.addWidget(qr, 0, Qt.AlignHCenter)
        addr = QLineEdit(DONATE_ADDRESS)
        addr.setReadOnly(True)
        addr.setAlignment(Qt.AlignCenter)
        addr.setFixedWidth(440)
        l.addWidget(addr, 0, Qt.AlignHCenter)
        note = label("Double-check the address before sending. Bitcoin payments can't be reversed.",
                     "muted")
        l.addWidget(note, 0, Qt.AlignHCenter)
        l.addSpacing(4)
        copy = QPushButton("Copy address")
        copy.setObjectName("primary")
        copy.setCursor(Qt.PointingHandCursor)
        copy.setFixedWidth(220)
        copy.clicked.connect(lambda: self.copy_address(copy))
        l.addWidget(copy, 0, Qt.AlignHCenter)
        v.addWidget(f)
        v.addStretch()
        return w

    def copy_address(self, btn):
        QGuiApplication.clipboard().setText(DONATE_ADDRESS)
        btn.setText("Copied")
        QTimer.singleShot(1500, lambda: btn.setText("Copy address"))

    def _about(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(28, 24, 28, 24)
        v.setSpacing(14)
        v.addWidget(label("About", "h1"))

        f = card()
        l = QVBoxLayout(f)
        l.setContentsMargins(24, 18, 24, 18)
        l.setSpacing(8)
        head = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(QPixmap(str(BASE / "assets" / "icon.png")).scaledToWidth(
            56, Qt.SmoothTransformation))
        head.addWidget(icon)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(label(APP_NAME, "h2"))
        names.addWidget(label("Version " + APP_VERSION, "muted"))
        head.addLayout(names)
        head.addStretch()
        l.addLayout(head)
        desc = label("A single-threaded solo Bitcoin miner with a desktop dashboard. "
                     "The GUI controls the original PySoloMiner command-line engine.")
        desc.setWordWrap(True)
        l.addWidget(desc)
        v.addWidget(f)

        chips = QHBoxLayout()
        chips.setSpacing(12)
        for title, text in (("Mining", "CPU, single thread"),
                            ("Protocol", "Stratum V1"),
                            ("Source", "Open source")):
            c = card()
            cl = QVBoxLayout(c)
            cl.setContentsMargins(16, 12, 16, 12)
            cl.setSpacing(2)
            cl.addWidget(label(title, "tileTitle"))
            cl.addWidget(label(text))
            chips.addWidget(c)
        v.addLayout(chips)

        s = card()
        sl = QVBoxLayout(s)
        sl.setContentsMargins(24, 18, 24, 18)
        sl.setSpacing(6)
        sl.addWidget(label("What is solo mining?", "h2"))
        st = label("Solo mining means mining on your own instead of sharing work and rewards with "
                   "a pool. Your computer makes billions of guesses (hashes) hoping to find a valid "
                   "Bitcoin block. If you find one, you keep the entire block reward, currently "
                   "3.125 BTC plus fees. Most people solo mine for the lottery-style chance.")
        st.setWordWrap(True)
        sl.addWidget(st)
        v.addWidget(s)

        c = card()
        cl = QVBoxLayout(c)
        cl.setContentsMargins(24, 18, 24, 18)
        cl.setSpacing(6)
        cl.addWidget(label("Credits", "h2"))
        cr = label("<style>a { color: #a78bfa; }</style><p style='margin:0 0 8px 0'><b>Created by Alfred</b><br>GitHub: "
                   "<a href='%s'>github.com/alfredalappat</a></p>"
                   "<p style='margin:0'><b>Created with AI help</b><br>Built with the help of AI "
                   "(Claude) and reviewed by the author.</p>" % GITHUB_URL)
        cr.setTextFormat(Qt.RichText)
        cr.setOpenExternalLinks(True)
        cr.setWordWrap(True)
        pal = cr.palette()
        pal.setColor(QPalette.Link, QColor("#a78bfa"))
        cr.setPalette(pal)
        cl.addWidget(cr)
        v.addWidget(c)
        v.addStretch()
        return w

    # ------------------------------------------------------------ config
    def form_values(self):
        return {k: e.text().strip() for k, e in self.fields.items()}

    def save_config(self, silent=False):
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            CONFIG_FILE.write_text(json.dumps(self.form_values(), indent=2), encoding="utf-8")
            try:
                os.chmod(CONFIG_FILE, 0o600)
            except OSError:
                pass
            if not silent:
                self.cfg_msg.setText("Settings saved.")
        except OSError as e:
            self.cfg_msg.setText("Couldn't save settings: %s" % e)

    def load_config(self, silent=False):
        data = dict(DEFAULTS)
        try:
            if CONFIG_FILE.exists():
                data.update({k: str(v) for k, v in json.loads(
                    CONFIG_FILE.read_text(encoding="utf-8")).items() if k in DEFAULTS})
                if not silent:
                    self.cfg_msg.setText("Settings loaded.")
            elif not silent:
                self.cfg_msg.setText("No saved settings yet.")
        except (OSError, ValueError):
            self.cfg_msg.setText("Couldn't read the settings file.")
        for k, e in self.fields.items():
            e.setText(data[k])

    def reset_config(self):
        for k, e in self.fields.items():
            e.setText(DEFAULTS[k])
        self.save_config(silent=True)
        self.cfg_msg.setText("Settings reset to defaults.")

    def validate(self, cfg):
        if not ADDR_RE.match(cfg["address"]):
            return "Enter a valid Bitcoin mainnet address."
        host, _, port = normalize_url(cfg["url"]).rpartition(":")
        if not host or not port.isdigit():
            return "Pool URL must look like host:port, for example pool.example.com:3333."
        return ""

    # ------------------------------------------------------------ state
    def running(self):
        return self.proc is not None and self.proc.state() != QProcess.NotRunning

    def set_state(self, state):
        text, tone = STATES[state]
        self.pill.setText(text)
        self.pill.setProperty("tone", tone)
        polish(self.pill)
        run = self.running()
        self.btn_start.setEnabled(not run)
        self.btn_stop.setEnabled(run)
        for e in self.fields.values():
            e.setEnabled(not run)

    def log_line(self, text):
        self.log.appendPlainText(text)

    def reset_stats(self):
        self.rate.setText("0.00")
        self.unit.setText("H/s")
        self.sub.setText("")
        self.info = {}
        for _, val in (self.t_best, self.t_acc, self.t_rej, self.t_up):
            val.setText("-")
            val.setStyleSheet("")

    # ------------------------------------------------------------ process
    def start_mining(self):
        if self.running():                       # never run two engines
            return
        cfg = self.form_values()
        err = self.validate(cfg)
        if err:
            self.nav[1].setChecked(True)
            self.pages.setCurrentIndex(1)
            QMessageBox.warning(self, APP_NAME, err)
            return
        self.save_config(silent=True)
        args = ["--address", cfg["address"], "--url", normalize_url(cfg["url"]),
                "--password", cfg["password"] or "x", "--refresh", "1"]
        if cfg["worker"]:
            args += ["--worker", cfg["worker"]]
        exe, argv = engine_cmd(args)

        self.reset_stats()
        self.log.clear()
        self.buf, self.fatal, self.stopping = "", "", False
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONUNBUFFERED", "1")
        env.insert("PYTHONIOENCODING", "utf-8")
        self.proc.setProcessEnvironment(env)
        if sys.platform == "win32":              # never flash a console window for the engine
            try:
                def no_window(args):
                    args.flags |= 0x08000000     # CREATE_NO_WINDOW
                self.proc.setCreateProcessArgumentsModifier(no_window)
            except (AttributeError, TypeError):
                pass
        self.proc.readyReadStandardOutput.connect(self.on_output)
        self.proc.finished.connect(self.on_finished)
        self.proc.errorOccurred.connect(self.on_error)
        self.log_line("Starting mining engine\u2026")
        self.proc.start(exe, argv)
        self.set_state("connecting")

    def stop_mining(self, wait=False):
        if not self.running():
            return
        p = self.proc
        self.stopping = True
        if sys.platform == "win32":
            kill_tree(p)
        else:
            p.terminate()
        if wait:
            if not p.waitForFinished(4000):
                kill_tree(p)
                p.waitForFinished(2000)
        else:
            QTimer.singleShot(4000, lambda: p.state() != QProcess.NotRunning and kill_tree(p))

    def on_output(self):
        self.buf += bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace")
        *lines, self.buf = self.buf.split("\n")
        for ln in lines:
            self.handle_line(ANSI_RE.sub("", ln.rstrip("\r")))

    def handle_line(self, ln):
        m = STAT_RE.match(ln)
        if m:
            self.apply_stat(m.group(1), m.group(2).strip())
            return
        if not ln.strip() or ln.startswith("---- STATISTICS"):
            return
        self.log_line(ln)
        m = LOG_RE.match(ln)
        if not m or self.stopping:
            return
        level, msg = m.groups()
        if level == "FATAL":
            self.fatal = msg
        elif level == "LOST":
            self.set_state("lost")
        elif msg.startswith("Connected to") or msg.startswith("Reconnected"):
            self.set_state("connected")

    def apply_stat(self, key, val):
        if self.stopping:
            return
        if key == "Status":
            if val.startswith("CONNECTION LOST"):
                self.set_state("lost")
            elif val.startswith("CONNECTED"):
                self.set_state("connected")
            else:
                self.set_state("connecting")
        elif key == "Hashrate":
            num, _, unit = val.partition(" ")
            self.rate.setText(num)
            self.unit.setText(unit)
        elif key == "Best share":
            self.t_best[1].setText(val)
        elif key == "Uptime":
            self.t_up[1].setText(val)
        elif key == "Shares accepted":
            self.t_acc[1].setText(val)
            self.t_acc[1].setStyleSheet("color: #86efac;" if val != "0" else "")
        elif key == "Shares rejected":
            self.t_rej[1].setText(val)
            self.t_rej[1].setStyleSheet("color: #fca5a5;" if val != "0" else "")
        elif key in ("Pool difficulty", "Network difficulty", "Block height"):
            self.info[key] = val
            self.sub.setText("   |   ".join("%s %s" % (k, self.info[k]) for k in (
                "Pool difficulty", "Network difficulty", "Block height") if k in self.info))

    def on_finished(self, code, _status):
        tail = ANSI_RE.sub("", self.buf).strip()
        self.buf = ""
        if tail:
            self.log_line(tail)
        if self.stopping:
            self.log_line("Mining stopped.")
            state = "stopped"
        elif self.fatal or code != 0:
            self.log_line("Engine exited unexpectedly (code %s)." % code)
            state = "error"
        else:
            state = "stopped"
        self.stopping = False
        self.proc = None
        self.set_state(state)

    def on_error(self, err):
        if err == QProcess.FailedToStart:
            self.log_line("Couldn't start the mining engine.")
            self.proc = None
            self.set_state("error")

    def closeEvent(self, event):
        self.stop_mining(wait=True)
        event.accept()


def app_icon():
    return QIcon(str(BASE / "assets" / "icon.png"))
