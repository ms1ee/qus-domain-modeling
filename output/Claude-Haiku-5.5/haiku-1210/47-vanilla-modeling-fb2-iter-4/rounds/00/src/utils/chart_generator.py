"""Statistical chart generation with matplotlib (PNG output to data/charts)."""
import os
import time

from config.settings import FILE_PATHS
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    _MPL_AVAILABLE = True
except ImportError:  # pragma: no cover
    plt = None
    _MPL_AVAILABLE = False


class ChartGenerator:
    """Creates bar and pie charts and stores them as PNG files."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _output_path(self, filename):
        os.makedirs(self.output_dir, exist_ok=True)
        name = os.path.basename(filename)
        if not name.lower().endswith(".png"):
            name += ".png"
        return os.path.join(self.output_dir, name)

    def generate_bar_chart(self, labels, values, title, filename="bar_chart.png"):
        """Create a bar chart. Returns the PNG path or None on failure."""
        if not _MPL_AVAILABLE:
            log_error("chart", "matplotlib is not installed")
            return None
        if not labels or len(labels) != len(values):
            return None
        fig = None
        try:
            path = self._output_path(filename)
            fig, ax = plt.subplots(figsize=(10, 6))
            positions = list(range(len(labels)))
            bars = ax.bar(positions, values, color="steelblue")
            ax.set_xticks(positions)
            ax.set_xticklabels([str(lbl) for lbl in labels], rotation=45, ha="right")
            ax.set_title(title)
            ax.set_ylabel("Count")
            for bar, value in zip(bars, values):
                ax.annotate(str(value), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                            ha="center", va="bottom", fontsize=8)
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=100)
            log_operation("CHART", "system", f"Bar chart saved: {path}")
            return path
        except Exception as exc:
            log_error("chart_bar", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, labels, values, title, filename="pie_chart.png"):
        """Create a pie chart. Returns the PNG path or None on failure."""
        if not _MPL_AVAILABLE:
            log_error("chart", "matplotlib is not installed")
            return None
        if not labels or len(labels) != len(values) or sum(values) <= 0:
            return None
        fig = None
        try:
            path = self._output_path(filename)
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=100)
            log_operation("CHART", "system", f"Pie chart saved: {path}")
            return path
        except Exception as exc:
            log_error("chart_pie", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def remove_old_charts(self, max_age_days=7):
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.lower().endswith(".png") and os.path.isfile(path) and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
