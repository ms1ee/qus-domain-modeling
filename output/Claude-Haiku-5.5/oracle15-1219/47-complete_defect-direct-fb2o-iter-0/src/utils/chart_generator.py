"""Statistical chart generation with matplotlib (PNG files saved to data/charts)."""
import datetime
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def __init__(self):
        self.chart_dir = FILE_PATHS["chart_dir"]

    def _output_path(self, prefix, filename=None):
        os.makedirs(self.chart_dir, exist_ok=True)
        if not filename:
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            filename = f"{prefix}_{stamp}.png"
        if not filename.lower().endswith(".png"):
            filename += ".png"
        return os.path.join(self.chart_dir, os.path.basename(filename))

    def bar_chart(self, labels, values, title, xlabel="", ylabel="", filename=None):
        """Create a bar chart. Returns the PNG path, or None on failure or empty data."""
        if not labels:
            return None
        fig = None
        try:
            path = self._output_path("bar", filename)
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.8), 5))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=100)
            log_operation("CHART", "system", f"bar chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, labels, values, title, filename=None):
        """Create a pie chart. Returns the PNG path, or None on failure or empty data."""
        if not labels or not values or sum(values) <= 0:
            return None
        fig = None
        try:
            path = self._output_path("pie", filename)
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.0f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.savefig(path, format="png", dpi=100)
            log_operation("CHART", "system", f"pie chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def cleanup_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than the given number of days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            for name in os.listdir(self.chart_dir):
                if not name.lower().endswith(".png"):
                    continue
                full_path = os.path.join(self.chart_dir, name)
                if os.path.getmtime(full_path) < cutoff:
                    os.remove(full_path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
