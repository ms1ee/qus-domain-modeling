"""Statistical chart generation with matplotlib (saved as PNG files)."""
import datetime
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS  # noqa: E402
from utils.logger import log_error  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, file_stem):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{file_stem}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, file_stem):
        """Create a bar chart and return the PNG path, or None on failure or empty data."""
        if not labels or not values:
            return None
        try:
            path = self._output_path(file_stem)
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_bar", str(exc))
            return None
        finally:
            plt.close("all")

    def generate_pie_chart(self, labels, values, title, file_stem):
        """Create a pie chart and return the PNG path, or None on failure or empty data."""
        if not labels or not values or sum(values) <= 0:
            return None
        try:
            path = self._output_path(file_stem)
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, format="png")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_pie", str(exc))
            return None
        finally:
            plt.close("all")

    def cleanup_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than the given number of days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
