import sys
import json
from datetime import date, timedelta
from pathlib import Path

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QFrame,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QStackedWidget
)

import qtawesome as qta

from gui.employee_view import EmployeePage
from gui.shift_view import ShiftManagementPage
from gui.schedule_view import ShiftResultPage
from gui.dashboard import DashboardPage
from gui.setting import SettingsPage
from gui.comparison_view import ComparisonPage
from gui.algorithm_view import AlgorithmPage


class HeaderWidget(QFrame):
    def __init__(self):
        super().__init__()

        self.setFixedHeight(70)
        self.setObjectName("Header")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 0, 20, 0)

        title = QLabel("☕ Hệ thống xếp lịch quán cà phê")
        title.setObjectName("HeaderTitle")

        user = QLabel("Quản lý")
        user.setObjectName("UserLabel")

        layout.addWidget(title)
        layout.addStretch()
        layout.addWidget(user)


class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Hệ thống xếp lịch quán cà phê")
        self.resize(1400, 850)

        self.setup_ui()
        self.setup_style()

    def setup_ui(self):

        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.header = HeaderWidget()
        main_layout.addWidget(self.header)

        body_layout = QHBoxLayout()
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFixedWidth(260)

        sidebar_layout = QVBoxLayout(self.sidebar)

        self.btn_dashboard = QPushButton(" Tổng quan")
        self.btn_employee = QPushButton(" Quản lý nhân viên")
        self.btn_shift = QPushButton(" Quản lý ca làm")
        self.btn_schedule = QPushButton(" Lịch & kết quả")
        self.btn_settings = QPushButton(" Cài đặt")
        self.btn_algorithm = QPushButton(" Thuật toán")
        self.btn_comparison = QPushButton(" So sánh thuật toán")

        self.btn_dashboard.setIcon(
            qta.icon("fa5s.home", color="white")
        )

        self.btn_employee.setIcon(
            qta.icon("fa5s.users", color="white")
        )

        self.btn_shift.setIcon(
            qta.icon("fa5s.calendar-alt", color="white")
        )

        self.btn_schedule.setIcon(
            qta.icon("fa5s.clipboard-list", color="white")
        )

        self.btn_settings.setIcon(
            qta.icon("fa5s.cog", color="white")
        )
        self.btn_algorithm.setIcon(qta.icon("fa5s.code", color="white"))
        self.btn_comparison.setIcon(qta.icon("fa5s.chart-bar", color="white"))

        buttons = [
            self.btn_dashboard,
            self.btn_employee,
            self.btn_shift,
            self.btn_schedule,
            self.btn_algorithm,
            self.btn_comparison,
            self.btn_settings
        ]

        for btn in buttons:
            btn.setMinimumHeight(60)
            sidebar_layout.addWidget(btn)

        sidebar_layout.addStretch()

        self.stack = QStackedWidget()
        self.stack.setObjectName("ContentArea")

        self.dashboard_page = DashboardPage(self.stack.setCurrentIndex)
        self.employee_page = EmployeePage()
        self.shift_page = ShiftManagementPage()
        self.schedule_page = ShiftResultPage()
        self.settings_page = SettingsPage()
        self.comparison_page = ComparisonPage()
        self.algorithm_page = AlgorithmPage(self.apply_algorithm_result)
        self.algorithm_page.generated.connect(self.preview_algorithm_result)

        self.stack.addWidget(self.dashboard_page)   # 0
        self.stack.addWidget(self.employee_page)    # 1
        self.stack.addWidget(self.shift_page)       # 2
        self.stack.addWidget(self.schedule_page)    # 3
        self.stack.addWidget(self.settings_page)    # 4
        self.stack.addWidget(self.comparison_page)  # 5
        self.stack.addWidget(self.algorithm_page)   # 6

        body_layout.addWidget(self.sidebar)
        body_layout.addWidget(self.stack)

        main_layout.addLayout(body_layout)

        self.btn_dashboard.clicked.connect(
            lambda: self.stack.setCurrentIndex(0)
        )

        self.btn_employee.clicked.connect(
            lambda: self.stack.setCurrentIndex(1)
        )

        self.btn_shift.clicked.connect(
            lambda: self.stack.setCurrentIndex(2)
        )

        self.btn_schedule.clicked.connect(
            lambda: self.stack.setCurrentIndex(3)
        )

        self.btn_settings.clicked.connect(
            lambda: self.stack.setCurrentIndex(4)
        )

        self.btn_comparison.clicked.connect(
            lambda: self.stack.setCurrentIndex(5)
        )

        self.btn_algorithm.clicked.connect(
            lambda: self.stack.setCurrentIndex(6)
        )

    def setup_style(self):

        self.setStyleSheet("""

        QMainWindow{
            background-color:#EEF2F7;
        }

        QLabel{
            background:transparent;
        }

        #Header{
            background-color:#1F1D5A;
        }

        #HeaderTitle{
            color:white;
            font-size:26px;
            font-weight:bold;
            background:transparent;
        }

        #UserLabel{
            color:white;
            font-size:18px;
            padding-right:20px;
            background:transparent;
        }

        #Sidebar{
            background-color:#1F1D5A;
        }

        #Sidebar QPushButton{
            border:none;
            background:transparent;
            color:white;
            font-size:16px;
            text-align:left;
            padding-left:20px;
        }

        #Sidebar QPushButton:hover{
            background-color:#2E7DDB;
            border-radius:10px;
        }

        #Sidebar QPushButton:pressed{
            background-color:#2367BC;
        }

        #ContentArea{
            background-color:#EEF2F7;
        }

        #PageTitle{
            font-size:32px;
            font-weight:bold;
            color:#1F1D5A;
            padding:20px;
            background:transparent;
        }

        """)

    def preview_algorithm_result(self, payload):
        self.apply_algorithm_result(payload, preview=True)

    def apply_algorithm_result(self, payload, preview=False):
        data, results = payload["data"], payload["results"]
        candidates = [(name, result) for name, result in results.items() if result.get("cells")]
        if not candidates:
            return
        name, result = min(candidates, key=lambda item: (not item[1].get("valid", False),
                                                         item[1].get("fitness", float("inf"))))
        start = date.fromisoformat(data["startDate"])
        assignments = {(start + timedelta(days=day)).isoformat():
                       {shift["name"]: [] for shift in data["shifts"]}
                       for day in range(7)}
        for employee_index, employee in enumerate(data["employees"]):
            for day, demand_index in enumerate(result["cells"][employee_index * 7:employee_index * 7 + 7]):
                if demand_index >= 0:
                    job = data["demands"][demand_index]
                    assignments[(start + timedelta(days=day)).isoformat()][job["shift"]].append(employee["name"])
        if not preview:
            schedule_path = Path(__file__).resolve().parent / "datasets" / "schedules.json"
            schedule_path.write_text(json.dumps({"schedules": assignments, "published_weeks": []},
                                                ensure_ascii=False, indent=2), encoding="utf-8")
            datasets_dir = Path(__file__).resolve().parent / "datasets"
            source_name = Path(payload.get("source", "")).name
            if source_name in {"small.json", "medium.json", "large.json", "difficult.json"}:
                employee_data_path = datasets_dir / source_name
            else:
                employee_data_path = datasets_dir / "algorithm_input.json"
                employee_data_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            self.employee_page.load_algorithm_dataset(data, employee_data_path)
        self.shift_page.apply_algorithm_result(data, assignments)
        self.schedule_page.apply_algorithm_result(data, assignments, name, result)
        if not preview:
            self.stack.setCurrentIndex(3)


if __name__ == "__main__":

    app = QApplication(sys.argv)

    app.setFont(QFont("Segoe UI", 10))

    window = MainWindow()
    window.show()

    sys.exit(app.exec())
