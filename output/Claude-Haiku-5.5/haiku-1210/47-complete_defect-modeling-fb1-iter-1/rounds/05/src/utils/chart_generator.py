"""Statistical chart generation with matplotlib (PNG files in data/charts)."""
import os
from datetime import datetime

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.logger import log_error

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # pragma: no cover - matplotlib is a declared dependency
    plt = None


class ChartGenerator:
    def __init__(self, chart_dir=None):
        self.chart_dir = chart_dir or FILE_PATHS["chart_dir"]

    def _new_path(self, prefix):
        os.makedirs(self.chart_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.chart_dir, f"{prefix}_{stamp}.png")

    def bar_chart(self, title, labels, values, prefix="bar_chart", xlabel="", ylabel=""):
        """Save a bar chart as PNG; returns the file path or None."""
        if plt is None:
            log_error("chart", "matplotlib is not installed")
            return None
        if not labels or not values:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            path = self._new_path(prefix)
            fig.savefig(path, format="png")
            return path
        except Exception as exc:
            log_error("chart:bar", repr(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, title, labels, values, prefix="pie_chart"):
        """Save a pie chart as PNG; returns the file path or None."""
        if plt is None:
            log_error("chart", "matplotlib is not installed")
            return None
        pairs = [(str(label), value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie([value for _, value in pairs], labels=[label for label, _ in pairs],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            path = self._new_path(prefix)
            fig.savefig(path, format="png")
            return path
        except Exception as exc:
            log_error("chart:pie", repr(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def cleanup_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than the given number of days; returns the count removed."""
        removed = 0
        if not os.path.isdir(self.chart_dir):
            return removed
        cutoff = datetime.now().timestamp() - days * 86400
        try:
            for name in os.listdir(self.chart_dir):
                path = os.path.join(self.chart_dir, name)
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart:cleanup", repr(exc))
        return removed


chart_generator = ChartGenerator()
