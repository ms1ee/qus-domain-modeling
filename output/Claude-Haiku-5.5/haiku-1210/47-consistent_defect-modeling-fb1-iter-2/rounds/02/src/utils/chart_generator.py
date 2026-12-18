"""Statistical chart generation with matplotlib (saved as PNG)."""
import datetime
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS, ensure_directories  # noqa: E402
from utils.logger import log_error  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=FILE_PATHS["charts_dir"]):
        self.output_dir = output_dir

    def _output_path(self, prefix):
        ensure_directories()
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def generate_bar_chart(self, data, title, prefix="bar_chart", x_label="", y_label=""):
        """Create a bar chart from {label: value}. Returns the PNG path or None."""
        if not data:
            return None
        try:
            labels = [str(key) for key in data.keys()]
            values = list(data.values())
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.8), 5))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png")
            return path
        except Exception as exc:  # chart failures must never crash the program
            log_error("generate_bar_chart", str(exc))
            return None
        finally:
            plt.close("all")

    def generate_pie_chart(self, data, title, prefix="pie_chart"):
        """Create a pie chart from {label: value}. Returns the PNG path or None."""
        if not data or sum(data.values()) <= 0:
            return None
        try:
            labels = [str(key) for key in data.keys()]
            values = list(data.values())
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            path = self._output_path(prefix)
            fig.savefig(path, format="png")
            return path
        except Exception as exc:
            log_error("generate_pie_chart", str(exc))
            return None
        finally:
            plt.close("all")


chart_generator = ChartGenerator()
