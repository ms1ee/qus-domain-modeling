"""Matplotlib chart generation for circulation and inventory statistics."""

import os
from datetime import datetime

from config.settings import CHARTS_DIR
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # matplotlib is a declared dependency; keep the program running if missing.
    plt = None


class ChartGenerator:
    """Creates PNG charts from already-queried data and saves them to data/charts."""

    def __init__(self, output_dir: str = CHARTS_DIR):
        self.output_dir = output_dir

    def _output_path(self, name: str) -> str:
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name)
        return os.path.join(self.output_dir, f"{safe_name}_{stamp}.png")

    def _ready(self, labels, values) -> bool:
        if plt is None:
            log_error("chart", "matplotlib is not installed")
            return False
        return bool(labels) and len(labels) == len(values)

    def _save(self, figure, path):
        try:
            figure.savefig(path, dpi=120, bbox_inches="tight")
            log_operation("chart", "system", f"saved {path}")
            return path
        except (OSError, ValueError) as exc:
            log_error("chart_save", str(exc))
            return None
        finally:
            plt.close(figure)

    def generate_bar_chart(self, labels, values, title, name, xlabel="", ylabel=""):
        """Create and save a bar chart. Returns the PNG path or None."""
        if not self._ready(labels, values):
            return None
        try:
            path = self._output_path(name)
            width = max(6.0, 0.6 * len(labels) + 2)
            figure, axis = plt.subplots(figsize=(width, 5))
            bars = axis.bar([str(label) for label in labels], values, color="steelblue")
            for bar, value in zip(bars, values):
                axis.annotate(
                    str(value),
                    (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                    ha="center",
                    va="bottom",
                    fontsize=8,
                )
            axis.set_title(title)
            axis.set_xlabel(xlabel)
            axis.set_ylabel(ylabel)
            plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
            return self._save(figure, path)
        except OSError as exc:
            log_error("chart_bar", str(exc))
            return None

    def generate_pie_chart(self, labels, values, title, name):
        """Create and save a pie chart. Returns the PNG path or None."""
        if not self._ready(labels, values) or sum(values) <= 0:
            return None
        try:
            path = self._output_path(name)
            figure, axis = plt.subplots(figsize=(7, 7))
            axis.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            axis.set_title(title)
            axis.axis("equal")
            return self._save(figure, path)
        except OSError as exc:
            log_error("chart_pie", str(exc))
            return None


chart_generator = ChartGenerator()
