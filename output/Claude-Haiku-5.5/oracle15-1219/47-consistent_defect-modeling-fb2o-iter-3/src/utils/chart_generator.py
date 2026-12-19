"""Statistical chart generation with matplotlib. Charts are saved as PNG files."""
import glob
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD, ensure_directories  # noqa: E402
from utils.database import DatabaseError, db_manager  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Builds charts from database query results."""

    def _save(self, fig, prefix: str):
        try:
            ensure_directories()
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(FILE_PATHS["charts_dir"], f"{prefix}_{stamp}.png")
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=100)
            log_operation("generate_chart", "system", path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("generate_chart", str(exc))
            return None
        finally:
            plt.close(fig)

    def generate_circulation_bar_chart(self, top_n: int = 10):
        """Bar chart of the most frequently borrowed books. Returns the PNG path or None."""
        try:
            rows = db_manager.execute_query(
                """SELECT b.BookName AS name, COUNT(l.LoanId) AS cnt
                   FROM book b
                   LEFT JOIN user_book l ON l.BookId = b.BookId AND l.BookingState = 0
                   GROUP BY b.BookId, b.BookName
                   ORDER BY cnt DESC, b.BookName
                   LIMIT ?""",
                (int(top_n),),
            )
        except DatabaseError as exc:
            log_error("chart_circulation", str(exc))
            return None
        if not rows or all(int(r["cnt"]) == 0 for r in rows):
            return None
        names = [str(r["name"])[:25] for r in rows]
        counts = [int(r["cnt"]) for r in rows]
        fig, ax = plt.subplots(figsize=(11, 6))
        ax.bar(names, counts, color="steelblue")
        ax.set_title("Circulation frequency (top books)")
        ax.set_ylabel("Number of loans")
        ax.tick_params(axis="x", labelrotation=45)
        return self._save(fig, "circulation_bar")

    def generate_category_pie_chart(self):
        """Pie chart of book titles per category. Returns the PNG path or None."""
        try:
            rows = db_manager.execute_query(
                """SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS cat,
                          COUNT(*) AS cnt
                   FROM book GROUP BY cat ORDER BY cnt DESC"""
            )
        except DatabaseError as exc:
            log_error("chart_category", str(exc))
            return None
        if not rows:
            return None
        labels = [str(r["cat"]) for r in rows]
        counts = [int(r["cnt"]) for r in rows]
        fig, ax = plt.subplots(figsize=(8, 8))
        ax.pie(counts, labels=labels, autopct="%1.1f%%", startangle=90)
        ax.set_title("Book distribution by category")
        ax.axis("equal")
        return self._save(fig, "category_pie")

    def generate_stock_bar_chart(self):
        """Horizontal bar chart of stock quantities with the low-stock threshold. Returns path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT BookName AS name, NumStorage AS stock FROM book "
                "ORDER BY NumStorage ASC, BookName LIMIT 20"
            )
        except DatabaseError as exc:
            log_error("chart_stock", str(exc))
            return None
        if not rows:
            return None
        names = [str(r["name"])[:25] for r in rows]
        stocks = [int(r["stock"]) for r in rows]
        colors = ["indianred" if s < LOW_STOCK_THRESHOLD else "seagreen" for s in stocks]
        fig, ax = plt.subplots(figsize=(10, 7))
        ax.barh(names, stocks, color=colors)
        ax.axvline(LOW_STOCK_THRESHOLD, color="black", linestyle="--",
                   label=f"Low-stock threshold ({LOW_STOCK_THRESHOLD})")
        ax.set_xlabel("Stock quantity")
        ax.set_title("Stock quantity by book (lowest 20)")
        ax.legend(loc="lower right")
        return self._save(fig, "stock_bar")

    def generate_all(self) -> list:
        """Generate every supported chart and return the list of saved paths."""
        paths = []
        for generator in (self.generate_circulation_bar_chart,
                          self.generate_category_pie_chart,
                          self.generate_stock_bar_chart):
            path = generator()
            if path:
                paths.append(path)
        return paths

    def cleanup_old_charts(self, max_age_days: int = 7) -> int:
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        for path in glob.glob(os.path.join(FILE_PATHS["charts_dir"], "*.png")):
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("chart_cleanup", f"{path}: {exc}")
        return removed


chart_generator = ChartGenerator()
