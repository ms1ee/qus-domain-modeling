"""Matplotlib chart generation for circulation and inventory statistics (saved as PNG)."""
import datetime
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from query results and saves them to data/charts."""

    def __init__(self):
        self.charts_dir = FILE_PATHS["charts_dir"]

    def _output_path(self, name):
        os.makedirs(self.charts_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.charts_dir, f"{name}_{stamp}.png")

    def bar_chart(self, labels, values, title, name="bar_chart", xlabel="", ylabel=""):
        """Create a bar chart and return the PNG path, or None on failure."""
        if not labels or not values:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            for tick in ax.get_xticklabels():
                tick.set_rotation(45)
                tick.set_ha("right")
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png")
            log_operation("CHART", "system", f"bar chart saved: {path}")
            return path
        except Exception as exc:
            log_error("bar_chart", f"{type(exc).__name__}: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, labels, values, title, name="pie_chart"):
        """Create a pie chart from positive values and return the PNG path, or None."""
        pairs = [(str(label), value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie([value for _, value in pairs], labels=[label for label, _ in pairs],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png")
            log_operation("CHART", "system", f"pie chart saved: {path}")
            return path
        except Exception as exc:
            log_error("pie_chart", f"{type(exc).__name__}: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def cleanup_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than the retention period; returns the number removed."""
        if not os.path.isdir(self.charts_dir):
            return 0
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            for name in os.listdir(self.charts_dir):
                path = os.path.join(self.charts_dir, name)
                if name.lower().endswith(".png") and os.path.isfile(path) and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("cleanup_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
