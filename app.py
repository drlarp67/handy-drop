"""Oberflaeche von Handy-Drop. Start: python app.py"""
import atexit
import ctypes
import io
import os
import subprocess
import sys
import threading
import time

from PySide6.QtCore import QEasingCurve, QObject, QRectF, QRunnable, Qt, QThreadPool, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox,
                               QPushButton, QScrollArea, QVBoxLayout, QWidget)

import handydrop as core

INK, CARD, LINE = "#11131a", "#1a1d27", "#2b3040"
TEXT, DIM = "#f3f4f8", "#9ba2b5"
BLUE, DEEP = "#9aadf6", "#5a72e0"  # Ultramarin wie das iPhone 16
GOOD, BAD = "#7fd8a6", "#ff8f8a"

STYLE = f"""
* {{ font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: 14px; color: {TEXT}; }}
#window, QDialog, QMessageBox {{ background: {INK}; }}
QLabel {{ background: transparent; }}
#brand {{ font-family: 'Segoe UI Variable Display', 'Segoe UI'; font-size: 20px; font-weight: 600; }}
#dim {{ color: {DIM}; font-size: 13px; }}
#row {{ background: {CARD}; border-radius: 12px; }}
QScrollArea, #list {{ background: transparent; border: none; }}
QPushButton {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 9px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {BLUE}; }}
QPushButton:focus {{ border: 1px solid {BLUE}; }}
QPushButton:pressed {{ background: {LINE}; }}
#turbo:checked {{ background: {BLUE}; color: {INK}; border-color: {BLUE}; }}
#primary {{ background: {BLUE}; color: {INK}; border-color: {BLUE}; font-weight: 600; }}
QPushButton:disabled {{ background: {LINE}; color: {DIM}; border-color: {LINE}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; height: 0; }}
"""

SETUP = [
    ("App aufs iPhone spielen", "iPhone anstecken und entsperren. In iloader auf „IPA importieren“ klicken und Handy-Drop.ipa auswählen. "
                                "Nach 7 Tagen läuft die App ab, dann dort einfach nochmal aufspielen."),
    ("App erlauben", "Am iPhone: Einstellungen → Datenschutz & Sicherheit → Entwicklermodus einschalten. Danach unter "
                     "Allgemein → VPN und Geräteverwaltung deiner Apple-ID vertrauen."),
    ("Einmal öffnen", "Handy-Drop am iPhone öffnen und den Zugriff auf Fotos erlauben. Fertig."),
]


def draw_phone(p, box, fill, done=False):
    """Zeichnet ein iPhone; fill (0..1) ist der Fuellstand des Bildschirms."""
    w = box.width()
    p.setPen(QPen(QColor(BLUE), max(1.5, w * .025)))
    p.setBrush(QColor("#0c0e14"))
    p.drawRoundedRect(box, w * .19, w * .19)
    screen = box.adjusted(w * .06, w * .06, -w * .06, -w * .06)
    clip = QPainterPath()
    clip.addRoundedRect(screen, w * .14, w * .14)
    p.save()
    p.setClipPath(clip)
    if fill > 0:
        level = QRectF(screen)
        level.setTop(screen.bottom() - screen.height() * fill)
        g = QLinearGradient(screen.topLeft(), screen.bottomLeft())
        g.setColorAt(0, QColor(BLUE))
        g.setColorAt(1, QColor(DEEP))
        p.fillRect(level, g)
    p.restore()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#000000"))
    p.drawRoundedRect(QRectF(box.center().x() - w * .15, screen.top() + w * .05, w * .3, w * .085), w * .043, w * .043)
    c, u = screen.center(), w * .13
    mark = QPainterPath()
    if done:
        mark.moveTo(c.x() - u, c.y())
        mark.lineTo(c.x() - u * .25, c.y() + u * .75)
        mark.lineTo(c.x() + u * 1.1, c.y() - u * .8)
    else:
        mark.moveTo(c.x(), c.y() - u * 1.2)
        mark.lineTo(c.x(), c.y() + u)
        mark.moveTo(c.x() - u * .85, c.y() + u * .2)
        mark.lineTo(c.x(), c.y() + u)
        mark.lineTo(c.x() + u * .85, c.y() + u * .2)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(TEXT), w * .045, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(mark)


def app_icon():
    icon = QIcon()
    for size in (16, 32, 48, 256):
        pix = QPixmap(size, size)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        draw_phone(p, QRectF(size * .24, size * .03, size * .52, size * .94), .6)
        p.end()
        icon.addPixmap(pix)
    return icon


class Hero(QWidget):
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedHeight(236)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.fill, self.hot, self.done = 0.0, False, False
        self.setAccessibleName("Fotos und Videos auswählen")
        self.anim = QVariantAnimation(self, duration=260, easingCurve=QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._tick)
        self.title = QLabel("Fotos und Videos\nhier reinziehen")
        self.title.setStyleSheet("font-family: 'Segoe UI Variable Display', 'Segoe UI'; font-size: 28px; font-weight: 600;")
        self.sub = QLabel("oder klicken und auswählen")
        self.sub.setStyleSheet(f"color: {DIM}; font-size: 15px;")
        for label in (self.title, self.sub):
            label.setWordWrap(True)
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
        box = QVBoxLayout(self)
        box.setContentsMargins(32, 24, 190, 24)
        box.setSpacing(8)
        box.addStretch()
        box.addWidget(self.title)
        box.addWidget(self.sub)
        box.addStretch()

    def _tick(self, value):
        self.fill = value
        self.update()

    def show_state(self, title, sub, fill, done=False):
        self.title.setText(title)
        self.sub.setText(sub)
        self.done = done
        if self.anim.endValue() != fill:
            self.anim.stop()
            self.anim.setStartValue(float(self.fill))
            self.anim.setEndValue(float(fill))
            self.anim.start()
        self.update()

    def set_hot(self, hot):
        self.hot = hot
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.hot or self.hasFocus()
        p.setPen(QPen(QColor(BLUE if active else LINE), 2, Qt.SolidLine if self.hot else Qt.DashLine))
        p.setBrush(QColor("#232941" if self.hot else CARD))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 20, 20)
        h = self.height() - 44
        draw_phone(p, QRectF(self.width() - 44 - h * .49, 22, h * .49, h), self.fill, self.done)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(e)


class Bar(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(4)
        self.value, self.color = 0.0, BLUE

    def set(self, value, color):
        self.value, self.color = value, color
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(LINE))
        p.drawRoundedRect(self.rect(), 2, 2)
        if self.value > 0:
            p.setBrush(QColor(self.color))
            p.drawRoundedRect(QRectF(0, 0, max(4, self.width() * self.value), 4), 2, 2)


class Elided(QLabel):
    """Kuerzt lange Dateinamen in der Mitte, damit die Endung sichtbar bleibt."""

    def __init__(self, text):
        super().__init__()
        self.full = text
        self.setToolTip(text)
        self.setTextFormat(Qt.PlainText)
        self.setMinimumWidth(60)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.setText(self.fontMetrics().elidedText(self.full, Qt.ElideMiddle, self.width()))


class Row(QFrame):
    def __init__(self, job, retry):
        super().__init__(objectName="row")
        self.job, self.start, self.speed, self.shrunk = job, None, "", ""
        self.sent, self.finished, self.failed, self.in_photos = 0.0, False, False, False
        self.thumb = QLabel(alignment=Qt.AlignCenter)
        self.thumb.setFixedSize(48, 48)
        self.thumb.setStyleSheet(f"background: {LINE}; border-radius: 8px;")
        self.state = QLabel("In der Warteschlange", objectName="dim", alignment=Qt.AlignRight | Qt.AlignVCenter)
        self.state.setTextFormat(Qt.PlainText)
        self.bar = Bar()
        self.again = QPushButton("Nochmal")
        self.again.clicked.connect(retry)
        self.again.hide()
        top = QHBoxLayout()
        top.addWidget(Elided(job.source.name), 1)
        top.addWidget(self.state)
        mid = QVBoxLayout()
        mid.setSpacing(8)
        mid.addStretch()
        mid.addLayout(top)
        mid.addWidget(self.bar)
        mid.addStretch()
        line = QHBoxLayout(self)
        line.setContentsMargins(10, 10, 14, 10)
        line.setSpacing(12)
        line.addWidget(self.thumb)
        line.addLayout(mid, 1)
        line.addWidget(self.again)

    def show_state(self, text, part, finished):
        self.finished, self.failed = finished, finished and part is None
        if self.job.turbo and self.job.original > self.job.size + 1e6:
            self.shrunk = f"  ·  Turbo: {self.job.original / 1e6:.0f} → {self.job.size / 1e6:.0f} MB"
        sending = text == "Sende"
        self.in_photos = text == "In Fotos"
        self.sent = 1.0 if finished else part if sending else 0.0
        color = BAD if self.failed else GOOD if finished else DIM
        if sending:
            self.measure(part)
        elif not finished:
            self.start, self.speed = None, ""
        if finished and not self.failed:
            text = ("In Fotos" if self.in_photos else "Auf dem iPhone") + self.speed + self.shrunk
        elif part and not finished:
            text = f"{text}  {part:.0%}{self.speed}"
        if len(text) > 60:
            self.state.setToolTip(text)
            text = text[:59] + "…"
        self.state.setText(text)
        self.state.setStyleSheet(f"color: {color};")
        self.bar.set(1.0 if finished else part or 0.0, color if finished else BLUE if sending else DIM)
        self.again.setVisible(self.failed)

    def measure(self, part):
        now = time.monotonic()
        if self.start is None or part < self.start[1]:  # neuer Anlauf nach Abbruch
            self.start, self.speed = (now, part, self.job.size), ""
        began, first, size = self.start
        if now - began > 0.5:  # bei winzigen Dateien waere der Wert geraten
            self.speed = f"  ·  {(part - first) * size / (now - began) / 1e6:.0f} MB/s"

    def set_thumb(self, image):
        pix = QPixmap(96, 96)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(0, 0, 96, 96, 16, 16)
        p.setClipPath(clip)
        p.drawImage(0, 0, image)
        p.end()
        pix.setDevicePixelRatio(2)
        self.thumb.setPixmap(pix)


class Bridge(QObject):
    """Bringt Meldungen aus den Hintergrund-Threads sicher in die Oberflaeche."""
    report = Signal(object, str, object, bool)
    status = Signal(str)
    call = Signal(object)
    thumb = Signal(object, QImage)


class Thumb(QRunnable):
    def __init__(self, job, bridge):
        super().__init__()
        self.job, self.bridge = job, bridge

    def run(self):
        try:
            path = self.job.source
            if path.suffix.lower() in core.VIDEO:
                data = subprocess.run(
                    ["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-frames:v", "1", "-vf",
                     "scale=96:96:force_original_aspect_ratio=increase,crop=96:96", "-f", "image2pipe", "-c:v", "png", "-"],
                    capture_output=True, timeout=20, creationflags=core.NO_WINDOW).stdout
            else:
                import pillow_heif
                from PIL import Image, ImageOps
                pillow_heif.register_heif_opener()
                with Image.open(path) as im:
                    im.draft("RGB", (192, 192))
                    buf = io.BytesIO()
                    ImageOps.fit(ImageOps.exif_transpose(im).convert("RGBA"), (96, 96)).save(buf, "PNG")
                data = buf.getvalue()
            image = QImage.fromData(data)
            if not image.isNull():
                self.bridge.thumb.emit(self.job, image)
        except Exception:
            pass  # ohne Vorschau geht's genauso


def show_ipa():
    """Oeffnet den Ordner mit markierter App-Datei, zum Reinladen in iloader."""
    subprocess.Popen(f'explorer /select,"{core.IPA}"')


class Setup(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("iPhone einrichten")
        self.setFixedWidth(500)
        box = QVBoxLayout(self)
        box.setContentsMargins(28, 24, 28, 24)
        box.setSpacing(16)
        box.addWidget(QLabel("Einmal einrichten, dann läuft's", objectName="brand"))
        for i, (title, text) in enumerate(SETUP, 1):
            line = QHBoxLayout()
            line.setSpacing(14)
            number = QLabel(str(i), alignment=Qt.AlignCenter)
            number.setFixedSize(28, 28)
            number.setStyleSheet(f"background: {LINE}; color: {BLUE}; border-radius: 14px; font-weight: 600;")
            words = QVBoxLayout()
            words.setSpacing(2)
            head = QLabel(title)
            head.setStyleSheet("font-weight: 600;")
            body = QLabel(text, objectName="dim", wordWrap=True)
            words.addWidget(head)
            words.addWidget(body)
            words.addStretch()
            line.addWidget(number, 0, Qt.AlignTop)
            line.addLayout(words, 1)
            box.addLayout(line)
            if i == 1:
                show = QPushButton("Handy-Drop.ipa zeigen", objectName="primary", autoDefault=False)
                show.clicked.connect(show_ipa)
                words.insertSpacing(2, 6)
                words.insertWidget(3, show, 0, Qt.AlignLeft)
        ok = QPushButton("Schließen", autoDefault=False)
        ok.clicked.connect(self.accept)
        box.addWidget(ok, 0, Qt.AlignRight)

class Window(QWidget):
    def __init__(self, connect=None):
        super().__init__(objectName="window")
        self.setWindowTitle("Handy-Drop")
        self.setWindowIcon(app_icon())
        self.resize(720, 680)
        self.setMinimumSize(540, 460)
        self.setAcceptDrops(True)
        self.rows, self.message = {}, ""
        self.pool = QThreadPool(self, maxThreadCount=2)

        setup = QPushButton("iPhone einrichten")
        setup.clicked.connect(lambda: Setup(self).exec())
        head = QHBoxLayout()
        head.addWidget(QLabel("Handy-Drop", objectName="brand"))
        head.addStretch()
        self.turbo = QPushButton("Turbo", objectName="turbo", checkable=True, checked=bool(core.load().get("turbo")))
        self.turbo.setToolTip("Große Videos werden vor dem Senden auf 720p mit 30 Bildern verkleinert.\n"
                              "Viel schneller drüben, aber schlechtere Qualität. Das Original am PC bleibt, wie es ist.")
        self.turbo.toggled.connect(self.set_turbo)
        head.addWidget(self.turbo)
        head.addWidget(setup)
        self.hero = Hero()
        self.hero.clicked.connect(self.choose)
        self.count = QLabel(objectName="dim")
        self.clear = QPushButton("Liste aufräumen")
        self.clear.clicked.connect(self.clear_done)
        self.tools = QWidget()
        tools = QHBoxLayout(self.tools)
        tools.setContentsMargins(4, 0, 0, 0)
        tools.addWidget(self.count)
        tools.addStretch()
        tools.addWidget(self.clear)
        self.tools.hide()
        inner = QWidget(objectName="list")
        self.list = QVBoxLayout(inner)
        self.list.setContentsMargins(0, 0, 4, 0)
        self.list.setSpacing(8)
        self.list.addStretch()
        self.scroll = QScrollArea(widgetResizable=True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setWidget(inner)
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 18, 24, 20)
        box.setSpacing(14)
        box.addLayout(head)
        box.addWidget(self.hero)
        box.addWidget(self.tools)
        box.addWidget(self.scroll, 1)

        self.bridge = b = Bridge()
        b.report.connect(self.on_report)
        b.status.connect(self.on_status)
        b.call.connect(lambda work: work())
        b.thumb.connect(lambda job, image: job in self.rows and self.rows[job].set_thumb(image))
        self.worker = core.Worker(b.report.emit, b.status.emit, self.confirm, connect or core.open_iphone)
        self.worker.start()
        self.setFocus()  # kein Knopf soll beim Start markiert sein

    def in_ui(self, work):
        """Aus einem Hintergrund-Thread: fragt im Fenster nach und wartet auf die Antwort."""
        done, answer = threading.Event(), []

        def run():
            try:
                answer.append(work())
            finally:
                done.set()
        self.bridge.call.emit(run)
        done.wait()
        return answer[0] if answer else None

    def top(self):
        return QApplication.activeModalWidget() or self

    def confirm(self, serial):
        def ask():
            box = QMessageBox(self.top())
            box.setWindowTitle("Neues iPhone")
            box.setText(f"Ist das dein iPhone 16? (Endung {serial[-4:]})\n\nBei „Nein“ lasse ich es in Ruhe.")
            yes = box.addButton("Ja, das ist meins", QMessageBox.YesRole)
            box.addButton("Nein", QMessageBox.NoRole)
            box.exec()
            return box.clickedButton() is yes
        return self.in_ui(ask)

    def set_turbo(self, on):
        core.save(turbo=on)
        self.refresh()

    def choose(self):
        kinds = " ".join("*" + e for e in sorted(core.SUPPORTED))
        files, _ = QFileDialog.getOpenFileNames(self, "Fotos und Videos auswählen", "", f"Fotos und Videos ({kinds})")
        self.add(files)

    def add(self, paths):
        for path in core.expand(paths):
            job = core.Job(path, self.turbo.isChecked())
            row = Row(job, lambda _=False, j=job: self.retry(j))
            self.rows[job] = row
            self.list.insertWidget(self.list.count() - 1, row)
            self.pool.start(Thumb(job, self.bridge))
            self.worker.todo.put(job)
        self.refresh()

    def retry(self, job):
        self.rows[job].show_state("In der Warteschlange", 0, False)
        self.worker.todo.put(job)
        self.refresh()

    def clear_done(self):
        for job in [j for j, r in self.rows.items() if r.finished]:
            self.rows.pop(job).deleteLater()
        self.refresh()

    def on_report(self, job, text, part, finished):
        if job in self.rows:
            self.rows[job].show_state(text, part, finished)
            self.refresh()

    def on_status(self, text):
        self.message = text
        self.refresh()

    def refresh(self):
        rows = list(self.rows.values())
        self.tools.setVisible(bool(rows))
        self.clear.setVisible(any(r.finished for r in rows))
        failed = sum(r.failed for r in rows)
        sent = sum(r.finished and not r.failed for r in rows)
        total = len(rows) - failed
        self.count.setText(f"{len(rows)} {'Datei' if len(rows) == 1 else 'Dateien'}"
                           + (f", {failed} nicht gesendet" if failed else ""))
        if not rows:
            self.hero.show_state("Fotos und Videos\nhier reinziehen", "Turbo: große Videos kommen kleiner an (720p)" if self.turbo.isChecked()
                                 else "oder klicken und auswählen", 0)
        elif all(r.finished for r in rows):
            if sent:
                saved = sum(r.in_photos for r in rows)
                where = "in Fotos" if saved == sent else "drüben"
                title = f"{sent} von {len(rows)} {where}" if failed else f"Alles {where}"
                hint = ("Du kannst das Kabel abziehen." if saved == sent
                        else "Öffne Handy-Drop am iPhone, dann landet alles in Fotos.")
                self.hero.show_state(title, hint, sent / len(rows), not failed)
            else:
                self.hero.show_state("Das hat nicht geklappt", "Der Grund steht unten bei der Datei.", 0)
        else:
            self.hero.show_state(f"{sent} von {total} drüben", self.message or "Wird vorbereitet",
                                 sum(r.sent for r in rows if not r.failed) / total)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self.hero.set_hot(True)

    def dragLeaveEvent(self, _):
        self.hero.set_hot(False)

    def dropEvent(self, e):
        self.hero.set_hot(False)
        e.setDropAction(Qt.CopyAction)
        e.accept()
        self.add([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    def closeEvent(self, e):
        if any(not r.finished for r in self.rows.values()):
            box = QMessageBox(self)
            box.setWindowTitle("Handy-Drop beenden")
            box.setText("Es ist noch nicht alles auf dem iPhone. Trotzdem beenden?")
            quit_ = box.addButton("Beenden", QMessageBox.DestructiveRole)
            box.addButton("Weiter senden", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is not quit_:
                e.ignore()


def main():
    if sys.platform == "win32":  # eigenes Symbol in der Taskleiste statt dem von Python
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("handydrop")
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    window = Window()
    window.show()
    code = app.exec()
    atexit._run_exitfuncs()
    os._exit(code)  # Fenster zu = wirklich Schluss, auch mit laufenden Hintergrund-Threads


if __name__ == "__main__":
    main()
