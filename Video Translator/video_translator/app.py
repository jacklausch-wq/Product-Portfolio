"""Video Translator desktop app (PySide6). English video in → subtitled video out
(Ukrainian, Latvian, Estonian, Lithuanian, Japanese, German, Spanish, French, Italian, Tagalog). Offline."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import traceback
from pathlib import Path

# Hard offline mode for this process: Hugging Face libraries cannot touch the network.
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")

from PySide6.QtCore import QProcess, QProcessEnvironment, QRectF, QSettings, QSize, Qt, QThread, Signal  # noqa: E402
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QIcon, QImage, QPainter, QPixmap  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QButtonGroup, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QRadioButton, QSizePolicy, QVBoxLayout, QWidget,
)

from . import APP_NAME, __version__, languages, media, pipeline  # noqa: E402
from .languages import Language  # noqa: E402
from .models import (ALL_MODELS, WHISPER_MODELS, ModelSpec, cache_dir,  # noqa: E402
                     is_cached, resolve_translator, translators_for)

ROOT = Path(__file__).resolve().parent.parent

STYLE = """
* { font-size: 13px; }
QMainWindow, QWidget#root { background: __BG__; }
QLabel { color: #e6e8ee; background: transparent; }
QLabel#title { font-size: 26px; font-weight: 700; }
QLabel#subtitle { color: #9aa1ad; }
QLabel#badge { background: #16302a; color: #7ee2b8; border: 1px solid #1f4d41; border-radius: 10px;
               padding: 3px 10px; font-weight: 600; }
QLabel#cardTitle { color: #c9ceda; font-weight: 700; font-size: 12px; }
QLabel#muted { color: #8b92a0; }
QLabel#ok { color: #7ee2b8; font-weight: 600; }
QLabel#warn { color: #ffcf6e; font-weight: 600; }
QLabel#status { color: #c9ceda; font-weight: 600; }
QLabel#dropText { color: #c9ceda; font-size: 14px; }
QLabel#dropHint { color: #7d8492; }
QLabel#flag { background: transparent; }
QFrame#card { background: __CARD__; border: 1px solid __CARD_BORDER__; border-radius: 12px; }
QFrame#drop { border: 2px dashed __DROP_BORDER__; border-radius: 12px; background: __DROP_BG__; }
QFrame#drop[active="true"] { border-color: __PRIMARY__; background: __CARD__; }
QFrame#drop[loaded="true"] { border: 2px solid __ACCENT__; background: __DROP_BG__; }
QPushButton { background: #2a2e37; color: #e6e8ee; border: 1px solid #363b47; border-radius: 8px;
              padding: 7px 14px; }
QPushButton:hover { background: #333845; }
QPushButton:disabled { color: #6b7280; background: #22252d; border-color: #2a2e37; }
QPushButton#primary { background: __PRIMARY__; color: __PRIMARY_TEXT__; font-weight: 700; font-size: 14px;
                      padding: 11px 20px; border: none; }
QPushButton#primary:hover { background: __PRIMARY_HOVER__; }
QPushButton#primary:disabled { background: __PRIMARY_DIS__; color: __PRIMARY_DIS_TEXT__; }
QPushButton#link { background: transparent; border: none; color: __ACCENT__; padding: 2px 4px; }
QPushButton#link:hover { color: __ACCENT_HOVER__; }
QComboBox { background: #22252d; color: #e6e8ee; border: 1px solid #363b47; border-radius: 8px;
            padding: 5px 10px; min-height: 20px; }
QComboBox:disabled { color: #6b7280; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow { image: url(__CHEVRON__); width: 12px; height: 12px; }
QComboBox:focus { border-color: __ACCENT__; }
QComboBox QAbstractItemView { background: #22252d; color: #e6e8ee; selection-background-color: __SELECT__;
                              border: 1px solid #363b47; }
QRadioButton { color: #e6e8ee; spacing: 7px; background: transparent; }
QRadioButton:disabled { color: #6b7280; }
QRadioButton::indicator { width: 14px; height: 14px; border-radius: 8px; border: 2px solid #5a6170;
                          background: #22252d; }
QRadioButton::indicator:hover { border-color: #8b92a0; }
QRadioButton::indicator:checked { border: 2px solid __ACCENT__;
    background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
                                stop:0 __ACCENT__, stop:0.5 __ACCENT__, stop:0.6 #22252d, stop:1 #22252d); }
QProgressBar { background: #22252d; border: none; border-radius: 5px; max-height: 10px; }
QProgressBar::chunk { background: __ACCENT__; border-radius: 5px; }
QPlainTextEdit { background: #0f1115; color: #aab1bd; border: 1px solid #2a2e37; border-radius: 8px;
                 font-family: Menlo, Monaco, monospace; font-size: 11px; }
"""


BASE_BG, BASE_CARD, BASE_BORDER = "#14161b", "#1c1f26", "#2a2e37"


def _mix(a: str, b: str, t: float) -> str:
    """Blend colour a toward colour b by fraction t."""
    ca, cb = QColor(a), QColor(b)
    return QColor(round(ca.red() + (cb.red() - ca.red()) * t),
                  round(ca.green() + (cb.green() - ca.green()) * t),
                  round(ca.blue() + (cb.blue() - ca.blue()) * t)).name()


def _luminance(c: str) -> float:
    q = QColor(c)
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(q.red()) + 0.7152 * ch(q.green()) + 0.0722 * ch(q.blue())


def theme_colors(lang: Language) -> dict[str, str]:
    """UI palette derived from the language's national flag."""
    tint = lang.tint or lang.accent
    light_primary = _luminance(lang.primary) > 0.35
    return {
        "__BG__": _mix(BASE_BG, tint, 0.10),
        "__CARD__": _mix(BASE_CARD, tint, 0.13),
        "__CARD_BORDER__": _mix(BASE_BORDER, tint, 0.45),
        "__DROP_BG__": _mix(BASE_BG, tint, 0.16),
        "__DROP_BORDER__": _mix("#3a3f4b", tint, 0.45),
        "__PRIMARY__": lang.primary,
        "__PRIMARY_TEXT__": "#16130a" if light_primary else "#ffffff",
        "__PRIMARY_HOVER__": _mix(lang.primary, "#ffffff", 0.18),
        "__PRIMARY_DIS__": _mix(BASE_CARD, lang.primary, 0.30),
        "__PRIMARY_DIS_TEXT__": _mix(BASE_CARD, lang.primary if light_primary else "#ffffff", 0.55),
        "__ACCENT__": lang.accent,
        "__ACCENT_HOVER__": _mix(lang.accent, "#ffffff", 0.30),
        "__SELECT__": _mix("#22252d", tint, 0.45),
    }


def styled(lang: Language = languages.DEFAULT) -> str:
    """Stylesheet with asset paths and the language's flag colours filled in."""
    css = STYLE.replace("__CHEVRON__", (ROOT / "assets" / "chevron.png").as_posix())
    for k, v in theme_colors(lang).items():
        css = css.replace(k, v)
    return css


def flag_pixmap(lang: Language, height: int, box_width: int | None = None, dpr: float = 2.0) -> QPixmap:
    """The national flag at its official proportions, rendered from the bundled SVG.
    If box_width is given the flag is fitted and centred in a box_width × height canvas
    (so dropdown icons line up); it is never stretched."""
    r = QSvgRenderer(str(ROOT / "assets" / "flags" / lang.flag_file))
    ds = r.defaultSize()
    aspect = ds.width() / ds.height() if ds.height() else 1.5
    fh, fw = float(height), height * aspect
    if box_width is not None and fw > box_width:
        fw, fh = float(box_width), box_width / aspect
    cw = box_width if box_width is not None else round(fw)
    img = QImage(round(cw * dpr), round(height * dpr), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    img.setDevicePixelRatio(dpr)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    target = QRectF((cw - fw) / 2, (height - fh) / 2, fw, fh)
    r.render(p, target)
    p.setPen(QColor(255, 255, 255, 60))  # hairline so white flag fields read on dark UI
    p.drawRect(target.adjusted(0.25, 0.25, -0.25, -0.25))
    p.end()
    return QPixmap.fromImage(img)


class FlagBand(QFrame):
    """A thin band of the flag's colours across the top of the window."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(5)
        self._stripes: tuple = ()

    def set_language(self, lang: Language):
        self._stripes = lang.stripes
        self.update()

    def paintEvent(self, e):
        if not self._stripes:
            return
        p = QPainter(self)
        total = sum(w for _, w in self._stripes)
        x = 0.0
        for color, w in self._stripes:
            width = self.width() * w / total
            p.fillRect(QRectF(x, 0, width + 0.5, self.height()), QColor(color))
            x += width
        p.end()


def human_gb(gb: float) -> str:
    return f"{gb:.1f} GB"


# ------------------------------------------------------------------ widgets

class Card(QFrame):
    def __init__(self, title: str):
        super().__init__()
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(18, 14, 18, 16)
        self.body.setSpacing(10)
        t = QLabel(title.upper())
        t.setObjectName("cardTitle")
        self.body.addWidget(t)


class DropZone(QFrame):
    fileChosen = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("drop")
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(104)
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon = QLabel("🎬")
        self.icon.setStyleSheet("font-size: 28px;")
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text = QLabel("Drop an English video here, or click to choose")
        self.text.setObjectName("dropText")
        self.text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint = QLabel("MP4, MOV, MKV, WebM, AVI…")
        self.hint.setObjectName("dropHint")
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.icon)
        lay.addWidget(self.text)
        lay.addWidget(self.hint)
        self._enabled = True

    def set_enabled(self, on: bool):
        self._enabled = on
        self.setCursor(Qt.CursorShape.PointingHandCursor if on else Qt.CursorShape.ArrowCursor)

    def set_loaded(self, name: str, detail: str):
        self.icon.setText("✅")
        self.text.setText(name)
        self.hint.setText(detail + "   ·   click or drop to change")
        self.setProperty("loaded", True)
        self._restyle()

    def _restyle(self):
        self.style().unpolish(self)
        self.style().polish(self)

    @staticmethod
    def _video_from_mime(mime) -> str | None:
        if not mime.hasUrls():
            return None
        for u in mime.urls():
            p = u.toLocalFile()
            if p and Path(p).suffix.lower() in media.VIDEO_EXTS:
                return p
        return None

    def dragEnterEvent(self, e: QDragEnterEvent):
        if self._enabled and self._video_from_mime(e.mimeData()):
            e.acceptProposedAction()
            self.setProperty("active", True)
            self._restyle()
        else:
            e.ignore()

    def dragLeaveEvent(self, e):
        self.setProperty("active", False)
        self._restyle()

    def dropEvent(self, e: QDropEvent):
        self.setProperty("active", False)
        self._restyle()
        p = self._video_from_mime(e.mimeData())
        if p and self._enabled:
            e.acceptProposedAction()
            self.fileChosen.emit(p)

    def mousePressEvent(self, e):
        if not self._enabled:
            return
        exts = " ".join(f"*{x}" for x in sorted(media.VIDEO_EXTS))
        p, _ = QFileDialog.getOpenFileName(self, "Choose a video", "", f"Video files ({exts});;All files (*)")
        if p:
            self.fileChosen.emit(p)


# ------------------------------------------------------------------ workers

class Worker(QThread):
    progress = Signal(float, str)
    log = Signal(str)
    done = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, opts: pipeline.Options):
        super().__init__()
        self.opts = opts
        self._cancel = threading.Event()

    def cancel(self):
        self._cancel.set()

    def run(self):
        try:
            r = pipeline.run(self.opts,
                             lambda stage, frac, msg: self.progress.emit(frac, msg),
                             lambda m: self.log.emit(m),
                             self._cancel.is_set)
            self.done.emit(r)
        except media.Cancelled:
            self.cancelled.emit()
        except Exception as e:  # noqa: BLE001
            self.log.emit(traceback.format_exc())
            self.failed.emit(str(e))


class Downloader:
    """Runs `python -m video_translator.models download <key>` for each model, one after another,
    in a separate process that is allowed to reach huggingface.co."""

    def __init__(self, parent, on_progress, on_log, on_finished):
        self.parent = parent
        self.on_progress = on_progress
        self.on_log = on_log
        self.on_finished = on_finished
        self.queue: list[ModelSpec] = []
        self.proc: QProcess | None = None
        self.current: ModelSpec | None = None
        self.failed: list[str] = []

    def start(self, specs: list[ModelSpec]):
        self.queue = list(specs)
        self.failed = []
        self._next()

    def cancel(self):
        self.queue = []
        if self.proc is not None:
            self.proc.kill()

    def _next(self):
        if not self.queue:
            self.on_finished(self.failed)
            return
        self.current = self.queue.pop(0)
        env = QProcessEnvironment.systemEnvironment()
        env.remove("HF_HUB_OFFLINE")
        env.remove("TRANSFORMERS_OFFLINE")
        env.insert("HF_HUB_DISABLE_TELEMETRY", "1")
        p = QProcess(self.parent)
        p.setProcessEnvironment(env)
        p.setWorkingDirectory(str(ROOT))
        p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        p.readyReadStandardOutput.connect(self._read)
        p.finished.connect(self._finished)
        self.proc = p
        self.on_log(f"Downloading {self.current.repo} from huggingface.co…")
        p.start(sys.executable, ["-m", "video_translator.models", "download", self.current.key])

    def _read(self):
        assert self.proc is not None
        data = bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace")
        for line in data.splitlines():
            line = line.strip()
            if line.startswith("PROGRESS "):
                try:
                    _, got, exp = line.split()
                    self.on_progress(self.current, int(got), int(exp))
                except ValueError:
                    pass
            elif line.startswith("ERROR "):
                self.on_log(line)
            elif line and not line.startswith("DONE"):
                self.on_log(line)

    def _finished(self, code, _status):
        assert self.current is not None
        if code != 0:
            self.failed.append(self.current.label)
            self.on_log(f"Download of {self.current.repo} failed (exit code {code}).")
        else:
            self.on_log(f"Downloaded {self.current.repo}.")
        self.proc = None
        self._next()


# ------------------------------------------------------------------ main window

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings(APP_NAME, APP_NAME)
        self._migrate_settings()
        self.lang: Language = languages.get(self.settings.value("language"))
        self.video: Path | None = None
        self.info: media.MediaInfo | None = None
        self.worker: Worker | None = None
        self.result: pipeline.Result | None = None
        self.downloader = Downloader(self, self._dl_progress, self._log, self._dl_finished)
        self.busy = False
        self.custom_out: Path | None = None
        self._build()
        self._load_settings()
        self.refresh_models()
        self._check_ffmpeg()

    # ---- UI ----
    def _build(self):
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        col = QVBoxLayout(root)
        col.setContentsMargins(24, 0, 24, 20)
        col.setSpacing(14)

        # flag-colour band
        self.flag_band = FlagBand()
        col.addWidget(self.flag_band)

        # header
        head = QHBoxLayout()
        head.setSpacing(14)
        self.header_flag = QLabel()
        self.header_flag.setObjectName("flag")
        head.addWidget(self.header_flag, alignment=Qt.AlignmentFlag.AlignVCenter)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        t = QLabel(APP_NAME)
        t.setObjectName("title")
        self.subtitle = QLabel()
        self.subtitle.setWordWrap(True)
        self.subtitle.setObjectName("subtitle")
        titles.addWidget(t)
        titles.addWidget(self.subtitle)
        head.addLayout(titles, 1)
        head.addSpacing(16)
        badge = QLabel("● OFFLINE  ·  nothing leaves your computer")
        badge.setObjectName("badge")
        badge.setToolTip("This process runs with network access to model servers disabled.\n"
                         "The only network use is the one-time model download you trigger below.")
        head.addWidget(badge, alignment=Qt.AlignmentFlag.AlignTop)
        col.addLayout(head)

        # 1 video
        c1 = Card("1 · Video")
        self.drop = DropZone()
        self.drop.fileChosen.connect(self.set_video)
        c1.body.addWidget(self.drop)
        col.addWidget(c1)

        # 2 language
        cl = Card("2 · Subtitle language")
        lrow = QHBoxLayout()
        lrow.setSpacing(12)
        l = QLabel("Translate the English speech into")
        l.setObjectName("muted")
        self.lang_combo = QComboBox()
        self.lang_combo.setIconSize(QSize(30, 18))
        self.lang_combo.setMinimumWidth(320)
        for lang in languages.LANGUAGES:
            self.lang_combo.addItem(QIcon(flag_pixmap(lang, 18, 30)), lang.label, lang.key)
        self.lang_combo.setCurrentIndex(self.lang_combo.findData(self.lang.key))
        self.lang_combo.currentIndexChanged.connect(self._on_language_changed)
        lrow.addWidget(l)
        lrow.addWidget(self.lang_combo)
        lrow.addStretch()
        cl.body.addLayout(lrow)
        col.addWidget(cl)

        # 3 models
        c2 = Card("3 · Models (run locally)")
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        self.whisper_combo = QComboBox()
        for m in WHISPER_MODELS:
            self.whisper_combo.addItem(m.label, m.key)
        self.translator_combo = QComboBox()
        self._fill_translators()
        self.whisper_status = QLabel()
        self.translator_status = QLabel()
        for i, (lbl, combo, status) in enumerate([
            ("Speech recognition", self.whisper_combo, self.whisper_status),
            ("Translation", self.translator_combo, self.translator_status),
        ]):
            l = QLabel(lbl)
            l.setObjectName("muted")
            grid.addWidget(l, i, 0)
            grid.addWidget(combo, i, 1)
            grid.addWidget(status, i, 2)
            combo.currentIndexChanged.connect(self.refresh_models)
        c2.body.addLayout(grid)
        dl_row = QHBoxLayout()
        self.dl_button = QPushButton("Download missing models…")
        self.dl_button.clicked.connect(self.download_models)
        self.dl_cancel = QPushButton("Cancel download")
        self.dl_cancel.clicked.connect(self.downloader.cancel)
        self.dl_cancel.hide()
        self.dl_label = QLabel("")
        self.dl_label.setObjectName("muted")
        dl_row.addWidget(self.dl_button)
        dl_row.addWidget(self.dl_cancel)
        dl_row.addWidget(self.dl_label, 1)
        c2.body.addLayout(dl_row)
        hint = QLabel("Models are downloaded once from huggingface.co and kept in "
                      f"{cache_dir()}. Processing never uses the network.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        c2.body.addWidget(hint)
        col.addWidget(c2)

        # 3 output
        c3 = Card("4 · Output")
        og = QGridLayout()
        og.setHorizontalSpacing(12)
        og.setVerticalSpacing(8)
        og.setColumnStretch(1, 1)
        l = QLabel("Subtitles")
        l.setObjectName("muted")
        og.addWidget(l, 0, 0)
        mode_row = QHBoxLayout()
        mode_row.setSpacing(22)
        self.mode_burn = QRadioButton("Rendered into the picture (plays anywhere)")
        self.mode_soft = QRadioButton("Separate track (can be switched off)")
        self.mode_group = QButtonGroup(self)
        self.mode_group.addButton(self.mode_burn)
        self.mode_group.addButton(self.mode_soft)
        self.mode_burn.setChecked(True)
        mode_row.addWidget(self.mode_burn)
        mode_row.addWidget(self.mode_soft)
        mode_row.addStretch()
        og.addLayout(mode_row, 0, 1, 1, 2)
        l = QLabel("Text size")
        l.setObjectName("muted")
        og.addWidget(l, 1, 0)
        self.size_combo = QComboBox()
        for label, key in (("Small", "small"), ("Medium", "medium"), ("Large", "large")):
            self.size_combo.addItem(label, key)
        self.size_combo.setCurrentIndex(1)
        self.size_combo.setMaximumWidth(160)
        og.addWidget(self.size_combo, 1, 1, alignment=Qt.AlignmentFlag.AlignLeft)
        l = QLabel("Save to")
        l.setObjectName("muted")
        og.addWidget(l, 2, 0)
        out_row = QHBoxLayout()
        self.out_label = QLabel("Same folder as the video")
        self.out_change = QPushButton("Change…")
        self.out_change.setObjectName("link")
        self.out_change.clicked.connect(self.choose_out_dir)
        self.out_reset = QPushButton("Use video folder")
        self.out_reset.setObjectName("link")
        self.out_reset.clicked.connect(self.reset_out_dir)
        self.out_reset.hide()
        out_row.addWidget(self.out_label)
        out_row.addWidget(self.out_change)
        out_row.addWidget(self.out_reset)
        out_row.addStretch()
        og.addLayout(out_row, 2, 1, 1, 2)
        c3.body.addLayout(og)
        col.addWidget(c3)

        # action row
        act = QHBoxLayout()
        self.start_button = QPushButton()
        self.start_button.setObjectName("primary")
        self.start_button.clicked.connect(self.start)
        self.start_button.setEnabled(False)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.cancel)
        self.cancel_button.hide()
        act.addWidget(self.start_button)
        act.addWidget(self.cancel_button)
        act.addStretch()
        self.reveal_button = QPushButton("Show in Finder")
        self.reveal_button.clicked.connect(self.reveal)
        self.open_button = QPushButton("Open video")
        self.open_button.clicked.connect(self.open_video)
        self.reveal_button.hide()
        self.open_button.hide()
        act.addWidget(self.open_button)
        act.addWidget(self.reveal_button)
        col.addLayout(act)

        # progress
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.status = QLabel("Choose a video to begin.")
        self.status.setObjectName("status")
        col.addWidget(self.progress)
        col.addWidget(self.status)

        # log
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumHeight(150)
        self.log_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        col.addWidget(self.log_view)

        self.setMinimumWidth(760)
        self.resize(800, 960)
        self._apply_language()

    # ---- language / theme ----
    def _fill_translators(self):
        """Translator choices for the current language; keeps the previous choice if possible."""
        prev = self.translator_combo.currentData() or self.settings.value("translator")
        self.translator_combo.blockSignals(True)
        self.translator_combo.clear()
        for m in translators_for(self.lang):
            # OPUS-MT is stored as the generic "opus-mt" so the choice carries across languages
            self.translator_combo.addItem(m.label, "opus-mt" if m.kind == "marian" else m.key)
        i = self.translator_combo.findData(prev)
        self.translator_combo.setCurrentIndex(max(i, 0))
        self.translator_combo.blockSignals(False)

    def _apply_language(self):
        lang = self.lang
        self.setWindowTitle(f"{APP_NAME} — {lang.name} subtitles, offline")
        self.subtitle.setText(f"English video  →  {lang.name} subtitles, entirely on this Mac.")
        self.start_button.setText(f"Create {lang.name} subtitles")
        self.header_flag.setPixmap(flag_pixmap(lang, 40))
        self.header_flag.setToolTip(f"Flag of {lang.country}")
        self.flag_band.set_language(lang)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(styled(lang))

    def _on_language_changed(self, _i: int):
        self.lang = languages.get(self.lang_combo.currentData())
        self._fill_translators()
        self._apply_language()
        self.result = None
        self.refresh_models()

    # ---- settings ----
    def _migrate_settings(self):
        """Carry preferences over from the app's previous name (Tlumach)."""
        if self.settings.allKeys():
            return
        old = QSettings("Tlumach", "Tlumach")
        for k in old.allKeys():
            self.settings.setValue(k, old.value(k))

    def _load_settings(self):
        s = self.settings
        for combo, key in ((self.whisper_combo, "whisper"), (self.translator_combo, "translator"),
                           (self.size_combo, "size")):
            v = s.value(key)
            if v is not None:
                i = combo.findData(v)
                if i >= 0:
                    combo.setCurrentIndex(i)
        if s.value("mode") == "soft":
            self.mode_soft.setChecked(True)
        out = s.value("out_dir")
        self.custom_out = Path(out) if out and Path(out).is_dir() else None
        self._update_out_label()

    def _save_settings(self):
        s = self.settings
        s.setValue("language", self.lang.key)
        s.setValue("whisper", self.whisper_combo.currentData())
        s.setValue("translator", self.translator_combo.currentData())
        s.setValue("size", self.size_combo.currentData())
        s.setValue("mode", "soft" if self.mode_soft.isChecked() else "burn")
        s.setValue("out_dir", str(self.custom_out) if self.custom_out else "")

    # ---- helpers ----
    def _log(self, msg: str):
        self.log_view.appendPlainText(msg.rstrip())
        sb = self.log_view.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _set_status(self, text: str, kind: str = "status"):
        self.status.setText(text)
        self.status.setObjectName(kind)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def _check_ffmpeg(self):
        try:
            media.ffmpeg_bin()
            media.ffprobe_bin()
        except media.FFmpegMissing as e:
            self._set_status(str(e), "warn")
            self._log(str(e))

    def _spec(self, combo: QComboBox) -> ModelSpec:
        if combo is self.translator_combo:
            return resolve_translator(combo.currentData(), self.lang)
        return ALL_MODELS[combo.currentData()]

    def _missing(self) -> list[ModelSpec]:
        return [m for m in (self._spec(self.whisper_combo), self._spec(self.translator_combo)) if not is_cached(m)]

    def refresh_models(self):
        for combo, label in ((self.whisper_combo, self.whisper_status),
                             (self.translator_combo, self.translator_status)):
            spec = self._spec(combo)
            if is_cached(spec):
                label.setText("Ready")
                label.setObjectName("ok")
            else:
                label.setText(f"Not downloaded · {human_gb(spec.size_gb)}")
                label.setObjectName("warn")
            label.style().unpolish(label)
            label.style().polish(label)
        missing = self._missing()
        if missing:
            total = sum(m.size_gb for m in missing)
            self.dl_button.setText(f"Download missing models ({human_gb(total)})…")
            self.dl_button.show()
        else:
            self.dl_button.hide()
            if not self.busy:
                self.dl_label.setText("")
        self._update_start()
        self._save_settings()

    def _update_start(self):
        ready = self.video is not None and not self._missing() and not self.busy
        self.start_button.setEnabled(ready)
        if self.video is not None and self._missing() and not self.busy:
            self._set_status("Download the selected models (one time) to continue.", "warn")
        elif self.video is not None and not self.busy and self.result is None:
            self._set_status(f"Ready. Click “Create {self.lang.name} subtitles”.")

    def _set_busy(self, busy: bool):
        self.busy = busy
        for w in (self.lang_combo, self.whisper_combo, self.translator_combo, self.size_combo, self.mode_burn,
                  self.mode_soft, self.out_change, self.out_reset, self.dl_button):
            w.setEnabled(not busy)
        self.drop.set_enabled(not busy)
        self._update_start()

    def _update_out_label(self):
        if self.custom_out:
            self.out_label.setText(str(self.custom_out))
            self.out_reset.show()
        else:
            self.out_label.setText("Same folder as the video")
            self.out_reset.hide()

    # ---- actions ----
    def set_video(self, path: str):
        p = Path(path)
        try:
            info = media.probe(p)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Cannot read video", f"{p.name}\n\n{e}")
            return
        self.video, self.info, self.result = p, info, None
        self.reveal_button.hide()
        self.open_button.hide()
        self.progress.setValue(0)
        mins, secs = divmod(int(round(info.duration)), 60)
        detail = f"{info.width}×{info.height}  ·  {mins}:{secs:02d}  ·  {info.video_codec}"
        detail += f"  ·  audio {info.audio_codec}" if info.has_audio else "  ·  NO AUDIO"
        self.drop.set_loaded(p.name, detail)
        self._log(f"Loaded {p}")
        if not info.has_audio:
            self._set_status("This video has no audio track, so there is nothing to transcribe.", "warn")
        self._update_start()

    def choose_out_dir(self):
        start = str(self.custom_out or (self.video.parent if self.video else Path.home()))
        d = QFileDialog.getExistingDirectory(self, "Choose output folder", start)
        if d:
            self.custom_out = Path(d)
            self._update_out_label()
            self._save_settings()

    def reset_out_dir(self):
        self.custom_out = None
        self._update_out_label()
        self._save_settings()

    def download_models(self):
        missing = self._missing()
        if not missing:
            return
        total = sum(m.size_gb for m in missing)
        names = "\n".join(f"  •  {m.label}   ({m.repo})" for m in missing)
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Question)
        msg.setWindowTitle("One-time model download")
        msg.setText(f"Download {human_gb(total)} of model files from huggingface.co?")
        msg.setInformativeText(
            f"{names}\n\nThis is the only time the app uses the internet. It downloads model "
            "weights only; nothing from your computer is uploaded. After this, you can even "
            "turn Wi-Fi off and the app keeps working.")
        msg.setStandardButtons(QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Ok)
        msg.button(QMessageBox.StandardButton.Ok).setText("Download")
        if msg.exec() != QMessageBox.StandardButton.Ok:
            return
        self._set_busy(True)
        self.dl_button.hide()
        self.dl_cancel.show()
        self.progress.setValue(0)
        self._set_status("Downloading models…")
        self.downloader.start(missing)

    def _dl_progress(self, spec: ModelSpec, got: int, expected: int):
        frac = min(1.0, got / max(expected, 1))
        self.progress.setValue(int(frac * 1000))
        self.dl_label.setText(f"{spec.label.split(' —')[0]}: {got/1e9:.2f} GB")

    def _dl_finished(self, failed: list[str]):
        self.dl_cancel.hide()
        self._set_busy(False)
        self.progress.setValue(0)
        self.dl_label.setText("")
        self.refresh_models()
        if failed:
            self._set_status("Some downloads failed. Check the log and try again.", "warn")
        elif not self._missing():
            self._set_status("Models ready. Processing runs fully offline from now on.", "ok")

    def start(self):
        if self.video is None or self.info is None:
            return
        out_dir = self.custom_out or self.video.parent
        opts = pipeline.Options(
            video=self.video, out_dir=out_dir,
            whisper=self._spec(self.whisper_combo), translator=self._spec(self.translator_combo),
            language=self.lang, mode="soft" if self.mode_soft.isChecked() else "burn",
            size=self.size_combo.currentData(),
        )
        self.result = None
        self.reveal_button.hide()
        self.open_button.hide()
        self._set_busy(True)
        self.start_button.hide()
        self.cancel_button.show()
        self.progress.setValue(0)
        self._log(f"Starting: English → {opts.language.name}, {opts.whisper.key} + {opts.translator.key}, mode={opts.mode}, size={opts.size}")
        self.worker = Worker(opts)
        self.worker.progress.connect(self._on_progress)
        self.worker.log.connect(self._log)
        self.worker.done.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.cancelled.connect(self._on_cancelled)
        self.worker.start()

    def cancel(self):
        if self.worker:
            self.cancel_button.setEnabled(False)
            self._set_status("Cancelling…")
            self.worker.cancel()

    def _on_progress(self, frac: float, msg: str):
        self.progress.setValue(int(frac * 1000))
        if msg:
            self._set_status(msg)

    def _finish_common(self):
        self.cancel_button.hide()
        self.cancel_button.setEnabled(True)
        self.start_button.show()
        self._set_busy(False)
        self.worker = None

    def _on_done(self, r: pipeline.Result):
        self.result = r
        self._finish_common()
        self.progress.setValue(1000)
        mins, secs = divmod(int(r.seconds), 60)
        self._set_status(f"Done in {mins}:{secs:02d}  ·  {r.n_cues} subtitles  ·  {r.video_out.name}", "ok")
        self._log(f"Output: {r.video_out}")
        self.reveal_button.show()
        self.open_button.show()

    def _on_failed(self, msg: str):
        self._finish_common()
        self.progress.setValue(0)
        self._set_status("Failed: " + msg.splitlines()[0][:160], "warn")

    def _on_cancelled(self):
        self._finish_common()
        self.progress.setValue(0)
        self._set_status("Cancelled.")

    def reveal(self):
        if self.result:
            subprocess.Popen(["open", "-R", str(self.result.video_out)])

    def open_video(self):
        if self.result:
            subprocess.Popen(["open", str(self.result.video_out)])

    def closeEvent(self, e):
        if self.worker and self.worker.isRunning():
            if QMessageBox.question(self, "Quit?", "A video is still being processed. Quit anyway?") \
                    != QMessageBox.StandardButton.Yes:
                e.ignore()
                return
            self.worker.cancel()
            self.worker.wait(3000)
        self.downloader.cancel()
        self._save_settings()
        e.accept()


def main() -> int:
    QApplication.setApplicationName(APP_NAME)
    QApplication.setApplicationDisplayName(APP_NAME)
    QApplication.setApplicationVersion(__version__)
    app = QApplication(sys.argv)
    icon = ROOT / "assets" / "icon.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    w = MainWindow()
    w.show()
    if len(sys.argv) > 1 and Path(sys.argv[1]).exists():
        w.set_video(sys.argv[1])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
