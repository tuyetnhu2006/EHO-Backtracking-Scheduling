from PyQt6.QtWidgets import *
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QHeaderView


class ShiftManagementPage(QWidget):

    def __init__(self):
        super().__init__()

        self.setStyleSheet("""
        QWidget{
            background:#EEF2F7;
        }

        QLabel{
            color:#1F1D5A;
            background:transparent;
        }

        QFrame#Card{
            background:white;
            border-radius:15px;
        }

        QPushButton{
            background:white;
            color:#1F1D5A;
            border:none;
            border-radius:10px;
            padding:12px;
            font-weight:bold;
        }

        QPushButton:hover{
            background:#F3F4F6;
        }

        QLineEdit{
            background:white;
            border:none;
            border-radius:10px;
            padding:10px;
            color:#333333;
        }

        QComboBox{
            background:white;
            border:none;
            border-radius:10px;
            padding:10px;
            color:#333333;
        }
        """)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        header_layout = QHBoxLayout()

        title_layout = QVBoxLayout()

        title = QLabel("📅 Quản lý ca làm")
        title.setStyleSheet("""
            font-size:34px;
            font-weight:bold;
        """)

        subtitle = QLabel(
            "Quản lý ca làm trong tuần và phân công nhân viên"
        )

        subtitle.setStyleSheet("""
            color:#6B7280;
            font-size:14px;
        """)

        title_layout.addWidget(title)
        title_layout.addWidget(subtitle)

        add_shift_btn = QPushButton("+ Thêm ca")

        add_shift_btn.setStyleSheet("""
        QPushButton{
            background:#2E7DDB;
            color:white;
            border:none;
            border-radius:12px;
            padding:12px;
            font-weight:bold;
        }

        QPushButton:hover{
            background:#2367BC;
        }
        """)

        header_layout.addLayout(title_layout)
        header_layout.addStretch()
        header_layout.addWidget(add_shift_btn)

        main_layout.addLayout(header_layout)

        toolbar = QHBoxLayout()

        prev_btn = QPushButton("❮")
        next_btn = QPushButton("❯")

        week_label = QLabel("7 - 13 tháng 12, 2026")

        week_label.setStyleSheet("""
            font-size:28px;
            font-weight:bold;
            color:#1F1D5A;
        """)

        week_btn = QPushButton("Tuần này")

        search = QLineEdit()
        search.setPlaceholderText("Tìm nhân viên...")

        pos_filter = QComboBox()
        pos_filter.addItems([
            "Tất cả vị trí",
            "Pha chế",
            "Thu ngân",
            "Phục vụ"
        ])

        shift_filter = QComboBox()
        shift_filter.addItems([
            "Tất cả ca",
            "Ca sáng",
            "Ca chiều",
            "Nghỉ"
        ])

        toolbar.addWidget(prev_btn)
        toolbar.addWidget(week_label)
        toolbar.addWidget(next_btn)
        toolbar.addWidget(week_btn)

        toolbar.addStretch()

        toolbar.addWidget(search)
        toolbar.addWidget(pos_filter)
        toolbar.addWidget(shift_filter)

        main_layout.addLayout(toolbar)

        card = QFrame()
        card.setObjectName("Card")

        card_layout = QVBoxLayout(card)

        schedule_title = QLabel("Lịch làm việc trong tuần")

        schedule_title.setStyleSheet("""
            font-size:26px;
            font-weight:bold;
        """)

        card_layout.addWidget(schedule_title)

        self.schedule_table = QTableWidget()

        self.schedule_table.setColumnCount(8)

        self.schedule_table.setHorizontalHeaderLabels([
            "Nhân viên",
            "T2 • 07/12",
            "T3 • 08/12",
            "T4 • 09/12",
            "T5 • 10/12",
            "T6 • 11/12",
            "T7 • 12/12",
            "CN • 13/12"
        ])

        self.schedule_table.verticalHeader().hide()

        self.schedule_table.horizontalHeader().setFixedHeight(60)

        self.schedule_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

        self.schedule_table.setColumnWidth(0, 260)

        self.schedule_table.setShowGrid(False)

        self.schedule_table.setFrameShape(
            QFrame.Shape.NoFrame
        )

        self.schedule_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.schedule_table.setSelectionMode(
            QAbstractItemView.SelectionMode.NoSelection
        )

        self.schedule_table.setFocusPolicy(
            Qt.FocusPolicy.NoFocus
        )

        self.schedule_table.setStyleSheet("""
        QTableWidget{
            background:white;
            border:none;
            color:#374151;
            gridline-color:transparent;
            outline:none;
            font-size:14px;
        }

        QHeaderView::section{
            background:white;
            color:#1F1D5A;
            font-size:16px;
            font-weight:700;
            border:none;
            border-bottom:2px solid #E5E7EB;
            padding:14px 10px;
        }

        QTableCornerButton::section{
            background:white;
            border:none;
        }

        QTableWidget::item{
            border-bottom:1px solid #EEF2F7;
            padding:12px;
        }
        """)

        employees = [
            ("HA", "Trần Hoài An", "Pha chế"),
            ("KA", "Nguyễn Kim Anh", "Thu ngân"),
            ("AT", "Trần Anh Tú", "Phục vụ"),
            ("NY", "Nguyễn Như Ý", "Pha chế"),
            ("AV", "Bùi Anh Vũ", "Thu ngân"),
            ("TN", "Ngô Tuyết Nhi", "Pha chế")
        ]

        shifts = [
            ["Morning","Morning","Afternoon","Off","Morning","Afternoon","Off"],
            ["Afternoon","Off","Morning","Morning","Off","Morning","Afternoon"],
            ["Off","Afternoon","Afternoon","Morning","Morning","Off","Morning"],
            ["Morning","Afternoon","Off","Afternoon","Afternoon","Morning","Off"],
            ["Off","Morning","Off","Off","Afternoon","Afternoon","Morning"],
            ["Afternoon","Off","Off","Afternoon","Off","Morning","Off"]
        ]

        self.schedule_table.setRowCount(len(employees))

        for row, employee in enumerate(employees):

            code, name, role = employee

            employee_item = QTableWidgetItem(
                f"{code}\n\n{name}\n{role}"
            )

            employee_item.setForeground(
                QColor("#1F1D5A")
            )

            self.schedule_table.setItem(
                row,
                0,
                employee_item
            )

            self.schedule_table.setRowHeight(
                row,
                70
            )

            for col in range(7):

                shift = shifts[row][col]

                item = QTableWidgetItem()

                if shift == "Morning":

                    item.setText(
                        "Sáng\n07:00-15:00"
                    )

                    item.setBackground(
                        QColor("#D8EBFF")
                    )

                    item.setForeground(
                        QColor("#1976D2")
                    )

                elif shift == "Afternoon":

                    item.setText(
                        "Chiều\n15:00-22:00"
                    )

                    item.setBackground(
                        QColor("#FBE4BF")
                    )

                    item.setForeground(
                        QColor("#B86200")
                    )

                else:

                    item.setText("Nghỉ")

                    item.setBackground(
                        QColor("#ECEFF3")
                    )

                    item.setForeground(
                        QColor("#8690A3")
                    )

                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignCenter
                )

                self.schedule_table.setItem(
                    row,
                    col + 1,
                    item
                )

        card_layout.addWidget(self.schedule_table)

        footer = QHBoxLayout()

        footer.addWidget(QLabel("T2: 4 nhân viên"))
        footer.addWidget(QLabel("T3: 4 nhân viên"))
        footer.addWidget(QLabel("T4: 3 nhân viên"))
        footer.addWidget(QLabel("T5: 4 nhân viên"))
        footer.addWidget(QLabel("T6: 4 nhân viên"))
        footer.addWidget(QLabel("T7: 5 nhân viên"))
        footer.addWidget(QLabel("CN: 3 nhân viên"))

        card_layout.addLayout(footer)

        main_layout.addWidget(card)
