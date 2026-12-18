"""Statistical chart generation with matplotlib; charts are saved as PNG under data/charts."""
import os
import time
from datetime import datetime

from config.settings import CHARTS_DIR, CHART_RETENTION_DAYS
from services.statistics_service import statistics_service
from utils.logger import log_error, log_operation

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    MATPLOTLIB_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on the environment
    plt = None
    MATPLOTLIB_AVAILABLE = False


class ChartGenerator:
    def __init__(self) -> None:
        self.last_error = ""

    @staticmethod
    def _short(text, length=20) -> str:
        text = str(text)
        return text if len(text) <= length else text[:length - 3] + "..."

    def _check(self) -> bool:
        if not MATPLOTLIB_AVAILABLE:
            self.last_error = "matplotlib is not installed."
            return False
        return True

    def _save(self, fig, name):
        try:
            os.makedirs(CHARTS_DIR, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(CHARTS_DIR, f"{name}_{stamp}.png")
            fig.savefig(path, dpi=100, bbox_inches="tight", format="png")
            log_operation("chart generated", "system", path)
            return path
        except (OSError, ValueError) as exc:
            self.last_error = f"could not save chart: {exc.strerror or exc}"
            log_error("chart generation", self.last_error)
            return None
        finally:
            plt.close(fig)

    def generate_circulation_bar_chart(self, top_n=10):
        """Bar chart of the most frequently circulated books."""
        self.last_error = ""
        if not self._check():
            return None
        data = [row for row in statistics_service.get_circulation_frequency() if row["times"] > 0][:top_n]
        if not data:
            self.last_error = "no circulation data to chart."
            return None
        fig, ax = plt.subplots(figsize=(10, 6))
        positions = list(range(len(data)))
        ax.bar(positions, [row["times"] for row in data], color="steelblue")
        ax.set_xticks(positions)
        ax.set_xticklabels([self._short(row["book_name"]) for row in data], rotation=45, ha="right")
        ax.set_title("Top books by circulation frequency")
        ax.set_ylabel("Number of loan records")
        fig.tight_layout()
        return self._save(fig, "circulation_frequency")

    def generate_category_pie_chart(self):
        """Pie chart of book titles per category."""
        self.last_error = ""
        if not self._check():
            return None
        data = [row for row in statistics_service.get_category_distribution() if row["count"] > 0]
        if not data:
            self.last_error = "no book data to chart."
            return None
        fig, ax = plt.subplots(figsize=(8, 8))
        ax.pie([row["count"] for row in data],
               labels=[self._short(row["category"]) for row in data],
               autopct="%1.1f%%", startangle=90)
        ax.axis("equal")
        ax.set_title("Books by category")
        return self._save(fig, "category_distribution")

    def generate_stock_bar_chart(self, limit=10):
        """Grouped bar chart comparing total stock and available copies."""
        self.last_error = ""
        if not self._check():
            return None
        data = statistics_service.get_stock_overview(limit)
        if not data:
            self.last_error = "no book data to chart."
            return None
        fig, ax = plt.subplots(figsize=(10, 6))
        positions = list(range(len(data)))
        width = 0.4
        ax.bar([p - width / 2 for p in positions], [row["total"] for row in data], width,
               label="Total stock")
        ax.bar([p + width / 2 for p in positions], [row["available"] for row in data], width,
               label="Available")
        ax.set_xticks(positions)
        ax.set_xticklabels([self._short(row["book_name"]) for row in data], rotation=45, ha="right")
        ax.set_title("Stock versus available copies")
        ax.set_ylabel("Copies")
        ax.legend()
        fig.tight_layout()
        return self._save(fig, "stock_overview")

    def cleanup_old_charts(self, days=CHART_RETENTION_DAYS) -> int:
        """Delete PNG charts older than the retention period; returns the number removed."""
        removed = 0
        cutoff = time.time() - days * 24 * 60 * 60
        try:
            names = os.listdir(CHARTS_DIR)
        except OSError:
            return 0
        for name in names:
            path = os.path.join(CHARTS_DIR, name)
            try:
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError:
                continue
        return removed


chart_generator = ChartGenerator()
