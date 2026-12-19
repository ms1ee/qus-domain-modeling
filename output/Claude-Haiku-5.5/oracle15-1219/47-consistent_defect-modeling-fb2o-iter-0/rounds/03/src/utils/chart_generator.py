"""Matplotlib chart generation based on database statistics (saved as PNG)."""

import os
import time
from datetime import datetime

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from services.stats_service import stats_service
from utils.logger import log_error, log_system_event


class ChartGenerator:
    """Builds bar and pie charts from database query results."""

    def _pyplot(self):
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            return plt
        except ImportError as exc:
            log_error("chart", f"matplotlib is not available: {exc}")
            return None

    def _output_path(self, name) -> str:
        directory = FILE_PATHS["charts_dir"]
        os.makedirs(directory, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(directory, f"{name}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, xlabel, ylabel, name):
        if not labels:
            return None
        plt = self._pyplot()
        if plt is None:
            return None
        try:
            fig, ax = plt.subplots(figsize=(10, 5))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            path = self._output_path(name)
            fig.savefig(path, format="png", bbox_inches="tight")
            plt.close(fig)
            log_system_event("chart", f"saved bar chart {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart", str(exc))
            return None

    def generate_pie_chart(self, labels, values, title, name):
        total = sum(values) if values else 0
        if not labels or total <= 0:
            return None
        plt = self._pyplot()
        if plt is None:
            return None
        try:
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            path = self._output_path(name)
            fig.savefig(path, format="png", bbox_inches="tight")
            plt.close(fig)
            log_system_event("chart", f"saved pie chart {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart", str(exc))
            return None

    def generate_circulation_bar_chart(self, top_n=10):
        rows = [r for r in stats_service.get_circulation_frequency() if r["Times"] > 0][:top_n]
        labels = [r["BookName"] or r["BookId"] for r in rows]
        values = [r["Times"] for r in rows]
        return self.generate_bar_chart(labels, values, "Top circulated books",
                                       "Book", "Times borrowed", "circulation_bar")

    def generate_category_pie_chart(self):
        rows = stats_service.get_category_distribution()
        labels = [r["Category"] for r in rows]
        values = [r["Count"] for r in rows]
        return self.generate_pie_chart(labels, values, "Books by category", "category_pie")

    def generate_low_stock_chart(self):
        rows = stats_service.get_insufficient_stock()
        labels = [r["BookName"] for r in rows]
        values = [r["NumStorage"] for r in rows]
        return self.generate_bar_chart(labels, values, "Books with insufficient stock",
                                       "Book", "Stock quantity", "low_stock_bar")

    def generate_all_charts(self) -> list:
        paths = [
            self.generate_circulation_bar_chart(),
            self.generate_category_pie_chart(),
            self.generate_low_stock_chart(),
        ]
        return [p for p in paths if p]

    def delete_old_charts(self, days=CHART_RETENTION_DAYS) -> int:
        """Remove chart files older than the retention period; returns the count removed."""
        directory = FILE_PATHS["charts_dir"]
        cutoff = time.time() - days * 24 * 60 * 60
        removed = 0
        try:
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
