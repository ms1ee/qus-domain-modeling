"""Matplotlib chart generation for statistics. Charts are saved as PNG files."""
import datetime
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, name: str) -> str:
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def bar_chart(self, labels, values, title, name, ylabel="Count"):
        """Save a bar chart; returns the PNG path or None on failure."""
        if not labels or not values or len(labels) != len(values):
            return None
        fig = None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.8), 5))
            ax.bar(range(len(labels)), values, color="steelblue")
            ax.set_xticks(range(len(labels)))
            ax.set_xticklabels([str(label)[:20] for label in labels], rotation=45, ha="right")
            ax.set_title(title)
            ax.set_ylabel(ylabel)
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"bar chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart", f"bar chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, labels, values, title, name):
        """Save a pie chart; returns the PNG path or None on failure."""
        if not labels or not values or len(labels) != len(values) or sum(values) <= 0:
            return None
        fig = None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=[str(label)[:20] for label in labels],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"pie chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart", f"pie chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)


chart_generator = ChartGenerator()
