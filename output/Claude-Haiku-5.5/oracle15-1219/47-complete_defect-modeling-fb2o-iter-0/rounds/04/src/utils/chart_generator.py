"""Statistical chart generation with matplotlib. Charts are saved as PNG files."""
import datetime
import os

from config.settings import FILE_PATHS
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    MATPLOTLIB_AVAILABLE = True
except ImportError:
    plt = None
    MATPLOTLIB_AVAILABLE = False


class ChartGenerator:
    """Creates bar and pie charts and saves them to the charts directory."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def bar_chart(self, labels, values, title, prefix="bar_chart"):
        """Create a bar chart and return the PNG path, or None on failure."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("bar_chart", "matplotlib is not installed")
            return None
        if not labels or not values:
            return None
        fig = None
        try:
            path = self._output_path(prefix)
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.8), 5))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("chart", None, f"bar chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("bar_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, labels, values, title, prefix="pie_chart"):
        """Create a pie chart and return the PNG path, or None on failure."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("pie_chart", "matplotlib is not installed")
            return None
        pairs = [(label, value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            return None
        fig = None
        try:
            path = self._output_path(prefix)
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie([value for _, value in pairs], labels=[str(label) for label, _ in pairs], autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("chart", None, f"pie chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("pie_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)


chart_generator = ChartGenerator()
