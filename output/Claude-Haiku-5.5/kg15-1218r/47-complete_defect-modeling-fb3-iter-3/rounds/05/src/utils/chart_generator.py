"""Matplotlib chart generation for circulation and inventory statistics."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error, log_operation

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    _MPL_OK = True
except ImportError:
    plt = None
    _MPL_OK = False


class ChartGenerator:
    """Creates PNG charts from query results and saves them to data/charts."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, stem):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{stem}_{stamp}.png")

    def _finish(self, fig, stem):
        try:
            path = self._output_path(stem)
            fig.savefig(path, format="png", bbox_inches="tight")
            log_operation("CHART", "system", f"saved {path}")
            return path
        except (OSError, ValueError) as exc:
            log_error("chart_save", str(exc))
            return None
        finally:
            plt.close(fig)

    def bar_chart(self, labels, values, title, stem="bar_chart", xlabel="", ylabel="Count"):
        """Create a bar chart. Returns the PNG path or None."""
        if not _MPL_OK:
            log_error("bar_chart", "matplotlib is not installed")
            return None
        if not labels or not values or len(labels) != len(values):
            return None
        try:
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.8), 5))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            return self._finish(fig, stem)
        except Exception as exc:
            plt.close("all")
            log_error("bar_chart", str(exc))
            return None

    def pie_chart(self, labels, values, title, stem="pie_chart"):
        """Create a pie chart. Returns the PNG path or None."""
        if not _MPL_OK:
            log_error("pie_chart", "matplotlib is not installed")
            return None
        pairs = [(str(l), v) for l, v in zip(labels, values) if v and v > 0]
        if not pairs:
            return None
        try:
            fig, ax = plt.subplots(figsize=(6, 6))
            ax.pie([v for _, v in pairs], labels=[l for l, _ in pairs], autopct="%1.1f%%",
                   startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            return self._finish(fig, stem)
        except Exception as exc:
            plt.close("all")
            log_error("pie_chart", str(exc))
            return None


chart_generator = ChartGenerator()
