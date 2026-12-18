"""Statistical chart generation with matplotlib (PNG files saved to data/charts)."""
import datetime
import os
import time

from config.settings import CHARTS_DIR, ensure_directories
from utils.logger import log_error, log_system_event


class ChartGenerator:
    """Creates bar and pie charts from query results."""

    def __init__(self):
        self.charts_dir = CHARTS_DIR

    @staticmethod
    def _load_pyplot():
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            return plt
        except Exception as exc:  # ImportError or backend problems
            log_error("chart_load", str(exc))
            return None

    def _output_path(self, name):
        ensure_directories()
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.charts_dir, f"{name}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, name="bar_chart"):
        """Save a bar chart as PNG and return its path, or None on failure."""
        if not labels or not values or len(labels) != len(values):
            return None
        plt = self._load_pyplot()
        if plt is None:
            return None
        fig = None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.8), 5))
            bars = ax.bar([str(label) for label in labels], values, color="steelblue")
            for bar, value in zip(bars, values):
                ax.annotate(str(value), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                            ha="center", va="bottom")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_system_event("CHART", f"Saved bar chart {path}")
            return path
        except Exception as exc:
            log_error("chart_bar", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, labels, values, title, name="pie_chart"):
        """Save a pie chart as PNG and return its path, or None on failure."""
        if not labels or not values or len(labels) != len(values):
            return None
        if sum(values) <= 0:
            return None
        plt = self._load_pyplot()
        if plt is None:
            return None
        fig = None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_system_event("CHART", f"Saved pie chart {path}")
            return path
        except Exception as exc:
            log_error("chart_pie", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def remove_old_charts(self, max_age_days=30):
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            names = os.listdir(self.charts_dir)
        except OSError:
            return 0
        for name in names:
            path = os.path.join(self.charts_dir, name)
            try:
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError:
                continue
        return removed


chart_generator = ChartGenerator()
