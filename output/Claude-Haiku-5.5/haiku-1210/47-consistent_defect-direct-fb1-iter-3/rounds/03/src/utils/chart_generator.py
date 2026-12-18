"""Matplotlib chart generation for circulation statistics (saved as PNG)."""

import datetime
import os

from config.settings import FILE_PATHS
from utils.logger import log_error

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    MATPLOTLIB_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on the environment
    plt = None
    MATPLOTLIB_AVAILABLE = False


class ChartGenerator:
    """Creates bar and pie charts and saves them as PNG files."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def bar_chart(self, labels, values, title, name):
        """Create a bar chart and return the PNG path, or None on failure."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("bar_chart", "matplotlib is not installed")
            return None
        if not labels:
            return None
        fig, ax = plt.subplots(figsize=(10, 6))
        try:
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("bar_chart", str(exc))
            return None
        finally:
            plt.close(fig)

    def pie_chart(self, labels, values, title, name):
        """Create a pie chart and return the PNG path, or None on failure."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("pie_chart", "matplotlib is not installed")
            return None
        if not values or sum(values) == 0:
            return None
        fig, ax = plt.subplots(figsize=(7, 7))
        try:
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("pie_chart", str(exc))
            return None
        finally:
            plt.close(fig)


chart_generator = ChartGenerator()
