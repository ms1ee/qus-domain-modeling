"""Statistical chart generation with matplotlib (PNG output)."""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from already-queried data."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _output_path(self, filename):
        os.makedirs(self.output_dir, exist_ok=True)
        return os.path.join(self.output_dir, filename)

    def generate_bar_chart(self, labels, values, title, filename):
        """Save a bar chart as PNG. Returns the file path, or None on failure."""
        if not labels or len(labels) != len(values):
            return None
        figure = None
        try:
            path = self._output_path(filename)
            figure, axes = plt.subplots(figsize=(10, 6))
            axes.bar(labels, values, color="steelblue")
            axes.set_title(title)
            axes.set_ylabel("Count")
            axes.tick_params(axis="x", labelrotation=45)
            for label in axes.get_xticklabels():
                label.set_ha("right")
            figure.tight_layout()
            figure.savefig(path, format="png")
            log_system_event("CHART", f"Saved bar chart {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART_GENERATION", str(exc))
            return None
        finally:
            if figure is not None:
                plt.close(figure)

    def generate_pie_chart(self, labels, values, title, filename):
        """Save a pie chart as PNG. Returns the file path, or None on failure."""
        if not labels or len(labels) != len(values) or sum(values) <= 0:
            return None
        figure = None
        try:
            path = self._output_path(filename)
            figure, axes = plt.subplots(figsize=(8, 8))
            axes.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            axes.set_title(title)
            axes.axis("equal")
            figure.tight_layout()
            figure.savefig(path, format="png")
            log_system_event("CHART", f"Saved pie chart {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART_GENERATION", str(exc))
            return None
        finally:
            if figure is not None:
                plt.close(figure)


chart_generator = ChartGenerator()
