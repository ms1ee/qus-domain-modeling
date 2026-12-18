"""Statistical chart generation (matplotlib) based on database query results."""

import datetime
import os
import time

from config.settings import BUSINESS_RULES, FILE_PATHS
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    MATPLOTLIB_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on the environment
    plt = None
    MATPLOTLIB_AVAILABLE = False


class ChartGenerator:
    """Creates PNG charts in the data/charts directory."""

    def __init__(self, charts_dir=None):
        self.charts_dir = charts_dir or FILE_PATHS["charts_dir"]

    def _build_path(self, prefix) -> str:
        os.makedirs(self.charts_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.charts_dir, f"{prefix}_{stamp}.png")

    def bar_chart(self, labels, values, title, xlabel, ylabel, prefix):
        """Save a bar chart and return its path (or None on failure)."""
        if not MATPLOTLIB_AVAILABLE or not labels:
            return None
        fig, ax = plt.subplots(figsize=(10, 6))
        try:
            positions = list(range(len(labels)))
            ax.bar(positions, values, color="steelblue")
            ax.set_xticks(positions)
            ax.set_xticklabels(labels, rotation=45, ha="right")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            fig.tight_layout()
            path = self._build_path(prefix)
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"bar chart saved: {path}")
            return path
        except (OSError, ValueError) as exc:
            log_error("chart", str(exc))
            return None
        finally:
            plt.close(fig)

    def pie_chart(self, labels, values, title, prefix):
        """Save a pie chart and return its path (or None on failure)."""
        pairs = [(label, value) for label, value in zip(labels, values) if value and value > 0]
        if not MATPLOTLIB_AVAILABLE or not pairs:
            return None
        fig, ax = plt.subplots(figsize=(8, 8))
        try:
            ax.pie([v for _, v in pairs], labels=[l for l, _ in pairs], autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            path = self._build_path(prefix)
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"pie chart saved: {path}")
            return path
        except (OSError, ValueError) as exc:
            log_error("chart", str(exc))
            return None
        finally:
            plt.close(fig)

    def generate_circulation_bar(self, top_n=10):
        """Bar chart of the most frequently circulated books."""
        try:
            rows = db_manager.execute_query(
                """SELECT b.BookName AS label, COUNT(u.StudentId) AS total
                   FROM book b
                   LEFT JOIN user_book u ON u.BookId = b.BookId
                        AND (u.BorrowState = 1 OR u.ReturnTime IS NOT NULL)
                   GROUP BY b.BookId, b.BookName
                   ORDER BY total DESC, b.BookName
                   LIMIT ?""",
                (top_n,),
            )
        except DatabaseError:
            return None
        labels = [str(r["label"])[:20] for r in rows]
        values = [int(r["total"]) for r in rows]
        return self.bar_chart(labels, values, "Top circulated books", "Book", "Circulation count",
                              "circulation_bar")

    def generate_category_pie(self):
        """Pie chart of book titles per category."""
        try:
            rows = db_manager.execute_query(
                """SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS label,
                          COUNT(*) AS total
                   FROM book GROUP BY label ORDER BY total DESC"""
            )
        except DatabaseError:
            return None
        return self.pie_chart([r["label"] for r in rows], [int(r["total"]) for r in rows],
                              "Book titles by category", "category_pie")

    def generate_loan_status_pie(self):
        """Pie chart of loans, reservations and returned records."""
        try:
            on_loan = db_manager.execute_query(
                "SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 1")[0]["total"]
            reserved = db_manager.execute_query(
                "SELECT COUNT(*) AS total FROM user_book WHERE BookingState > 0")[0]["total"]
            returned = db_manager.execute_query(
                """SELECT COUNT(*) AS total FROM user_book
                   WHERE BorrowState = 0 AND BookingState = 0 AND ReturnTime IS NOT NULL""")[0]["total"]
        except DatabaseError:
            return None
        return self.pie_chart(["On loan", "Reserved", "Returned"], [on_loan, reserved, returned],
                              "Circulation status", "loan_status_pie")

    def generate_all(self):
        """Generate every chart from current data and return the saved paths."""
        self.cleanup_old_charts()
        paths = []
        for generator in (self.generate_circulation_bar, self.generate_category_pie,
                          self.generate_loan_status_pie):
            path = generator()
            if path:
                paths.append(path)
        return paths

    def cleanup_old_charts(self, max_age_days=None) -> int:
        """Delete chart files older than the retention period; return the count."""
        days = max_age_days or BUSINESS_RULES["chart_retention_days"]
        cutoff = time.time() - days * 86400
        removed = 0
        try:
            for name in os.listdir(self.charts_dir):
                if not name.endswith(".png"):
                    continue
                path = os.path.join(self.charts_dir, name)
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
