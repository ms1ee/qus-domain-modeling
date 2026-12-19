"""Statistical chart generation with matplotlib; charts are saved as PNG files."""

import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Builds bar and pie charts from data supplied by the statistics service."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _save(self, fig, name):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.output_dir, f"{name}_{stamp}.png")
            fig.savefig(path, dpi=100, bbox_inches="tight")
            log_operation("CHART", None, f"saved {path}")
            return path
        except (OSError, ValueError) as exc:
            log_error("CHART", f"save failed: {exc}")
            return None
        finally:
            plt.close(fig)

    def bar_chart(self, labels, values, title, name, xlabel="", ylabel="Count"):
        """Create a bar chart and save it as PNG. Returns the file path or None."""
        if not labels or not values:
            return None
        try:
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.6), 4.5))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
        except (ValueError, TypeError) as exc:
            plt.close("all")
            log_error("CHART", f"bar chart failed: {exc}")
            return None
        return self._save(fig, name)

    def pie_chart(self, labels, values, title, name):
        """Create a pie chart and save it as PNG. Returns the file path or None."""
        if not labels or not values or sum(values) <= 0:
            return None
        try:
            fig, ax = plt.subplots(figsize=(6, 6))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
        except (ValueError, TypeError) as exc:
            plt.close("all")
            log_error("CHART", f"pie chart failed: {exc}")
            return None
        return self._save(fig, name)

    def cleanup_old_charts(self, max_age_days=CHART_RETENTION_DAYS) -> int:
        """Delete PNG charts older than the retention period. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            names = os.listdir(self.output_dir)
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
            return 0
        for name in names:
            if not name.lower().endswith(".png"):
                continue
            path = os.path.join(self.output_dir, name)
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError:
                continue
        return removed


chart_generator = ChartGenerator()
