"""Statistical chart generation using matplotlib (PNG output)."""
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS  # noqa: E402
from utils.logger import log_error  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from query results and saves them as PNG files."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _new_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, x_label="", y_label="",
                           prefix="bar_chart"):
        """Create a bar chart and return the PNG path, or None on failure."""
        if not labels or not values:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            ax.tick_params(axis="x", labelrotation=30)
            fig.tight_layout()
            path = self._new_path(prefix)
            fig.savefig(path, format="png")
            return path
        except Exception as exc:  # matplotlib or filesystem errors must not crash the program
            log_error("generate_bar_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, labels, values, title, prefix="pie_chart"):
        """Create a pie chart and return the PNG path, or None on failure."""
        if not labels or not values or sum(values) <= 0:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%",
                   startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            path = self._new_path(prefix)
            fig.savefig(path, format="png")
            return path
        except Exception as exc:
            log_error("generate_pie_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def clean_old_charts(self, days=CHART_RETENTION_DAYS):
        """Remove PNG charts older than the given number of days; return the count removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            if not os.path.isdir(self.output_dir):
                return 0
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("clean_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
