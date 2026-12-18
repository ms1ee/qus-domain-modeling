"""Matplotlib-based chart generation. Charts are saved as PNG files under data/charts."""
import datetime
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _target_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, name="bar_chart"):
        """Create a bar chart and return the PNG path (None on failure)."""
        if not labels or not values:
            return None
        fig = None
        try:
            path = self._target_path(name)
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Value")
            ax.tick_params(axis="x", labelrotation=45)
            for label in ax.get_xticklabels():
                label.set_ha("right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_system_event("chart_generated", f"bar chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_bar", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, labels, values, title, name="pie_chart"):
        """Create a pie chart and return the PNG path (None on failure)."""
        if not labels or not values:
            return None
        fig = None
        try:
            path = self._target_path(name)
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.savefig(path, format="png")
            log_system_event("chart_generated", f"pie chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_pie", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)


chart_generator = ChartGenerator()
