"""Statistical chart generation with matplotlib (PNG files saved in data/charts)."""
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from data supplied by the statistics service."""

    def __init__(self, output_dir):
        self.output_dir = output_dir

    def _new_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def bar_chart(self, labels, values, title, name, ylabel="Count"):
        """Save a bar chart and return the PNG path, or None on failure."""
        if not labels:
            return None
        try:
            fig, ax = plt.subplots(figsize=(max(6.0, 0.6 * len(labels) + 2), 5))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            path = self._new_path(name)
            fig.savefig(path, format="png", dpi=100)
            log_operation("chart", "system", f"saved bar chart {path}")
            return path
        except Exception as exc:  # matplotlib or filesystem failure
            log_error("bar chart", str(exc))
            return None
        finally:
            plt.close("all")

    def pie_chart(self, labels, values, title, name):
        """Save a pie chart and return the PNG path, or None on failure."""
        if not labels or sum(values) <= 0:
            return None
        try:
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            path = self._new_path(name)
            fig.savefig(path, format="png", dpi=100)
            log_operation("chart", "system", f"saved pie chart {path}")
            return path
        except Exception as exc:
            log_error("pie chart", str(exc))
            return None
        finally:
            plt.close("all")

    def cleanup_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than the given number of days. Returns the number removed."""
        cutoff = time.time() - days * 86400
        removed = 0
        try:
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart cleanup", str(exc))
        return removed


chart_generator = ChartGenerator(FILE_PATHS["charts_dir"])
