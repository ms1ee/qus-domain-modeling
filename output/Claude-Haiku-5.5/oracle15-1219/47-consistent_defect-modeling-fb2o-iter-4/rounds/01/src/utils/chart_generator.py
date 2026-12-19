"""Matplotlib chart generation saved as PNG files."""
import datetime
import glob
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _save(self, figure, prefix):
        path = None
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(self.output_dir, f"{prefix}_{stamp}.png")
            figure.savefig(path, dpi=120, bbox_inches="tight")
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", f"save failed: {exc}")
            return None
        finally:
            plt.close(figure)
        log_operation("CHART", "system", f"chart saved: {path}")
        return path

    def generate_circulation_bar_chart(self, items, title="Circulation Frequency"):
        """items: list of (label, value). Returns PNG path or None."""
        if not items:
            return None
        try:
            labels = [str(label) for label, _ in items]
            values = [value for _, value in items]
            figure, axis = plt.subplots(figsize=(10, 6))
            axis.bar(range(len(values)), values, color="steelblue")
            axis.set_xticks(range(len(labels)))
            axis.set_xticklabels(labels, rotation=45, ha="right", fontsize=8)
            axis.set_ylabel("Number of circulations")
            axis.set_title(title)
            return self._save(figure, "circulation_bar")
        except Exception as exc:  # chart failures must not crash the menu
            plt.close("all")
            log_error("CHART", f"bar chart failed: {exc}")
            return None

    def generate_category_pie_chart(self, items, title="Book Categories"):
        """items: list of (label, value). Returns PNG path or None."""
        if not items:
            return None
        try:
            labels = [str(label) for label, _ in items]
            values = [value for _, value in items]
            figure, axis = plt.subplots(figsize=(8, 8))
            axis.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            axis.axis("equal")
            axis.set_title(title)
            return self._save(figure, "category_pie")
        except Exception as exc:
            plt.close("all")
            log_error("CHART", f"pie chart failed: {exc}")
            return None

    def cleanup_old_charts(self, max_age_days=7):
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 24 * 3600
        try:
            for path in glob.glob(os.path.join(self.output_dir, "*.png")):
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CHART", f"cleanup failed: {exc}")
        return removed


chart_generator = ChartGenerator()
