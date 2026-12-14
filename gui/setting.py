from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


class SettingsPage(QWidget):
    """Biểu mẫu cài đặt thông tin cửa hàng và tùy chọn xếp lịch."""

    def __init__(self):
        super().__init__()
        self.setStyleSheet("""
            QWidget { background: #EEF2F7; }
            QLabel { color: #1F1D5A; background: transparent; }
            QLabel#Muted { color: #6B7280; font-size: 14px; }
            QFrame#Card { background: white; border-radius: 15px; }
            QLineEdit, QComboBox, QSpinBox {
                background: #FFFFFF; color: #333333; border: 1px solid #DADFE7;
                border-radius: 8px; padding: 9px 10px; min-height: 22px;
            }
            QPushButton {
                background: #2E7DDB; color: white; border: none;
                border-radius: 9px; padding: 11px 18px; font-weight: bold;
            }
            QPushButton:hover { background: #2367BC; }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(18)

        title = QLabel("⚙️ Cài đặt")
        title.setStyleSheet("font-size: 32px; font-weight: bold;")
        layout.addWidget(title)
        subtitle = QLabel("Thiết lập thông tin cửa hàng và tùy chọn xếp lịch")
        subtitle.setObjectName("Muted")
        layout.addWidget(subtitle)

        details = QFrame()
        details.setObjectName("Card")
        details_layout = QVBoxLayout(details)
        details_layout.setContentsMargins(22, 20, 22, 22)
        details_layout.setSpacing(12)
        details_title = QLabel("Thông tin cửa hàng")
        details_title.setStyleSheet("font-size: 21px; font-weight: bold;")
        details_layout.addWidget(details_title)
        details_layout.addWidget(self._muted("Thông tin nhận diện không gian làm việc của bạn."))
        self.shop_name = self._field(details_layout, "Tên cửa hàng", "Quán cà phê")
        self.manager_name = self._field(details_layout, "Tên quản lý", "Quản lý")
        self.opening_time = self._field(details_layout, "Giờ mở cửa", "07:00")
        self.closing_time = self._field(details_layout, "Giờ đóng cửa", "22:00")
        layout.addWidget(details)

        preferences = QFrame()
        preferences.setObjectName("Card")
        pref_layout = QVBoxLayout(preferences)
        pref_layout.setContentsMargins(22, 20, 22, 22)
        pref_layout.setSpacing(12)
        pref_title = QLabel("Tùy chọn xếp lịch")
        pref_title.setStyleSheet("font-size: 21px; font-weight: bold;")
        pref_layout.addWidget(pref_title)
        pref_layout.addWidget(self._muted("Thiết lập mặc định khi tạo lịch làm việc hằng tuần."))

        fields = QHBoxLayout()
        hours_column = QVBoxLayout()
        hours_column.addWidget(QLabel("Số giờ tối đa mỗi nhân viên / tuần"))
        self.max_hours = QSpinBox()
        self.max_hours.setRange(1, 168)
        self.max_hours.setValue(40)
        hours_column.addWidget(self.max_hours)
        fields.addLayout(hours_column)

        role_column = QVBoxLayout()
        role_column.addWidget(QLabel("Chế độ xem lịch mặc định"))
        self.default_view = QComboBox()
        self.default_view.addItems(["Lịch tuần", "Lịch ngày"])
        role_column.addWidget(self.default_view)
        fields.addLayout(role_column)
        pref_layout.addLayout(fields)
        layout.addWidget(preferences)

        footer = QHBoxLayout()
        footer.addStretch()
        self.save_button = QPushButton("Lưu cài đặt")
        self.save_button.setEnabled(False)
        self.save_button.setToolTip("Chức năng lưu cài đặt chưa được kết nối.")
        footer.addWidget(self.save_button, alignment=Qt.AlignmentFlag.AlignRight)
        layout.addLayout(footer)
        layout.addStretch()

    @staticmethod
    def _muted(text):
        label = QLabel(text)
        label.setObjectName("Muted")
        return label

    @staticmethod
    def _field(parent_layout, label_text, value):
        parent_layout.addWidget(QLabel(label_text))
        field = QLineEdit(value)
        parent_layout.addWidget(field)
        return field
