"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""
import os
import re

from config.settings import FILE_PATHS
from utils.logger import log_error, log_system_event


class ChartGenerator:
    """Creates bar and pie charts from data supplied by the statistics service."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, filename):
        os.makedirs(self.output_dir, exist_ok=True)
        base = re.sub(r"[^A-Za-z0-9_\-]", "_", str(filename)) or "chart"
        if base.lower().endswith(".png"):
            base = base[:-4]
        return os.path.join(self.output_dir, base + ".png")

    @staticmethod
    def _pyplot():
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt

    def _render(self, kind, labels, values, title, filename, x_label="", y_label=""):
        try:
            plt = self._pyplot()
        except ImportError as exc:
            log_error("chart generation", f"matplotlib is not installed: {exc}")
            return None
        try:
            path = self._output_path(filename)
            fig, ax = plt.subplots(figsize=(8, 5))
            if kind == "bar":
                ax.bar([str(label) for label in labels], values, color="steelblue")
                ax.set_xlabel(x_label)
                ax.set_ylabel(y_label)
                plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            else:
                ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
                ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, format="png")
            plt.close(fig)
            log_system_event("chart generated", path)
            return path
        except Exception as exc:  # chart failures must not crash the program
            log_error("chart generation", f"{title}: {exc}")
            return None

    def create_bar_chart(self, labels, values, title, filename, x_label="", y_label=""):
        """Create a bar chart PNG. Returns the file path, or None on failure."""
        if not labels or len(labels) != len(values):
            log_error("chart generation", f"No data for bar chart '{title}'.")
            return None
        return self._render("bar", labels, values, title, filename, x_label, y_label)

    def create_pie_chart(self, labels, values, title, filename):
        """Create a pie chart PNG. Returns the file path, or None on failure."""
        if not labels or len(labels) != len(values) or sum(values) <= 0:
            log_error("chart generation", f"No data for pie chart '{title}'.")
            return None
        return self._render("pie", labels, values, title, filename)


chart_generator = ChartGenerator()
