"""Matplotlib chart generation for circulation statistics (saved as PNG)."""
import datetime
import os

import matplotlib

matplotlib.use("Agg")  # headless rendering, no GUI needed
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts and stores them in the chart directory."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _save(self, figure, name):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.output_dir, f"{name}_{stamp}.png")
            figure.savefig(path, format="png", dpi=100, bbox_inches="tight")
            log_operation("chart", "system", f"chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart saving", str(exc))
            return None
        finally:
            plt.close(figure)

    def generate_bar_chart(self, labels, values, title, name="bar_chart",
                           xlabel="", ylabel=""):
        """Create a bar chart. Returns the PNG path or None."""
        if not labels or not values:
            return None
        try:
            figure, axis = plt.subplots(figsize=(max(6, len(labels) * 0.7), 5))
            axis.bar(labels, values, color="steelblue")
            axis.set_title(title)
            axis.set_xlabel(xlabel)
            axis.set_ylabel(ylabel)
            plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
        except Exception as exc:  # matplotlib failures must not crash the program
            log_error("bar chart generation", str(exc))
            return None
        return self._save(figure, name)

    def generate_pie_chart(self, labels, values, title, name="pie_chart"):
        """Create a pie chart. Returns the PNG path or None."""
        if not labels or not values or sum(values) <= 0:
            return None
        try:
            figure, axis = plt.subplots(figsize=(6, 6))
            axis.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            axis.set_title(title)
            axis.axis("equal")
        except Exception as exc:
            log_error("pie chart generation", str(exc))
            return None
        return self._save(figure, name)


chart_generator = ChartGenerator()
