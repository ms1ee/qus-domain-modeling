"""Matplotlib chart generation for circulation and category statistics (PNG output)."""
import os
import time
from datetime import datetime

from config import settings
from utils.logger import log_error, log_operation


class ChartGenerator:
    """Generates bar and pie charts from query results and saves them to data/charts."""

    def __init__(self):
        self.charts_dir = settings.FILE_PATHS["charts_dir"]

    def _output_path(self, filename):
        os.makedirs(self.charts_dir, exist_ok=True)
        if not filename.lower().endswith(".png"):
            filename += ".png"
        return os.path.join(self.charts_dir, filename)

    @staticmethod
    def _load_pyplot():
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            return plt
        except ImportError as exc:
            log_error("CHART", f"matplotlib is unavailable: {exc}")
            return None

    def generate_bar_chart(self, labels, values, title, filename, xlabel="Item", ylabel="Count"):
        """Create a bar chart PNG. Returns the saved path or None."""
        if not labels or not values or len(labels) != len(values):
            return None
        plt = self._load_pyplot()
        if plt is None:
            return None
        try:
            path = self._output_path(filename)
            figure, axis = plt.subplots(figsize=(max(6, len(labels) * 0.6), 5))
            positions = list(range(len(labels)))
            bars = axis.bar(positions, values, color="steelblue")
            axis.set_xticks(positions)
            axis.set_xticklabels([str(label)[:20] for label in labels], rotation=45, ha="right")
            axis.set_title(title)
            axis.set_xlabel(xlabel)
            axis.set_ylabel(ylabel)
            for bar, value in zip(bars, values):
                axis.annotate(str(value), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                              ha="center", va="bottom", fontsize=8)
            figure.tight_layout()
            figure.savefig(path, format="png", dpi=100)
            plt.close(figure)
            log_operation("CHART", "system", f"bar chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", f"bar chart failed: {exc}")
            plt.close("all")
            return None

    def generate_pie_chart(self, labels, values, title, filename):
        """Create a pie chart PNG. Returns the saved path or None."""
        if not labels or not values or len(labels) != len(values) or sum(values) <= 0:
            return None
        plt = self._load_pyplot()
        if plt is None:
            return None
        try:
            path = self._output_path(filename)
            figure, axis = plt.subplots(figsize=(7, 7))
            axis.pie(values, labels=[str(label)[:20] for label in labels],
                     autopct="%1.1f%%", startangle=90)
            axis.axis("equal")
            axis.set_title(title)
            figure.tight_layout()
            figure.savefig(path, format="png", dpi=100)
            plt.close(figure)
            log_operation("CHART", "system", f"pie chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", f"pie chart failed: {exc}")
            plt.close("all")
            return None

    def generate_circulation_charts(self, circulation_pairs, category_pairs):
        """Generate the circulation bar chart and category pie chart. Returns a list of paths."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        paths = []
        if circulation_pairs:
            labels = [name for name, _ in circulation_pairs]
            values = [value for _, value in circulation_pairs]
            path = self.generate_bar_chart(labels, values, "Top Books by Circulation",
                                           f"circulation_bar_{stamp}.png",
                                           xlabel="Book", ylabel="Circulations")
            if path:
                paths.append(path)
        if category_pairs:
            labels = [name for name, _ in category_pairs]
            values = [value for _, value in category_pairs]
            path = self.generate_pie_chart(labels, values, "Books by Category",
                                           f"category_pie_{stamp}.png")
            if path:
                paths.append(path)
        return paths

    def clean_old_charts(self, max_age_days=None):
        """Delete PNG charts older than the retention period. Returns the number removed."""
        max_age = max_age_days if max_age_days is not None else settings.CHART_RETENTION_DAYS
        cutoff = time.time() - max_age * 24 * 60 * 60
        removed = 0
        try:
            if not os.path.isdir(self.charts_dir):
                return 0
            for name in os.listdir(self.charts_dir):
                path = os.path.join(self.charts_dir, name)
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEAN", f"{exc}")
        return removed


chart_generator = ChartGenerator()
