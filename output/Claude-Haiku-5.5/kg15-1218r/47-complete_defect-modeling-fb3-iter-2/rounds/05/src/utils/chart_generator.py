"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""
import os
import time

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.logger import log_error, log_system_event

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    MATPLOTLIB_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on environment
    plt = None
    MATPLOTLIB_AVAILABLE = False


class ChartGenerator:
    """Generates bar and pie charts from already-queried data."""

    def __init__(self):
        self.output_dir = FILE_PATHS["charts_dir"]

    def _output_path(self, filename):
        os.makedirs(self.output_dir, exist_ok=True)
        return os.path.join(self.output_dir, os.path.basename(filename))

    def generate_bar_chart(self, labels, values, title, filename="bar_chart.png"):
        """Create a bar chart and return the PNG path, or None on failure."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("CHART", "matplotlib is not installed")
            return None
        if not labels or len(labels) != len(values):
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            ax.tick_params(axis="x", labelrotation=30)
            fig.tight_layout()
            path = self._output_path(filename)
            fig.savefig(path, format="png")
            log_system_event("CHART", f"saved {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, labels, values, title, filename="pie_chart.png"):
        """Create a pie chart and return the PNG path, or None on failure."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("CHART", "matplotlib is not installed")
            return None
        if not labels or len(labels) != len(values) or sum(values) <= 0:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            path = self._output_path(filename)
            fig.savefig(path, format="png")
            log_system_event("CHART", f"saved {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def clear_old_charts(self, max_age_days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than the retention period. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            if not os.path.isdir(self.output_dir):
                return 0
            for name in os.listdir(self.output_dir):
                if not name.lower().endswith(".png"):
                    continue
                path = os.path.join(self.output_dir, name)
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
