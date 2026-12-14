from PyQt6.QtCore import QDate, Qt
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)


class DashboardPage(QWidget):
    """Trang tổng quan nhanh về lịch làm việc của cửa hàng."""

    def __init__(self, navigate=None):
        super().__init__()
        self.navigate = navigate
        self.setStyleSheet("""
            QWidget { background: #EEF2F7; }
            QLabel { color: #1F1D5A; background: transparent; }
            QFrame#Card { background: white; border-radius: 15px; }
            QLabel#Muted { color: #6B7280; font-size: 14px; }
            QLabel#StatValue { color: #1F1D5A; font-size: 30px; font-weight: bold; }
            QPushButton {
                background: #2E7DDB; color: white; border: none;
                border-radius: 9px; padding: 11px 16px; font-weight: bold;
            }
            QPushButton:hover { background: #2367BC; }
            QPushButton#SecondaryButton {
                background: #E8F1FC; color: #1F1D5A;
            }
            QPushButton#SecondaryButton:hover { background: #D8E8FA; }
            QProgressBar {
                border: none; background: #E5E7EB; border-radius: 5px;
                height: 10px; text-align: center;
            }
            QProgressBar::chunk { background: #2E7DDB; border-radius: 5px; }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(18)

        heading = QHBoxLayout()
        titles = QVBoxLayout()
        title = QLabel("☕ Tổng quan")
        title.setStyleSheet("font-size: 32px; font-weight: bold;")
        subtitle = QLabel("Tổng quan nhanh về lịch làm việc của quán cà phê")
        subtitle.setObjectName("Muted")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        heading.addLayout(titles)
        heading.addStretch()
        view_schedule = QPushButton("Xem lịch làm việc")
        view_schedule.clicked.connect(lambda: self._go(3))
        heading.addWidget(view_schedule, alignment=Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(heading)

        stats = QHBoxLayout()
        stats.setSpacing(14)
        for label, value, note in [
            ("Nhân viên đang làm", "12", "Ở tất cả vị trí"),
            ("Ca làm tuần này", "28", "Ca đã được phân công"),
            ("Mức độ đáp ứng", "92%", "26/28 ca đã đủ người"),
            ("Cần chú ý", "2", "Ca cần bổ sung nhân viên"),
        ]:
            card = QFrame()
            card.setObjectName("Card")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(18, 16, 18, 16)
            name = QLabel(label)
            name.setObjectName("Muted")
            number = QLabel(value)
            number.setObjectName("StatValue")
            detail = QLabel(note)
            detail.setObjectName("Muted")
            card_layout.addWidget(name)
            card_layout.addWidget(number)
            card_layout.addWidget(detail)
            stats.addWidget(card)
        layout.addLayout(stats)

        content = QHBoxLayout()
        content.setSpacing(14)

        coverage = QFrame()
        coverage.setObjectName("Card")
        coverage_layout = QVBoxLayout(coverage)
        coverage_layout.setContentsMargins(20, 18, 20, 18)
        coverage_title = QLabel("Tình hình nhân sự hôm nay")
        coverage_title.setStyleSheet("font-size: 21px; font-weight: bold;")
        coverage_layout.addWidget(coverage_title)
        coverage_layout.addWidget(self._muted(self._vietnamese_date()))
        for shift, hours, assigned, progress in [
            ("Ca sáng", "07:00 – 15:00", "3/3 nhân viên", 100),
            ("Ca chiều", "15:00 – 22:00", "2/3 nhân viên", 67),
        ]:
            row = QHBoxLayout()
            shift_info = QVBoxLayout()
            shift_name = QLabel(shift)
            shift_name.setStyleSheet("font-size: 16px; font-weight: bold;")
            shift_info.addWidget(shift_name)
            shift_info.addWidget(self._muted(hours))
            row.addLayout(shift_info)
            row.addStretch()
            row.addWidget(self._muted(assigned))
            coverage_layout.addLayout(row)
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(progress)
            bar.setTextVisible(False)
            coverage_layout.addWidget(bar)
        coverage_layout.addStretch()

        actions = QFrame()
        actions.setObjectName("Card")
        actions_layout = QVBoxLayout(actions)
        actions_layout.setContentsMargins(20, 18, 20, 18)
        actions_title = QLabel("Truy cập nhanh")
        actions_title.setStyleSheet("font-size: 21px; font-weight: bold;")
        actions_layout.addWidget(actions_title)
        actions_layout.addWidget(self._muted("Đi nhanh đến các mục trong ứng dụng"))
        for caption, index in [
            ("Quản lý nhân viên", 1),
            ("Quản lý ca làm", 2),
            ("Lịch & kết quả", 3),
        ]:
            button = QPushButton(caption)
            button.setObjectName("SecondaryButton")
            button.clicked.connect(lambda checked=False, page=index: self._go(page))
            actions_layout.addWidget(button)
        actions_layout.addStretch()

        content.addWidget(coverage, 3)
        content.addWidget(actions, 2)
        layout.addLayout(content)
        layout.addStretch()

    @staticmethod
    def _muted(text):
        label = QLabel(text)
        label.setObjectName("Muted")
        return label

    @staticmethod
    def _vietnamese_date():
        date = QDate.currentDate()
        weekdays = ["", "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
        return f"{weekdays[date.dayOfWeek()]}, ngày {date.day()} tháng {date.month()} năm {date.year()}"

    def _go(self, index):
        if self.navigate:
            self.navigate(index)
