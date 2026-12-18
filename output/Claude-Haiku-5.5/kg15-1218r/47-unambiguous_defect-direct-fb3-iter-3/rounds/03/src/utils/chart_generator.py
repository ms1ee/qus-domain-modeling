"""Matplotlib chart generation. Charts are saved as PNG files under data/charts."""
import os
import time

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.logger import log_error, log_operation


class ChartGenerator:
    """Creates bar and pie charts from query results."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    @staticmethod
    def _pyplot():
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt

    def _target(self, filename):
        os.makedirs(self.output_dir, exist_ok=True)
        return os.path.join(self.output_dir, filename)

    def bar_chart(self, labels, values, title, filename, xlabel="", ylabel=""):
        """Save a bar chart and return its path, or None on failure."""
        if not labels:
            return None
        plt = None
        try:
            plt = self._pyplot()
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            ax.tick_params(axis="x", labelrotation=30)
            fig.tight_layout()
            path = self._target(filename)
            fig.savefig(path, format="png")
            plt.close(fig)
            log_operation("CHART", "system", f"bar chart saved to {path}")
            return path
        except Exception as exc:  # matplotlib can raise many error types
            log_error("bar_chart", str(exc))
            if plt is not None:
                plt.close("all")
            return None

    def pie_chart(self, labels, values, title, filename):
        """Save a pie chart and return its path, or None on failure."""
        if not labels or not values or sum(values) <= 0:
            return None
        plt = None
        try:
            plt = self._pyplot()
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            path = self._target(filename)
            fig.savefig(path, format="png")
            plt.close(fig)
            log_operation("CHART", "system", f"pie chart saved to {path}")
            return path
        except Exception as exc:
            log_error("pie_chart", str(exc))
            if plt is not None:
                plt.close("all")
            return None

    def cleanup_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than the given number of days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            if not os.path.isdir(self.output_dir):
                return 0
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("cleanup_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
