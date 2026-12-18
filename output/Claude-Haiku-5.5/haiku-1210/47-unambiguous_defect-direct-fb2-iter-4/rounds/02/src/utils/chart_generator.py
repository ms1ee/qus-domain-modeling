"""Statistical chart generation with matplotlib (PNG files in data/charts)."""
import datetime
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS, ensure_directories  # noqa: E402
from utils.logger import log_error  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from data already queried from the database."""

    def _output_path(self, prefix: str) -> str:
        ensure_directories()
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safe_prefix = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in prefix)
        return os.path.join(FILE_PATHS["charts_dir"], f"{safe_prefix}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, file_prefix="bar_chart"):
        if not labels or len(labels) != len(values):
            log_error("CHART", "bar chart skipped: no data")
            return None
        path = self._output_path(file_prefix)
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            return path
        except Exception as exc:  # rendering or file errors must not stop the program
            log_error("CHART", f"bar chart failed: {exc}")
            return None
        finally:
            plt.close("all")

    def generate_pie_chart(self, labels, values, title, file_prefix="pie_chart"):
        if not labels or len(labels) != len(values) or sum(values) <= 0:
            log_error("CHART", "pie chart skipped: no data")
            return None
        path = self._output_path(file_prefix)
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, format="png")
            return path
        except Exception as exc:
            log_error("CHART", f"pie chart failed: {exc}")
            return None
        finally:
            plt.close("all")

    def cleanup_old_charts(self, days=CHART_RETENTION_DAYS) -> int:
        """Delete PNG charts older than the retention period. Returns the count removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            ensure_directories()
            for name in os.listdir(FILE_PATHS["charts_dir"]):
                path = os.path.join(FILE_PATHS["charts_dir"], name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
