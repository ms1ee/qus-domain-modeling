"""Statistical chart generation (PNG files saved to data/charts)."""
import glob
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Builds bar and pie charts from database query results."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    @staticmethod
    def _label(text, limit=25):
        text = "" if text is None else str(text)
        return text if len(text) <= limit else text[:limit - 3] + "..."

    def _save(self, figure, name):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(self.output_dir, f"{name}_{stamp}.png")
            figure.savefig(path, format="png", dpi=100, bbox_inches="tight")
            log_operation("CHART", None, f"saved {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", f"{name}: {exc}")
            return None
        finally:
            plt.close(figure)

    def generate_circulation_bar_chart(self, top_n=10):
        """Bar chart of circulation frequency per book (top N)."""
        rows = db_manager.execute_query(
            "SELECT b.BookName AS name, COUNT(ub.id) AS times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName LIMIT ?",
            (top_n,),
        )
        if not rows:
            log_error("CHART", "no book data for circulation chart")
            return None
        labels = [self._label(r["name"]) for r in rows]
        values = [int(r["times"] or 0) for r in rows]
        figure, axis = plt.subplots(figsize=(10, 6))
        axis.bar(labels, values, color="steelblue")
        axis.set_title("Circulation Frequency per Book")
        axis.set_ylabel("Times circulated")
        for label in axis.get_xticklabels():
            label.set_rotation(45)
            label.set_ha("right")
        figure.tight_layout()
        return self._save(figure, "circulation_frequency")

    def generate_stock_bar_chart(self, top_n=10):
        """Grouped bar chart: stock, available, and queued reservations per book."""
        rows = db_manager.execute_query(
            "SELECT BookName AS name, NumStorage AS total, NumCanBorrow AS available, "
            "NumBookinged AS queued FROM book ORDER BY NumStorage DESC, BookName LIMIT ?",
            (top_n,),
        )
        if not rows:
            log_error("CHART", "no book data for stock chart")
            return None
        labels = [self._label(r["name"]) for r in rows]
        positions = list(range(len(rows)))
        width = 0.28
        figure, axis = plt.subplots(figsize=(11, 6))
        axis.bar([p - width for p in positions], [r["total"] or 0 for r in rows], width, label="Stock")
        axis.bar(positions, [r["available"] or 0 for r in rows], width, label="Available")
        axis.bar([p + width for p in positions], [r["queued"] or 0 for r in rows], width, label="Queued")
        axis.set_xticks(positions)
        axis.set_xticklabels(labels, rotation=45, ha="right")
        axis.set_title("Stock, Availability and Reservations")
        axis.set_ylabel("Copies")
        axis.legend()
        figure.tight_layout()
        return self._save(figure, "stock_overview")

    def generate_category_pie_chart(self):
        """Pie chart of the number of titles per category."""
        rows = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category, "
            "COUNT(*) AS cnt FROM book GROUP BY 1 ORDER BY cnt DESC"
        )
        if not rows:
            log_error("CHART", "no book data for category chart")
            return None
        labels = [self._label(r["category"]) for r in rows]
        values = [int(r["cnt"]) for r in rows]
        figure, axis = plt.subplots(figsize=(8, 8))
        axis.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
        axis.set_title("Book Titles by Category")
        axis.axis("equal")
        return self._save(figure, "category_distribution")

    def generate_loan_status_pie_chart(self):
        """Pie chart of available copies versus copies on loan."""
        rows = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumCanBorrow), 0) AS available, "
            "COALESCE(SUM(NumStorage - NumCanBorrow), 0) AS on_loan FROM book"
        )
        if not rows:
            return None
        available = int(rows[0]["available"] or 0)
        on_loan = int(rows[0]["on_loan"] or 0)
        if available + on_loan == 0:
            log_error("CHART", "no copies recorded for loan status chart")
            return None
        figure, axis = plt.subplots(figsize=(7, 7))
        axis.pie([available, on_loan], labels=["Available", "On loan"],
                 autopct="%1.1f%%", startangle=90, colors=["seagreen", "darkorange"])
        axis.set_title("Copies: Available vs On Loan")
        axis.axis("equal")
        return self._save(figure, "loan_status")

    def cleanup_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than the retention period. Returns number removed."""
        cutoff = time.time() - days * 86400
        removed = 0
        for path in glob.glob(os.path.join(self.output_dir, "*.png")):
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("CHART_CLEANUP", f"{path}: {exc}")
        return removed


chart_generator = ChartGenerator()
