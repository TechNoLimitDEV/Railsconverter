"""Windows desktop frontend for ZDSimulator conversion."""

import sys
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from exporter import convert
from zds import read


class Worker(QThread):
    success = Signal(dict)
    failure = Signal(str)

    def __init__(self, source, target=None):
        super().__init__()
        self.source, self.target = source, target

    def run(self):
        try:
            self.success.emit(
                convert(self.source, self.target) if self.target else read(self.source)
            )
        except Exception as error:
            self.failure.emit(str(error))


class Profile(QWidget):
    track = None

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#101f30"))
        w, h = self.width(), self.height()
        p.setPen(QColor("#223549"))
        for x in range(0, w, 48):
            p.drawLine(x, 0, x, h)
        for y in range(0, h, 26):
            p.drawLine(0, y, w, y)
        if not self.track:
            p.setPen(QColor("#9bb0c8"))
            p.drawText(
                self.rect(), Qt.AlignCenter, "Здесь появится профиль первого пути"
            )
            return
        pts = self.track["points"]
        low, high = min(q[1] for q in pts), max(q[1] for q in pts)

        def location(q):
            return (
                12 + (w - 24) * q[3] / pts[-1][3],
                (
                    h / 2
                    if low == high
                    else h - 24 - (h - 48) * (q[1] - low) / (high - low)
                ),
            )

        line = QPainterPath()
        line.moveTo(*location(pts[0]))
        for q in pts[1:]:
            line.lineTo(*location(q))
        p.setPen(QPen(QColor("#5ae3c1"), 2))
        p.drawPath(line)
        for signal in self.track["signals"]:
            x, y = location(pts[signal["index"]])
            p.fillRect(int(x) - 1, int(y) - 9, 3, 10, QColor("#ffd186"))
        p.setPen(QColor("#b2c5d8"))
        p.drawText(12, 16, f"Путь 1   /   высота {low:.1f} – {high:.1f} м")
        p.drawText(w - 110, h - 7, f"{pts[-1][3] / 1000:.2f} км")


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("RailsConverter   •   0.1.0")
        self.setMinimumSize(740, 570)
        self.resize(850, 630)
        self.worker = None
        self.valid = False
        self.saved = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 26)
        layout.setSpacing(12)
        layout.addWidget(
            QLabel('<span style="color:#5ae3c1">TECHNOLIMITDEV</span>　 /　 0.1.0')
        )
        layout.addWidget(
            QLabel(
                '<span style="font-size:28px"><b>RailsConverter</b></span> &nbsp; &nbsp; ZDSimulator　 →　 Open Rails / MSTS'
            )
        )
        self.paths = QFrame()
        paths = QVBoxLayout(self.paths)
        paths.setContentsMargins(0, 0, 0, 0)
        self.inputs = []
        for title, fn in [
            ("Исходный маршрут ZDSimulator", self.source),
            ("Новая папка результата", self.destination),
        ]:
            paths.addWidget(QLabel(title))
            row = QHBoxLayout()
            field = QLineEdit()
            field.setPlaceholderText(
                "Каталог с route1.trk"
                if not self.inputs
                else "Выберите папку для сохранения"
            )
            field.setReadOnly(not self.inputs)
            field.textChanged.connect(self.validate)
            self.inputs.append(field)
            row.addWidget(field)
            button = QPushButton("Обзор…")
            button.clicked.connect(fn)
            row.addWidget(button)
            paths.addLayout(row)
        layout.addWidget(self.paths)
        self.summary = QLabel("Главные пути   /   продольный профиль   /   светофоры")
        layout.addWidget(self.summary)
        self.profile = Profile()
        self.profile.setMinimumHeight(96)
        layout.addWidget(self.profile, 1)
        self.status = QLabel(
            "Выберите папку маршрута. Исходные файлы останутся без изменений."
        )
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(44)
        layout.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setFixedHeight(4)
        self.bar.setTextVisible(False)
        layout.addWidget(self.bar)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.show_folder = QPushButton("Открыть результат")
        self.show_folder.setEnabled(False)
        self.show_folder.clicked.connect(self.open_folder)
        row.addWidget(self.show_folder)
        row.addStretch()
        self.action = QPushButton("Конвертировать   →")
        self.action.setObjectName("primary")
        self.action.setEnabled(False)
        self.action.clicked.connect(self.start)
        row.addWidget(self.action)
        self.setStyleSheet("""
            QWidget {font:14px "Segoe UI";background:#0b1521;color:#e4eef9}
            QPushButton,QLineEdit {padding:10px 14px;border:1px solid #2a4056;border-radius:7px;background:#142538}
            QLineEdit:focus,QPushButton:hover {border-color:#5ae3c1}
            QPushButton#primary {background:#5ae3c1;color:#092531;font-weight:600}
            QPushButton:disabled,QPushButton#primary:disabled {color:#879cb1;background:#162333}
            QProgressBar {background:#213549;border:0} QProgressBar::chunk {background:#5ae3c1}
        """)

    def validate(self):
        if len(self.inputs) < 2:
            return
        self.action.setEnabled(
            self.valid and self.worker is None and bool(self.inputs[1].text().strip())
        )

    def source(self):
        name = QFileDialog.getExistingDirectory(self, "Маршрут ZDSimulator")
        if name:
            self.load(Path(name))

    def load(self, path):
        self.valid = False
        self.saved = None
        self.show_folder.setEnabled(False)
        self.inputs[0].setText(str(path))
        self.inputs[1].setText(str(path.parent / (path.name + "_OR")))
        self.summary.setText("Проверка секций…")
        self.profile.track = None
        self.profile.update()
        self.process(Worker(path), self.analyzed, "Читаю файлы ZDSimulator…")

    def destination(self):
        name = QFileDialog.getExistingDirectory(self, "Где сохранить новую папку")
        if name:
            self.inputs[1].setText(
                str(Path(name) / (Path(self.inputs[0].text()).name + "_OR"))
            )

    def analyzed(self, data):
        self.valid = True
        tracks = data["tracks"]
        self.profile.track = tracks[0]
        self.profile.update()
        self.summary.setText(
            f"Путей   {len(tracks)}      •      Секций   {sum(len(t['points']) - 1 for t in tracks)}"
            f"      •      Сигналов   {sum(len(t['signals']) for t in tracks)}"
            f"      •      Предупреждений   {len(data['warnings'])}"
        )
        self.status.setText(
            "Переносятся главные пути. Без боковых путей и оригинальных моделей. "
            f"Пропускается файлов в корне маршрута — {len(data['skipped'])}. Подробности в report.json."
        )

    def start(self):
        self.show_folder.setEnabled(False)
        self.saved = Path(self.inputs[1].text()).resolve()
        self.process(
            Worker(Path(self.inputs[0].text()), self.saved),
            self.done,
            "Переношу маршрут…",
        )

    def process(self, worker, callback, message):
        self.worker = worker
        self.paths.setEnabled(False)
        self.validate()
        self.status.setText(message)
        self.bar.setRange(0, 0)
        worker.success.connect(callback)
        worker.failure.connect(self.failed)
        worker.finished.connect(self.finished)
        worker.start()

    def failed(self, error):
        self.status.setText(error)
        if not self.valid:
            self.summary.setText("Маршрут не прочитан")

    def done(self, summary):
        self.status.setText(
            f"Готово. Тайлов — {summary['tiles']}, сигналов — {summary['items']}. "
            "Проверьте report.json перед открытием в симуляторе."
        )
        self.show_folder.setEnabled(True)

    def finished(self):
        self.bar.setRange(0, 100)
        self.bar.setValue(100 if self.show_folder.isEnabled() else 0)
        self.paths.setEnabled(True)
        self.worker.deleteLater()
        self.worker = None
        self.validate()

    def open_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.saved)))

    def closeEvent(self, event):
        if self.worker is not None:
            self.status.setText("Дождитесь завершения операции.")
            event.ignore()
        else:
            event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = Window()
    win.show()
    if "--smoke-test" in sys.argv:
        app.processEvents()
        sys.exit(0)
    sys.exit(app.exec())
