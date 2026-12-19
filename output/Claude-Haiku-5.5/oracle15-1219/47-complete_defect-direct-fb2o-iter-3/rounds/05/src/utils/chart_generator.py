"""Statistical chart generation with matplotlib (PNG files in data/charts)."""
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from already-queried data."""

    def __init__(self):
        self.charts_dir = FILE_PATHS["charts_dir"]

    def _output_path(self, name):
        os.makedirs(self.charts_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.charts_dir, f"{name}_{stamp}.png")

    def bar_chart(self, labels, values, title, name, x_label="", y_label=""):
        """Save a bar chart and return the PNG path, or None on failure."""
        if not labels:
            return None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            plt.close(fig)
            log_operation("chart", "system", path)
            return path
        except Exception as exc:
            log_error("chart_generation", str(exc))
            return None

    def pie_chart(self, labels, values, title, name):
        """Save a pie chart and return the PNG path, or None on failure."""
        if not labels or sum(values) <= 0:
            return None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.savefig(path, format="png")
            plt.close(fig)
            log_operation("chart", "system", path)
            return path
        except Exception as exc:
            log_error("chart_generation", str(exc))
            return None

    def clear_old_charts(self, keep_days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than keep_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - keep_days * 86400
        try:
            for file_name in os.listdir(self.charts_dir):
                full = os.path.join(self.charts_dir, file_name)
                if file_name.endswith(".png") and os.path.getmtime(full) < cutoff:
                    os.remove(full)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
