"""Statistical chart generation (PNG files saved to data/charts)."""
import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHARTS_DIR  # noqa: E402
from utils.database import DatabaseError, db_manager  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def _save(self, fig, name: str):
        try:
            os.makedirs(CHARTS_DIR, exist_ok=True)
            path = os.path.join(CHARTS_DIR, f"{name}_{datetime.now():%Y%m%d_%H%M%S}.png")
            fig.savefig(path, dpi=100, bbox_inches="tight", format="png")
            return path
        except (OSError, ValueError) as exc:
            log_error("CHART_SAVE", str(exc))
            return None
        finally:
            plt.close(fig)

    def circulation_bar_chart(self, top_n: int = 10):
        """Bar chart of the most frequently circulated books."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookName AS name, COUNT(u.BookId) AS times FROM book b "
                "LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName LIMIT ?",
                (int(top_n),),
            )
        except DatabaseError:
            return None
        if not rows:
            return None
        names = [r["name"][:25] for r in rows]
        values = [r["times"] for r in rows]
        fig, ax = plt.subplots(figsize=(10, 6))
        ax.bar(names, values, color="steelblue")
        ax.set_title("Circulation Frequency (Top Books)")
        ax.set_ylabel("Number of circulation records")
        plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
        return self._save(fig, "circulation_bar")

    def category_pie_chart(self):
        """Pie chart of stock distribution by category."""
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, "
                "SUM(NumStorage) AS total FROM book GROUP BY category HAVING total > 0"
            )
        except DatabaseError:
            return None
        if not rows:
            return None
        fig, ax = plt.subplots(figsize=(8, 8))
        ax.pie([r["total"] for r in rows], labels=[r["category"] for r in rows], autopct="%1.1f%%", startangle=90)
        ax.set_title("Stock Distribution by Category")
        return self._save(fig, "category_pie")

    def loan_status_bar_chart(self):
        """Bar chart of borrowed, reserved and returned record counts."""
        try:
            row = db_manager.execute_query(
                "SELECT SUM(CASE WHEN BorrowState = 1 THEN 1 ELSE 0 END) AS borrowed, "
                "SUM(CASE WHEN BookingState > 0 THEN 1 ELSE 0 END) AS reserved, "
                "SUM(CASE WHEN BorrowState = 0 AND BookingState = 0 AND ReturnTime IS NOT NULL THEN 1 ELSE 0 END) AS returned "
                "FROM user_book"
            )[0]
        except (DatabaseError, IndexError):
            return None
        labels = ["Borrowed", "Reserved", "Returned"]
        values = [row["borrowed"] or 0, row["reserved"] or 0, row["returned"] or 0]
        fig, ax = plt.subplots(figsize=(7, 5))
        ax.bar(labels, values, color=["indianred", "goldenrod", "seagreen"])
        ax.set_title("Circulation Status Overview")
        ax.set_ylabel("Records")
        return self._save(fig, "loan_status_bar")

    def generate_all_charts(self) -> list:
        """Generate every available chart and return the saved file paths."""
        paths = [
            self.circulation_bar_chart(),
            self.category_pie_chart(),
            self.loan_status_bar_chart(),
        ]
        saved = [p for p in paths if p]
        log_operation("CHARTS", None, f"generated {len(saved)} chart(s)")
        return saved


chart_generator = ChartGenerator()
