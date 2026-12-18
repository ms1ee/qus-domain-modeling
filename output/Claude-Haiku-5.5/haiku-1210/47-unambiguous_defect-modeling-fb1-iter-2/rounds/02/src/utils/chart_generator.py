"""Statistical chart generation with matplotlib, saved as PNG files."""
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS  # noqa: E402
from utils.database import DatabaseError, db_manager  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def _truncate(text, limit: int = 20) -> str:
    text = "" if text is None else str(text)
    return text if len(text) <= limit else text[: limit - 3] + "..."


class ChartGenerator:
    """Builds bar and pie charts from database query results."""

    def __init__(self) -> None:
        self.output_dir = FILE_PATHS["charts_dir"]

    def _save(self, fig, name: str):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            path = os.path.join(self.output_dir, f"{name}_{datetime.now():%Y%m%d_%H%M%S}.png")
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=100)
            log_system_event("CHART", f"saved {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART_SAVE", str(exc))
            return None
        finally:
            plt.close(fig)

    def generate_bar_chart(self, labels, values, title, name, xlabel="", ylabel="Count"):
        """Create a vertical bar chart and return the PNG path (or None)."""
        if not labels or not values or len(labels) != len(values):
            log_error("CHART_BAR", "no data to plot")
            return None
        try:
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.8), 5))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            for index, value in enumerate(values):
                ax.text(index, value, str(value), ha="center", va="bottom")
            return self._save(fig, name)
        except Exception as exc:  # matplotlib errors must not crash the menu
            log_error("CHART_BAR", str(exc))
            plt.close("all")
            return None

    def generate_pie_chart(self, labels, values, title, name):
        """Create a pie chart and return the PNG path (or None)."""
        if not labels or not values or sum(values) <= 0:
            log_error("CHART_PIE", "no data to plot")
            return None
        try:
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            return self._save(fig, name)
        except Exception as exc:
            log_error("CHART_PIE", str(exc))
            plt.close("all")
            return None

    def generate_circulation_chart(self, limit: int = 10):
        """Bar chart of the most circulated books (from user_book records)."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookName AS title, COUNT(ub.StudentId) AS times FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName LIMIT ?",
                (int(limit),),
            )
        except DatabaseError:
            return None
        labels = [_truncate(r["title"]) for r in rows]
        values = [int(r["times"]) for r in rows]
        return self.generate_bar_chart(labels, values, "Top circulated books", "circulation_top_books",
                                       xlabel="Book", ylabel="Circulation count")

    def generate_category_chart(self):
        """Pie chart of book titles per category."""
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, COUNT(*) AS n "
                "FROM book GROUP BY category ORDER BY n DESC"
            )
        except DatabaseError:
            return None
        return self.generate_pie_chart([r["category"] for r in rows], [int(r["n"]) for r in rows],
                                       "Books by category", "category_distribution")

    def generate_stock_chart(self, limit: int = 10):
        """Bar chart of the books with the lowest stock."""
        try:
            rows = db_manager.execute_query(
                "SELECT BookName AS title, NumStorage AS stock FROM book ORDER BY NumStorage ASC, BookName LIMIT ?",
                (int(limit),),
            )
        except DatabaseError:
            return None
        labels = [_truncate(r["title"]) for r in rows]
        values = [int(r["stock"] or 0) for r in rows]
        return self.generate_bar_chart(labels, values, "Lowest stock levels", "stock_levels",
                                       xlabel="Book", ylabel="Stock quantity")

    def clean_old_charts(self, days: int = CHART_RETENTION_DAYS) -> int:
        """Delete PNG charts older than the retention period. Returns the number removed."""
        removed = 0
        cutoff = time.time() - days * 24 * 60 * 60
        try:
            for filename in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, filename)
                if filename.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed

    def generate_all_charts(self) -> list:
        """Generate the standard charts and return the paths that were created."""
        results = [
            self.generate_circulation_chart(),
            self.generate_category_chart(),
            self.generate_stock_chart(),
        ]
        return [path for path in results if path]


chart_generator = ChartGenerator()
