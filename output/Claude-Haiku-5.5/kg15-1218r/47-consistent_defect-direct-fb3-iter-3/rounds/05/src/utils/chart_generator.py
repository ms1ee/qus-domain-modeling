"""Matplotlib chart generation from database query results. Charts are saved as PNG."""
import datetime
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    """Generates basic statistical charts into data/charts."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _save(self, figure, name):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.output_dir, f"{name}_{stamp}.png")
            figure.savefig(path, dpi=120, bbox_inches="tight", format="png")
            log_system_event("CHART", f"saved {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART_SAVE", str(exc))
            return None
        finally:
            plt.close(figure)

    def generate_category_bar_chart(self):
        """Bar chart of stock quantity per category."""
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category, "
                "COALESCE(SUM(NumStorage), 0) AS total FROM book GROUP BY category ORDER BY total DESC"
            )
            if not rows:
                return None
            figure, axis = plt.subplots(figsize=(8, 5))
            axis.bar([row["category"] for row in rows], [row["total"] for row in rows], color="steelblue")
            axis.set_title("Book Stock by Category")
            axis.set_xlabel("Category")
            axis.set_ylabel("Copies")
            plt.setp(axis.get_xticklabels(), rotation=30, ha="right")
            return self._save(figure, "category_stock_bar")
        except Exception as exc:
            log_error("CHART_CATEGORY", repr(exc))
            return None

    def generate_circulation_pie_chart(self):
        """Pie chart of borrowed / returned / reserved circulation records."""
        try:
            rows = db_manager.execute_query(
                "SELECT SUM(CASE WHEN BorrowState = 1 THEN 1 ELSE 0 END) AS borrowed, "
                "SUM(CASE WHEN BorrowState = 0 AND BookingState = 0 THEN 1 ELSE 0 END) AS returned, "
                "SUM(CASE WHEN BorrowState = 0 AND BookingState > 0 THEN 1 ELSE 0 END) AS reserved "
                "FROM user_book"
            )
            if not rows:
                return None
            data = [
                ("Borrowed", rows[0]["borrowed"] or 0),
                ("Returned", rows[0]["returned"] or 0),
                ("Reserved", rows[0]["reserved"] or 0),
            ]
            data = [(label, value) for label, value in data if value > 0]
            if not data:
                return None
            figure, axis = plt.subplots(figsize=(6, 6))
            axis.pie([value for _, value in data], labels=[label for label, _ in data],
                     autopct="%1.1f%%", startangle=90)
            axis.set_title("Circulation Status Distribution")
            axis.axis("equal")
            return self._save(figure, "circulation_status_pie")
        except Exception as exc:
            log_error("CHART_PIE", repr(exc))
            return None

    def generate_top_books_bar_chart(self, limit=10):
        """Bar chart of the most frequently circulated books."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookName AS name, COUNT(ub.RecordId) AS times FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName LIMIT ?",
                (limit,),
            )
            if not rows:
                return None
            labels = [(row["name"] or "")[:20] for row in rows]
            figure, axis = plt.subplots(figsize=(9, 5))
            axis.barh(labels[::-1], [row["times"] for row in rows][::-1], color="darkorange")
            axis.set_title("Circulation Frequency (Top Books)")
            axis.set_xlabel("Number of circulation records")
            return self._save(figure, "top_books_frequency_bar")
        except Exception as exc:
            log_error("CHART_TOP", repr(exc))
            return None

    def generate_all(self):
        """Generate every chart and return the list of saved PNG paths."""
        paths = [
            self.generate_category_bar_chart(),
            self.generate_circulation_pie_chart(),
            self.generate_top_books_bar_chart(),
        ]
        return [path for path in paths if path]


chart_generator = ChartGenerator()
