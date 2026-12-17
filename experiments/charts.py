"""Qt charts for comparing benchmark runtime and Fitness results."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QWidget


ALGORITHM_COLORS = {
    "Backtracking": QColor("#2E7DDB"),
    "EHO": QColor("#F29D38"),
}


class ExperimentCharts(QWidget):
    """Draw grouped runtime and Fitness bar charts without extra dependencies."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.results = []
        self.setMinimumHeight(270)

    def set_results(self, results):
        self.results = list(results or [])
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("white"))
        if not self.results:
            painter.setPen(QColor("#6B7280"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Chạy thực nghiệm để xem biểu đồ")
            return

        split = self.width() // 2
        self._draw_chart(painter, 0, split, "Thời gian chạy trung bình (giây)", "mean_runtime_seconds", 3)
        self._draw_chart(painter, split, self.width() - split, "Fitness trung bình (thấp hơn tốt hơn)", "mean_fitness", 0)
        painter.end()

    def _draw_chart(self, painter, left, width, title, metric, decimals):
        pad_left, pad_right, pad_top, pad_bottom = 48, 16, 42, 62
        plot = self.results
        datasets = list(dict.fromkeys(row.get("dataset", "") for row in plot))
        values = [self._number(row.get(metric)) for row in plot]
        maximum = max(values, default=0) or 1
        maximum *= 1.15
        x0, y0 = left + pad_left, pad_top
        plot_width = max(30, width - pad_left - pad_right)
        plot_height = max(50, self.height() - pad_top - pad_bottom)

        painter.setPen(QColor("#1F1D5A"))
        font = QFont()
        font.setBold(True)
        font.setPointSize(10)
        painter.setFont(font)
        painter.drawText(left + 10, 24, title)

        regular = QFont()
        regular.setPointSize(8)
        painter.setFont(regular)
        for tick in range(5):
            ratio = tick / 4
            y = y0 + plot_height - int(plot_height * ratio)
            value = maximum * ratio
            painter.setPen(QPen(QColor("#E5E7EB"), 1))
            painter.drawLine(x0, y, x0 + plot_width, y)
            painter.setPen(QColor("#6B7280"))
            painter.drawText(left + 2, y + 4, f"{value:.{decimals}f}")

        group_width = plot_width / max(1, len(datasets))
        bar_width = min(24, group_width * 0.25)
        for index, dataset in enumerate(datasets):
            center = x0 + group_width * (index + 0.5)
            matching = [row for row in plot if row.get("dataset") == dataset]
            for algo_index, algorithm in enumerate(("Backtracking", "EHO")):
                row = next((item for item in matching if item.get("algorithm") == algorithm), None)
                if row is None:
                    continue
                value = self._number(row.get(metric))
                height = int(plot_height * value / maximum)
                offset = (algo_index - 0.5) * (bar_width + 5)
                x = int(center + offset - bar_width / 2)
                y = y0 + plot_height - height
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(ALGORITHM_COLORS[algorithm])
                painter.drawRoundedRect(x, y, int(bar_width), max(2, height), 3, 3)
            painter.setPen(QColor("#374151"))
            painter.drawText(int(center - group_width / 2), y0 + plot_height + 18,
                             int(group_width), 18, Qt.AlignmentFlag.AlignHCenter, dataset.capitalize())

        legend_y = self.height() - 13
        algorithms = ("Backtracking", "EHO")
        item_widths = [14 + painter.fontMetrics().horizontalAdvance(name) for name in algorithms]
        gap = 22
        total_width = sum(item_widths) + gap
        legend_x = left + max(8, (width - total_width) // 2)
        for algorithm, item_width in zip(algorithms, item_widths):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(ALGORITHM_COLORS[algorithm])
            painter.drawRect(legend_x, legend_y - 9, 10, 10)
            painter.setPen(QColor("#374151"))
            painter.drawText(legend_x + 15, legend_y, algorithm)
            legend_x += item_width + gap

    @staticmethod
    def _number(value):
        try:
            return max(0.0, float(value))
        except (TypeError, ValueError):
            return 0.0
