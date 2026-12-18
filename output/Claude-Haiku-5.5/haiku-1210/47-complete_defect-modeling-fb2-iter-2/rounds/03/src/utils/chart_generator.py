"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error, log_operation


class ChartGenerator:
    """Creates bar and pie charts from already-queried data."""

    def __init__(self):
        self.output_dir = FILE_PATHS["charts_dir"]

    def _output_path(self, name):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    @staticmethod
    def _pyplot():
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt

    def generate_bar_chart(self, labels, values, title, name):
        """Save a bar chart and return its PNG path, or None on failure."""
        if not labels or len(labels) != len(values):
            return None
        try:
            plt = self._pyplot()
            os.makedirs(self.output_dir, exist_ok=True)
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(10, 6))
            try:
                positions = list(range(len(labels)))
                ax.bar(positions, values, color="steelblue")
                ax.set_xticks(positions)
                ax.set_xticklabels(labels, rotation=45, ha="right")
                ax.set_title(title)
                ax.set_ylabel("Count")
                fig.tight_layout()
                fig.savefig(path, format="png", dpi=100)
            finally:
                plt.close(fig)
            log_operation("CHART", "system", f"bar chart saved: {path}")
            return path
        except (ImportError, OSError, ValueError, RuntimeError) as exc:
            log_error("generate_bar_chart", str(exc))
            return None

    def generate_pie_chart(self, labels, values, title, name):
        """Save a pie chart and return its PNG path, or None on failure."""
        if not labels or len(labels) != len(values) or sum(values) <= 0:
            return None
        try:
            plt = self._pyplot()
            os.makedirs(self.output_dir, exist_ok=True)
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(8, 8))
            try:
                ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
                ax.axis("equal")
                ax.set_title(title)
                fig.tight_layout()
                fig.savefig(path, format="png", dpi=100)
            finally:
                plt.close(fig)
            log_operation("CHART", "system", f"pie chart saved: {path}")
            return path
        except (ImportError, OSError, ValueError, RuntimeError) as exc:
            log_error("generate_pie_chart", str(exc))
            return None


chart_generator = ChartGenerator()
