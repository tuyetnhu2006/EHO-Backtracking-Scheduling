
from copy import deepcopy

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QFrame,
    QDialog,
    QFormLayout,
    QLineEdit,
    QSpinBox,
    QCheckBox,
    QMessageBox,
    QFileDialog,
    QAbstractItemView
)


class ShiftDialog(QDialog):

    def __init__(self, parent=None, shift=None):
        super().__init__(parent)

        self.setWindowTitle("Thông tin ca làm việc")
        self.setMinimumWidth(380)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Ví dụ: Ca sáng")

        self.start_input = QSpinBox()
        self.start_input.setRange(0, 23)
        self.start_input.setSuffix(" giờ")

        self.hours_input = QSpinBox()
        self.hours_input.setRange(1, 24)
        self.hours_input.setSuffix(" giờ")

        self.night_input = QCheckBox("Đây là ca tối")

        form.addRow("Tên ca:", self.name_input)
        form.addRow("Giờ bắt đầu:", self.start_input)
        form.addRow("Thời lượng:", self.hours_input)
        form.addRow("", self.night_input)

        layout.addLayout(form)

        button_layout = QHBoxLayout()

        self.save_button = QPushButton("Lưu")
        self.cancel_button = QPushButton("Hủy")

        self.save_button.clicked.connect(self.accept)
        self.cancel_button.clicked.connect(self.reject)

        button_layout.addStretch()
        button_layout.addWidget(self.cancel_button)
        button_layout.addWidget(self.save_button)

        layout.addLayout(button_layout)

        if shift is not None:
            self.name_input.setText(shift["name"])
            self.start_input.setValue(shift["startHour"])
            self.hours_input.setValue(shift["hours"])
            self.night_input.setChecked(shift["night"])

        self.setStyleSheet("""
            QDialog {
                background-color: #EEF2F7;
            }

            QLabel {
                color: #1F1D5A;
                background: transparent;
            }

            QLineEdit, QSpinBox {
                background: white;
                color: #333333;
                border: 1px solid #DADADA;
                border-radius: 6px;
                padding: 7px;
                min-height: 25px;
            }

            QPushButton {
                background: #2E7DDB;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px 18px;
                font-weight: bold;
            }

            QPushButton:hover {
                background: #2367BC;
            }
        """)

    def get_shift(self):
        return {
            "name": self.name_input.text().strip(),
            "startHour": self.start_input.value(),
            "hours": self.hours_input.value(),
            "night": self.night_input.isChecked()
        }


class ShiftManagementPage(QWidget):

    def __init__(self):
        super().__init__()

        self.data = {
            "startDate": "2026-12-21",
            "minRestHours": 8,
            "department": "",
            "employees": [],
            "shifts": [],
            "demands": []
        }

        self.setup_ui()
        self.setup_style()
        self.refresh_table()

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(25, 20, 25, 20)
        main_layout.setSpacing(15)

        # Tiêu đề.
        header_layout = QHBoxLayout()

        title = QLabel("Quản lý ca làm việc")
        title.setObjectName("PageTitle")

        header_layout.addWidget(title)
        header_layout.addStretch()

        self.add_button = QPushButton("+ Thêm ca")
        self.add_button.setMinimumHeight(42)
        self.add_button.clicked.connect(self.add_shift)

        header_layout.addWidget(self.add_button)
        main_layout.addLayout(header_layout)

        # Mô tả.
        description = QLabel(
            "Quản lý thời gian bắt đầu, thời lượng và loại ca làm việc."
        )
        description.setStyleSheet(
            "color: #64748B; font-size: 14px; background: transparent;"
        )
        main_layout.addWidget(description)

        # Thanh thao tác.
        toolbar = QHBoxLayout()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Tìm kiếm ca làm việc...")
        self.search_input.setMinimumHeight(40)
        self.search_input.textChanged.connect(self.refresh_table)

        self.type_filter = QLineEdit()
        self.type_filter.setPlaceholderText(
            "Lọc: nhập 'Ca tối' hoặc 'Ca thường'"
        )
        self.type_filter.setMinimumHeight(40)
        self.type_filter.textChanged.connect(self.refresh_table)

        toolbar.addWidget(self.search_input, 2)
        toolbar.addWidget(self.type_filter, 1)

        main_layout.addLayout(toolbar)

        # Bảng ca làm việc.
        table_frame = QFrame()
        table_frame.setObjectName("TableFrame")

        table_layout = QVBoxLayout(table_frame)
        table_layout.setContentsMargins(10, 10, 10, 10)

        self.table = QTableWidget()
        self.table.setColumnCount(5)

        self.table.setHorizontalHeaderLabels([
            "Tên ca",
            "Giờ bắt đầu",
            "Thời lượng",
            "Loại ca",
            "Thao tác"
        ])

        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.table.verticalHeader().setDefaultSectionSize(55)

        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        table_layout.addWidget(self.table)
        main_layout.addWidget(table_frame)

        # Thống kê.
        self.summary_label = QLabel("Tổng số ca: 0")
        self.summary_label.setObjectName("SummaryLabel")
        main_layout.addWidget(self.summary_label)

        # Nút nhập và xuất dữ liệu.
        file_layout = QHBoxLayout()

        self.import_button = QPushButton("Nhập dữ liệu JSON")
        self.export_button = QPushButton("Xuất dữ liệu JSON")

        self.import_button.clicked.connect(self.import_data)
        self.export_button.clicked.connect(self.export_data)

        file_layout.addWidget(self.import_button)
        file_layout.addWidget(self.export_button)
        file_layout.addStretch()

        main_layout.addLayout(file_layout)

    def setup_style(self):
        self.setStyleSheet("""
            QWidget {
                background-color: #EEF2F7;
            }

            QLabel {
                background: transparent;
            }

            #PageTitle {
                color: #1F1D5A;
                font-size: 30px;
                font-weight: bold;
            }

            #TableFrame {
                background: white;
                border-radius: 12px;
            }

            QLineEdit {
                background: white;
                color: #333333;
                border: 1px solid #DADADA;
                border-radius: 8px;
                padding-left: 10px;
            }

            QTableWidget {
                background: white;
                color: #333333;
                border: none;
                gridline-color: #E5E7EB;
            }

            QHeaderView::section {
                background: #F8FAFC;
                color: #1F1D5A;
                font-weight: bold;
                border: none;
                border-bottom: 1px solid #E5E7EB;
                padding: 12px;
            }

            QTableWidget::item {
                padding: 8px;
            }

            QTableWidget::item:selected {
                background: #DBEAFE;
                color: #1F1D5A;
            }

            QPushButton {
                background: #2E7DDB;
                color: white;
                border: none;
                border-radius: 7px;
                padding: 8px 12px;
                font-weight: bold;
            }

            QPushButton:hover {
                background: #2367BC;
            }

            #SummaryLabel {
                color: #1F1D5A;
                font-size: 15px;
                font-weight: bold;
            }
        """)

    def set_data(self, data):
        """
        Nhận dữ liệu chung từ chương trình.
        Không làm mất employees và demands khi cập nhật shifts.
        """
        if not isinstance(data, dict):
            raise ValueError("Dữ liệu phải là dictionary.")

        self.data = deepcopy(data)
        self.data.setdefault("shifts", [])
        self.refresh_table()

    def get_data(self):
        """
        Trả về dữ liệu hiện tại sau khi chỉnh sửa.
        """
        return deepcopy(self.data)

    def refresh_table(self):
        keyword = self.search_input.text().strip().lower()
        filter_text = self.type_filter.text().strip().lower()

        shifts = self.data.get("shifts", [])
        filtered = []

        for index, shift in enumerate(shifts):
            name = shift["name"].lower()

            if keyword and keyword not in name:
                continue

            shift_type = "ca tối" if shift["night"] else "ca thường"

            if filter_text and filter_text not in shift_type:
                continue

            filtered.append((index, shift))

        self.table.setRowCount(len(filtered))

        for row, item in enumerate(filtered):
            original_index, shift = item

            values = [
                shift["name"],
                f"{shift['startHour']:02d}:00",
                f"{shift['hours']} giờ",
                "Ca tối" if shift["night"] else "Ca thường"
            ]

            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, column, cell)

            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(5, 3, 5, 3)

            edit_button = QPushButton("Sửa")
            delete_button = QPushButton("Xóa")

            edit_button.clicked.connect(
                lambda checked=False, i=original_index: self.edit_shift(i)
            )
            delete_button.clicked.connect(
                lambda checked=False, i=original_index: self.delete_shift(i)
            )

            action_layout.addWidget(edit_button)
            action_layout.addWidget(delete_button)

            self.table.setCellWidget(row, 4, action_widget)

        self.summary_label.setText(
            f"Đang hiển thị {len(filtered)} / {len(shifts)} ca làm việc"
        )

    def add_shift(self):
        if len(self.data.get("shifts", [])) >= 6:
            QMessageBox.warning(
                self,
                "Không thể thêm",
                "Theo cấu trúc dữ liệu hiện tại, tối đa 6 loại ca."
            )
            return

        dialog = ShiftDialog(self)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        shift = dialog.get_shift()

        if not shift["name"]:
            QMessageBox.warning(
                self, "Dữ liệu không hợp lệ", "Tên ca không được để trống."
            )
            return

        if any(
            item["name"].lower() == shift["name"].lower()
            for item in self.data["shifts"]
        ):
            QMessageBox.warning(
                self, "Dữ liệu trùng", "Tên ca đã tồn tại."
            )
            return

        self.data["shifts"].append(shift)
        self.refresh_table()

    def edit_shift(self, index):
        if not 0 <= index < len(self.data["shifts"]):
            return

        old_shift = self.data["shifts"][index]
        dialog = ShiftDialog(self, old_shift)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        new_shift = dialog.get_shift()

        if not new_shift["name"]:
            QMessageBox.warning(
                self, "Dữ liệu không hợp lệ", "Tên ca không được để trống."
            )
            return

        for other_index, item in enumerate(self.data["shifts"]):
            if other_index != index and item["name"].lower() == new_shift["name"].lower():
                QMessageBox.warning(
                    self, "Dữ liệu trùng", "Tên ca đã tồn tại."
                )
                return

        old_name = old_shift["name"]
        self.data["shifts"][index] = new_shift

        # Cập nhật tên ca trong các nhu cầu tương ứng.
        if old_name != new_shift["name"]:
            for demand in self.data.get("demands", []):
                if demand["shift"] == old_name:
                    demand["shift"] = new_shift["name"]

            for employee in self.data.get("employees", []):
                for wish in employee.get("wishes", []):
                    if wish.get("shift") == old_name:
                        wish["shift"] = new_shift["name"]

                for unavailable in employee.get("unavailable", []):
                    if unavailable.get("shift") == old_name:
                        unavailable["shift"] = new_shift["name"]

        self.refresh_table()

    def delete_shift(self, index):
        if not 0 <= index < len(self.data["shifts"]):
            return

        shift = self.data["shifts"][index]
        shift_name = shift["name"]

        used = any(
            demand["shift"] == shift_name
            for demand in self.data.get("demands", [])
        )

        if used:
            QMessageBox.warning(
                self,
                "Không thể xóa",
                "Ca này đang được sử dụng trong nhu cầu nhân sự. "
                "Hãy cập nhật nhu cầu trước khi xóa."
            )
            return

        answer = QMessageBox.question(
            self,
            "Xác nhận xóa",
            f"Bạn có chắc muốn xóa ca '{shift_name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        del self.data["shifts"][index]

        for employee in self.data.get("employees", []):
            employee["wishes"] = [
                wish for wish in employee.get("wishes", [])
                if wish.get("shift") != shift_name
            ]

            employee["unavailable"] = [
                item for item in employee.get("unavailable", [])
                if item.get("shift") != shift_name
            ]

        self.refresh_table()

    def import_data(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Chọn tệp dữ liệu JSON",
            "",
            "JSON Files (*.json)"
        )

        if not file_path:
            return

        try:
            import json

            with open(file_path, "r", encoding="utf-8") as file:
                imported = json.load(file)

            if not isinstance(imported, dict) or not isinstance(
                imported.get("shifts"), list
            ):
                raise ValueError("Tệp JSON không có danh sách shifts hợp lệ.")

            self.data = imported
            self.data.setdefault("employees", [])
            self.data.setdefault("demands", [])
            self.refresh_table()

            QMessageBox.information(
                self, "Thành công", "Đã nhập dữ liệu thành công."
            )

        except (OSError, ValueError, TypeError) as error:
            QMessageBox.critical(
                self, "Lỗi nhập dữ liệu", str(error)
            )

    def export_data(self):
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Lưu dữ liệu JSON",
            "schedule_data.json",
            "JSON Files (*.json)"
        )

        if not file_path:
            return

        try:
            import json

            with open(file_path, "w", encoding="utf-8") as file:
                json.dump(
                    self.data,
                    file,
                    ensure_ascii=False,
                    indent=4
                )

            QMessageBox.information(
                self, "Thành công", "Đã xuất dữ liệu thành công."
            )

        except OSError as error:
            QMessageBox.critical(
                self, "Lỗi xuất dữ liệu", str(error)
            )
