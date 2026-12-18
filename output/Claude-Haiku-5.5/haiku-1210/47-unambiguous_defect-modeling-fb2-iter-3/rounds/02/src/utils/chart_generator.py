"""Statistical chart generation with matplotlib (saved as PNG files)."""
import os
import time
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    _MPL_AVAILABLE = True
except Exception:  # matplotlib missing or broken
    plt = None
    _MPL_AVAILABLE = False


class ChartGenerator:
    """Creates bar and pie charts from query results."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, prefix="bar_chart", xlabel="", ylabel=""):
        """Save a bar chart and return its PNG path, or None on failure."""
        if not _MPL_AVAILABLE:
            log_error("chart", "matplotlib is not available")
            return None
        if not labels or len(labels) != len(values):
            return None
        fig = None
        try:
            path = self._output_path(prefix)
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.6), 5))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("CHART", None, f"bar chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_bar", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, labels, values, title, prefix="pie_chart"):
        """Save a pie chart and return its PNG path, or None on failure."""
        if not _MPL_AVAILABLE:
            log_error("chart", "matplotlib is not available")
            return None
        pairs = [(str(l), v) for l, v in zip(labels or [], values or []) if v and v > 0]
        if not pairs:
            return None
        fig = None
        try:
            path = self._output_path(prefix)
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie([v for _, v in pairs], labels=[l for l, _ in pairs], autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("CHART", None, f"pie chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_pie", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def cleanup_old_charts(self, max_age_days=7):
        """Delete chart PNG files older than max_age_days. Returns the number removed."""
        removed = 0
        if not os.path.isdir(self.output_dir):
            return 0
        cutoff = time.time() - max_age_days * 86400
        try:
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
