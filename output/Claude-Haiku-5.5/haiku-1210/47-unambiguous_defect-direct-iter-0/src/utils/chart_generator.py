"""Statistical chart generation with matplotlib (PNG output to data/charts)."""
import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from data already queried by the caller."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _build_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def bar_chart(self, labels, values, title, name="bar_chart"):
        """Save a bar chart as PNG. Returns the file path, or None on failure."""
        if not labels or not values or len(labels) != len(values):
            return None
        figure = None
        try:
            figure, axis = plt.subplots(figsize=(10, 6))
            axis.bar([str(label) for label in labels], values, color="steelblue")
            axis.set_title(title)
            axis.set_ylabel("Count")
            plt.setp(axis.get_xticklabels(), rotation=30, ha="right")
            figure.tight_layout()
            path = self._build_path(name)
            figure.savefig(path, format="png")
            log_system_event("CHART", f"saved {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_bar", str(exc))
            return None
        finally:
            if figure is not None:
                plt.close(figure)

    def pie_chart(self, labels, values, title, name="pie_chart"):
        """Save a pie chart as PNG. Zero-valued slices are skipped. Returns path or None."""
        if not labels or not values or len(labels) != len(values):
            return None
        pairs = [(str(label), value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            return None
        figure = None
        try:
            figure, axis = plt.subplots(figsize=(8, 8))
            axis.pie([v for _, v in pairs], labels=[l for l, _ in pairs],
                     autopct="%1.1f%%", startangle=90)
            axis.axis("equal")
            axis.set_title(title)
            path = self._build_path(name)
            figure.savefig(path, format="png")
            log_system_event("CHART", f"saved {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_pie", str(exc))
            return None
        finally:
            if figure is not None:
                plt.close(figure)


chart_generator = ChartGenerator()
