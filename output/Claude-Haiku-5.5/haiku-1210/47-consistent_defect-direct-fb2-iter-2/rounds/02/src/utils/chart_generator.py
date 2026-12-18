"""Matplotlib chart generation for circulation and inventory statistics."""
import glob
import os
import time

from config.settings import FILE_PATHS
from utils.logger import log_error

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # matplotlib is optional at runtime
    plt = None


class ChartGenerator:
    """Creates PNG charts in the chart output directory."""

    def __init__(self, output_dir=FILE_PATHS["chart_dir"]):
        self.output_dir = output_dir

    def _target_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    @staticmethod
    def _short(label, limit=20):
        label = str(label)
        return label if len(label) <= limit else label[: limit - 3] + "..."

    def bar_chart(self, items, title, ylabel, name):
        """Save a bar chart of (label, value) pairs. Returns the PNG path or None."""
        if plt is None:
            print("[Warning] matplotlib is not installed; charts cannot be generated.")
            return None
        items = [(str(label), value) for label, value in items if value is not None]
        if not items:
            return None
        fig = None
        try:
            path = self._target_path(name)
            labels = [self._short(label) for label, _ in items]
            values = [value for _, value in items]
            fig, ax = plt.subplots(figsize=(max(6, len(items) * 0.8), 5))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            return path
        except Exception as exc:
            log_error("bar_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, items, title, name):
        """Save a pie chart of (label, value) pairs. Returns the PNG path or None."""
        if plt is None:
            print("[Warning] matplotlib is not installed; charts cannot be generated.")
            return None
        items = [(str(label), value) for label, value in items if value and value > 0]
        if not items:
            return None
        fig = None
        try:
            path = self._target_path(name)
            fig, ax = plt.subplots(figsize=(6, 6))
            ax.pie(
                [value for _, value in items],
                labels=[label for label, _ in items],
                autopct="%1.1f%%",
                startangle=90,
            )
            ax.axis("equal")
            ax.set_title(title)
            fig.savefig(path, format="png")
            return path
        except Exception as exc:
            log_error("pie_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def cleanup_old_charts(self, max_age_days=7):
        """Delete chart files older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            for path in glob.glob(os.path.join(self.output_dir, "*.png")):
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
