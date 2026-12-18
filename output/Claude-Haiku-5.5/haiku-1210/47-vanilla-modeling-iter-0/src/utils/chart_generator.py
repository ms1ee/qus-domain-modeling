"""Statistical chart generation with matplotlib (PNG files in data/charts)."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error, log_operation


def _import_pyplot():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


class ChartGenerator:
    """Creates bar and pie charts from query results."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, name="bar_chart",
                           x_label="", y_label=""):
        """Save a bar chart as PNG and return its path (None on failure)."""
        if not labels or not values:
            return None
        path = None
        try:
            plt = _import_pyplot()
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            plt.close(fig)
        except Exception as exc:
            log_error("CHART", f"bar chart generation failed: {exc}")
            return None
        log_operation("CHART", "system", f"bar chart saved to {path}")
        return path

    def generate_pie_chart(self, labels, values, title, name="pie_chart"):
        """Save a pie chart as PNG and return its path (None on failure)."""
        pairs = [(str(label), value) for label, value in zip(labels, values) if value]
        if not pairs:
            return None
        path = None
        try:
            plt = _import_pyplot()
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie([value for _, value in pairs], labels=[label for label, _ in pairs],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            fig.savefig(path, format="png")
            plt.close(fig)
        except Exception as exc:
            log_error("CHART", f"pie chart generation failed: {exc}")
            return None
        log_operation("CHART", "system", f"pie chart saved to {path}")
        return path


chart_generator = ChartGenerator()
