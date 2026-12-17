import json
from pathlib import Path

from PyQt6.QtCore import Qt, QDate
from PyQt6.QtGui import QColor, QBrush
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QAbstractItemView,
    QLineEdit, QComboBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QMessageBox, QDialog, QDialogButtonBox, QFormLayout, QDateEdit
)


class AddShiftDialog(QDialog):
    """Dialog for assigning one employee to a shift on a selected date."""

    def __init__(self, parent, employees, selected_date, shifts=("Sáng", "Chiều")):
        super().__init__(parent)
        self.setWindowTitle("Thêm ca làm")
        self.setMinimumWidth(390)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.date_input = QDateEdit(selected_date)
        self.date_input.setCalendarPopup(True)
        self.date_input.setDisplayFormat("dd/MM/yyyy")

        self.shift_input = QComboBox()
        self.shift_input.addItems(list(shifts))

        self.employee_input = QComboBox()
        for name, role in employees:
            self.employee_input.addItem(f"{name} — {role}", name)

        form.addRow("Ngày:", self.date_input)
        form.addRow("Ca làm:", self.shift_input)
        form.addRow("Nhân viên:", self.employee_input)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self):
        return (
            self.date_input.date(),
            self.shift_input.currentText(),
            self.employee_input.currentData(),
        )


class ShiftManagementPage(QWidget):
    """Weekly employee-by-day shift calendar matching the Shift Management mockup."""

    SCHEDULE_FILE = (
        Path(__file__).resolve().parents[1] / "datasets" / "schedules.json"
    )

    # Keep this list consistent with the current demo employee list in schedule_view.py.
    EMPLOYEES = [
        ("Trần Hoài An", "Pha chế"),
        ("Nguyễn Kim Anh", "Thu ngân"),
        ("Trần Anh Tú", "Phục vụ"),
        ("Nguyễn Như Ý", "Pha chế"),
        ("Bùi Anh Vũ", "Thu ngân"),
        ("Ngô Tuyết Nhi", "Pha chế"),
    ]

    SHIFTS = ("Sáng", "Chiều")
    SHIFT_TIMES = {
        "Sáng": "07:00–15:00",
        "Chiều": "15:00–22:00",
    }
    REQUIRED_PER_DAY = 4

    def __init__(self):
        super().__init__()
        self.schedules, self.published_weeks = self._load_schedules()
        self.selected_date = QDate.currentDate()
        self._build_ui()
        self._refresh_calendar()

    def _load_schedules(self):
        try:
            if self.SCHEDULE_FILE.exists():
                with self.SCHEDULE_FILE.open("r", encoding="utf-8") as file:
                    payload = json.load(file)
                if isinstance(payload, dict):
                    schedules = payload.get("schedules", {})
                    published = payload.get("published_weeks", [])
                    if isinstance(schedules, dict):
                        return schedules, set(published)
        except (OSError, json.JSONDecodeError) as error:
            QMessageBox.warning(
                self, "Không thể đọc lịch", f"Không đọc được dữ liệu lịch:\n{error}"
            )
        return {}, set()

    def apply_algorithm_result(self, data, schedules):
        self.algorithm_data = data
        self.EMPLOYEES = [(person["name"], person["skills"][0]) for person in data["employees"]]
        self.SHIFTS = tuple(shift["name"] for shift in data["shifts"])
        self.SHIFT_TIMES = {
            shift["name"]: f'{shift["startHour"]:02}:00–{(shift["startHour"] + shift["hours"]) % 24:02}:00'
            for shift in data["shifts"]
        }
        self.REQUIRED_BY_DAY = [sum(job["counts"][day] for job in data["demands"])
                                for day in range(7)]
        self.schedules = schedules
        self.published_weeks = set()
        start = QDate.fromString(data["startDate"], "yyyy-MM-dd")
        self.selected_date = start
        self.position_filter.clear()
        self.position_filter.addItems(["Tất cả vị trí", *sorted({role for _, role in self.EMPLOYEES})])
        self.shift_filter.clear()
        self.shift_filter.addItems(["Tất cả ca", *self.SHIFTS, "Nghỉ"])
        self._refresh_calendar()

    def _save_schedules(self):
        payload = {
            "schedules": self.schedules,
            "published_weeks": sorted(self.published_weeks),
        }
        try:
            self.SCHEDULE_FILE.parent.mkdir(parents=True, exist_ok=True)
            temporary_file = self.SCHEDULE_FILE.with_suffix(".tmp")
            with temporary_file.open("w", encoding="utf-8") as file:
                json.dump(payload, file, ensure_ascii=False, indent=2)
            temporary_file.replace(self.SCHEDULE_FILE)
            return True
        except OSError as error:
            QMessageBox.critical(
                self, "Không thể lưu lịch", f"Không thể lưu dữ liệu:\n{error}"
            )
            return False

    def _build_ui(self):
        self.setStyleSheet("""
            QWidget { background: #EEF2F7; color: #1F1D5A; }
            QLabel { background: transparent; }
            QFrame#CalendarCard { background: white; border-radius: 14px; }
            QLabel#PageTitle { color: #1F1D5A; font-size: 29px; font-weight: bold; }
            QLabel#SubTitle { color: #748094; font-size: 13px; }
            QPushButton {
                background: white; color: #1F1D5A; border: 1px solid #E1E7EF;
                border-radius: 9px; padding: 10px 14px; font-weight: bold;
            }
            QPushButton:hover { background: #E8F1FC; }
            QPushButton#PrimaryButton {
                background: #2E7DDB; color: white; border: none;
            }
            QPushButton#PrimaryButton:hover { background: #2367BC; }
            QLineEdit, QComboBox {
                background: white; color: #333333; border: 1px solid #DCE2EA;
                border-radius: 9px; padding: 9px 12px; min-height: 24px;
            }
            QComboBox QAbstractItemView {
                background: white; color: #333333;
                selection-background-color: #DBEAFE; selection-color: #1F1D5A;
            }
            QTableWidget {
                background: white; color: #1F1D5A; border: none;
                gridline-color: #E8ECF2; selection-background-color: #EEF4FC;
                selection-color: #1F1D5A;
            }
            QHeaderView::section {
                background: white; color: #1F1D5A; font-weight: bold;
                border: none; border-bottom: 1px solid #E5EAF0; padding: 10px 4px;
            }
        """)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(13)

        # Page title and primary action.
        header = QHBoxLayout()
        title_block = QVBoxLayout()
        title = QLabel("▦  Shift Management")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Xếp ca làm và theo dõi số người trong từng ca theo tuần")
        subtitle.setObjectName("SubTitle")
        title_block.addWidget(title)
        title_block.addWidget(subtitle)
        header.addLayout(title_block)
        header.addStretch()

        self.add_button = QPushButton("+ Thêm ca làm")
        self.add_button.setObjectName("PrimaryButton")
        self.add_button.clicked.connect(self._add_assignment)
        header.addWidget(self.add_button)
        root.addLayout(header)

        # Week navigation and filters.
        controls = QHBoxLayout()
        self.previous_button = QPushButton("‹")
        self.previous_button.setFixedWidth(48)
        self.previous_button.clicked.connect(lambda: self._move_week(-7))
        self.week_label = QLabel()
        self.week_label.setMinimumWidth(220)
        self.week_label.setStyleSheet("font-size: 16px; font-weight: bold;")
        self.next_button = QPushButton("›")
        self.next_button.setFixedWidth(48)
        self.next_button.clicked.connect(lambda: self._move_week(7))
        self.today_button = QPushButton("Tuần này")
        self.today_button.clicked.connect(self._go_to_current_week)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Tìm nhân viên...")
        self.search_input.textChanged.connect(self._refresh_calendar)
        self.position_filter = QComboBox()
        self.position_filter.addItems(["Tất cả vị trí", "Pha chế", "Thu ngân", "Phục vụ"])
        self.position_filter.currentIndexChanged.connect(self._refresh_calendar)
        self.shift_filter = QComboBox()
        self.shift_filter.addItems(["Tất cả ca", "Sáng", "Chiều", "Nghỉ"])
        self.shift_filter.currentIndexChanged.connect(self._refresh_calendar)

        controls.addWidget(self.previous_button)
        controls.addWidget(self.week_label)
        controls.addWidget(self.next_button)
        controls.addWidget(self.today_button)
        controls.addSpacing(12)
        controls.addWidget(self.search_input, 2)
        controls.addWidget(self.position_filter, 1)
        controls.addWidget(self.shift_filter, 1)
        root.addLayout(controls)

        # Main calendar card.
        card = QFrame()
        card.setObjectName("CalendarCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 14, 18, 14)
        card_layout.setSpacing(8)

        card_header = QHBoxLayout()
        calendar_title = QLabel("Lịch ca tuần")
        calendar_title.setStyleSheet("font-size: 18px; font-weight: bold;")
        card_header.addWidget(calendar_title)
        card_header.addStretch()
        card_header.addWidget(self._legend("Dưới 4 người", "#FCE7E7", "#B94242"))
        card_header.addWidget(self._legend("Nghỉ", "#F1F3F6", "#7B8493"))
        card_header.addWidget(self._legend("Chiều 15:00–22:00", "#FDE8C8", "#A45D12"))
        card_header.addWidget(self._legend("Sáng 07:00–15:00", "#DDF0FC", "#2876A8"))
        card_layout.addLayout(card_header)

        self.week_table = QTableWidget()
        self.week_table.setColumnCount(8)
        self.week_table.setHorizontalHeaderLabels(["Nhân viên"] * 8)
        self.week_table.verticalHeader().hide()
        self.week_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.week_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.week_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.week_table.setShowGrid(False)
        self.week_table.setAlternatingRowColors(False)
        self.week_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        for column in range(1, 8):
            self.week_table.horizontalHeader().setSectionResizeMode(
                column, QHeaderView.ResizeMode.Stretch
            )
        self.week_table.verticalHeader().setDefaultSectionSize(57)
        self.week_table.setMinimumHeight(480)
        card_layout.addWidget(self.week_table)
        root.addWidget(card, 1)

        self.status_label = QLabel("")
        self.status_label.setObjectName("SubTitle")
        root.addWidget(self.status_label)

    @staticmethod
    def _legend(text, background, foreground):
        label = QLabel(text)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setStyleSheet(
            f"background:{background}; color:{foreground}; border-radius:14px; "
            "padding:6px 12px; font-weight:bold;"
        )
        return label

    def _week_dates(self):
        if hasattr(self, "algorithm_data"):
            start = QDate.fromString(self.algorithm_data["startDate"], "yyyy-MM-dd")
            return [start.addDays(offset) for offset in range(7)]
        monday = self.selected_date.addDays(1 - self.selected_date.dayOfWeek())
        return [monday.addDays(offset) for offset in range(7)]

    @staticmethod
    def _date_key(day):
        return day.toString("yyyy-MM-dd")

    def _day_assignments(self, day):
        key = self._date_key(day)
        return self.schedules.get(key, {"Sáng": [], "Chiều": []})

    def _move_week(self, number_of_days):
        self.selected_date = self.selected_date.addDays(number_of_days)
        self._refresh_calendar()

    def _go_to_current_week(self):
        self.selected_date = QDate.currentDate()
        self._refresh_calendar()

    def _filtered_employees(self):
        keyword = self.search_input.text().strip().casefold()
        position = self.position_filter.currentText()
        selected_shift = self.shift_filter.currentText()
        result = []

        for name, role in self.EMPLOYEES:
            if keyword and keyword not in name.casefold():
                continue
            if position != "Tất cả vị trí" and role != position:
                continue
            if selected_shift in self.SHIFTS:
                appears = False
                for day in self._week_dates():
                    if name in self._day_assignments(day).get(selected_shift, []):
                        appears = True
                        break
                if not appears:
                    continue
            result.append((name, role))
        return result

    def _refresh_calendar(self, *_args):
        dates = self._week_dates()
        first_day = dates[0]
        last_day = dates[-1]
        self.week_label.setText(
            f"{first_day.toString('d')} – {last_day.toString('d MMMM, yyyy')}"
        )

        headers = ["Nhân viên"]
        day_names = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]
        for index, day in enumerate(dates):
            headers.append(f"{day_names[index]} · {day.toString('dd/MM')}")
        self.week_table.setHorizontalHeaderLabels(headers)

        employees = self._filtered_employees()
        self.week_table.setRowCount(len(employees) + 1)

        visible_shift_filter = self.shift_filter.currentText()
        for row, (name, role) in enumerate(employees):
            name_item = QTableWidgetItem(f"{name}\n{role}")
            name_item.setForeground(QBrush(QColor("#1F1D5A")))
            name_item.setFont(self._bold_font(10))
            name_item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
            self.week_table.setItem(row, 0, name_item)

            for column, day in enumerate(dates, start=1):
                assignments = self._day_assignments(day)
                assigned_shift = None
                for shift in self.SHIFTS:
                    if name in assignments.get(shift, []):
                        assigned_shift = shift
                        break

                if visible_shift_filter == "Nghỉ" and assigned_shift is not None:
                    display = "—"
                    background = "#FFFFFF"
                    foreground = "#A0A8B4"
                elif assigned_shift is None:
                    display = "Nghỉ"
                    background = "#F1F3F6"
                    foreground = "#7B8493"
                else:
                    display = f"{assigned_shift}\n{self.SHIFT_TIMES[assigned_shift]}"
                    if assigned_shift == "Sáng":
                        background, foreground = "#DDF0FC", "#2876A8"
                    else:
                        background, foreground = "#FDE8C8", "#A45D12"

                item = QTableWidgetItem(display)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                item.setBackground(QBrush(QColor(background)))
                item.setForeground(QBrush(QColor(foreground)))
                item.setFont(self._bold_font(9))
                self.week_table.setItem(row, column, item)

        # Daily totals use the complete schedule, not the filtered employee rows.
        footer_row = len(employees)
        footer_title = QTableWidgetItem("Tổng người mỗi ngày")
        footer_title.setFont(self._bold_font(9))
        self.week_table.setItem(footer_row, 0, footer_title)

        total_assigned = 0
        shortage_days = 0
        for column, day in enumerate(dates, start=1):
            assignments = self._day_assignments(day)
            names = set(assignments.get("Sáng", [])) | set(assignments.get("Chiều", []))
            count = len(names)
            total_assigned += count
            required = (self.REQUIRED_BY_DAY[column - 1] if hasattr(self, "REQUIRED_BY_DAY")
                        else self.REQUIRED_PER_DAY)
            if count < required:
                shortage_days += 1
            item = QTableWidgetItem(f"{count} người")
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item.setFont(self._bold_font(10))
            item.setForeground(QBrush(QColor("#B94242" if count < required else "#1F1D5A")))
            if day == QDate.currentDate():
                item.setBackground(QBrush(QColor("#EEF4FC")))
            self.week_table.setItem(footer_row, column, item)

        self.week_table.setRowHeight(footer_row, 42)
        self.status_label.setText(
            f"Đang hiển thị {len(employees)} nhân viên · "
            f"{total_assigned} lượt phân công trong tuần · "
            f"{shortage_days} ngày chưa đủ người theo nhu cầu"
        )

    @staticmethod
    def _bold_font(size):
        from PyQt6.QtGui import QFont
        font = QFont("Segoe UI", size)
        font.setBold(True)
        return font

    def _add_assignment(self):
        dialog = AddShiftDialog(self, self.EMPLOYEES, self.selected_date, self.SHIFTS)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        chosen_date, shift, employee_name = dialog.values()
        key = self._date_key(chosen_date)
        day_data = self.schedules.setdefault(key, {"Sáng": [], "Chiều": []})
        day_data.setdefault("Sáng", [])
        day_data.setdefault("Chiều", [])

        if employee_name in day_data["Sáng"] or employee_name in day_data["Chiều"]:
            QMessageBox.warning(
                self, "Không thể phân công",
                "Nhân viên này đã được xếp ca trong ngày đã chọn."
            )
            return
        if len(day_data[shift]) >= 2:
            QMessageBox.warning(
                self, "Ca đã đủ người",
                f"Ca {shift.lower()} đã có đủ 2 nhân viên theo cấu hình hiện tại."
            )
            return

        day_data[shift].append(employee_name)
        if not self._save_schedules():
            day_data[shift].remove(employee_name)
            return

        self.selected_date = chosen_date
        self._refresh_calendar()
        QMessageBox.information(self, "Đã cập nhật", "Đã thêm nhân viên vào ca làm và lưu lịch.")
