"""Statistical chart generation with matplotlib (PNG files saved to data/charts)."""
import os
import time
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error, log_operation


class ChartGenerator:
    """Builds bar and pie charts from database query results."""

    def _pyplot(self):
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        return plt

    def _output_path(self, name):
        os.makedirs(FILE_PATHS["charts_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["charts_dir"], f"{name}_{stamp}.png")

    @staticmethod
    def _short(label, limit=18):
        label = str(label)
        return label if len(label) <= limit else label[: limit - 2] + ".."

    def _render(self, name, builder):
        """Run builder(plt) -> figure, save it as PNG, and return the path (or None on failure)."""
        try:
            plt = self._pyplot()
        except ImportError as exc:
            log_error("CHART", f"matplotlib unavailable: {exc}")
            return None
        try:
            figure = builder(plt)
            path = self._output_path(name)
            figure.savefig(path, format="png")
            log_operation("CHART", "system", f"chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError, TypeError) as exc:
            log_error("CHART", f"failed to generate {name}: {exc}")
            return None
        finally:
            plt.close("all")

    def bar_chart_circulation(self, data):
        """data: list of (book_name, circulation_count)."""
        if not data:
            return None

        def build(plt):
            labels = [self._short(label) for label, _ in data]
            values = [value for _, value in data]
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title("Circulation Frequency by Book")
            ax.set_ylabel("Circulation count")
            ax.tick_params(axis="x", labelrotation=45)
            for tick in ax.get_xticklabels():
                tick.set_horizontalalignment("right")
            fig.tight_layout()
            return fig

        return self._render("circulation_bar", build)

    def pie_chart_categories(self, data):
        """data: list of (category, book_count)."""
        if not data or sum(value for _, value in data) <= 0:
            return None

        def build(plt):
            labels = [str(label) for label, _ in data]
            sizes = [value for _, value in data]
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(sizes, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title("Book Distribution by Category")
            ax.axis("equal")
            fig.tight_layout()
            return fig

        return self._render("category_pie", build)

    def bar_chart_low_stock(self, data):
        """data: list of (book_name, stock_quantity)."""
        if not data:
            return None

        def build(plt):
            labels = [self._short(label) for label, _ in data]
            values = [value for _, value in data]
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.barh(labels, values, color="indianred")
            ax.set_title("Books with Insufficient Stock (< 3)")
            ax.set_xlabel("Stock quantity")
            fig.tight_layout()
            return fig

        return self._render("low_stock_bar", build)

    def cleanup_old_charts(self, days=30):
        """Remove PNG charts older than the given number of days. Returns the count removed."""
        cutoff = time.time() - days * 86400
        removed = 0
        try:
            for name in os.listdir(FILE_PATHS["charts_dir"]):
                path = os.path.join(FILE_PATHS["charts_dir"], name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
