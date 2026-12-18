"""Statistical chart generation with matplotlib. Charts are saved as PNG files."""

import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error, log_operation


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    @staticmethod
    def _pyplot():
        import matplotlib

        matplotlib.use("Agg")  # headless rendering, no GUI required
        import matplotlib.pyplot as plt

        return plt

    def _output_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def bar_chart(self, labels, values, title, prefix="bar_chart", x_label="", y_label=""):
        """Draw a bar chart and save it as PNG. Returns the file path or None."""
        if not labels:
            return None
        try:
            plt = self._pyplot()
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png", dpi=100)
            plt.close(fig)
            log_operation("CHART", "system", f"bar chart saved: {path}")
            return path
        except Exception as exc:
            log_error("bar_chart", repr(exc))
            return None

    def pie_chart(self, labels, values, title, prefix="pie_chart"):
        """Draw a pie chart and save it as PNG. Returns the file path or None."""
        if not labels or sum(values) <= 0:
            return None
        try:
            plt = self._pyplot()
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png", dpi=100)
            plt.close(fig)
            log_operation("CHART", "system", f"pie chart saved: {path}")
            return path
        except Exception as exc:
            log_error("pie_chart", repr(exc))
            return None

    def generate_statistics_charts(self, frequency_data, category_data):
        """Create the circulation bar chart and category pie chart. Returns a list of paths."""
        paths = []
        top = list(frequency_data or [])[:10]
        bar = self.bar_chart(
            [row["book_name"] for row in top],
            [row["times"] for row in top],
            "Top Circulated Books",
            prefix="circulation_bar",
            x_label="Book",
            y_label="Times borrowed",
        )
        if bar:
            paths.append(bar)
        pie = self.pie_chart(
            [row["category"] for row in category_data or []],
            [row["count"] for row in category_data or []],
            "Book Distribution by Category",
            prefix="category_pie",
        )
        if pie:
            paths.append(pie)
        return paths


chart_generator = ChartGenerator()
