"""Statistical chart generation with matplotlib, saved as PNG in data/charts."""
import datetime
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS, ensure_directories  # noqa: E402
from utils.logger import log_error  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from data supplied by the statistics service."""

    def _build_path(self, prefix):
        ensure_directories()
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(FILE_PATHS["chart_dir"], f"{prefix}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, file_prefix="bar_chart"):
        """Return the saved PNG path, or None on failure."""
        if not labels or not values or len(labels) != len(values):
            log_error("chart", "Bar chart skipped: no data")
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.8), 5))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            path = self._build_path(file_prefix)
            fig.savefig(path, format="png")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart", f"Bar chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, labels, values, title, file_prefix="pie_chart"):
        """Return the saved PNG path, or None on failure or when there is no data."""
        if not labels or not values or len(labels) != len(values) or sum(values) <= 0:
            log_error("chart", "Pie chart skipped: no data")
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            path = self._build_path(file_prefix)
            fig.savefig(path, format="png", bbox_inches="tight")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart", f"Pie chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def cleanup_old_charts(self, max_age_days=7):
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        directory = FILE_PATHS["chart_dir"]
        try:
            for name in os.listdir(directory):
                if not name.lower().endswith(".png"):
                    continue
                full_path = os.path.join(directory, name)
                if os.path.getmtime(full_path) < cutoff:
                    os.remove(full_path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
