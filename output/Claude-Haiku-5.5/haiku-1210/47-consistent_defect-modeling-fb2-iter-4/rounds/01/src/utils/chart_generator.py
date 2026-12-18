"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""
import os
import time
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    MATPLOTLIB_AVAILABLE = True
except ImportError:  # charts become unavailable, the rest of the system still works
    plt = None
    MATPLOTLIB_AVAILABLE = False


class ChartGenerator:
    """Creates bar and pie charts from data supplied by the statistics service."""

    def __init__(self, chart_dir):
        self.chart_dir = chart_dir

    def _target_path(self, prefix):
        os.makedirs(self.chart_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.chart_dir, f"{prefix}_{stamp}.png")

    def bar_chart(self, labels, values, title, x_label, y_label, prefix="bar_chart"):
        """Create a bar chart and return the PNG path, or None on failure."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("CHART", "matplotlib is not installed; chart skipped")
            return None
        if not labels:
            return None
        try:
            figure, axis = plt.subplots(figsize=(max(6.0, 0.7 * len(labels) + 2), 5.0))
            axis.bar([str(label) for label in labels], values, color="steelblue")
            axis.set_title(title)
            axis.set_xlabel(x_label)
            axis.set_ylabel(y_label)
            plt.setp(axis.get_xticklabels(), rotation=30, ha="right")
            figure.tight_layout()
            path = self._target_path(prefix)
            figure.savefig(path, format="png", dpi=100)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", f"bar chart failed: {exc}")
            return None
        finally:
            if MATPLOTLIB_AVAILABLE:
                plt.close("all")

    def pie_chart(self, labels, values, title, prefix="pie_chart"):
        """Create a pie chart and return the PNG path, or None on failure."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("CHART", "matplotlib is not installed; chart skipped")
            return None
        if not labels or sum(values) <= 0:
            return None
        try:
            figure, axis = plt.subplots(figsize=(7, 7))
            axis.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            axis.axis("equal")
            axis.set_title(title)
            figure.tight_layout()
            path = self._target_path(prefix)
            figure.savefig(path, format="png", dpi=100)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", f"pie chart failed: {exc}")
            return None
        finally:
            if MATPLOTLIB_AVAILABLE:
                plt.close("all")

    def cleanup_old_charts(self, max_age_days=7) -> int:
        """Delete PNG charts older than max_age_days and return how many were removed."""
        if not os.path.isdir(self.chart_dir):
            return 0
        cutoff = time.time() - max_age_days * 86400
        removed = 0
        for name in os.listdir(self.chart_dir):
            if not name.endswith(".png"):
                continue
            path = os.path.join(self.chart_dir, name)
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("CHART_CLEANUP", f"cannot remove {path}: {exc}")
        return removed


chart_generator = ChartGenerator(FILE_PATHS["chart_dir"])
