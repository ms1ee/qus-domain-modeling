"""Matplotlib chart generation based on database query results."""
import datetime as dt
import os

from config.settings import FILE_PATHS, ensure_directories
from utils.database import db_manager
from utils.errors import DatabaseError
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    MATPLOTLIB_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on environment
    plt = None
    MATPLOTLIB_AVAILABLE = False


class ChartGenerator:
    def _output_path(self, name: str) -> str:
        ensure_directories()
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["charts_dir"], f"{name}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, name, xlabel="", ylabel="") -> str | None:
        if not MATPLOTLIB_AVAILABLE:
            log_error("CHART", "matplotlib is not installed")
            return None
        if not labels:
            return None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(9, 5))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            plt.close(fig)
            log_operation("CHART", "system", path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART_BAR", repr(exc))
            return None

    def generate_pie_chart(self, labels, values, title, name) -> str | None:
        if not MATPLOTLIB_AVAILABLE:
            log_error("CHART", "matplotlib is not installed")
            return None
        if not labels or sum(values) <= 0:
            return None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=labels, autopct="%1.0f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            fig.savefig(path, format="png")
            plt.close(fig)
            log_operation("CHART", "system", path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART_PIE", repr(exc))
            return None

    def generate_all_charts(self) -> list[str]:
        """Generate the standard statistical charts from database query results."""
        charts: list[str] = []
        if not MATPLOTLIB_AVAILABLE:
            log_error("CHART", "matplotlib is not installed; no charts generated")
            return charts
        try:
            top = db_manager.execute_query(
                "SELECT b.BookName AS name, COUNT(u.StudentId) AS cnt "
                "FROM book b LEFT JOIN user_book u "
                "ON u.BookId = b.BookId AND u.BookingState = 0 AND u.BorrowTime IS NOT NULL "
                "GROUP BY b.BookId, b.BookName ORDER BY cnt DESC, b.BookName LIMIT 10"
            )
            path = self.generate_bar_chart(
                [r["name"] for r in top],
                [r["cnt"] for r in top],
                "Top 10 Books by Circulation Frequency",
                "circulation_frequency",
                "Book",
                "Times circulated",
            )
            if path:
                charts.append(path)

            on_loan = int(db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"
            )[0]["c"])
            available = int(db_manager.execute_query(
                "SELECT COALESCE(SUM(NumCanBorrow), 0) AS a FROM book"
            )[0]["a"])
            path = self.generate_pie_chart(
                ["On loan", "Available"],
                [on_loan, available],
                "Copies: On Loan vs Available",
                "loan_status",
            )
            if path:
                charts.append(path)

            categories = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS cat, "
                "COALESCE(SUM(NumStorage), 0) AS total FROM book GROUP BY cat ORDER BY total DESC"
            )
            path = self.generate_pie_chart(
                [r["cat"] for r in categories],
                [int(r["total"]) for r in categories],
                "Stock Distribution by Category",
                "category_distribution",
            )
            if path:
                charts.append(path)
        except DatabaseError as exc:
            log_error("CHART_DATA", str(exc))
        return charts


chart_generator = ChartGenerator()
