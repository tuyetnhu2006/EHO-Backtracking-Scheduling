"""Optional desktop host for the local planner and the team's PyQt6 pages."""
import json
from pathlib import Path
from threading import Thread

from PyQt6.QtCore import QDate, QObject, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (QApplication, QMessageBox, QFileDialog, QHBoxLayout, QPushButton,
                             QVBoxLayout, QWidget)

from main import MainWindow
from gui.algorithm_view import add_algorithm_button, make_draft


class WindowBar(QWidget):
    def __init__(self, host, back):
        super().__init__()
        self.setFixedHeight(40)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setStyleSheet("""
            QPushButton { background: transparent; border: none; color: white; font-size: 21px; }
            QPushButton:hover { background: #35477d; }
            QPushButton#close:hover { background: #bf2445; }
        """)
        for glyph, title, command in (
            ("‹", "Quay lại", back), ("−", "Thu nhỏ", host.showMinimized),
            ("□", "Phóng to hoặc khôi phục", self.toggle), ("×", "Đóng", host.close)
        ):
            button = QPushButton(glyph)
            button.setToolTip(title)
            button.setAccessibleName(title)
            button.setFixedSize(60, 40)
            button.clicked.connect(command)
            layout.addWidget(button)
            if glyph == "‹":
                layout.addStretch()
            if glyph == "×":
                button.setObjectName("close")

    def toggle(self):
        window = self.window()
        if window.isMaximized():
            window.showNormal()
        else:
            window.showMaximized()

    def mouseDoubleClickEvent(self, event):
        self.toggle()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.window().windowHandle().startSystemMove()


class Navigation(QObject):
    select = pyqtSignal(int)
    algorithm_complete = pyqtSignal(object)
    draft_requested = pyqtSignal(object)


def run(server, url):
    app = QApplication(["Coffee"])
    app.setFont(QFont("Segoe UI", 10))
    host = QWidget()
    host.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
    host.setObjectName("planner")
    host.setStyleSheet("#planner { background: #1e285d; }")
    host.setWindowTitle("Hệ thống xếp lịch quán cà phê")
    host.resize(1536, 1024)
    layout = QVBoxLayout(host)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    # The same header and sidebar stay mounted for all six pages.
    team = MainWindow()
    nav = Navigation(host)
    web = QWebEngineView()
    web.page().setBackgroundColor(QColor("#EEF2F7"))
    team.stack.addWidget(web)
    server.embedded = True
    server.times = team.shift_page.SHIFT_TIMES
    server.request_draft = lambda state, name, version: nav.draft_requested.emit((state, name, version))

    def show_screen(index):
        team.stack.setCurrentIndex(index)

    def show_planner():
        team.stack.setCurrentWidget(web)

    def sync_algorithm_result(payload):
        team.preview_algorithm_result(payload)

    def import_draft(request):
        state, name, version = request
        if state.version != version or state.running or name not in state.results:
            return
        page = team.schedule_page
        try:
            employees = [(person["name"], person["skills"][0]) for person in team.employee_page.employees]
            week = make_draft(state.data, state.results[name], page.published_weeks, employees,
                              team.shift_page.SHIFT_TIMES, page.STAFF_PER_SHIFT, page.MAX_SHIFTS_PER_WEEK)
        except ValueError as error:
            QMessageBox.warning(host, "Không thể nhập bản nháp", str(error))
            return
        schedules = dict(page.schedules)
        schedules.update(week)
        page.apply_algorithm_result(state.data, schedules, name, state.results[name])
        show_screen(3)

    def back():
        if team.stack.currentWidget() is not web:
            show_planner()
        elif web.url().path() in ("/edit", "/preview", "/save", "/staff"):
            web.setUrl(QUrl(url))

    def save(download):
        target, _ = QFileDialog.getSaveFileName(host, "Lưu tệp", download.suggestedFileName())
        if target:
            path = Path(target)
            download.setDownloadDirectory(str(path.parent))
            download.setDownloadFileName(path.name)
            download.accept()
        else:
            download.cancel()

    nav.select.connect(show_screen)
    nav.algorithm_complete.connect(sync_algorithm_result)
    nav.draft_requested.connect(import_draft)
    team.btn_algorithm.clicked.connect(show_planner)
    server.open_screen = nav.select.emit
    server.on_algorithm_complete = nav.algorithm_complete.emit
    layout.addWidget(WindowBar(host, back))
    layout.addWidget(team)
    show_planner()
    web.page().profile().downloadRequested.connect(save)
    Thread(target=server.serve_forever, daemon=True).start()
    web.setUrl(QUrl(url))
    host.showMaximized()
    try:
        return app.exec()
    finally:
        server.shutdown()
