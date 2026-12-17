"""Desktop view for repeatable Backtracking and EHO experiments."""
import csv
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                             QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout,
                             QWidget, QHeaderView)

from experiments.benchmark import DATASET_NAMES, DEFAULT_RESULTS_PATH, run_benchmarks
from experiments.charts import ExperimentCharts


class _BenchmarkWorker(QThread):
    finished_rows = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, trials):
        super().__init__()
        self.trials = trials

    def run(self):
        try:
            self.finished_rows.emit(run_benchmarks(trials=self.trials))
        except Exception as error:
            self.failed.emit(str(error))


class ComparisonPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("QWidget{background:#EEF2F7;color:#1F1D5A} QFrame#Card{background:white;border-radius:12px} QTableWidget{background:white;border:1px solid #E5E7EB;gridline-color:#EEF2F7}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        title = QLabel("So sánh thuật toán")
        title.setStyleSheet("font-size:28px;font-weight:bold")
        layout.addWidget(title)
        description = QLabel("Backtracking và Elephant Herding Optimization trên bộ dữ liệu nhỏ, vừa, lớn và khó.")
        layout.addWidget(description)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Số lần chạy mỗi thuật toán / bộ dữ liệu"))
        self.trials = QSpinBox()
        self.trials.setRange(1, 20)
        self.trials.setValue(3)
        controls.addWidget(self.trials)
        self.run_button = QPushButton("Chạy thực nghiệm")
        self.run_button.clicked.connect(self.run_experiments)
        controls.addWidget(self.run_button)
        self.status = QLabel("Đang tải kết quả đã lưu…")
        controls.addWidget(self.status, 1)
        layout.addLayout(controls)

        self.chart = ExperimentCharts()
        card = QFrame()
        card.setObjectName("Card")
        card_layout = QVBoxLayout(card)
        card_layout.addWidget(self.chart)
        layout.addWidget(card)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Bộ dữ liệu", "Thuật toán", "Lần chạy", "Thời gian TB (s)", "Fitness TB", "Lịch hợp lệ"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table, 1)
        self._load_results()

    def _load_results(self):
        try:
            with Path(DEFAULT_RESULTS_PATH).open(encoding="utf-8", newline="") as source:
                self.set_results(list(csv.DictReader(source)))
            self.status.setText(f"Kết quả đã lưu: {DEFAULT_RESULTS_PATH.name} (thiếu nhóm sẽ ghi Chưa có kết quả)")
        except (OSError, csv.Error):
            self.set_results([])
            self.status.setText("Chưa có kết quả. Nhấn Chạy thực nghiệm để bắt đầu.")

    def set_results(self, rows):
        # Biểu đồ chỉ nhận kết quả thật; không đưa dòng trống vào biểu đồ.
        self.chart.set_results(rows)
        by_pair = {(row.get("dataset"), row.get("algorithm")): row for row in rows}
        algorithms = ("Backtracking", "EHO")
        self.table.setRowCount(len(DATASET_NAMES) * len(algorithms))
        for r, (dataset, algorithm) in enumerate(
            (dataset, algorithm)
            for dataset in DATASET_NAMES
            for algorithm in algorithms
        ):
            row = by_pair.get((dataset, algorithm))
            if row is None:
                values = (dataset, algorithm, "", "", "", "Chưa có kết quả")
            else:
                try:
                    valid_rate = f'{float(row.get("valid_schedule_rate") or 0):.0%}'
                except (ValueError, TypeError):
                    valid_rate = "Không xác định"
                values = (
                    dataset, algorithm, row.get("trials", ""),
                    row.get("mean_runtime_seconds", ""),
                    row.get("mean_fitness", ""), valid_rate,
                )
            for c, value in enumerate(values):
                self.table.setItem(r, c, QTableWidgetItem(str(value)))

    def run_experiments(self):
        self.run_button.setEnabled(False)
        self.status.setText("Đang chạy 8 nhóm thực nghiệm (gồm difficult)…")
        self.worker = _BenchmarkWorker(self.trials.value())
        self.worker.finished_rows.connect(self._completed)
        self.worker.failed.connect(self._failed)
        self.worker.start()

    def _completed(self, rows):
        self.set_results(rows)
        self.status.setText(f"Hoàn tất {len(rows)} nhóm kết quả; đã lưu {DEFAULT_RESULTS_PATH.name}.")
        self.run_button.setEnabled(True)

    def _failed(self, message):
        self.status.setText("Thực nghiệm thất bại.")
        self.run_button.setEnabled(True)
        QMessageBox.critical(self, "Không thể chạy thực nghiệm", message)
