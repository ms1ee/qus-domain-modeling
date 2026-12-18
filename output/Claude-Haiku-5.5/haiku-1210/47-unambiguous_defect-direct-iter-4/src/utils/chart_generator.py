"""Statistical chart generation with matplotlib (PNG output in data/charts)."""
import os
import time
from datetime import datetime

from config import settings
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    MATPLOTLIB_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on environment
    plt = None
    MATPLOTLIB_AVAILABLE = False


class ChartGenerator:
    """Creates bar and pie charts and saves them as PNG files."""

    def __init__(self):
        self.output_dir = settings.FILE_PATHS["charts_dir"]

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def _ready(self, labels, values):
        if not MATPLOTLIB_AVAILABLE:
            log_error("CHART", "matplotlib is not installed")
            return False
        if not labels or len(labels) != len(values):
            log_error("CHART", "No data available for chart")
            return False
        return True

    def bar_chart(self, labels, values, title, name, ylabel="Count"):
        """Save a bar chart. Returns the PNG path, or None on failure."""
        if not self._ready(labels, values):
            return None
        fig = None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(10, 6))
            bars = ax.bar([str(label) for label in labels], values, color="steelblue")
            for bar, value in zip(bars, values):
                ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(), str(value),
                        ha="center", va="bottom")
            ax.set_title(title)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("CHART", "system", f"Bar chart saved: {path}")
            return path
        except Exception as exc:  # never let chart errors crash the system
            log_error("CHART", f"bar chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, labels, values, title, name):
        """Save a pie chart. Zero-valued slices are omitted. Returns path or None."""
        if not self._ready(labels, values):
            return None
        pairs = [(str(label), value) for label, value in zip(labels, values) if value > 0]
        if not pairs:
            log_error("CHART", "All pie chart values are zero")
            return None
        fig = None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie([v for _, v in pairs], labels=[l for l, _ in pairs],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("CHART", "system", f"Pie chart saved: {path}")
            return path
        except Exception as exc:
            log_error("CHART", f"pie chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def remove_old_charts(self, max_age_days=30) -> int:
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 24 * 60 * 60
        try:
            if not os.path.isdir(self.output_dir):
                return 0
            for filename in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, filename)
                if filename.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
