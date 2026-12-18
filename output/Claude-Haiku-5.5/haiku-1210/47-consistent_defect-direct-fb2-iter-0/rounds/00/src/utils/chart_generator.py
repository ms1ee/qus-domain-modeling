"""Matplotlib chart generation based on database query results."""

import datetime
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.database import DB_ERRORS, db_manager  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402

_CHART_ERRORS = DB_ERRORS + (OSError, ValueError, RuntimeError)


class ChartGenerator:
    """Creates PNG charts from database data and saves them to the charts directory."""

    def __init__(self, output_dir=None) -> None:
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _save(self, fig, prefix: str) -> str:
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(self.output_dir, f"{prefix}_{stamp}.png")
        try:
            fig.savefig(path, format="png", bbox_inches="tight")
        finally:
            plt.close(fig)
        log_operation("chart_generate", "system", f"saved {path}")
        return path

    def generate_circulation_chart(self, top_n: int = 10):
        """Bar chart of the most frequently circulated books. Returns the PNG path or None."""
        try:
            rows = db_manager.execute_query(
                """
                SELECT b.BookName AS name, COUNT(ub.RecordId) AS times
                FROM book b
                JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0
                GROUP BY b.BookId, b.BookName
                ORDER BY times DESC, b.BookName
                LIMIT ?
                """,
                (top_n,),
            )
            if not rows:
                return None
            names = [str(r["name"])[:25] for r in rows]
            counts = [int(r["times"]) for r in rows]
            fig, ax = plt.subplots(figsize=(10, 6))
            bars = ax.barh(names[::-1], counts[::-1], color="steelblue")
            ax.bar_label(bars, padding=3)
            ax.set_title("Circulation Frequency (Top Books)")
            ax.set_xlabel("Number of loans")
            return self._save(fig, "circulation_frequency")
        except _CHART_ERRORS as exc:
            plt.close("all")
            log_error("chart_circulation", str(exc))
            return None

    def generate_category_chart(self):
        """Pie chart of stock distribution by category. Returns the PNG path or None."""
        try:
            rows = db_manager.execute_query(
                """
                SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category,
                       SUM(NumStorage) AS total
                FROM book
                GROUP BY category
                HAVING SUM(NumStorage) > 0
                ORDER BY total DESC
                """
            )
            if not rows:
                return None
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(
                [int(r["total"]) for r in rows],
                labels=[r["category"] for r in rows],
                autopct="%1.1f%%",
                startangle=90,
            )
            ax.set_title("Stock Distribution by Category")
            ax.axis("equal")
            return self._save(fig, "category_distribution")
        except _CHART_ERRORS as exc:
            plt.close("all")
            log_error("chart_category", str(exc))
            return None

    def generate_stock_chart(self):
        """Pie chart of copies available versus copies on loan. Returns the PNG path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(SUM(NumCanBorrow), 0) AS available, "
                "COALESCE(SUM(NumStorage), 0) AS total FROM book"
            )
            total = int(rows[0]["total"])
            available = int(rows[0]["available"])
            if total == 0:
                return None
            on_loan = total - available
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(
                [available, on_loan],
                labels=["Available", "On loan"],
                autopct="%1.1f%%",
                colors=["#6abf69", "#f4a261"],
                startangle=90,
            )
            ax.set_title("Copies Available vs. On Loan")
            ax.axis("equal")
            return self._save(fig, "stock_status")
        except _CHART_ERRORS as exc:
            plt.close("all")
            log_error("chart_stock", str(exc))
            return None

    def generate_all_charts(self) -> list:
        """Generate every supported chart and return the paths of those created."""
        paths = [
            self.generate_circulation_chart(),
            self.generate_category_chart(),
            self.generate_stock_chart(),
        ]
        return [p for p in paths if p]

    def clear_old_charts(self, days: int = 30) -> int:
        """Delete PNG charts older than the given number of days. Returns the count removed."""
        if not os.path.isdir(self.output_dir):
            return 0
        cutoff = time.time() - days * 86400
        removed = 0
        try:
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
