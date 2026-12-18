"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""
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

    def _new_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def _save(self, fig, prefix):
        try:
            path = self._new_path(prefix)
            fig.savefig(path, dpi=100, bbox_inches="tight")
            log_system_event("CHART", f"Saved chart to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_save", str(exc))
            return None
        finally:
            plt.close(fig)

    def bar_chart(self, labels, values, title, prefix, xlabel="", ylabel=""):
        """Create a bar chart and return the PNG path (or None on failure)."""
        if not labels:
            return None
        try:
            fig, ax = plt.subplots(figsize=(max(6.0, 0.6 * len(labels)), 4.5))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            return self._save(fig, prefix)
        except Exception as exc:  # chart problems must never crash the program
            log_error("bar_chart", str(exc))
            plt.close("all")
            return None

    def pie_chart(self, labels, values, title, prefix):
        """Create a pie chart and return the PNG path (or None on failure)."""
        pairs = [(str(label), value) for label, value in zip(labels, values) if value]
        if not pairs:
            return None
        try:
            fig, ax = plt.subplots(figsize=(7, 6))
            ax.pie([value for _, value in pairs], labels=[label for label, _ in pairs],
                   autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            return self._save(fig, prefix)
        except Exception as exc:
            log_error("pie_chart", str(exc))
            plt.close("all")
            return None


chart_generator = ChartGenerator()
