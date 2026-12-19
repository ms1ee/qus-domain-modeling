"""Statistical chart generation with matplotlib (saved as PNG)."""
import datetime
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def generate_bar_chart(self, data, title, name="bar_chart", xlabel="", ylabel=""):
        """Save a bar chart of {label: value}. Returns the PNG path or None."""
        if not data:
            return None
        fig = None
        try:
            path = self._output_path(name)
            labels = [str(key) for key in data.keys()]
            values = list(data.values())
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            return path
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            log_error("generate_bar_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, data, title, name="pie_chart"):
        """Save a pie chart of {label: value}, ignoring zero slices. Returns the PNG path or None."""
        items = [(str(k), v) for k, v in data.items() if v and v > 0]
        if not items:
            return None
        fig = None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie([v for _, v in items], labels=[k for k, _ in items],
                   autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.savefig(path, format="png")
            return path
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            log_error("generate_pie_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)


chart_generator = ChartGenerator()
