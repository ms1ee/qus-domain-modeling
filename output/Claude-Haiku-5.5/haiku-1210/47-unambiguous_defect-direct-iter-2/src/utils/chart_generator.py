"""Matplotlib chart generation for circulation and inventory statistics. Charts are saved as PNG."""
import datetime
import os
import time

from config.settings import CHARTS_DIR, CHART_RETENTION_DAYS
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # matplotlib is required, but the program should still run without it
    plt = None


class ChartGenerator:
    """Creates bar and pie charts from already-queried statistics."""

    @staticmethod
    def _short(label):
        text = str(label)
        return text if len(text) <= 18 else text[:15] + "..."

    @staticmethod
    def _output_path(name):
        os.makedirs(CHARTS_DIR, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(CHARTS_DIR, f"{name}_{stamp}.png")

    def _save(self, fig, name):
        try:
            path = self._output_path(name)
            fig.savefig(path, dpi=100, bbox_inches="tight")
            log_operation("chart", "system", f"saved {path}")
            return path
        except (OSError, ValueError) as exc:
            log_error("chart save", str(exc))
            return None
        finally:
            plt.close(fig)

    def bar_chart(self, labels, values, title, name, ylabel="Count"):
        """Create a bar chart. Returns the PNG path, or None when there is nothing to draw."""
        if plt is None or not labels or sum(values) == 0:
            return None
        fig, ax = plt.subplots(figsize=(9, 5))
        short_labels = [self._short(label) for label in labels]
        ax.bar(short_labels, values, color="steelblue")
        for index, value in enumerate(values):
            ax.text(index, value, str(value), ha="center", va="bottom")
        ax.set_title(title)
        ax.set_ylabel(ylabel)
        plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
        return self._save(fig, name)

    def pie_chart(self, labels, values, title, name):
        """Create a pie chart. Returns the PNG path, or None when there is nothing to draw."""
        if plt is None or not labels or sum(values) == 0:
            return None
        fig, ax = plt.subplots(figsize=(7, 7))
        ax.pie(values, labels=[self._short(label) for label in labels], autopct="%1.1f%%", startangle=90)
        ax.set_title(title)
        ax.axis("equal")
        return self._save(fig, name)

    def statistics_charts(self, circulation, available, on_loan):
        """Build the standard statistics charts.

        circulation: list of (book_title, circulation_count), already sorted.
        available / on_loan: integers for the copy-status pie chart.
        """
        paths = []
        top = circulation[:10]
        paths.append(self.bar_chart(
            [title for title, _ in top],
            [count for _, count in top],
            "Top Books by Circulation",
            "circulation_bar",
            ylabel="Times circulated",
        ))
        paths.append(self.pie_chart(
            ["Available copies", "On loan"],
            [available, on_loan],
            "Copy Status",
            "copy_status_pie",
        ))
        return [path for path in paths if path]

    def clean_old_charts(self, days=CHART_RETENTION_DAYS):
        """Remove chart files older than the retention period. Returns the number removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            for name in os.listdir(CHARTS_DIR):
                path = os.path.join(CHARTS_DIR, name)
                if name.endswith(".png") and os.path.isfile(path) and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
