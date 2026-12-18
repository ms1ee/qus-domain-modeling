"""Statistical chart generation with matplotlib (PNG output to data/charts)."""
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Builds bar and pie charts from data supplied by the statistics service."""

    def _output_path(self, name):
        directory = FILE_PATHS["charts_dir"]
        os.makedirs(directory, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        return os.path.join(directory, f"{name}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, name="bar_chart"):
        """Create a vertical bar chart and return the PNG path, or None on failure."""
        if not labels or len(labels) != len(values):
            log_error("CHART", "bar chart skipped: no data")
            return None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(10, 6))
            text_labels = [str(label) for label in labels]
            bars = ax.bar(text_labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            ax.tick_params(axis="x", labelrotation=45)
            for bar, value in zip(bars, values):
                ax.annotate(str(value), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                            ha="center", va="bottom")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("CHART", "system", f"bar chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", f"bar chart failed: {exc}")
            return None
        finally:
            plt.close("all")

    def generate_pie_chart(self, labels, values, title, name="pie_chart"):
        """Create a pie chart and return the PNG path, or None on failure."""
        if not labels or len(labels) != len(values) or sum(values) <= 0:
            log_error("CHART", "pie chart skipped: no data")
            return None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("CHART", "system", f"pie chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", f"pie chart failed: {exc}")
            return None
        finally:
            plt.close("all")

    def clear_old_charts(self, max_age_days=30):
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        directory = FILE_PATHS["charts_dir"]
        cutoff = time.time() - max_age_days * 86400
        try:
            if not os.path.isdir(directory):
                return 0
            for filename in os.listdir(directory):
                full = os.path.join(directory, filename)
                if filename.lower().endswith(".png") and os.path.getmtime(full) < cutoff:
                    os.remove(full)
                    removed += 1
        except OSError as exc:
            log_error("CHART", f"cleanup failed: {exc}")
        return removed


chart_generator = ChartGenerator()
