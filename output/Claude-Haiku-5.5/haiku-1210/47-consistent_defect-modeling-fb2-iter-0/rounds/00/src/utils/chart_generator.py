"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""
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
    """Creates basic statistical charts from query results."""

    def _output_path(self, prefix):
        directory = FILE_PATHS["chart_dir"]
        os.makedirs(directory, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(directory, f"{prefix}_{stamp}.png")

    def bar_chart(self, labels, values, title, xlabel, ylabel, prefix="bar_chart"):
        """Create a bar chart and return the PNG path, or None on failure."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("bar_chart", "matplotlib is not installed")
            return None
        if not labels or len(labels) != len(values):
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            positions = list(range(len(labels)))
            ax.bar(positions, values, color="steelblue")
            ax.set_xticks(positions)
            ax.set_xticklabels([str(label) for label in labels], rotation=45, ha="right")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png")
            return path
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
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
        if not labels or len(labels) != len(values) or sum(values) <= 0:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[str(label) for label in labels],
                   autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png")
            return path
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            log_error("pie_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)


chart_generator = ChartGenerator()
