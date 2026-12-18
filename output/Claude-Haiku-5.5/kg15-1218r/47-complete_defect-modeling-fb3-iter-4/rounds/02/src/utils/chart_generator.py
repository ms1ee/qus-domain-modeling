"""Matplotlib chart generation for statistics; charts are saved as PNG files."""

import os
import re
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config import settings  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from data supplied by the statistics service."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or settings.CHARTS_DIR

    def _output_path(self, filename):
        os.makedirs(self.output_dir, exist_ok=True)
        safe_name = re.sub(r"[^A-Za-z0-9_\-]", "_", filename) or "chart"
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{safe_name}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, filename="bar_chart", x_label="", y_label=""):
        """Save a bar chart as PNG and return its path, or None on failure."""
        if not labels or not values or len(labels) != len(values):
            log_error("chart_bar", "no data to plot")
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            path = self._output_path(filename)
            fig.savefig(path, format="png")
            log_operation("chart", None, f"bar chart saved to {path}")
            return path
        except Exception as exc:  # charts must never crash the program
            log_error("chart_bar", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, labels, values, title, filename="pie_chart"):
        """Save a pie chart as PNG and return its path, or None on failure."""
        if not labels or not values or len(labels) != len(values) or sum(values) <= 0:
            log_error("chart_pie", "no data to plot")
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            path = self._output_path(filename)
            fig.savefig(path, format="png")
            log_operation("chart", None, f"pie chart saved to {path}")
            return path
        except Exception as exc:
            log_error("chart_pie", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def clean_old_charts(self, days=30):
        """Delete PNG charts older than the given number of days; return the count removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            names = os.listdir(self.output_dir)
        except OSError as exc:
            log_error("clean_charts", str(exc))
            return 0
        for name in names:
            if not name.lower().endswith(".png"):
                continue
            path = os.path.join(self.output_dir, name)
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("clean_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
