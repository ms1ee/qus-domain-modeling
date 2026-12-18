"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Generates bar and pie charts from label->value dictionaries."""

    def __init__(self):
        self.output_dir = FILE_PATHS["charts_dir"]

    def _output_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def generate_bar_chart(self, data, title, xlabel, ylabel, filename_prefix="bar_chart"):
        """Save a bar chart as PNG. Returns the file path, or None on failure."""
        if not data:
            return None
        fig = None
        try:
            labels = [str(key) for key in data.keys()]
            values = list(data.values())
            fig, ax = plt.subplots(figsize=(10, 6))
            bars = ax.bar(labels, values, color="steelblue")
            for bar, value in zip(bars, values):
                ax.annotate(str(value), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                            ha="center", va="bottom")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            path = self._output_path(filename_prefix)
            fig.savefig(path, format="png")
            log_operation("CHART", "system", f"bar chart saved: {path}")
            return path
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            log_error("CHART", f"bar chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, data, title, filename_prefix="pie_chart"):
        """Save a pie chart as PNG. Returns the file path, or None on failure."""
        if not data or sum(data.values()) <= 0:
            return None
        fig = None
        try:
            labels = [str(key) for key in data.keys()]
            values = list(data.values())
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            path = self._output_path(filename_prefix)
            fig.savefig(path, format="png")
            log_operation("CHART", "system", f"pie chart saved: {path}")
            return path
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            log_error("CHART", f"pie chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def clean_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than the given number of days. Returns the number removed."""
        cutoff = time.time() - days * 86400
        removed = 0
        try:
            names = os.listdir(self.output_dir)
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
            return 0
        for name in names:
            if not name.lower().endswith(".png"):
                continue
            full_path = os.path.join(self.output_dir, name)
            try:
                if os.path.getmtime(full_path) < cutoff:
                    os.remove(full_path)
                    removed += 1
            except OSError as exc:
                log_error("CHART_CLEANUP", f"{full_path}: {exc}")
        return removed


chart_generator = ChartGenerator()
