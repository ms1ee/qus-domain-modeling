"""Matplotlib chart generation. Charts are saved as PNG files."""
import os
import time
from datetime import datetime

from config.settings import FILE_PATHS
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
    """Creates bar and pie charts from already-queried data."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _new_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def bar_chart(self, title, labels, values, x_label="", y_label="", prefix="bar_chart"):
        """Create a bar chart and return the PNG path, or None on failure."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("chart_generation", "matplotlib is not installed")
            return None
        if not labels or not values or len(labels) != len(values):
            return None
        fig = None
        try:
            path = self._new_path(prefix)
            fig, ax = plt.subplots(figsize=(10, 6))
            positions = list(range(len(labels)))
            bars = ax.bar(positions, values, color="steelblue")
            ax.set_xticks(positions)
            ax.set_xticklabels([str(label)[:18] for label in labels], rotation=30, ha="right")
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            for bar, value in zip(bars, values):
                ax.annotate(str(value), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                            ha="center", va="bottom", fontsize=8)
            fig.tight_layout()
            fig.savefig(path, dpi=100)
            log_system_event("chart_generated", path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_generation", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, title, labels, values, prefix="pie_chart"):
        """Create a pie chart (zero-valued slices are skipped) and return the PNG path."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("chart_generation", "matplotlib is not installed")
            return None
        pairs = [(label, value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            return None
        fig = None
        try:
            path = self._new_path(prefix)
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie([value for _, value in pairs], labels=[label for label, _ in pairs],
                   autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, dpi=100)
            log_system_event("chart_generated", path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_generation", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def cleanup_old_charts(self, max_age_days=30):
        """Delete PNG charts older than ``max_age_days``. Returns the number removed."""
        cutoff = time.time() - max_age_days * 86400
        removed = 0
        try:
            names = os.listdir(self.output_dir)
        except OSError:
            return 0
        for name in names:
            if not name.endswith(".png"):
                continue
            full_path = os.path.join(self.output_dir, name)
            try:
                if os.path.getmtime(full_path) < cutoff:
                    os.remove(full_path)
                    removed += 1
            except OSError:
                continue
        return removed


chart_generator = ChartGenerator()
