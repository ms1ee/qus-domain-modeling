"""Statistical chart generation with matplotlib. Charts are saved as PNG files."""
import glob
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from data retrieved from the database."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name)
        return os.path.join(self.output_dir, f"{safe_name}_{stamp}.png")

    def bar_chart(self, labels, values, title, name):
        """Save a bar chart and return the PNG path, or None on failure."""
        if not labels or not values or len(labels) != len(values):
            return None
        fig = None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(10, 6))
            positions = list(range(len(labels)))
            ax.bar(positions, values, color="steelblue")
            ax.set_xticks(positions)
            ax.set_xticklabels([str(label) for label in labels], rotation=45, ha="right")
            ax.set_title(title)
            ax.set_ylabel("Count")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("CHART_GENERATE", "system", f"Bar chart saved: {path}")
            return path
        except Exception as exc:
            log_error("CHART_BAR", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, labels, values, title, name):
        """Save a pie chart and return the PNG path, or None on failure."""
        if not labels or not values or len(labels) != len(values) or sum(values) <= 0:
            return None
        fig = None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("CHART_GENERATE", "system", f"Pie chart saved: {path}")
            return path
        except Exception as exc:
            log_error("CHART_PIE", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def cleanup_old_charts(self, max_age_days=30):
        """Delete chart PNG files older than max_age_days. Returns the number of files removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 24 * 60 * 60
        try:
            for path in glob.glob(os.path.join(self.output_dir, "*.png")):
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
