"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def _output_path(self, filename):
        os.makedirs(FILE_PATHS["charts_dir"], exist_ok=True)
        base = os.path.basename(filename)
        if not base.lower().endswith(".png"):
            base += ".png"
        return os.path.join(FILE_PATHS["charts_dir"], base)

    def bar_chart(self, labels, values, title, filename):
        """Save a bar chart and return the PNG path, or None on failure."""
        if not labels or len(labels) != len(values):
            log_error("chart_bar", "No data to plot")
            return None
        fig = None
        try:
            path = self._output_path(filename)
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.6), 5))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"bar chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_bar", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, labels, values, title, filename):
        """Save a pie chart and return the PNG path, or None on failure."""
        if not labels or len(labels) != len(values) or sum(values) <= 0:
            log_error("chart_pie", "No data to plot")
            return None
        fig = None
        try:
            path = self._output_path(filename)
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"pie chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_pie", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)


chart_generator = ChartGenerator()
