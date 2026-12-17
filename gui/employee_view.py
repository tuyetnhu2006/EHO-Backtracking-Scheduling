from pathlib import Path

from PyQt6.QtWidgets import *
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHeaderView, QMessageBox

from core.data_manager import read_data, write_data


class EmployeePage(QWidget):

    def __init__(self):
        super().__init__()

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        title = QLabel("👥 Quản lý nhân viên")
        title.setStyleSheet("""
            color:#1F1D5A;
            font-size:30px;
            font-weight:bold;
            background:transparent;
        """)
        main_layout.addWidget(title)

        search_layout = QHBoxLayout()

        self.search = QLineEdit()
        self.search.setPlaceholderText("Tìm nhân viên...")
        self.search.setMinimumHeight(45)
        self.search.setStyleSheet("""
            QLineEdit{
                background:white;
                color:#333333;
                border:1px solid #DADADA;
                border-radius:8px;
                padding-left:10px;
            }
        """)

        self.position_filter = QComboBox()
        self.position_filter.addItems([
            "Tất cả vị trí",
            "Pha chế",
            "Thu ngân",
            "Phục vụ"
        ])
        self.position_filter.setMinimumHeight(45)
        self.position_filter.setStyleSheet("""
            QComboBox{
                background:white;
                color:#333333;
                border:1px solid #DADADA;
                border-radius:8px;
                padding-left:10px;
            }
        """)

        self.status_filter = QComboBox()
        self.status_filter.addItems([
            "Tất cả trạng thái",
            "Đang làm",
            "Đã nghỉ"
        ])
        self.status_filter.setMinimumHeight(45)
        self.status_filter.setStyleSheet("""
            QComboBox{
                background:white;
                color:#333333;
                border:1px solid #DADADA;
                border-radius:8px;
                padding-left:10px;
            }
        """)

        self.dataset_path = Path(__file__).resolve().parents[1] / "datasets" / "medium.json"
        try:
            self.employees = read_data(self.dataset_path)["employees"]
        except (OSError, ValueError) as error:
            QMessageBox.critical(
                self,
                "Không thể tải dữ liệu nhân viên",
                f"Không đọc được {self.dataset_path}:\n{error}"
            )
            self.employees = []

        self.position_filter.addItems(sorted({
            skill
            for employee in self.employees
            for skill in employee["skills"]
        }, key=str.casefold))

        add_btn = QPushButton("+ Thêm nhân viên")
        add_btn.setMinimumHeight(45)
        add_btn.setStyleSheet("""
            QPushButton{
                background:#2E7DDB;
                color:white;
                border:none;
                border-radius:8px;
                font-weight:bold;
                padding:8px;
            }

            QPushButton:hover{
                background:#2367BC;
            }
        """)

        self.clear_btn = QPushButton("Clear")
        self.clear_btn.setMinimumHeight(45)
        self.clear_btn.setStyleSheet("""
            QPushButton{
                background:#E8F1FC;
                color:#1F1D5A;
                border:none;
                border-radius:8px;
                font-weight:bold;
                padding:8px;
            }

            QPushButton:hover{
                background:#D8E8FA;
            }
        """)
        self.clear_btn.clicked.connect(self.clear_filters)

        search_layout.addWidget(self.search, 4)
        search_layout.addWidget(self.position_filter, 2)
        search_layout.addWidget(self.status_filter, 2)
        search_layout.addWidget(self.clear_btn, 1)
        search_layout.addWidget(add_btn, 1)

        main_layout.addLayout(search_layout)

        content_layout = QHBoxLayout()

        self.table = QTableWidget()

        self.table.setColumnCount(5)

        self.table.setHorizontalHeaderLabels([
            "Mã NV",
            "Họ và tên",
            "Vị trí",
            "Giờ mục tiêu",
            "Trạng thái"
        ])

        self.table.verticalHeader().hide()

        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

        self.table.verticalHeader().setDefaultSectionSize(42)

        self.table.setFrameShape(QFrame.Shape.NoFrame)

        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.table.setStyleSheet("""
            QTableWidget{
                background:white;
                border:none;
                border-radius:15px;
                gridline-color:#E5E7EB;
                color:#333333;
            }

            QHeaderView::section{
                background:#F8FAFC;
                color:#1F1D5A;
                font-weight:bold;
                border:none;
                border-bottom:1px solid #E5E7EB;
                padding:12px;
            }

            QTableCornerButton::section{
                background:#F8FAFC;
                border:none;
            }

            QTableWidget::item{
                padding-left:10px;
            }

            QTableWidget::item:selected{
                background:#DBEAFE;
                color:#1F1D5A;
            }
        """)

        self._populate_employee_table()

        self.search.textChanged.connect(self._filter_employees)
        self.position_filter.currentTextChanged.connect(self._filter_employees)
        self.status_filter.currentTextChanged.connect(self._filter_employees)
        self.table.itemSelectionChanged.connect(self._update_employee_details)

        detail = QFrame()
        detail.setMaximumWidth(350)

        detail.setStyleSheet("""
            QFrame{
                background:white;
                border-radius:15px;
            }
        """)

        detail_layout = QVBoxLayout(detail)

        avatar = QLabel("👤")
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar.setStyleSheet("""
            font-size:60px;
            background:transparent;
        """)

        self.detail_name = QLabel("Chưa chọn nhân viên")
        self.detail_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail_name.setStyleSheet("""
            color:#1F1D5A;
            font-size:22px;
            font-weight:bold;
            background:transparent;
        """)

        self.detail_info = QLabel("Chọn một dòng trong lưới để xem thông tin.")
        self.detail_info.setWordWrap(True)

        self.detail_info.setStyleSheet("""
            color:#333333;
            font-size:15px;
            background:transparent;
        """)

        edit_btn = QPushButton("Chỉnh sửa nhân viên")
        edit_btn.setStyleSheet("""
            QPushButton{
                background:#2E7DDB;
                color:white;
                border:none;
                border-radius:8px;
                padding:10px;
                font-weight:bold;
            }

            QPushButton:hover{
                background:#2367BC;
            }
        """)

        self.delete_btn = QPushButton("Xóa")
        self.delete_btn.setStyleSheet("""
            QPushButton{
                background:#DC2626;
                color:white;
                border:none;
                border-radius:8px;
                padding:10px;
                font-weight:bold;
            }

            QPushButton:hover{
                background:#B91C1C;
            }
        """)
        self.delete_btn.clicked.connect(self.delete_employee)
        self.delete_btn.hide()

        detail_layout.addWidget(avatar)
        detail_layout.addWidget(self.detail_name)
        detail_layout.addSpacing(10)
        detail_layout.addWidget(self.detail_info)
        detail_layout.addStretch()
        action_layout = QHBoxLayout()
        action_layout.addWidget(edit_btn)
        action_layout.addWidget(self.delete_btn)
        detail_layout.addLayout(action_layout)

        content_layout.addWidget(self.table, 3)
        content_layout.addWidget(detail, 1)

        main_layout.addLayout(content_layout)

    def _populate_employee_table(self):
        self.table.setRowCount(len(self.employees))

        for row, employee in enumerate(self.employees):
            values = [
                employee["id"],
                employee["name"],
                ", ".join(employee["skills"]),
                f'{employee["targetHours"]} giờ/tuần',
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, col, item)

            status = employee.get("status", "Đang làm")
            status_button = QPushButton(status)
            status_button.setCursor(Qt.CursorShape.ArrowCursor)
            if status == "Đang làm":
                status_button.setStyleSheet("""
                    QPushButton{
                        background:#16A34A;
                        color:white;
                        border:none;
                        border-radius:8px;
                        font-weight:bold;
                        margin:5px;
                        padding:4px;
                    }
                """)
            else:
                status_button.setStyleSheet("""
                    QPushButton{
                        background:#D1D5DB;
                        color:#333333;
                        border:none;
                        border-radius:8px;
                        font-weight:bold;
                        margin:5px;
                        padding:4px;
                    }
                """)
            status_button.clicked.connect(
                lambda checked=False, selected_row=row: self.table.selectRow(selected_row)
            )
            self.table.setCellWidget(row, 4, status_button)

    def delete_employee(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.employees):
            return

        employee = self.employees[row]
        if employee.get("status", "Đang làm") != "Đã nghỉ":
            QMessageBox.warning(
                self,
                "Không thể xóa",
                "Chỉ có thể xóa nhân viên đã nghỉ."
            )
            return

        answer = QMessageBox.question(
            self,
            "Xác nhận xóa nhân viên",
            f'Bạn có chắc muốn xóa hồ sơ {employee["name"]} ({employee["id"]}) không? '
            "Thao tác này không thể hoàn tác.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            data = read_data(self.dataset_path)
            current_employee = next(
                (person for person in data["employees"] if person["id"] == employee["id"]),
                None
            )
            if current_employee is None or current_employee.get("status", "Đang làm") != "Đã nghỉ":
                raise ValueError("Hồ sơ không còn ở trạng thái đã nghỉ. Hãy tải lại danh sách.")
            data["employees"] = [
                person for person in data["employees"]
                if person["id"] != employee["id"]
            ]
            write_data(self.dataset_path, data)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Không thể xóa nhân viên", str(error))
            return

        self.employees = data["employees"]
        self.table.clearSelection()
        self.table.setCurrentCell(-1, -1)
        self._populate_employee_table()
        self._filter_employees()
        QMessageBox.information(
            self,
            "Đã xóa nhân viên",
            f'Hồ sơ {employee["name"]} đã được xóa khỏi dữ liệu.'
        )

    def _filter_employees(self):
        search_text = self.search.text().strip().casefold()
        selected_position = self.position_filter.currentText()
        selected_status = self.status_filter.currentText()

        for row, employee in enumerate(self.employees):
            matches_search = (
                not search_text
                or search_text in employee["id"].casefold()
                or search_text in employee["name"].casefold()
            )
            matches_position = (
                selected_position == "Tất cả vị trí"
                or selected_position in employee["skills"]
            )
            matches_status = (
                selected_status == "Tất cả trạng thái"
                or employee.get("status", "Đang làm") == selected_status
            )
            self.table.setRowHidden(
                row,
                not (matches_search and matches_position and matches_status)
            )
        if self.table.currentRow() >= 0 and self.table.isRowHidden(self.table.currentRow()):
            self.table.clearSelection()
            self.table.setCurrentCell(-1, -1)
        self._update_employee_details()

    def clear_filters(self):
        self.search.clear()
        self.position_filter.setCurrentIndex(0)
        self.status_filter.setCurrentIndex(0)
        self.table.clearSelection()
        self.table.setCurrentCell(-1, -1)

    def _update_employee_details(self):
        row = self.table.currentRow()
        if row < 0 or self.table.isRowHidden(row):
            self.detail_name.setText("Chưa chọn nhân viên")
            self.detail_info.setText("Chọn một dòng trong lưới để xem thông tin.")
            self.delete_btn.hide()
            return

        employee = self.employees[row]
        unavailable = self._format_requests(employee["unavailable"])
        wishes = self._format_requests(employee["wishes"])
        previous_end = employee.get("previousEnd", "Không có")
        self.detail_name.setText(employee["name"])
        self.delete_btn.setVisible(employee.get("status", "Đang làm") == "Đã nghỉ")
        self.detail_info.setText(
            f'Mã nhân viên: {employee["id"]}\n\n'
            f'SĐT: {employee.get("sdt", "Chưa cập nhật")}\n\n'
            f'Vị trí: {", ".join(employee["skills"])}\n\n'
            f'Giờ mục tiêu: {employee["targetHours"]} giờ/tuần\n\n'
            f'Ca tối mục tiêu: {employee["targetNights"]}\n\n'
            f'Kết thúc ca trước: {previous_end}\n\n'
            f'Không thể làm: {unavailable}\n\n'
            f'Nguyện vọng: {wishes}'
        )

    @staticmethod
    def _format_requests(requests):
        if not requests:
            return "Không có"
        return ", ".join(
            f'Ngày {request["day"]}'
            + (f' - {request["shift"]}' if request.get("shift") else "")
            for request in requests
        )
