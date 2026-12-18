"""Statistical chart generation with matplotlib (PNG files saved to data/charts)."""
import glob
import os
import time

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.logger import log_error, log_system_event


class ChartGenerator:
    """Creates bar and pie charts from query results."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _pyplot(self):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt

    def _output_path(self, filename):
        os.makedirs(self.output_dir, exist_ok=True)
        return os.path.join(self.output_dir, filename)

    def bar_chart(self, labels, values, title, filename, xlabel="", ylabel=""):
        """Save a bar chart as PNG. Returns the file path, or None on failure."""
        if not labels or not values or len(labels) != len(values):
            return None
        plt = None
        try:
            plt = self._pyplot()
            path = self._output_path(filename)
            fig, ax = plt.subplots(figsize=(10, 6))
            positions = list(range(len(labels)))
            ax.bar(positions, values, color="steelblue")
            ax.set_xticks(positions)
            ax.set_xticklabels([str(label)[:18] for label in labels], rotation=45, ha="right")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=100)
            log_system_event("CHART", f"bar chart saved: {path}")
            return path
        except Exception as exc:
            log_error("CHART_BAR", f"{exc}")
            return None
        finally:
            if plt is not None:
                plt.close("all")

    def pie_chart(self, labels, values, title, filename):
        """Save a pie chart as PNG. Returns the file path, or None on failure."""
        if not labels or not values or len(labels) != len(values) or sum(values) <= 0:
            return None
        plt = None
        try:
            plt = self._pyplot()
            path = self._output_path(filename)
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=100)
            log_system_event("CHART", f"pie chart saved: {path}")
            return path
        except Exception as exc:
            log_error("CHART_PIE", f"{exc}")
            return None
        finally:
            if plt is not None:
                plt.close("all")

    def remove_old_charts(self, max_age_days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than max_age_days. Returns the number of files removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 24 * 60 * 60
        try:
            for path in glob.glob(os.path.join(self.output_dir, "*.png")):
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", f"{exc}")
        return removed


chart_generator = ChartGenerator()
