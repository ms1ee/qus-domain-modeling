"""Statistical chart generation with matplotlib (PNG output to data/charts)."""
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _prepare_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def save_bar_chart(self, labels, values, title, prefix="bar_chart"):
        """Save a bar chart. Returns the PNG path, or None on failure."""
        if not labels or len(labels) != len(values):
            return None
        try:
            path = self._prepare_path(prefix)
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.8), 5))
            bars = ax.bar([str(label) for label in labels], values, color="steelblue")
            for bar, value in zip(bars, values):
                ax.annotate(
                    str(value),
                    (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                    ha="center",
                    va="bottom",
                )
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=100)
            plt.close(fig)
            log_operation("chart", "system", f"bar chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            plt.close("all")
            log_error("chart_bar", str(exc))
            return None

    def save_pie_chart(self, labels, values, title, prefix="pie_chart"):
        """Save a pie chart. Returns the PNG path, or None on failure."""
        if not labels or len(labels) != len(values) or sum(values) <= 0:
            return None
        try:
            path = self._prepare_path(prefix)
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=[str(label) for label in labels],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=100)
            plt.close(fig)
            log_operation("chart", "system", f"pie chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            plt.close("all")
            log_error("chart_pie", str(exc))
            return None

    def clear_old_charts(self, max_age_days=CHART_RETENTION_DAYS):
        """Remove PNG charts older than max_age_days. Returns the number of removed files."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            if not os.path.isdir(self.output_dir):
                return 0
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("clear_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
