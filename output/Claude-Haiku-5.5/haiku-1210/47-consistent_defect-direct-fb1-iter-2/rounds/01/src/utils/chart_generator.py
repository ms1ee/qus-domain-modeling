"""Statistical chart generation with matplotlib (saved as PNG under data/charts)."""
import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.database import DatabaseError, db_manager  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def _short(text, length=18):
    text = "" if text is None else str(text)
    return text if len(text) <= length else text[: length - 3] + "..."


class ChartGenerator:
    """Builds bar and pie charts from database query results."""

    def _save(self, fig, name):
        try:
            os.makedirs(FILE_PATHS["charts_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(FILE_PATHS["charts_dir"], f"{name}_{stamp}.png")
            fig.savefig(path, format="png", dpi=120, bbox_inches="tight")
            log_system_event("CHART", f"saved {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart", str(exc))
            return None
        finally:
            plt.close(fig)

    def circulation_bar_chart(self, top_n=10):
        """Bar chart of the most frequently circulated books. Returns PNG path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookName AS BookName, COUNT(u.RecordId) AS times "
                "FROM book b LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName LIMIT ?",
                (int(top_n),),
            )
        except DatabaseError:
            return None
        rows = [row for row in rows if row["times"] > 0]
        if not rows:
            return None
        labels = [_short(row["BookName"]) for row in rows]
        values = [row["times"] for row in rows]
        fig, ax = plt.subplots(figsize=(10, 6))
        bars = ax.bar(labels, values, color="steelblue")
        ax.bar_label(bars)
        ax.set_title("Circulation Frequency (Top Books)")
        ax.set_xlabel("Book")
        ax.set_ylabel("Times borrowed")
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
        return self._save(fig, "circulation_bar")

    def _pie(self, labels, sizes, title, name):
        pairs = [(label, size) for label, size in zip(labels, sizes) if size and size > 0]
        if not pairs:
            return None
        fig, ax = plt.subplots(figsize=(7, 7))
        ax.pie([p[1] for p in pairs], labels=[p[0] for p in pairs],
               autopct="%1.1f%%", startangle=90)
        ax.axis("equal")
        ax.set_title(title)
        return self._save(fig, name)

    def loan_status_pie_chart(self):
        """Pie chart of borrowed / reserved / returned records. Returns PNG path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT "
                "SUM(CASE WHEN BorrowState = 1 THEN 1 ELSE 0 END) AS borrowed, "
                "SUM(CASE WHEN BorrowState = 0 AND BookingState > 0 THEN 1 ELSE 0 END) AS reserved, "
                "SUM(CASE WHEN BorrowState = 0 AND BookingState = 0 THEN 1 ELSE 0 END) AS returned "
                "FROM user_book"
            )
        except DatabaseError:
            return None
        row = rows[0]
        labels = ["Borrowed", "Reserved", "Returned"]
        sizes = [row["borrowed"] or 0, row["reserved"] or 0, row["returned"] or 0]
        return self._pie(labels, sizes, "Loan Status Distribution", "loan_status_pie")

    def category_pie_chart(self):
        """Pie chart of stock distribution by category. Returns PNG path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Cat, "
                "SUM(NumStorage) AS total FROM book GROUP BY Cat ORDER BY total DESC"
            )
        except DatabaseError:
            return None
        return self._pie([r["Cat"] for r in rows], [r["total"] for r in rows],
                         "Stock by Category", "category_pie")


chart_generator = ChartGenerator()
