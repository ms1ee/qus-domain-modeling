"""Statistical charts generated from database query results (saved as PNG)."""

import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_DIR  # noqa: E402
from utils.database import DatabaseError, db_manager  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=CHART_DIR):
        self.output_dir = output_dir

    def _new_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def _save(self, figure, prefix):
        try:
            path = self._new_path(prefix)
            figure.savefig(path, format="png", bbox_inches="tight")
            log_operation("generate_chart", None, f"Saved chart {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("generate_chart", str(exc))
            return None
        finally:
            plt.close(figure)

    def _query(self, sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def generate_circulation_bar_chart(self, limit=10):
        """Bar chart of the most frequently borrowed books. Returns the PNG path or None."""
        rows = self._query(
            "SELECT b.BookName AS title, COUNT(r.RecordId) AS times "
            "FROM book b LEFT JOIN user_book r ON r.BookId = b.BookId "
            "GROUP BY b.BookId ORDER BY times DESC, b.BookName LIMIT ?",
            (limit,),
        )
        rows = [row for row in rows if int(row["times"]) > 0]
        if not rows:
            return None
        titles = [str(row["title"])[:18] for row in rows]
        counts = [int(row["times"]) for row in rows]
        figure, axis = plt.subplots(figsize=(10, 6))
        axis.bar(range(len(titles)), counts, color="steelblue")
        axis.set_xticks(range(len(titles)))
        axis.set_xticklabels(titles, rotation=30, ha="right")
        axis.set_ylabel("Times borrowed")
        axis.set_title("Circulation Frequency (Top Books)")
        figure.tight_layout()
        return self._save(figure, "circulation_bar")

    def generate_category_pie_chart(self):
        """Pie chart of stock distribution by category. Returns the PNG path or None."""
        rows = self._query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, "
            "SUM(NumStorage) AS total FROM book GROUP BY 1 HAVING total > 0 ORDER BY total DESC"
        )
        if not rows:
            return None
        labels = [str(row["category"]) for row in rows]
        values = [int(row["total"]) for row in rows]
        figure, axis = plt.subplots(figsize=(8, 8))
        axis.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
        axis.axis("equal")
        axis.set_title("Stock Distribution by Category")
        return self._save(figure, "category_pie")

    def generate_loan_status_pie_chart(self):
        """Pie chart of borrowed / reserved / returned records. Returns the PNG path or None."""
        rows = self._query(
            "SELECT COALESCE(SUM(CASE WHEN BorrowState = 1 THEN 1 ELSE 0 END), 0) AS borrowed, "
            "COALESCE(SUM(CASE WHEN BookingState > 0 THEN 1 ELSE 0 END), 0) AS reserved, "
            "COALESCE(SUM(CASE WHEN BorrowState = 0 AND BookingState = 0 THEN 1 ELSE 0 END), 0) AS returned "
            "FROM user_book"
        )
        if not rows:
            return None
        row = rows[0]
        labels = ["Borrowed", "Reserved (queued)", "Returned"]
        values = [int(row["borrowed"]), int(row["reserved"]), int(row["returned"])]
        if sum(values) == 0:
            return None
        figure, axis = plt.subplots(figsize=(7, 7))
        axis.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
        axis.axis("equal")
        axis.set_title("Circulation Status")
        return self._save(figure, "loan_status_pie")

    def generate_all(self):
        """Generate all available charts and return the list of saved paths."""
        paths = [
            self.generate_circulation_bar_chart(),
            self.generate_category_pie_chart(),
            self.generate_loan_status_pie_chart(),
        ]
        return [path for path in paths if path]

    def clear_old_charts(self, max_age_days=30):
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        if not os.path.isdir(self.output_dir):
            return removed
        cutoff = time.time() - max_age_days * 86400
        try:
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("clear_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
