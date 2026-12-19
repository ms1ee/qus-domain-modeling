"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""

import datetime
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error  # noqa: E402


class ChartGenerator:
    def _output_path(self, name):
        directory = FILE_PATHS["chart_dir"]
        os.makedirs(directory, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(directory, f"{name}_{stamp}.png")

    def bar_chart(self, labels, values, title, name="bar_chart"):
        """Create a bar chart; returns the PNG path or None on failure."""
        if not labels or not values:
            return None
        figure = None
        try:
            figure, axis = plt.subplots(figsize=(10, 6))
            axis.bar([str(label) for label in labels], values, color="steelblue")
            axis.set_title(title)
            axis.set_ylabel("Count")
            plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
            figure.tight_layout()
            path = self._output_path(name)
            figure.savefig(path, format="png")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_generation", str(exc))
            return None
        finally:
            if figure is not None:
                plt.close(figure)

    def pie_chart(self, labels, values, title, name="pie_chart"):
        """Create a pie chart; returns the PNG path or None on failure."""
        if not labels or not values or sum(values) <= 0:
            return None
        figure = None
        try:
            figure, axis = plt.subplots(figsize=(8, 8))
            axis.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            axis.axis("equal")
            axis.set_title(title)
            path = self._output_path(name)
            figure.savefig(path, format="png")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_generation", str(exc))
            return None
        finally:
            if figure is not None:
                plt.close(figure)

    def clean_old_charts(self, max_age_days=7):
        """Delete chart PNG files older than max_age_days; returns the number removed."""
        directory = FILE_PATHS["chart_dir"]
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("clean_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
