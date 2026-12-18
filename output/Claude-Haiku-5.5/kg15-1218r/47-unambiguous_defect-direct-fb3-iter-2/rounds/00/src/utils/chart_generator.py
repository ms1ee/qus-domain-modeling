"""Matplotlib chart generation for circulation and inventory statistics (saved as PNG)."""
import datetime
import os
import time

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # matplotlib is a declared dependency; keep the app alive if missing
    plt = None

from config import settings
from utils.logger import log_error, log_operation


class ChartGenerator:
    """Creates bar and pie charts from query results and stores them in data/charts."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or settings.FILE_PATHS["charts_dir"]

    def _new_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    @staticmethod
    def _save(fig, path):
        try:
            fig.savefig(path, format="png", dpi=100, bbox_inches="tight")
        finally:
            plt.close(fig)

    def generate_bar_chart(self, data, title, filename_prefix="bar_chart", xlabel="", ylabel="Count"):
        """Create a bar chart from (label, value) pairs. Returns the PNG path or None."""
        if plt is None:
            log_error("generate_bar_chart", "matplotlib is not installed")
            return None
        items = [(str(label), value) for label, value in data if value is not None]
        if not items:
            return None
        try:
            path = self._new_path(filename_prefix)
            labels = [item[0] for item in items]
            values = [item[1] for item in items]
            fig, ax = plt.subplots(figsize=(max(6, len(items) * 0.6), 5))
            bars = ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            for bar, value in zip(bars, values):
                ax.annotate(str(value), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                            ha="center", va="bottom", fontsize=8)
            fig.tight_layout()
            self._save(fig, path)
            log_operation("generate_chart", "system", f"bar chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("generate_bar_chart", str(exc))
            return None

    def generate_pie_chart(self, data, title, filename_prefix="pie_chart"):
        """Create a pie chart from (label, value) pairs. Returns the PNG path or None."""
        if plt is None:
            log_error("generate_pie_chart", "matplotlib is not installed")
            return None
        items = [(str(label), value) for label, value in data if value]
        if not items:
            return None
        try:
            path = self._new_path(filename_prefix)
            labels = [item[0] for item in items]
            values = [item[1] for item in items]
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            self._save(fig, path)
            log_operation("generate_chart", "system", f"pie chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("generate_pie_chart", str(exc))
            return None

    def generate_circulation_bar_chart(self, frequency_rows, top_n=10):
        """Bar chart of the most frequently circulated books."""
        data = [(row.get("BookName") or row.get("BookId"), row.get("Frequency", 0))
                for row in frequency_rows[:top_n]]
        return self.generate_bar_chart(data, "Top circulated books", "circulation_bar",
                                       xlabel="Book", ylabel="Times circulated")

    def generate_category_pie_chart(self, category_rows):
        """Pie chart of book counts per category."""
        data = [(row.get("Category") or "Uncategorized", row.get("Count", 0)) for row in category_rows]
        return self.generate_pie_chart(data, "Books by category", "category_pie")

    def cleanup_old_charts(self, days=settings.CHART_RETENTION_DAYS):
        """Delete PNG charts older than the given number of days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("cleanup_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
