from datetime import date
import json
from pathlib import Path

from PyQt6.QtWidgets import *
from PyQt6.QtCore import Qt, QObject, QEvent
from PyQt6.QtWidgets import QHeaderView, QMessageBox

from core.data_manager import read_data, write_data


CHEVRON_DOWN = (
    Path(__file__).resolve().parents[1] / "wwwroot" / "icons" / "chevron-down.svg"
).as_posix()
CHEVRON_UP = (
    Path(__file__).resolve().parents[1] / "wwwroot" / "icons" / "chevron-up.svg"
).as_posix()





class _SpinArrows(QObject):
    def __init__(self, spin):
        super().__init__(spin)
        self.spin = spin
        spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.up = QPushButton("▲", spin)
        self.down = QPushButton("▼", spin)
        for button in (self.up, self.down):
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setStyleSheet("""
                QPushButton { color:#1F1D5A; background:#E8F1FC;
                    border:1px solid #AFC2DD; border-radius:3px;
                    font-size:10px; padding:0; }
                QPushButton:hover { background:#C9DDF9; }
                QPushButton:pressed { background:#9DBFEB; }
                QPushButton:disabled { color:#AAB4C3; background:#F3F4F6; }
            """)
        self.up.clicked.connect(spin.stepUp)
        self.down.clicked.connect(spin.stepDown)
        spin.valueChanged.connect(self.refresh)
        spin.installEventFilter(self)
        self.refresh()
        self.place()

    def place(self):
        width = 29
        height = max(28, self.spin.height() - 4)
        x = self.spin.width() - width - 3
        y = (self.spin.height() - height) // 2
        upper = height // 2
        self.up.setGeometry(x, y, width, upper)
        self.down.setGeometry(x, y + upper, width, height - upper)
        self.up.raise_()
        self.down.raise_()

    def eventFilter(self, watched, event):
        if watched is self.spin and event.type() == QEvent.Type.Resize:
            self.place()
        return False

    def refresh(self, *_):
        self.up.setEnabled(self.spin.value() < self.spin.maximum())
        self.down.setEnabled(self.spin.value() > self.spin.minimum())


def spin_with_buttons(spin):
    # Keep the same widget width and left alignment as regular text fields.
    spin.setMinimumHeight(38)
    spin.setStyleSheet(spin.styleSheet() + "QSpinBox { padding-right:36px; }")
    spin._arrow_controls = _SpinArrows(spin)
    return spin



class EmployeePage(QWidget):
    PAGE_SIZE = 10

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
        combo_style = """
            QComboBox{
                background:white;
                color:#333333;
                border:1px solid #DADADA;
                border-radius:8px;
                padding:0 34px 0 10px;
            }
            QComboBox::drop-down{
                subcontrol-origin:padding;
                subcontrol-position:top right;
                width:30px;
                border:none;
                border-left:1px solid #E5E7EB;
                border-top-right-radius:8px;
                border-bottom-right-radius:8px;
            }
            QComboBox::down-arrow{
                image:url("__CHEVRON_DOWN__");
                width:12px;
                height:12px;
            }
            QComboBox QAbstractItemView{
                background:white;
                color:#333333;
                border:1px solid #DADADA;
                selection-background-color:#DBEAFE;
                selection-color:#1F1D5A;
                outline:0;
            }
        """.replace("__CHEVRON_DOWN__", CHEVRON_DOWN)
        self.position_filter.setStyleSheet(combo_style)

        self.status_filter = QComboBox()
        self.status_filter.addItems([
            "Tất cả trạng thái",
            "Đang làm",
            "Đã nghỉ"
        ])
        self.status_filter.setMinimumHeight(45)
        self.status_filter.setStyleSheet(combo_style)

        self.dataset_path = Path(__file__).resolve().parents[1] / "datasets" / "medium.json"
        self._editing_employee_id = None
        try:
            self.employees = read_data(self.dataset_path)["employees"]
        except (OSError, ValueError) as error:
            QMessageBox.critical(
                self,
                "Không thể tải dữ liệu nhân viên",
                f"Không đọc được {self.dataset_path}:\n{error}"
            )
            self.employees = []

        self._sync_schedule_employee_names()
        self.position_filter.addItems(sorted({
            skill
            for employee in self.employees
            for skill in employee["skills"]
        }, key=str.casefold))

        self.add_btn = QPushButton("+ Thêm nhân viên")
        self.add_btn.setMinimumHeight(45)
        self.add_btn.setStyleSheet("""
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
        self.add_btn.clicked.connect(self.add_employee)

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
        search_layout.addWidget(self.add_btn, 1)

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

        self._current_page = 0
        self._filtered_employee_indices = list(range(len(self.employees)))
        pagination_widget = QWidget()
        pagination_layout = QHBoxLayout(pagination_widget)
        pagination_layout.setContentsMargins(0, 0, 0, 0)
        pagination_layout.setSpacing(6)

        self.page_summary_label = QLabel()
        self.page_summary_label.setStyleSheet("color:#6B7280; background:transparent;")
        pagination_layout.addWidget(self.page_summary_label)
        pagination_layout.addStretch()

        self._pagination_button_style = """
            QPushButton {
                background:#E8F1FC;
                color:#1F1D5A;
                border:none;
                border-radius:6px;
                font-weight:bold;
                min-width:34px;
                min-height:32px;
                padding:2px 8px;
            }
            QPushButton:hover { background:#D8E8FA; }
            QPushButton:disabled {
                background:#F3F4F6;
                color:#9CA3AF;
            }
        """
        self.previous_page_button = QPushButton("<")
        self.previous_page_button.setStyleSheet(self._pagination_button_style)
        self.previous_page_button.clicked.connect(self._previous_page)
        pagination_layout.addWidget(self.previous_page_button)

        self.page_buttons_layout = QHBoxLayout()
        self.page_buttons_layout.setSpacing(4)
        pagination_layout.addLayout(self.page_buttons_layout)

        self.next_page_button = QPushButton(">")
        self.next_page_button.setStyleSheet(self._pagination_button_style)
        self.next_page_button.clicked.connect(self._next_page)
        pagination_layout.addWidget(self.next_page_button)
        pagination_layout.addStretch()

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

        self.edit_form = QWidget()
        edit_form_style = """
            QLineEdit {
                background:white;
                color:#333333;
                border:1px solid #DADADA;
                border-radius:6px;
                padding:6px;
            }
            QSpinBox {
                background:white;
                color:#333333;
                border:1px solid #DADADA;
                border-radius:6px;
                padding:6px 28px 6px 6px;
            }
        """.replace("__CHEVRON_UP__", CHEVRON_UP).replace(
            "__CHEVRON_DOWN__", CHEVRON_DOWN
        )
        self.edit_form.setStyleSheet(edit_form_style)
        edit_form_layout = QVBoxLayout(self.edit_form)
        edit_form_layout.setContentsMargins(0, 0, 0, 0)
        self.edit_readonly_info = QLabel()
        self.edit_readonly_info.setWordWrap(True)
        self.edit_readonly_info.setStyleSheet("color:#6B7280; background:transparent;")
        edit_form_layout.addWidget(self.edit_readonly_info)

        edit_fields = QFormLayout()
        self.sdt_input = QLineEdit()
        self.skills_input = QLineEdit()
        self.skills_input.setPlaceholderText("Ví dụ: Pha chế, Phục vụ")
        self.target_hours_input = QSpinBox()
        self.target_hours_input.setRange(0, 168)
        self.target_nights_input = QSpinBox()
        self.target_nights_input.setRange(0, 7)
        self.unavailable_input = QLineEdit()
        self.unavailable_input.setPlaceholderText("Ví dụ: Ngày 1 - Sáng, Ngày 3")
        self.wishes_input = QLineEdit()
        self.wishes_input.setPlaceholderText("Ví dụ: Ngày 2 - Tối, Ngày 5")

        edit_fields.addRow("SĐT", self.sdt_input)
        edit_fields.addRow("Vị trí", self.skills_input)
        edit_fields.addRow("Giờ mục tiêu", spin_with_buttons(self.target_hours_input))
        edit_fields.addRow("Ca tối mục tiêu", spin_with_buttons(self.target_nights_input))
        edit_fields.addRow("Không thể làm", self.unavailable_input)
        edit_fields.addRow("Nguyện vọng", self.wishes_input)
        edit_form_layout.addLayout(edit_fields)
        self.edit_form.hide()

        self.edit_btn = QPushButton("Chỉnh sửa nhân viên")
        self.edit_btn.setStyleSheet("""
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
        self.edit_btn.clicked.connect(self.start_edit)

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

        self.save_btn = QPushButton("Lưu")
        self.save_btn.setStyleSheet("""
            QPushButton{
                background:#16A34A;
                color:white;
                border:none;
                border-radius:8px;
                padding:10px;
                font-weight:bold;
            }
            QPushButton:hover{ background:#15803D; }
        """)
        self.save_btn.clicked.connect(self.save_employee_changes)
        self.save_btn.hide()

        self.cancel_btn = QPushButton("Hủy")
        self.cancel_btn.setStyleSheet("""
            QPushButton{
                background:#E5E7EB;
                color:#333333;
                border:none;
                border-radius:8px;
                padding:10px;
                font-weight:bold;
            }
            QPushButton:hover{ background:#D1D5DB; }
        """)
        self.cancel_btn.clicked.connect(self.cancel_edit)
        self.cancel_btn.hide()

        detail_layout.addWidget(avatar)
        detail_layout.addWidget(self.detail_name)
        detail_layout.addSpacing(10)
        detail_layout.addWidget(self.detail_info)
        detail_layout.addWidget(self.edit_form)
        detail_layout.addStretch()
        action_layout = QHBoxLayout()
        action_layout.addWidget(self.edit_btn)
        action_layout.addWidget(self.delete_btn)
        action_layout.addWidget(self.save_btn)
        action_layout.addWidget(self.cancel_btn)
        detail_layout.addLayout(action_layout)

        table_panel = QWidget()
        table_panel_layout = QVBoxLayout(table_panel)
        table_panel_layout.setContentsMargins(0, 0, 0, 0)
        table_panel_layout.setSpacing(8)
        table_panel_layout.addWidget(self.table)
        table_panel_layout.addWidget(pagination_widget)

        content_layout.addWidget(table_panel, 3)
        content_layout.addWidget(detail, 1)

        main_layout.addLayout(content_layout)
        self._filter_employees()

    def _sync_schedule_employee_names(self):
        """Keep the schedule's name-to-role lookup in sync without editing it.

        Old schedules retain their assigned people, even if a person has
        since left or was removed from the active employee dataset.
        """
        from gui.schedule_view import ShiftResultPage

        # Preserve compatibility with the roster used by the schedule page.
        roster = dict(ShiftResultPage.EMPLOYEES)
        for person in self.employees:
            name = person.get("name")
            if name:
                skills = person.get("skills") or []
                roster[name] = skills[0] if skills else "Chưa xác định"

        # Historic assignments may reference people absent from medium.json.
        # Do not delete those assignments or modify schedules.json.
        try:
            saved = json.loads(ShiftResultPage.SCHEDULE_FILE.read_text(encoding="utf-8-sig"))
            schedules = saved.get("schedules", {})
            if isinstance(schedules, dict):
                for shifts in schedules.values():
                    if isinstance(shifts, dict):
                        for names in shifts.values():
                            if isinstance(names, list):
                                for name in names:
                                    if isinstance(name, str) and name:
                                        roster.setdefault(name, "Chưa xác định")
        except (OSError, ValueError, TypeError):
            pass

        ShiftResultPage.EMPLOYEES = list(roster.items())

        # The schedule may also modify its in-memory assignments after startup.
        # Safeguard its name/role lookup immediately before rendering, rather
        # than assuming the original six-person roster covers every name.
        if not getattr(ShiftResultPage, "_staff_lookup_guard", False):
            original_refresh = ShiftResultPage._refresh_view

            def refresh_with_staff(self_schedule, *args, **kwargs):
                current = dict(self_schedule.EMPLOYEES)
                assignments = getattr(self_schedule, "schedules", {})
                if isinstance(assignments, dict):
                    for shifts in assignments.values():
                        if not isinstance(shifts, dict):
                            continue
                        for names in shifts.values():
                            if not isinstance(names, list):
                                continue
                            for name in names:
                                if isinstance(name, str) and name:
                                    current.setdefault(name, "Chưa xác định")
                # This mirrors the lookup contract that schedule_view expects.
                self_schedule.EMPLOYEES = list(current.items())
                return original_refresh(self_schedule, *args, **kwargs)

            ShiftResultPage._refresh_view = refresh_with_staff
            ShiftResultPage._staff_lookup_guard = True

    def add_employee(self):
        try:
            initial_data = read_data(self.dataset_path)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Không thể tải dữ liệu nhân viên", str(error))
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Thêm nhân viên")
        dialog.setModal(True)
        dialog.setMinimumWidth(460)
        dialog.setStyleSheet(self.edit_form.styleSheet())

        dialog_layout = QVBoxLayout(dialog)
        dialog_layout.setContentsMargins(22, 18, 22, 18)
        dialog_layout.setSpacing(12)
        fields = QFormLayout()

        id_input = QLineEdit(self._next_employee_id(initial_data["employees"]))
        id_input.setObjectName("newEmployeeId")
        id_input.setReadOnly(True)
        name_input = QLineEdit()
        name_input.setObjectName("newEmployeeName")
        phone_input = QLineEdit()
        phone_input.setObjectName("newEmployeePhone")
        role_input = QComboBox()
        role_input.setObjectName("newEmployeeRole")
        role_input.setStyleSheet(self.position_filter.styleSheet())
        role_input.addItem("Chọn vị trí")
        roles = {
            skill
            for employee in initial_data["employees"]
            for skill in employee["skills"]
        }
        roles.update(demand["role"] for demand in initial_data["demands"])
        role_input.addItems(sorted(roles, key=str.casefold))

        target_hours_input = QSpinBox()
        target_hours_input.setObjectName("newEmployeeTargetHours")
        target_hours_input.setRange(0, 168)
        target_hours_input.setStyleSheet(self.edit_form.styleSheet())
        target_nights_input = QSpinBox()
        target_nights_input.setObjectName("newEmployeeTargetNights")
        target_nights_input.setRange(0, 7)
        target_nights_input.setStyleSheet(self.edit_form.styleSheet())
        unavailable_input = QLineEdit()
        unavailable_input.setObjectName("newEmployeeUnavailable")
        unavailable_input.setPlaceholderText("Ví dụ: Ngày 1 - Sáng, Ngày 3")
        wishes_input = QLineEdit()
        wishes_input.setObjectName("newEmployeeWishes")
        wishes_input.setPlaceholderText("Ví dụ: Ngày 2 - Tối, Ngày 5")

        fields.addRow("Mã nhân viên", id_input)
        fields.addRow("Họ và tên", name_input)
        fields.addRow("SĐT", phone_input)
        fields.addRow("Vị trí", role_input)
        fields.addRow("Giờ mục tiêu", spin_with_buttons(target_hours_input))
        fields.addRow("Ca tối mục tiêu", spin_with_buttons(target_nights_input))
        fields.addRow("Không thể làm", unavailable_input)
        fields.addRow("Nguyện vọng", wishes_input)
        dialog_layout.addLayout(fields)

        action_layout = QHBoxLayout()
        action_layout.addStretch()
        save_button = QPushButton("Lưu")
        save_button.setObjectName("newEmployeeSave")
        save_button.setStyleSheet(self.save_btn.styleSheet())
        cancel_button = QPushButton("Hủy")
        cancel_button.setObjectName("newEmployeeCancel")
        cancel_button.setStyleSheet(self.cancel_btn.styleSheet())
        action_layout.addWidget(save_button)
        action_layout.addWidget(cancel_button)
        dialog_layout.addLayout(action_layout)

        saved_data = None

        def save_new_employee():
            nonlocal saved_data
            try:
                data = read_data(self.dataset_path)
                employee_id = self._next_employee_id(data["employees"])
                id_input.setText(employee_id)
                if role_input.currentIndex() == 0:
                    raise ValueError("Hãy chọn vị trí cho nhân viên.")

                shifts = {shift["name"] for shift in data["shifts"]}
                employee = {
                    "id": employee_id,
                    "name": name_input.text().strip(),
                    "sdt": phone_input.text().strip(),
                    "status": "Đang làm",
                    "skills": [role_input.currentText()],
                    "targetHours": target_hours_input.value(),
                    "targetNights": target_nights_input.value(),
                    "unavailable": self._parse_requests(
                        unavailable_input.text(),
                        "Không thể làm",
                        shifts
                    ),
                    "wishes": self._parse_requests(
                        wishes_input.text(),
                        "Nguyện vọng",
                        shifts
                    ),
                }
                data["employees"].append(employee)
                write_data(self.dataset_path, data)
            except ValueError as error:
                QMessageBox.warning(dialog, "Dữ liệu không hợp lệ", str(error))
                return
            except OSError as error:
                QMessageBox.critical(dialog, "Không thể lưu nhân viên", str(error))
                return

            saved_data = data
            dialog.accept()

        def cancel_new_employee():
            for field in (name_input, phone_input, unavailable_input, wishes_input):
                field.clear()
            role_input.setCurrentIndex(0)
            target_hours_input.setValue(0)
            target_nights_input.setValue(0)
            dialog.reject()

        save_button.clicked.connect(save_new_employee)
        cancel_button.clicked.connect(cancel_new_employee)

        if dialog.exec() != QDialog.DialogCode.Accepted or saved_data is None:
            return

        self.employees = saved_data["employees"]
        self._sync_schedule_employee_names()
        self._refresh_position_filter()
        self.search.clear()
        self.position_filter.setCurrentIndex(0)
        self.status_filter.setCurrentIndex(0)
        self._populate_employee_table()
        self._filter_employees()
        new_row = next(
            index for index, employee in enumerate(self.employees)
            if employee["id"] == id_input.text()
        )
        self._current_page = new_row // self.PAGE_SIZE
        self._display_current_page()
        self.table.selectRow(new_row)
        QMessageBox.information(
            self,
            "Đã thêm nhân viên",
            f'Đã lưu hồ sơ nhân viên {id_input.text()}.'
        )

    @staticmethod
    def _next_employee_id(employees):
        suffixes = [
            employee["id"][2:]
            for employee in employees
            if employee["id"].startswith("NV") and employee["id"][2:].isdigit()
        ]
        width = max((len(suffix) for suffix in suffixes), default=2)
        next_number = max((int(suffix) for suffix in suffixes), default=0) + 1
        return f"NV{next_number:0{width}d}"

    def _employee_has_future_assignments(self, employee):
        schedule_path = self.dataset_path.with_name("schedules.json")
        try:
            schedule_data = json.loads(schedule_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return False
        except json.JSONDecodeError as error:
            raise ValueError("Không đọc được dữ liệu lịch phân ca.") from error

        if not isinstance(schedule_data, dict) or not isinstance(schedule_data.get("schedules"), dict):
            raise ValueError("Dữ liệu lịch phân ca không đúng cấu trúc.")

        identifiers = {employee["id"].casefold(), employee["name"].casefold()}
        today = date.today()
        for day_text, shifts in schedule_data["schedules"].items():
            try:
                scheduled_day = date.fromisoformat(day_text)
            except (TypeError, ValueError) as error:
                raise ValueError("Ngày trong dữ liệu lịch phân ca không hợp lệ.") from error
            if scheduled_day < today:
                continue
            if not isinstance(shifts, dict):
                raise ValueError("Dữ liệu ca làm trong lịch không hợp lệ.")
            for assigned_employees in shifts.values():
                if not isinstance(assigned_employees, list):
                    raise ValueError("Danh sách phân công trong lịch không hợp lệ.")
                if any(
                    str(assigned).casefold() in identifiers
                    for assigned in assigned_employees
                ):
                    return True
        return False

    def start_edit(self):
        if self._editing_employee_id is not None:
            return
        row = self.table.currentRow()
        if row < 0 or row >= len(self.employees):
            return

        employee = self.employees[row]
        try:
            if self._employee_has_future_assignments(employee):
                QMessageBox.warning(
                    self,
                    "Không thể chỉnh sửa",
                    "Nhân viên đang có lịch phân công từ hôm nay trở đi. "
                    "Hãy gỡ phân công trước khi chỉnh sửa."
                )
                return
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Không thể kiểm tra lịch", str(error))
            return

        self._editing_employee_id = employee["id"]
        self.sdt_input.setText(employee.get("sdt", ""))
        self.skills_input.setText(", ".join(employee["skills"]))
        self.target_hours_input.setValue(employee["targetHours"])
        self.target_nights_input.setValue(employee["targetNights"])
        self.unavailable_input.setText(self._format_requests(employee["unavailable"]))
        self.wishes_input.setText(self._format_requests(employee["wishes"]))
        self.edit_readonly_info.setText(
            f'Mã NV: {employee["id"]}\n'
            f'Họ tên: {employee["name"]}\n'
            f'Trạng thái: {employee.get("status", "Đang làm")}\n'
            f'Kết thúc ca trước: {employee.get("previousEnd", "Không có")}'
        )
        self.detail_info.hide()
        self.edit_form.show()
        self.edit_btn.hide()
        self.delete_btn.hide()
        self.save_btn.show()
        self.cancel_btn.show()
        self._set_editor_navigation_enabled(False)

    def save_employee_changes(self):
        employee_id = self._editing_employee_id
        if employee_id is None:
            return

        try:
            data = read_data(self.dataset_path)
            employee_index = next(
                (index for index, person in enumerate(data["employees"])
                 if person["id"] == employee_id),
                None
            )
            if employee_index is None:
                raise ValueError("Nhân viên không còn trong dữ liệu. Hãy tải lại danh sách.")

            employee = data["employees"][employee_index]
            if self._employee_has_future_assignments(employee):
                QMessageBox.warning(
                    self,
                    "Không thể lưu",
                    "Nhân viên hiện đã có lịch phân công từ hôm nay trở đi. "
                    "Hãy gỡ phân công trước khi lưu."
                )
                return

            employee["sdt"] = self.sdt_input.text().strip()
            employee["skills"] = [
                skill.strip()
                for skill in self.skills_input.text().split(",")
                if skill.strip()
            ]
            employee["targetHours"] = self.target_hours_input.value()
            employee["targetNights"] = self.target_nights_input.value()
            shifts = {shift["name"] for shift in data["shifts"]}
            employee["unavailable"] = self._parse_requests(
                self.unavailable_input.text(),
                "Không thể làm",
                shifts
            )
            employee["wishes"] = self._parse_requests(
                self.wishes_input.text(),
                "Nguyện vọng",
                shifts
            )
            write_data(self.dataset_path, data)
        except ValueError as error:
            QMessageBox.warning(self, "Dữ liệu không hợp lệ", str(error))
            return
        except OSError as error:
            QMessageBox.critical(self, "Không thể lưu nhân viên", str(error))
            return

        self._leave_edit_mode()
        self.employees = data["employees"]
        self._sync_schedule_employee_names()
        self._refresh_position_filter()
        self.table.clearSelection()
        self.table.setCurrentCell(-1, -1)
        self._populate_employee_table()
        self._filter_employees()
        saved_row = next(
            (index for index, person in enumerate(self.employees)
             if person["id"] == employee_id),
            None
        )
        if saved_row is not None and saved_row in self._filtered_employee_indices:
            filtered_position = self._filtered_employee_indices.index(saved_row)
            self._current_page = filtered_position // self.PAGE_SIZE
            self._display_current_page()
            self.table.selectRow(saved_row)
        QMessageBox.information(
            self,
            "Đã lưu",
            "Thông tin nhân viên đã được cập nhật."
        )

    def cancel_edit(self):
        if self._editing_employee_id is None:
            return
        self._leave_edit_mode()
        self._update_employee_details()

    def _leave_edit_mode(self):
        self._editing_employee_id = None
        self.edit_form.hide()
        self.detail_info.show()
        self.edit_btn.show()
        self.save_btn.hide()
        self.cancel_btn.hide()
        self._set_editor_navigation_enabled(True)

    def _set_editor_navigation_enabled(self, enabled):
        for widget in (
            self.search,
            self.position_filter,
            self.status_filter,
            self.clear_btn,
            self.add_btn,
            self.table,
        ):
            widget.setEnabled(enabled)

    def _refresh_position_filter(self):
        current_position = self.position_filter.currentText()
        roles = sorted({
            skill
            for employee in self.employees
            for skill in employee["skills"]
        }, key=str.casefold)
        self.position_filter.blockSignals(True)
        self.position_filter.clear()
        self.position_filter.addItem("Tất cả vị trí")
        self.position_filter.addItems(roles)
        selected_index = self.position_filter.findText(current_position)
        self.position_filter.setCurrentIndex(max(selected_index, 0))
        self.position_filter.blockSignals(False)

    @staticmethod
    def _parse_requests(text, field_name, shifts):
        if not text.strip() or text.strip().casefold() == "không có":
            return []

        requests = []
        for entry in text.split(","):
            day_text, separator, shift = entry.strip().partition("-")
            day_text = day_text.strip()
            if day_text.casefold().startswith("ngày"):
                day_text = day_text[4:].strip()
            if not day_text.isascii() or not day_text.isdigit():
                raise ValueError(
                    f"{field_name}: dùng định dạng 'Ngày 1' hoặc 'Ngày 1 - Sáng'."
                )
            request = {"day": int(day_text)}
            if separator:
                shift = shift.strip()
                if shift not in shifts:
                    raise ValueError(f"{field_name}: ca '{shift}' không tồn tại.")
                request["shift"] = shift
            requests.append(request)
        return requests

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

    def load_algorithm_dataset(self, data, dataset_path=None):
        if dataset_path is not None:
            self.dataset_path = Path(dataset_path)
        self.employees = data["employees"]
        self._sync_schedule_employee_names()
        self._editing_employee_id = None
        self._refresh_position_filter()
        self._populate_employee_table()
        self._filter_employees()

    def delete_employee(self):
        if self._editing_employee_id is not None:
            return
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
        self._sync_schedule_employee_names()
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

        self._filtered_employee_indices = []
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
            if matches_search and matches_position and matches_status:
                self._filtered_employee_indices.append(row)

        self._current_page = 0
        self._display_current_page()

    def _display_current_page(self):
        page_count = max(
            1,
            (len(self._filtered_employee_indices) + self.PAGE_SIZE - 1)
            // self.PAGE_SIZE
        )
        self._current_page = min(max(self._current_page, 0), page_count - 1)
        start = self._current_page * self.PAGE_SIZE
        visible_indices = set(
            self._filtered_employee_indices[start:start + self.PAGE_SIZE]
        )
        for row in range(len(self.employees)):
            self.table.setRowHidden(row, row not in visible_indices)

        if self._filtered_employee_indices:
            first_visible = start + 1
            last_visible = min(start + self.PAGE_SIZE, len(self._filtered_employee_indices))
            self.page_summary_label.setText(
                f"Hiển thị {first_visible}-{last_visible} / "
                f"{len(self._filtered_employee_indices)} nhân viên"
            )
        else:
            self.page_summary_label.setText("Hiển thị 0 / 0 nhân viên")

        self.previous_page_button.setEnabled(self._current_page > 0)
        self.next_page_button.setEnabled(self._current_page < page_count - 1)
        while self.page_buttons_layout.count():
            item = self.page_buttons_layout.takeAt(0)
            button = item.widget()
            if button is not None:
                button.deleteLater()

        button_count = min(page_count, 5)
        first_page = min(
            max(self._current_page - 2, 0),
            page_count - button_count
        )
        for page_index in range(first_page, first_page + button_count):
            page_button = QPushButton(str(page_index + 1))
            page_button.setStyleSheet(
                """
                    QPushButton {
                        background:#2E7DDB;
                        color:white;
                        border:none;
                        border-radius:6px;
                        font-weight:bold;
                        min-width:34px;
                        min-height:32px;
                        padding:2px 8px;
                    }
                    QPushButton:hover { background:#2367BC; }
                """
                if page_index == self._current_page
                else self._pagination_button_style
            )
            page_button.setEnabled(page_count > 1)
            page_button.clicked.connect(
                lambda checked=False, selected_page=page_index: self._go_to_page(
                    selected_page
                )
            )
            self.page_buttons_layout.addWidget(page_button)

        current_row = self.table.currentRow()
        if current_row >= 0 and current_row not in visible_indices:
            self.table.clearSelection()
            self.table.setCurrentCell(-1, -1)
        self._update_employee_details()

    def _go_to_page(self, page_index):
        self._current_page = page_index
        self._display_current_page()

    def _previous_page(self):
        self._go_to_page(self._current_page - 1)

    def _next_page(self):
        self._go_to_page(self._current_page + 1)

    def clear_filters(self):
        self.search.clear()
        self.position_filter.setCurrentIndex(0)
        self.status_filter.setCurrentIndex(0)
        self.table.clearSelection()
        self.table.setCurrentCell(-1, -1)

    def _update_employee_details(self):
        if self._editing_employee_id is not None:
            return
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
