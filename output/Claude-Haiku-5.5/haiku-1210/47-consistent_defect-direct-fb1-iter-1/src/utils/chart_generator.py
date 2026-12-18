"""Matplotlib chart generation. Charts are saved as PNG files."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error, log_system_event


class ChartGenerator:
    """Generates bar and pie charts from query results."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _load_pyplot(self):
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            return plt
        except ImportError as exc:
            log_error("chart_generation", f"matplotlib unavailable: {exc}")
            return None

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def _save(self, plt, figure, name):
        try:
            path = self._output_path(name)
            figure.savefig(path, format="png", dpi=100, bbox_inches="tight")
            log_system_event("chart_generated", path)
            return path
        except Exception as exc:  # chart errors must not crash the program
            log_error("chart_generation", str(exc))
            return None
        finally:
            plt.close(figure)

    def generate_bar_chart(self, title, labels, values, name="bar_chart"):
        """Save a bar chart and return its path, or None on failure."""
        if not labels or not values:
            return None
        plt = self._load_pyplot()
        if plt is None:
            return None
        try:
            figure, axis = plt.subplots(figsize=(max(6, len(labels) * 0.8), 5))
            axis.bar([str(label) for label in labels], values, color="steelblue")
            axis.set_title(title)
            axis.set_ylabel("Count")
            plt.setp(axis.get_xticklabels(), rotation=30, ha="right")
        except Exception as exc:
            log_error("chart_generation", str(exc))
            return None
        return self._save(plt, figure, name)

    def generate_pie_chart(self, title, labels, values, name="pie_chart"):
        """Save a pie chart and return its path, or None on failure."""
        if not labels or not values or sum(values) <= 0:
            return None
        plt = self._load_pyplot()
        if plt is None:
            return None
        try:
            figure, axis = plt.subplots(figsize=(6, 6))
            axis.pie(values, labels=[str(label) for label in labels],
                     autopct="%1.1f%%", startangle=90)
            axis.axis("equal")
            axis.set_title(title)
        except Exception as exc:
            log_error("chart_generation", str(exc))
            return None
        return self._save(plt, figure, name)


chart_generator = ChartGenerator()
