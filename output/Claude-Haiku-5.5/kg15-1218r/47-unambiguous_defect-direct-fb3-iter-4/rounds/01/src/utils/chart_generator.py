"""Statistical chart generation with matplotlib (PNG output in data/charts)."""

import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from data supplied by the statistics service."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _output_path(self, filename):
        os.makedirs(self.output_dir, exist_ok=True)
        return os.path.join(self.output_dir, filename)

    def generate_bar_chart(self, labels, values, title, filename):
        """Save a bar chart as PNG. Returns the file path, or None on failure."""
        if not labels or not values or len(labels) != len(values):
            log_error("chart generation", f"no data for bar chart '{title}'")
            return None
        fig = None
        try:
            path = self._output_path(filename)
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("CHART", "system", f"bar chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart generation", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, labels, values, title, filename):
        """Save a pie chart as PNG. Returns the file path, or None on failure."""
        if not labels or not values or len(labels) != len(values) or sum(values) <= 0:
            log_error("chart generation", f"no data for pie chart '{title}'")
            return None
        fig = None
        try:
            path = self._output_path(filename)
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("CHART", "system", f"pie chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart generation", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def clear_charts(self):
        """Delete outdated PNG chart files. Returns the number of files removed."""
        removed = 0
        try:
            for name in os.listdir(self.output_dir):
                if name.lower().endswith(".png"):
                    os.remove(os.path.join(self.output_dir, name))
                    removed += 1
        except OSError as exc:
            log_error("chart cleanup", str(exc))
        return removed

    @staticmethod
    def timestamp():
        return datetime.now().strftime("%Y%m%d_%H%M%S")


chart_generator = ChartGenerator()
