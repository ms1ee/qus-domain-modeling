"""Statistical chart generation with matplotlib, based on database query results."""

import glob
import os
import time
from datetime import datetime

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error


class ChartGenerator:
    """Creates PNG charts in data/charts."""

    def __init__(self):
        self.charts_dir = FILE_PATHS["charts_dir"]

    @staticmethod
    def _pyplot():
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt

    def _save(self, plt, figure, name):
        try:
            os.makedirs(self.charts_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(self.charts_dir, f"{name}_{stamp}.png")
            figure.savefig(path, format="png", bbox_inches="tight")
            return path
        except OSError as exc:
            log_error("chart", f"cannot save {name}: {exc}")
            return None
        finally:
            plt.close(figure)

    def generate_circulation_bar_chart(self, top_n=10):
        """Horizontal bar chart of the most frequently circulated books."""
        rows = db_manager.execute_query(
            """
            SELECT b.BookName AS BookName, COUNT(ub.StudentId) AS Times
            FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId
            GROUP BY b.BookId, b.BookName
            ORDER BY Times DESC, b.BookName
            LIMIT ?
            """,
            (int(top_n),),
        )
        if not rows:
            return None
        plt = None
        try:
            plt = self._pyplot()
            figure, axis = plt.subplots(figsize=(10, 6))
            names = [str(r["BookName"])[:25] for r in rows][::-1]
            values = [int(r["Times"]) for r in rows][::-1]
            axis.barh(names, values, color="steelblue")
            axis.set_title("Circulation frequency (most borrowed books)")
            axis.set_xlabel("Circulation records")
            figure.tight_layout()
            return self._save(plt, figure, "circulation_bar")
        except Exception as exc:
            log_error("chart", f"circulation chart failed: {exc}")
            if plt is not None:
                plt.close("all")
            return None

    def generate_category_pie_chart(self):
        """Pie chart of stock distribution by category."""
        rows = db_manager.execute_query(
            """
            SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS Category,
                   SUM(NumStorage) AS Total
            FROM book
            GROUP BY 1
            HAVING SUM(NumStorage) > 0
            ORDER BY Total DESC
            """
        )
        if not rows:
            return None
        plt = None
        try:
            plt = self._pyplot()
            figure, axis = plt.subplots(figsize=(8, 8))
            labels = [str(r["Category"]) for r in rows]
            values = [int(r["Total"]) for r in rows]
            axis.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            axis.set_title("Book stock by category")
            axis.axis("equal")
            return self._save(plt, figure, "category_pie")
        except Exception as exc:
            log_error("chart", f"pie chart failed: {exc}")
            if plt is not None:
                plt.close("all")
            return None

    def generate_stock_status_bar_chart(self, top_n=10):
        """Grouped bar chart comparing total stock and currently available copies."""
        rows = db_manager.execute_query(
            """
            SELECT BookName, NumStorage, NumCanBorrow
            FROM book
            ORDER BY NumStorage DESC, BookName
            LIMIT ?
            """,
            (int(top_n),),
        )
        if not rows:
            return None
        plt = None
        try:
            plt = self._pyplot()
            figure, axis = plt.subplots(figsize=(10, 6))
            names = [str(r["BookName"])[:18] for r in rows]
            stock = [int(r["NumStorage"] or 0) for r in rows]
            available = [int(r["NumCanBorrow"] or 0) for r in rows]
            indices = list(range(len(names)))
            axis.bar([i - 0.2 for i in indices], stock, width=0.4, label="Stock")
            axis.bar([i + 0.2 for i in indices], available, width=0.4, label="Available")
            axis.set_xticks(indices)
            axis.set_xticklabels(names, rotation=30, ha="right")
            axis.set_ylabel("Copies")
            axis.set_title("Stock vs. available copies")
            axis.legend()
            figure.tight_layout()
            return self._save(plt, figure, "stock_bar")
        except Exception as exc:
            log_error("chart", f"stock chart failed: {exc}")
            if plt is not None:
                plt.close("all")
            return None

    def generate_all_charts(self):
        """Generate every chart type and return the list of saved PNG paths."""
        paths = []
        for builder in (
            self.generate_circulation_bar_chart,
            self.generate_category_pie_chart,
            self.generate_stock_status_bar_chart,
        ):
            path = builder()
            if path:
                paths.append(path)
        return paths

    def clean_old_charts(self, days=CHART_RETENTION_DAYS) -> int:
        """Delete chart PNG files older than the retention period. Returns the removed count."""
        cutoff = time.time() - days * 86400
        removed = 0
        for path in glob.glob(os.path.join(self.charts_dir, "*.png")):
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("chart", f"cannot remove {path}: {exc}")
        return removed


chart_generator = ChartGenerator()
