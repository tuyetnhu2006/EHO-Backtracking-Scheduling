from PyQt6.QtWidgets import *
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHeaderView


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

        search_layout.addWidget(self.search, 4)
        search_layout.addWidget(self.position_filter, 2)
        search_layout.addWidget(self.status_filter, 2)
        search_layout.addWidget(add_btn, 1)

        main_layout.addLayout(search_layout)

        content_layout = QHBoxLayout()

        self.table = QTableWidget()

        self.table.setColumnCount(5)

        self.table.setHorizontalHeaderLabels([
            "Mã NV",
            "Họ và tên",
            "Điện thoại",
            "Vị trí",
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

        self.employees = [
            ["NV001", "Trần Hoài An", "012345678", "Pha chế", "Đang làm"],
            ["NV002", "Nguyễn Kim Anh", "098765432", "Thu ngân", "Đang làm"],
            ["NV003", "Trần Anh Tú", "090123456", "Phục vụ", "Đã nghỉ"],
            ["NV004", "Nguyễn Như Ý", "091234567", "Pha chế", "Đang làm"],
            ["NV005", "Bùi Anh Vũ", "092222222", "Thu ngân", "Đang làm"],
            ["NV006", "Ngô Tuyết Nhi", "093333333", "Pha chế", "Đang làm"]
        ]

        self.table.setRowCount(len(self.employees))

        for row, employee in enumerate(self.employees):
            for col, value in enumerate(employee):
                item = QTableWidgetItem(value)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, col, item)

        self.search.textChanged.connect(self._filter_employees)
        self.position_filter.currentTextChanged.connect(self._filter_employees)
        self.status_filter.currentTextChanged.connect(self._filter_employees)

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

        name = QLabel("Trần Hoài An")
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name.setStyleSheet("""
            color:#1F1D5A;
            font-size:22px;
            font-weight:bold;
            background:transparent;
        """)

        info = QLabel(
            "Điện thoại: 012345678\n\n"
            "Mail:\n"
            "hoaian@email.com\n\n"
            "Vị trí:\n"
            "Pha chế"
        )

        info.setStyleSheet("""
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

        detail_layout.addWidget(avatar)
        detail_layout.addWidget(name)
        detail_layout.addSpacing(10)
        detail_layout.addWidget(info)
        detail_layout.addStretch()
        detail_layout.addWidget(edit_btn)

        content_layout.addWidget(self.table, 3)
        content_layout.addWidget(detail, 1)

        main_layout.addLayout(content_layout)

    def _filter_employees(self):
        search_text = self.search.text().strip().casefold()
        selected_position = self.position_filter.currentText()
        selected_status = self.status_filter.currentText()

        for row, employee in enumerate(self.employees):
            matches_search = (
                not search_text
                or search_text in employee[0].casefold()
                or search_text in employee[1].casefold()
            )
            matches_position = (
                selected_position == "Tất cả vị trí"
                or employee[3] == selected_position
            )
            matches_status = (
                selected_status == "Tất cả trạng thái"
                or employee[4] == selected_status
            )
            self.table.setRowHidden(
                row,
                not (matches_search and matches_position and matches_status)
            )
