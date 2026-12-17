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


def connect_planner(team, web, url, show_planner):
    def open_page(path):
        show_planner()
        if not web.page().isLoading() or web.url().query() != "running=1":
            web.setUrl(QUrl(url + path))

    def shortcut(page, row, key, text, action):
        button = QPushButton(text)
        button.setObjectName("SecondaryButton")
        button.clicked.connect(action)
        page.layout().itemAt(row).layout().addWidget(button)
        setattr(page, key, button)

    shortcut(team.dashboard_page, 0, "planner_button", "Thiết lập thuật toán", show_planner)
    shortcut(team.employee_page, 1, "planner_button", "Dùng để xếp ca", lambda: open_page("/staff"))
    team.employee_page.planner_button.setStyleSheet(team.employee_page.clear_btn.styleSheet())
    team.employee_page.planner_button.setMinimumHeight(45)
    shortcut(team.shift_page, 0, "planner_button", "Nhu cầu xếp ca", lambda: open_page("/preview"))


class DraftBridge(QObject):
    requested = pyqtSignal(object, str, str)

    def __init__(self, team):
        super().__init__(team)
        self.team = team
        self.requested.connect(self.import_draft)

    def import_draft(self, state, name, version):
        page = self.team.schedule_page
        try:
            with state.lock:
                if version != state.version or state.running:
                    raise ValueError("Kết quả đã thay đổi. Hãy chọn lại lịch.")
                start = state.data["startDate"]
                week = make_draft(state.data, state.results[name], page.published_weeks,
                                  page.EMPLOYEES, state.times, page.STAFF_PER_SHIFT,
                                  page.MAX_SHIFTS_PER_WEEK)
            question = f"Dùng lịch {name} cho tuần {start}? Bản nháp hiện tại sẽ được thay thế."
            if QMessageBox.question(self.team, "Nhập bản nháp", question) != QMessageBox.StandardButton.Yes:
                return
            if page.SCHEDULE_FILE.exists():
                saved = json.loads(page.SCHEDULE_FILE.read_text(encoding="utf-8-sig"))
                if start in saved["published_weeks"]:
                    raise ValueError("Tuần này đã công bố.")
            if start in self.team.shift_page.published_weeks or version != state.version:
                raise ValueError("Tuần đã công bố hoặc kết quả đã thay đổi.")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            QMessageBox.warning(self.team, "Không thể nhập bản nháp", str(exc))
            return
        page.schedules.update(week)
        page.calendar.setSelectedDate(QDate.fromString(start, "yyyy-MM-dd"))
        page._refresh_view()
        self.team.btn_schedule.click()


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
    web = QWebEngineView()
    web.page().setBackgroundColor(QColor("#EEF2F7"))
    team.stack.addWidget(web)
    server.embedded = True
    server.times = team.shift_page.SHIFT_TIMES
    server.request_draft = DraftBridge(team).requested.emit

    def show_planner():
        team.stack.setCurrentWidget(web)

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

    add_algorithm_button(team, show_planner)
    connect_planner(team, web, url, show_planner)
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
