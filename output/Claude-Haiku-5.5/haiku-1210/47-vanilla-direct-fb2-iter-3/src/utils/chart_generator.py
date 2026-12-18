"""Matplotlib chart generation; charts are saved as PNG files in data/charts."""

import datetime
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def __init__(self, charts_dir=None):
        self.charts_dir = charts_dir or FILE_PATHS["charts_dir"]

    def _build_path(self, prefix):
        os.makedirs(self.charts_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.charts_dir, f"{prefix}_{stamp}.png")

    def generate_bar_chart(self, data, title, x_label, y_label, filename_prefix="bar_chart"):
        """Create a bar chart from {label: value}. Returns the PNG path or None."""
        if not data:
            return None
        labels = [str(key) for key in data.keys()]
        values = list(data.values())
        fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.8), 5))
        try:
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            path = self._build_path(filename_prefix)
            fig.savefig(path, format="png")
            log_operation("chart_generated", "system", f"bar chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("generate_bar_chart", str(exc))
            return None
        finally:
            plt.close(fig)

    def generate_pie_chart(self, data, title, filename_prefix="pie_chart"):
        """Create a pie chart from {label: value}; zero values are skipped. Returns path or None."""
        items = [(str(key), value) for key, value in data.items() if value and value > 0]
        if not items:
            return None
        labels = [key for key, _ in items]
        values = [value for _, value in items]
        fig, ax = plt.subplots(figsize=(7, 7))
        try:
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            path = self._build_path(filename_prefix)
            fig.savefig(path, format="png", bbox_inches="tight")
            log_operation("chart_generated", "system", f"pie chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("generate_pie_chart", str(exc))
            return None
        finally:
            plt.close(fig)

    def clear_old_charts(self, max_age_days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            names = os.listdir(self.charts_dir)
        except OSError as exc:
            log_error("clear_old_charts", str(exc))
            return 0
        for name in names:
            if not name.lower().endswith(".png"):
                continue
            path = os.path.join(self.charts_dir, name)
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("clear_old_charts", f"{path}: {exc}")
        return removed


chart_generator = ChartGenerator()
