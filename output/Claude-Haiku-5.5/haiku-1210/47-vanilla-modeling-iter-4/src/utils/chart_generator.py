"""Statistical chart generation with matplotlib (charts saved as PNG under data/charts)."""
import datetime
import os
import time

from config.settings import FILE_PATHS
from utils.logger import log_error


class ChartGenerator:
    """Creates bar and pie charts from query results."""

    def __init__(self):
        self.output_dir = FILE_PATHS["charts_dir"]

    def _pyplot(self):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt

    def _output_path(self, name) -> str:
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def bar_chart(self, labels, values, title, name, ylabel="Count"):
        """Save a bar chart as PNG. Returns the file path, or None on failure."""
        if not labels:
            return None
        try:
            plt = self._pyplot()
        except ImportError as exc:
            log_error("chart_generation", f"matplotlib unavailable: {exc}")
            print("Charts require matplotlib, which is not installed.")
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(x) for x in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_generation", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, labels, values, title, name):
        """Save a pie chart as PNG. Returns the file path, or None on failure."""
        if not labels or not any(v for v in values):
            return None
        try:
            plt = self._pyplot()
        except ImportError as exc:
            log_error("chart_generation", f"matplotlib unavailable: {exc}")
            print("Charts require matplotlib, which is not installed.")
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[str(x) for x in labels], autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            path = self._output_path(name)
            fig.savefig(path, format="png")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_generation", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def clean_old_charts(self, max_age_days=7) -> int:
        """Delete PNG charts older than max_age_days. Returns the number of removed files."""
        removed = 0
        if not os.path.isdir(self.output_dir):
            return removed
        cutoff = time.time() - max_age_days * 24 * 3600
        try:
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
