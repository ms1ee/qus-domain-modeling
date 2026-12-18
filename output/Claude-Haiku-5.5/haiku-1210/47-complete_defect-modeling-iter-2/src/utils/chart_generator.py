"""Statistical chart generation with matplotlib. Charts are saved as PNG files."""
import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config import settings  # noqa: E402
from utils.database import db_manager, DatabaseError  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Builds bar and pie charts from database query results."""

    def __init__(self, output_dir=None, db=None):
        self.output_dir = output_dir or settings.FILE_PATHS["charts_dir"]
        self._db = db or db_manager

    def _output_path(self, name: str) -> str:
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def _save(self, fig, name: str):
        try:
            path = self._output_path(name)
            fig.savefig(path, dpi=100, bbox_inches="tight")
            log_operation("CHART", None, f"saved {path}")
            return path
        except (OSError, ValueError) as exc:
            log_error("chart_save", str(exc))
            return None
        finally:
            plt.close(fig)

    def generate_circulation_chart(self, top_n: int = 10):
        """Bar chart of the most frequently circulated books. Returns the PNG path or None."""
        try:
            rows = self._db.execute_query(
                "SELECT b.BookName AS title, COUNT(u.rowid) AS cnt FROM user_book u "
                "JOIN book b ON b.BookId = u.BookId WHERE u.BookingState = 0 "
                "GROUP BY u.BookId, b.BookName ORDER BY cnt DESC LIMIT ?",
                (top_n,),
            )
        except DatabaseError:
            return None
        fig, ax = plt.subplots(figsize=(10, 6))
        if rows:
            titles = [str(r["title"])[:25] for r in rows]
            counts = [r["cnt"] for r in rows]
            ax.bar(titles, counts, color="steelblue")
            ax.set_ylabel("Times circulated")
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
        else:
            ax.text(0.5, 0.5, "No circulation data", ha="center", va="center", transform=ax.transAxes)
        ax.set_title("Most Circulated Books")
        return self._save(fig, "circulation_bar")

    def generate_category_pie_chart(self):
        """Pie chart of stock distribution by category. Returns the PNG path or None."""
        try:
            rows = self._db.execute_query(
                "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category, "
                "SUM(NumStorage) AS total FROM book GROUP BY category "
                "HAVING SUM(NumStorage) > 0 ORDER BY total DESC"
            )
        except DatabaseError:
            return None
        fig, ax = plt.subplots(figsize=(8, 8))
        if rows:
            ax.pie(
                [r["total"] for r in rows],
                labels=[r["category"] for r in rows],
                autopct="%1.1f%%",
                startangle=90,
            )
            ax.axis("equal")
        else:
            ax.text(0.5, 0.5, "No stock data", ha="center", va="center", transform=ax.transAxes)
        ax.set_title("Stock Distribution by Category")
        return self._save(fig, "category_pie")

    def generate_low_stock_chart(self):
        """Bar chart of books below the low-stock threshold. Returns the PNG path or None."""
        try:
            rows = self._db.execute_query(
                "SELECT BookName AS title, NumStorage AS stock FROM book "
                "WHERE NumStorage < ? ORDER BY NumStorage LIMIT 20",
                (settings.LOW_STOCK_THRESHOLD,),
            )
        except DatabaseError:
            return None
        fig, ax = plt.subplots(figsize=(10, 6))
        if rows:
            ax.barh([str(r["title"])[:30] for r in rows], [r["stock"] for r in rows], color="indianred")
            ax.set_xlabel("Stock quantity")
        else:
            ax.text(0.5, 0.5, "No low-stock books", ha="center", va="center", transform=ax.transAxes)
        ax.set_title(f"Books with Stock below {settings.LOW_STOCK_THRESHOLD}")
        return self._save(fig, "low_stock_bar")

    def generate_all(self) -> list:
        """Generate all standard charts and return the paths of those created."""
        results = [
            self.generate_circulation_chart(),
            self.generate_category_pie_chart(),
            self.generate_low_stock_chart(),
        ]
        return [path for path in results if path]


chart_generator = ChartGenerator()
