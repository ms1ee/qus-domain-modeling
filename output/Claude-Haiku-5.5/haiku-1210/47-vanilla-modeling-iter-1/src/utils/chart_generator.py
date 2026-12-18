"""Statistical chart generation with matplotlib (saved as PNG under data/charts)."""
import glob
import os
import time
from datetime import datetime

from config.settings import CHART_DIR, CHART_RETENTION_DAYS, ensure_directories
from utils.database import db_manager
from utils.logger import log_error, log_operation


class ChartGenerator:
    @staticmethod
    def _pyplot():
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt

    @staticmethod
    def _output_path(name):
        ensure_directories()
        return os.path.join(CHART_DIR, f"{name}_{datetime.now():%Y%m%d_%H%M%S}.png")

    def generate_circulation_bar_chart(self, top_n=10):
        """Bar chart of the most frequently circulated books. Returns the PNG path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookName AS name, COUNT(ub.StudentId) AS times "
                "FROM book b LEFT JOIN user_book ub ON b.BookId = ub.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, name ASC LIMIT ?",
                (int(top_n),),
            )
            if not rows:
                return None
            plt = self._pyplot()
            names = [str(r["name"])[:20] for r in rows]
            values = [r["times"] for r in rows]
            fig, ax = plt.subplots(figsize=(10, 6))
            positions = list(range(len(names)))
            ax.bar(positions, values, color="steelblue")
            ax.set_xticks(positions)
            ax.set_xticklabels(names, rotation=45, ha="right")
            ax.set_title("Top Books by Circulation Frequency")
            ax.set_ylabel("Circulation count")
            fig.tight_layout()
            path = self._output_path("circulation_bar")
            fig.savefig(path, format="png")
            plt.close(fig)
            log_operation("chart", "system", f"generated {path}")
            return path
        except Exception as exc:  # noqa: BLE001 - charts must not crash the program
            log_error("chart_circulation_bar", str(exc))
            return None

    def generate_category_pie_chart(self):
        """Pie chart of book distribution by category. Returns the PNG path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS name, "
                "COUNT(*) AS n FROM book GROUP BY name ORDER BY n DESC"
            )
            if not rows:
                return None
            plt = self._pyplot()
            labels = [str(r["name"]) for r in rows]
            values = [r["n"] for r in rows]
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title("Book Distribution by Category")
            ax.axis("equal")
            path = self._output_path("category_pie")
            fig.savefig(path, format="png")
            plt.close(fig)
            log_operation("chart", "system", f"generated {path}")
            return path
        except Exception as exc:  # noqa: BLE001
            log_error("chart_category_pie", str(exc))
            return None

    def generate_stock_bar_chart(self, limit=10):
        """Bar chart of the books with the lowest stock. Returns the PNG path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT BookName AS name, NumStorage AS stock, NumCanBorrow AS available "
                "FROM book ORDER BY NumStorage ASC, BookName ASC LIMIT ?",
                (int(limit),),
            )
            if not rows:
                return None
            plt = self._pyplot()
            names = [str(r["name"])[:20] for r in rows]
            stock = [r["stock"] for r in rows]
            available = [r["available"] for r in rows]
            positions = list(range(len(names)))
            width = 0.4
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([p - width / 2 for p in positions], stock, width, label="Stock", color="darkorange")
            ax.bar([p + width / 2 for p in positions], available, width, label="Available", color="seagreen")
            ax.set_xticks(positions)
            ax.set_xticklabels(names, rotation=45, ha="right")
            ax.set_title("Stock Levels of Lowest-Stock Books")
            ax.set_ylabel("Copies")
            ax.legend()
            fig.tight_layout()
            path = self._output_path("stock_bar")
            fig.savefig(path, format="png")
            plt.close(fig)
            log_operation("chart", "system", f"generated {path}")
            return path
        except Exception as exc:  # noqa: BLE001
            log_error("chart_stock_bar", str(exc))
            return None

    def cleanup_old_charts(self, max_age_days=CHART_RETENTION_DAYS):
        """Delete chart PNG files older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 24 * 60 * 60
        try:
            for path in glob.glob(os.path.join(CHART_DIR, "*.png")):
                try:
                    if os.path.getmtime(path) < cutoff:
                        os.remove(path)
                        removed += 1
                except OSError as exc:
                    log_error("chart_cleanup", f"{path}: {exc}")
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
