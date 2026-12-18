"""Statistical chart generation with matplotlib (saved as PNG in data/charts)."""

import os
import time
from datetime import datetime

from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from utils.logger import log_error, log_system_event


class ChartGenerator:
    """Creates bar and pie charts from database query results."""

    def __init__(self, output_dir: str | None = None) -> None:
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _pyplot(self):
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        return plt

    def _output_path(self, name: str) -> str:
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    @staticmethod
    def _shorten(text, length: int = 18) -> str:
        text = str(text or "")
        return text if len(text) <= length else text[: length - 3] + "..."

    def _save(self, plt, fig, name: str) -> str:
        path = self._output_path(name)
        fig.tight_layout()
        fig.savefig(path, format="png", dpi=100)
        plt.close(fig)
        log_system_event("CHART", f"Saved chart {path}")
        return path

    def generate_stock_bar_chart(self, books: list[dict]) -> str | None:
        """Bar chart of stock quantity per book (rows: BookName, NumStorage)."""
        if not books:
            return None
        try:
            plt = self._pyplot()
            labels = [self._shorten(b.get("BookName")) for b in books]
            values = [int(b.get("NumStorage") or 0) for b in books]
            fig, ax = plt.subplots(figsize=(max(8, len(labels) * 0.6), 6))
            ax.bar(labels, values, color="steelblue")
            ax.axhline(LOW_STOCK_THRESHOLD, color="red", linestyle="--",
                       label=f"Low-stock threshold ({LOW_STOCK_THRESHOLD})")
            ax.set_title("Stock Quantity per Book")
            ax.set_ylabel("Copies in stock")
            ax.tick_params(axis="x", labelrotation=45)
            ax.legend()
            return self._save(plt, fig, "stock_bar_chart")
        except Exception as exc:
            log_error("CHART_STOCK", str(exc))
            return None

    def generate_category_pie_chart(self, categories: list[dict]) -> str | None:
        """Pie chart of book distribution by category (rows: Category, Total)."""
        if not categories:
            return None
        try:
            plt = self._pyplot()
            labels = [self._shorten(c.get("Category"), 20) for c in categories]
            values = [int(c.get("Total") or 0) for c in categories]
            if sum(values) == 0:
                return None
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title("Books by Category")
            return self._save(plt, fig, "category_pie_chart")
        except Exception as exc:
            log_error("CHART_CATEGORY", str(exc))
            return None

    def generate_circulation_bar_chart(self, frequency: list[dict], top_n: int = 10) -> str | None:
        """Horizontal bar chart of the most circulated books (rows: BookName, Times)."""
        if not frequency:
            return None
        try:
            plt = self._pyplot()
            top = frequency[:top_n]
            labels = [self._shorten(item.get("BookName")) for item in top]
            values = [int(item.get("Times") or 0) for item in top]
            fig, ax = plt.subplots(figsize=(10, max(4, len(labels) * 0.5)))
            ax.barh(labels, values, color="darkorange")
            ax.invert_yaxis()
            ax.set_title(f"Top {len(labels)} Most Circulated Books")
            ax.set_xlabel("Number of circulations")
            return self._save(plt, fig, "circulation_bar_chart")
        except Exception as exc:
            log_error("CHART_CIRCULATION", str(exc))
            return None

    def remove_old_charts(self, max_age_days: int = 30) -> int:
        """Delete PNG charts older than the given number of days. Returns the count removed."""
        removed = 0
        if not os.path.isdir(self.output_dir):
            return 0
        cutoff = time.time() - max_age_days * 86400
        try:
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
