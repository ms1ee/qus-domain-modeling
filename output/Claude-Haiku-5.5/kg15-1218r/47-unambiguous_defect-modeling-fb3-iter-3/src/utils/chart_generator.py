"""Statistical chart generation with matplotlib (PNG files in data/charts)."""

import datetime
import os
import time

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.logger import log_error, log_system_event

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    _MPL_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on environment
    plt = None
    _MPL_AVAILABLE = False


class ChartGenerator:
    def __init__(self, charts_dir: str):
        self.charts_dir = charts_dir

    def _output_path(self, prefix: str) -> str:
        os.makedirs(self.charts_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.charts_dir, f"{prefix}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, prefix="bar_chart",
                           x_label="", y_label=""):
        """Create a bar chart and save it as PNG. Returns the file path or None."""
        if not _MPL_AVAILABLE:
            log_error("CHART", "matplotlib is not available")
            return None
        if not labels or not values or len(labels) != len(values):
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(max(6.0, 0.6 * len(labels) + 3), 5.0))
            bars = ax.bar([str(item) for item in labels], values, color="steelblue")
            ax.bar_label(bars, padding=2)
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            ax.tick_params(axis="x", labelrotation=45)
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png", dpi=120)
            log_system_event("CHART", f"Saved bar chart {path}")
            return path
        except Exception as exc:
            log_error("CHART", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, labels, values, title, prefix="pie_chart"):
        """Create a pie chart and save it as PNG. Returns the file path or None."""
        if not _MPL_AVAILABLE:
            log_error("CHART", "matplotlib is not available")
            return None
        pairs = [(label, value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie([value for _, value in pairs],
                   labels=[str(label) for label, _ in pairs],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            path = self._output_path(prefix)
            fig.savefig(path, format="png", dpi=120)
            log_system_event("CHART", f"Saved pie chart {path}")
            return path
        except Exception as exc:
            log_error("CHART", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def cleanup_old_charts(self, days=CHART_RETENTION_DAYS) -> int:
        """Remove PNG charts older than the retention period. Returns the number removed."""
        if not os.path.isdir(self.charts_dir):
            return 0
        cutoff = time.time() - days * 86400
        removed = 0
        try:
            for name in os.listdir(self.charts_dir):
                if not name.endswith(".png"):
                    continue
                path = os.path.join(self.charts_dir, name)
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator(FILE_PATHS["charts_dir"])
