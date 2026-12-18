"""Statistical chart generation with matplotlib (saved as PNG files)."""
import datetime as dt
import os
import time

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.logger import log_error


class ChartGenerator:
    """Creates bar and pie charts from data supplied by the statistics service."""

    def __init__(self):
        self.output_dir = FILE_PATHS["chart_dir"]

    def _pyplot(self):
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            return plt
        except ImportError as exc:
            log_error("chart", f"matplotlib unavailable: {exc}")
            print("[ERROR] matplotlib is not installed; charts cannot be generated.")
            return None

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def bar_chart(self, labels, values, title, x_label, y_label, name):
        """Save a bar chart and return its path, or None on failure."""
        if not labels or not values:
            return None
        plt = self._pyplot()
        if plt is None:
            return None
        path = self._output_path(name)
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=100)
            plt.close(fig)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_bar", str(exc))
            return None

    def pie_chart(self, labels, values, title, name):
        """Save a pie chart and return its path, or None on failure."""
        if not labels or not values or sum(values) <= 0:
            return None
        plt = self._pyplot()
        if plt is None:
            return None
        path = self._output_path(name)
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=100)
            plt.close(fig)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_pie", str(exc))
            return None

    def cleanup_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than the retention period. Returns the count removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            if not os.path.isdir(self.output_dir):
                return 0
            for name in os.listdir(self.output_dir):
                full = os.path.join(self.output_dir, name)
                if name.lower().endswith(".png") and os.path.getmtime(full) < cutoff:
                    os.remove(full)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
