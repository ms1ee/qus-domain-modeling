"""Statistical chart generation with matplotlib (saved as PNG under data/charts)."""
import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")  # headless rendering
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_KEEP_COUNT, FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from data gathered by the statistics service."""

    def __init__(self):
        self.output_dir = FILE_PATHS["charts_dir"]

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def bar_chart(self, labels, values, title, name="bar_chart"):
        """Save a vertical bar chart. Returns the PNG path or None on failure."""
        if not labels or not values or len(labels) != len(values):
            log_error("CHART_BAR", "no data to plot")
            return None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            plt.close(fig)
            log_system_event("CHART", f"saved {path}")
            return path
        except Exception as exc:  # matplotlib or file system errors
            log_error("CHART_BAR", str(exc))
            plt.close("all")
            return None

    def pie_chart(self, labels, values, title, name="pie_chart"):
        """Save a pie chart. Returns the PNG path or None on failure."""
        if not labels or not values or len(labels) != len(values) or sum(values) <= 0:
            log_error("CHART_PIE", "no data to plot")
            return None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            fig.savefig(path, format="png")
            plt.close(fig)
            log_system_event("CHART", f"saved {path}")
            return path
        except Exception as exc:
            log_error("CHART_PIE", str(exc))
            plt.close("all")
            return None

    def cleanup_old_charts(self, keep=CHART_KEEP_COUNT):
        """Delete the oldest PNG charts, keeping the newest `keep` files."""
        try:
            files = [
                os.path.join(self.output_dir, name)
                for name in os.listdir(self.output_dir)
                if name.lower().endswith(".png")
            ]
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
            return 0
        files.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        removed = 0
        for old in files[keep:]:
            try:
                os.remove(old)
                removed += 1
            except OSError as exc:
                log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
