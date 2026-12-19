"""Statistical chart generation with matplotlib (saved as PNG under data/charts)."""
import datetime
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from services.stats_service import stats_service  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402

CHART_ERRORS = (OSError, ValueError, RuntimeError, TypeError)


def _short(label, length=25):
    text = str(label)
    return text if len(text) <= length else text[: length - 3] + "..."


class ChartGenerator:
    """Builds bar and pie charts from database query results."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, name="bar_chart", xlabel="", ylabel=""):
        """Save a bar chart. Returns the PNG path or None."""
        if not labels or not values:
            return None
        fig = None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(10, 6))
            bars = ax.bar([_short(label) for label in labels], values, color="steelblue")
            ax.bar_label(bars)
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            ax.tick_params(axis="x", rotation=45)
            fig.tight_layout()
            fig.savefig(path, dpi=100)
            log_operation("chart", None, f"bar chart saved: {path}")
            return path
        except CHART_ERRORS as exc:
            log_error("chart_bar", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, labels, values, title, name="pie_chart"):
        """Save a pie chart (zero-valued slices are skipped). Returns the PNG path or None."""
        pairs = [(label, value) for label, value in zip(labels or [], values or []) if value and value > 0]
        if not pairs:
            return None
        fig = None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie([value for _, value in pairs],
                   labels=[_short(label, 20) for label, _ in pairs],
                   autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, dpi=100)
            log_operation("chart", None, f"pie chart saved: {path}")
            return path
        except CHART_ERRORS as exc:
            log_error("chart_pie", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_circulation_bar_chart(self, top_n=10):
        """Bar chart of the most frequently circulated books (data from the database)."""
        rows = [row for row in stats_service.get_circulation_frequency() if row["CirculationCount"] > 0]
        rows = rows[:top_n]
        return self.generate_bar_chart(
            [row["BookName"] for row in rows],
            [row["CirculationCount"] for row in rows],
            "Top Circulated Books",
            name="circulation_bar",
            xlabel="Book",
            ylabel="Circulation count",
        )

    def generate_stock_pie_chart(self):
        """Pie chart of total stock by category (data from the database)."""
        rows = stats_service.get_category_distribution()
        return self.generate_pie_chart(
            [row["Category"] for row in rows],
            [int(row["TotalStock"] or 0) for row in rows],
            "Stock Distribution by Category",
            name="stock_pie",
        )

    def generate_all_charts(self):
        """Generate every available chart. Returns the list of saved file paths."""
        paths = []
        for path in (self.generate_circulation_bar_chart(), self.generate_stock_pie_chart()):
            if path:
                paths.append(path)
        return paths

    def cleanup_old_charts(self, max_age_days=30):
        """Delete chart PNG files older than max_age_days. Returns the number removed."""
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
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
