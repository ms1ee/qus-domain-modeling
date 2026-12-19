"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""
import datetime
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHARTS_DIR  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from query results."""

    def __init__(self, output_dir=CHARTS_DIR):
        self.output_dir = output_dir

    def _output_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def generate_bar_chart(self, data, title, prefix, xlabel="", ylabel=""):
        """Save a bar chart for a {label: value} mapping. Returns the PNG path or None."""
        if not data:
            return None
        fig = None
        try:
            labels = [str(k) for k in data.keys()]
            values = [float(v) for v in data.values()]
            fig, ax = plt.subplots(figsize=(max(6.0, 0.6 * len(labels) + 2), 5.0))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            for label in ax.get_xticklabels():
                label.set_rotation(30)
                label.set_ha("right")
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png")
            log_system_event("CHART_GENERATED", path)
            return path
        except (OSError, ValueError, TypeError) as exc:
            log_error("generate_bar_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, data, title, prefix):
        """Save a pie chart for a {label: value} mapping. Returns the PNG path or None."""
        items = [(str(k), float(v)) for k, v in data.items() if float(v) > 0] if data else []
        if not items:
            return None
        fig = None
        try:
            labels = [k for k, _ in items]
            values = [v for _, v in items]
            fig, ax = plt.subplots(figsize=(6, 6))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png")
            log_system_event("CHART_GENERATED", path)
            return path
        except (OSError, ValueError, TypeError) as exc:
            log_error("generate_pie_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)


chart_generator = ChartGenerator()
