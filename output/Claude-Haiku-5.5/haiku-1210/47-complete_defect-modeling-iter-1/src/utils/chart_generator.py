"""Matplotlib chart generation for circulation and inventory statistics."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    MATPLOTLIB_AVAILABLE = True
except ImportError:
    plt = None
    MATPLOTLIB_AVAILABLE = False


class ChartGenerator:
    """Creates PNG charts in the data/charts directory."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, filename):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{filename}_{stamp}.png")

    @staticmethod
    def _can_draw(labels, values):
        if not MATPLOTLIB_AVAILABLE:
            log_error("chart", "matplotlib is not installed")
            return False
        return bool(labels) and bool(values) and len(labels) == len(values)

    def generate_bar_chart(self, labels, values, title, filename):
        """Save a bar chart and return its PNG path, or None on failure."""
        if not self._can_draw(labels, values):
            return None
        figure = None
        try:
            figure, axis = plt.subplots(figsize=(10, 6))
            axis.bar(labels, values, color="steelblue")
            axis.set_title(title)
            axis.set_ylabel("Count")
            plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
            figure.tight_layout()
            path = self._output_path(filename)
            figure.savefig(path, format="png")
            return path
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            log_error("chart_bar", str(exc))
            return None
        finally:
            if figure is not None:
                plt.close(figure)

    def generate_pie_chart(self, labels, values, title, filename):
        """Save a pie chart and return its PNG path, or None on failure."""
        if not self._can_draw(labels, values):
            return None
        figure = None
        try:
            figure, axis = plt.subplots(figsize=(8, 8))
            axis.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            axis.axis("equal")
            axis.set_title(title)
            path = self._output_path(filename)
            figure.savefig(path, format="png")
            return path
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            log_error("chart_pie", str(exc))
            return None
        finally:
            if figure is not None:
                plt.close(figure)


chart_generator = ChartGenerator()
