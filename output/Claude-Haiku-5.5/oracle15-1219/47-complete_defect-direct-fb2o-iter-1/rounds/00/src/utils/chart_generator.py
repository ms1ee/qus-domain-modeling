"""Statistical chart generation with matplotlib (PNG files in data/charts)."""

import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS, CHART_RETENTION_DAYS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def __init__(self):
        self.output_dir = FILE_PATHS["charts_dir"]

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def bar_chart(self, labels, values, title, name):
        """Create a bar chart and save it as PNG. Returns the file path or None."""
        if not labels or len(labels) != len(values):
            return None
        fig = None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.8), 5))
            bars = ax.bar(labels, values, color="steelblue")
            for rect, value in zip(bars, values):
                ax.text(rect.get_x() + rect.get_width() / 2, rect.get_height(), str(value),
                        ha="center", va="bottom")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=100)
            log_operation("CHART", None, f"bar chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART_BAR", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, labels, values, title, name):
        """Create a pie chart and save it as PNG. Returns the file path or None."""
        if not labels or len(labels) != len(values) or sum(values) <= 0:
            return None
        fig = None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(6, 6))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.savefig(path, format="png", dpi=100)
            log_operation("CHART", None, f"pie chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART_PIE", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def clear_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete chart PNG files older than the given number of days. Returns the count removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            if not os.path.isdir(self.output_dir):
                return 0
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
