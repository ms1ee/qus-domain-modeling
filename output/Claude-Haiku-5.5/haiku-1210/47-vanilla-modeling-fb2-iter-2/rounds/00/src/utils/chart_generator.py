"""Matplotlib chart generation; charts are saved as PNG files."""
import datetime as _dt
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config import settings  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or settings.FILE_PATHS["charts_dir"]

    def _save(self, fig, name):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.output_dir, f"{name}_{stamp}.png")
            fig.savefig(path, format="png", bbox_inches="tight")
            log_operation("CHART", "system", f"saved {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_save", str(exc))
            return None
        finally:
            plt.close(fig)

    def bar_chart(self, labels, values, title, name, xlabel="", ylabel=""):
        """Create a bar chart and return the PNG path (or None on failure)."""
        if not labels:
            return None
        try:
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.7), 5))
            ax.bar([str(x) for x in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            return self._save(fig, name)
        except Exception as exc:
            plt.close("all")
            log_error("bar_chart", str(exc))
            return None

    def pie_chart(self, labels, values, title, name):
        """Create a pie chart and return the PNG path (or None when there is no data)."""
        pairs = [(lab, val) for lab, val in zip(labels, values) if val and val > 0]
        if not pairs:
            return None
        try:
            fig, ax = plt.subplots(figsize=(6, 6))
            ax.pie([val for _, val in pairs], labels=[lab for lab, _ in pairs],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            return self._save(fig, name)
        except Exception as exc:
            plt.close("all")
            log_error("pie_chart", str(exc))
            return None

    def cleanup_old_charts(self, max_age_days=None):
        """Delete PNG charts older than the retention period; returns the number removed."""
        max_age = (max_age_days or settings.CHART_RETENTION_DAYS) * 86400
        removed = 0
        try:
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.endswith(".png") and time.time() - os.path.getmtime(path) > max_age:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
