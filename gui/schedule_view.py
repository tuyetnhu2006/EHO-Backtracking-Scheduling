import json
from itertools import combinations
from pathlib import Path
from time import perf_counter

from PyQt6.QtCore import QDate, QLocale, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCalendarWidget,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QHeaderView,
)


class ShiftResultPage(QWidget):
    """Giao diện phân ca, tạo lịch tuần và xem kết quả xếp lịch."""

    EMPLOYEES = [
        ("Trần Hoài An", "Pha chế"),
        ("Nguyễn Kim Anh", "Thu ngân"),
        ("Trần Anh Tú", "Phục vụ"),
        ("Nguyễn Như Ý", "Pha chế"),
        ("Bùi Anh Vũ", "Thu ngân"),
        ("Ngô Tuyết Nhi", "Pha chế"),
    ]
    SHIFTS = ("Sáng", "Chiều")
    STAFF_PER_SHIFT = 2
    MAX_SHIFTS_PER_WEEK = 5
    SCHEDULE_FILE = Path(__file__).resolve().parents[1] / "datasets" / "schedules.json"

    def __init__(self):
        super().__init__()
        self.schedules, self.published_weeks = self._load_schedules()
        self.selected_date = QDate.currentDate()
        self.setStyleSheet("""
            QWidget { background: #EEF2F7; }
            QLabel { background: transparent; color: #1F1D5A; }
            QFrame#Card { background: white; border-radius: 14px; }
            QLabel#Muted { color: #6B7280; font-size: 13px; }
            QLabel#StatValue { color: #1F1D5A; font-size: 26px; font-weight: bold; }
            QPushButton {
                background: #2E7DDB; color: white; border: none;
                border-radius: 9px; padding: 10px 14px; font-weight: bold;
            }
            QPushButton:hover { background: #2367BC; }
            QPushButton#Secondary { background: #E8F1FC; color: #1F1D5A; }
            QPushButton#Secondary:hover { background: #D8E8FA; }
            QCalendarWidget QWidget { background: white; color: #1F1D5A; }
            QCalendarWidget QAbstractItemView::item:hover {
                background: #DBEAFE; color: #1F1D5A; border-radius: 14px;
            }
            QCalendarWidget QAbstractItemView::item:selected {
                background: #2E7DDB; color: white; border-radius: 14px;
            }
            QListWidget, QTableWidget {
                background: white; color: #333333; border: 1px solid #E5E7EB;
                border-radius: 8px; gridline-color: #EEF2F7;
            }
            QHeaderView::section {
                background: #F8FAFC; color: #1F1D5A; font-weight: bold;
                border: none; border-bottom: 1px solid #E5E7EB; padding: 9px;
            }
            QComboBox {
                background: white; color: #333333; border: 1px solid #DADFE7;
                border-radius: 8px; padding: 8px;
            }
            QComboBox QAbstractItemView {
                background: white; color: #333333;
                selection-background-color: #2E7DDB;
                selection-color: white; outline: none;
            }
            QListWidget::item { color: #333333; padding: 5px; }
            QListWidget::item:selected {
                background: #DBEAFE; color: #1F1D5A;
            }
            QCheckBox { background: transparent; color: #333333; spacing: 8px; }
            QCheckBox::indicator {
                width: 16px; height: 16px; border: 1px solid #AAB4C3;
                border-radius: 8px; background: white;
            }
            QCheckBox::indicator:checked { background: #2E7DDB; border-color: #2E7DDB; }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title_block = QVBoxLayout()
        title = QLabel("📋 Lịch ca & kết quả")
        title.setStyleSheet("font-size: 30px; font-weight: bold;")
        subtitle = QLabel("Phân công nhân viên, tạo lịch tuần và theo dõi kết quả")
        subtitle.setObjectName("Muted")
        title_block.addWidget(title)
        title_block.addWidget(subtitle)
        header.addLayout(title_block)
        header.addStretch()
        self.generate_button = QPushButton("Tạo lịch tự động")
        self.generate_button.clicked.connect(self.generate_week_schedule)
        self.save_button = QPushButton("Lưu bản nháp")
        self.save_button.setObjectName("Secondary")
        self.save_button.clicked.connect(lambda: self._save_schedule(published=False))
        self.publish_button = QPushButton("Công bố lịch")
        self.publish_button.clicked.connect(lambda: self._save_schedule(published=True))
        header.addWidget(self.generate_button)
        header.addWidget(self.save_button)
        header.addWidget(self.publish_button)
        layout.addLayout(header)

        stats = QHBoxLayout()
        self.hours_value = self._stat_card(stats, "Tổng giờ làm", "0 giờ")
        self.coverage_value = self._stat_card(stats, "Ca đã đủ người", "0/14")
        self.missing_value = self._stat_card(stats, "Ca chưa đủ người", "14")
        self.status_value = self._stat_card(stats, "Trạng thái", "Bản nháp")
        layout.addLayout(stats)

        body = QHBoxLayout()
        body.setSpacing(12)

        controls = QFrame()
        controls.setObjectName("Card")
        controls.setMinimumWidth(300)
        controls_layout = QVBoxLayout(controls)
        controls_layout.setContentsMargins(16, 14, 16, 14)
        controls_layout.setSpacing(8)
        controls_title = QLabel("Phân công trong ngày")
        controls_title.setStyleSheet("font-size: 19px; font-weight: bold;")
        controls_layout.addWidget(controls_title)
        self.calendar = QCalendarWidget()
        self.calendar.setLocale(QLocale(QLocale.Language.Vietnamese))
        self.calendar.setSelectedDate(self.selected_date)
        self.calendar.selectionChanged.connect(self._on_date_changed)
        controls_layout.addWidget(self.calendar)
        controls_layout.addWidget(QLabel("Chọn ca làm"))
        self.shift_picker = QComboBox()
        self.shift_picker.addItems(["Ca sáng (07:00–15:00)", "Ca chiều (15:00–22:00)"])
        self.shift_picker.currentIndexChanged.connect(self._refresh_view)
        controls_layout.addWidget(self.shift_picker)
        controls_layout.addWidget(QLabel("Chọn nhân viên (tối đa 2 người)"))
        self.employee_list = QListWidget()
        self.employee_checks = []
        for name, role in self.EMPLOYEES:
            item = QListWidgetItem()
            checkbox = QCheckBox(f"{name} — {role}")
            checkbox.setProperty("employee_name", name)
            self.employee_checks.append(checkbox)
            self.employee_list.addItem(item)
            self.employee_list.setItemWidget(item, checkbox)
            item.setSizeHint(checkbox.sizeHint())
        controls_layout.addWidget(self.employee_list, 1)
        self.assign_button = QPushButton("Cập nhật phân công")
        self.assign_button.clicked.connect(self.assign_selected_employees)
        controls_layout.addWidget(self.assign_button)
        body.addWidget(controls, 2)

        results = QFrame()
        results.setObjectName("Card")
        results_layout = QVBoxLayout(results)
        results_layout.setContentsMargins(16, 14, 16, 14)
        results_layout.setSpacing(8)
        results_header = QHBoxLayout()
        results_title = QLabel("Kết quả lịch trong tuần")
        results_title.setStyleSheet("font-size: 19px; font-weight: bold;")
        self.week_label = QLabel()
        self.week_label.setObjectName("Muted")
        results_header.addWidget(results_title)
        results_header.addStretch()
        results_header.addWidget(self.week_label)
        results_layout.addLayout(results_header)

        self.week_table = QTableWidget(7, 3)
        self.week_table.setHorizontalHeaderLabels(["Ngày", "Ca sáng · 07:00–15:00", "Ca chiều · 15:00–22:00"])
        self.week_table.verticalHeader().hide()
        self.week_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.week_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.week_table.setAlternatingRowColors(True)
        self.week_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.week_table.verticalHeader().setDefaultSectionSize(48)
        self.week_table.setMouseTracking(True)
        self.week_dots = []
        self.hovered_week_row = -1
        self.week_table.cellEntered.connect(self._on_week_row_hovered)
        self.week_table.cellClicked.connect(self._on_week_row_clicked)
        results_layout.addWidget(self.week_table, 1)

        selected_title = QLabel("Nhân viên trong ca đã chọn")
        selected_title.setStyleSheet("font-size: 16px; font-weight: bold;")
        results_layout.addWidget(selected_title)
        self.selected_shift_list = QListWidget()
        self.selected_shift_list.setMaximumHeight(86)
        results_layout.addWidget(self.selected_shift_list)
        self.hint_label = QLabel("Mỗi ca cần 2 nhân viên. Một người không thể làm cả hai ca trong cùng ngày.")
        self.hint_label.setObjectName("Muted")
        self.hint_label.setWordWrap(True)
        results_layout.addWidget(self.hint_label)
        self.experiment_label = QLabel("Kết quả thuật toán: Chưa chạy. Thông số: Backtracking · 2 nhân viên/ca · tối đa 5 ca/nhân viên/tuần.")
        self.experiment_label.setObjectName("Muted")
        self.experiment_label.setWordWrap(True)
        results_layout.addWidget(self.experiment_label)
        body.addWidget(results, 5)
        layout.addLayout(body, 1)

        self._refresh_view()

    def apply_algorithm_result(self, data, schedules, algorithm, result):
        self.EMPLOYEES = [(person["name"], (person.get("skills") or ["Chưa xác định"])[0])
                          for person in data["employees"]]
        self.SHIFTS = tuple(shift["name"] for shift in data["shifts"])
        self.algorithm_data = data
        self.schedules = schedules
        # A generated result is initially a preview, not a published week.
        self.published_weeks = set()
        self.selected_date = QDate.fromString(data["startDate"], "yyyy-MM-dd")
        self.calendar.setSelectedDate(self.selected_date)
        self.shift_picker.blockSignals(True)
        self.shift_picker.clear()
        for shift in data["shifts"]:
            end = (shift["startHour"] + shift["hours"]) % 24
            self.shift_picker.addItem(f'{shift["name"]} ({shift["startHour"]:02}:00–{end:02}:00)')
        self.shift_picker.blockSignals(False)
        self.week_table.setColumnCount(len(self.SHIFTS) + 1)
        self.week_table.setHorizontalHeaderLabels([
            "Ngày", *[f'{shift["name"]} · {shift["startHour"]:02}:00' for shift in data["shifts"]]
        ])
        self.employee_list.clear()
        self.employee_checks = []
        for name, role in self.EMPLOYEES:
            item = QListWidgetItem()
            checkbox = QCheckBox(f"{name} — {role}")
            checkbox.setProperty("employee_name", name)
            self.employee_checks.append(checkbox)
            self.employee_list.addItem(item)
            self.employee_list.setItemWidget(item, checkbox)
            item.setSizeHint(checkbox.sizeHint())
        self.experiment_label.setText(
            f'Kết quả {algorithm}: {"Lịch hợp lệ" if result.get("valid") else "Lịch chưa đủ điều kiện"} · '
            f'Fitness {result.get("fitness", 0):g} · {result.get("seconds", 0):.4f} giây · '
            f'{len(self.EMPLOYEES)} nhân viên · {len(self.SHIFTS)} loại ca.'
        )
        self._refresh_view()

    @staticmethod
    def _stat_card(parent_layout, title, value):
        card = QFrame()
        card.setObjectName("Card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(14, 10, 14, 10)
        label = QLabel(title)
        label.setObjectName("Muted")
        value_label = QLabel(value)
        value_label.setObjectName("StatValue")
        card_layout.addWidget(label)
        card_layout.addWidget(value_label)
        parent_layout.addWidget(card)
        return value_label

    @classmethod
    def _load_schedules(cls):
        try:
            with cls.SCHEDULE_FILE.open("r", encoding="utf-8") as file:
                data = json.load(file)
            if isinstance(data, dict):
                return data.get("schedules", {}), set(data.get("published_weeks", []))
        except (OSError, json.JSONDecodeError):
            pass
        return {}, set()

    def _week_dates(self):
        if hasattr(self, "algorithm_data"):
            start = QDate.fromString(self.algorithm_data["startDate"], "yyyy-MM-dd")
            return [start.addDays(offset) for offset in range(7)]
        monday = self.selected_date.addDays(1 - self.selected_date.dayOfWeek())
        return [monday.addDays(offset) for offset in range(7)]

    @staticmethod
    def _date_key(date):
        return date.toString("yyyy-MM-dd")

    def _day_schedule(self, date):
        return self.schedules.setdefault(self._date_key(date), {shift: [] for shift in self.SHIFTS})

    def _current_shift(self):
        return self.SHIFTS[self.shift_picker.currentIndex()]

    def _required_staff(self, date, shift):
        data = getattr(self, "algorithm_data", None)
        if data is None:
            return self.STAFF_PER_SHIFT
        day = (date.toPyDate() - QDate.fromString(data["startDate"], "yyyy-MM-dd").toPyDate()).days
        if not 0 <= day < 7:
            return 0
        return sum(job["counts"][day] for job in data["demands"] if job["shift"] == shift)

    def _on_date_changed(self):
        self.selected_date = self.calendar.selectedDate()
        self.hovered_week_row = -1
        self._refresh_view()

    def _on_week_row_clicked(self, row, _column):
        date = self._week_dates()[row]
        self.calendar.setSelectedDate(date)
        self.selected_date = date
        self._refresh_view()

    def _on_week_row_hovered(self, row, _column):
        self.hovered_week_row = row
        active_row = self.selected_date.dayOfWeek() - 1
        for index, dot in enumerate(self.week_dots):
            dot.setVisible(index == active_row or index == self.hovered_week_row)

    def assign_selected_employees(self):
        shift = self._current_shift()
        day = self._day_schedule(self.selected_date)
        selected = [
            checkbox.property("employee_name")
            for checkbox in self.employee_checks
            if checkbox.isChecked()
        ]
        if not selected:
            QMessageBox.information(self, "Chưa chọn nhân viên", "Hãy chọn ít nhất một nhân viên để phân công.")
            return
        required = self._required_staff(self.selected_date, shift)
        if len(set(day[shift]) | set(selected)) > max(required, self.STAFF_PER_SHIFT):
            QMessageBox.warning(self, "Vượt số lượng nhân viên", f"Ca này cần tối đa {max(required, self.STAFF_PER_SHIFT)} nhân viên.")
            return
        other_shift = "Chiều" if shift == "Sáng" else "Sáng"
        conflict = [name for name in selected if name in day[other_shift]]
        if conflict:
            QMessageBox.warning(self, "Trùng ca", "Nhân viên đã được xếp ca còn lại trong ngày: " + ", ".join(conflict))
            return
        current = list(day[shift])
        for name in selected:
            if name not in current and len(current) < self.STAFF_PER_SHIFT:
                current.append(name)
        day[shift] = current
        self._clear_employee_selection()
        self._refresh_view()

    def _clear_employee_selection(self):
        for checkbox in self.employee_checks:
            checkbox.setChecked(False)

    def generate_week_schedule(self):
        started = perf_counter()
        dates = self._week_dates()
        assignments = {self._date_key(date): {shift: [] for shift in self.SHIFTS} for date in dates}
        weekly_count = {name: 0 for name, _role in self.EMPLOYEES}
        tasks = [(date, shift) for date in dates for shift in self.SHIFTS]

        def place(task_index):
            if task_index == len(tasks):
                return True
            date, shift = tasks[task_index]
            key = self._date_key(date)
            candidates = [
                name for name, _role in self.EMPLOYEES
                if weekly_count[name] < self.MAX_SHIFTS_PER_WEEK
                and name not in assignments[key]["Sáng"]
                and name not in assignments[key]["Chiều"]
            ]
            candidates.sort(key=lambda name: (weekly_count[name], self._employee_index(name)))
            for pair in combinations(candidates, self.STAFF_PER_SHIFT):
                assignments[key][shift] = list(pair)
                for name in pair:
                    weekly_count[name] += 1
                if place(task_index + 1):
                    return True
                for name in pair:
                    weekly_count[name] -= 1
                assignments[key][shift] = []
            return False

        if not place(0):
            elapsed = perf_counter() - started
            self.experiment_label.setText(
                f"Kết quả Backtracking: Không tìm được lịch hợp lệ · thời gian {elapsed:.4f} giây · "
                f"{self.STAFF_PER_SHIFT} nhân viên/ca · tối đa {self.MAX_SHIFTS_PER_WEEK} ca/nhân viên/tuần."
            )
            QMessageBox.warning(self, "Không thể tạo lịch", "Không tìm được lịch thỏa mãn giới hạn ca làm hiện tại.")
            return
        elapsed = perf_counter() - started
        for date in dates:
            self.schedules[self._date_key(date)] = assignments[self._date_key(date)]
        self._refresh_view()
        self.experiment_label.setText(
            f"Kết quả Backtracking: Lịch đủ {len(tasks)} ca · thời gian {elapsed:.4f} giây · "
            f"{self.STAFF_PER_SHIFT} nhân viên/ca · tối đa {self.MAX_SHIFTS_PER_WEEK} ca/nhân viên/tuần."
        )
        QMessageBox.information(self, "Đã tạo lịch", "Lịch tuần đã được tạo bằng thuật toán quay lui. Bạn có thể điều chỉnh hoặc lưu lịch.")

    def _employee_index(self, name):
        return next(index for index, (employee, _role) in enumerate(self.EMPLOYEES) if employee == name)

    def _save_schedule(self, published):
        dates = self._week_dates()
        if published:
            incomplete = [date for date in dates for shift in self.SHIFTS
                          if len(self._day_schedule(date)[shift]) < max(self._required_staff(date, shift), self.STAFF_PER_SHIFT)]
            if incomplete:
                QMessageBox.warning(self, "Lịch chưa hoàn chỉnh", "Hãy phân đủ 2 nhân viên cho cả 14 ca trước khi công bố.")
                return
        week_key = self._date_key(dates[0])
        if published:
            self.published_weeks.add(week_key)
        else:
            self.published_weeks.discard(week_key)
        payload = {
            "schedules": self.schedules,
            "published_weeks": sorted(self.published_weeks),
        }
        try:
            self.SCHEDULE_FILE.parent.mkdir(parents=True, exist_ok=True)
            with self.SCHEDULE_FILE.open("w", encoding="utf-8") as file:
                json.dump(payload, file, ensure_ascii=False, indent=2)
        except OSError as error:
            QMessageBox.critical(self, "Không thể lưu lịch", f"Đã xảy ra lỗi khi lưu tệp lịch:\n{error}")
            return
        self._refresh_view()
        message = "Lịch đã được công bố." if published else "Bản nháp đã được lưu."
        QMessageBox.information(self, "Lưu lịch thành công", message)

    def _refresh_view(self):
        dates = self._week_dates()
        self.week_label.setText(f"Tuần {dates[0].toString('dd/MM')} – {dates[-1].toString('dd/MM/yyyy')}")
        self.week_table.setRowCount(7)
        self.week_dots = []
        active_row = self.selected_date.dayOfWeek() - 1
        total_hours = 0
        covered = 0
        for row, date in enumerate(dates):
            day = self._day_schedule(date)
            weekday_names = ["", "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
            date_cell = QWidget()
            date_cell.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            date_layout = QHBoxLayout(date_cell)
            date_layout.setContentsMargins(8, 0, 4, 0)
            date_layout.setSpacing(7)
            dot = QLabel("●")
            dot.setStyleSheet("color: #2E7DDB; font-size: 12px; background: transparent;")
            dot.setVisible(row == active_row or row == self.hovered_week_row)
            date_text = QLabel(f"{weekday_names[date.dayOfWeek()]}, {date.toString('dd/MM')}")
            date_text.setStyleSheet("color: #1F1D5A; background: transparent;")
            date_layout.addWidget(dot)
            date_layout.addWidget(date_text)
            date_layout.addStretch()
            self.week_dots.append(dot)
            self.week_table.setCellWidget(row, 0, date_cell)
            for col, shift in enumerate(self.SHIFTS, start=1):
                names = day[shift]
                text = "\n".join(names) if names else "Chưa phân công"
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                target = self._required_staff(date, shift)
                required = max(target, self.STAFF_PER_SHIFT)
                active_slot = not hasattr(self, "algorithm_data") or target > 0
                if active_slot and len(names) >= required:
                    item.setBackground(QColor("#E6F4EA"))
                    item.setForeground(QColor("#237A45"))
                    covered += 1
                elif names:
                    item.setBackground(QColor("#FFF4DF"))
                    item.setForeground(QColor("#A35A00"))
                else:
                    item.setForeground(QColor("#8690A3"))
                self.week_table.setItem(row, col, item)
                shift_data = next((item for item in getattr(self, "algorithm_data", {}).get("shifts", [])
                                   if item["name"] == shift), None)
                duration = shift_data["hours"] if shift_data else (8 if shift == "Sáng" else 7)
                total_hours += len(names) * duration
            self.week_table.setRowHeight(row, 48)

        self.hours_value.setText(f"{total_hours} giờ")
        total_slots = (sum(self._required_staff(date, shift) > 0 for date in dates for shift in self.SHIFTS)
                       if hasattr(self, "algorithm_data") else len(dates) * len(self.SHIFTS))
        self.coverage_value.setText(f"{covered}/{total_slots}")
        self.missing_value.setText(str(total_slots - covered))
        week_key = self._date_key(dates[0])
        self.status_value.setText("Đã công bố" if week_key in self.published_weeks else "Bản nháp")

        day = self._day_schedule(self.selected_date)
        shift = self._current_shift()
        self.selected_shift_list.clear()
        for name in day[shift]:
            role = next((role for employee, role in self.EMPLOYEES if employee == name), "Chưa xác định")
            self.selected_shift_list.addItem(f"{name} — {role}")
