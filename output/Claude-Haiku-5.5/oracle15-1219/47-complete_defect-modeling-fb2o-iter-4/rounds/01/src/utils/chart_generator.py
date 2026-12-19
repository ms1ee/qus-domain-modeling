"""Matplotlib chart generation for circulation and stock statistics."""
import os
from datetime import datetime

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    MATPLOTLIB_AVAILABLE = True
except ImportError:  # matplotlib is optional at runtime; charts are simply unavailable
    plt = None
    MATPLOTLIB_AVAILABLE = False


class ChartGenerator:
    """Generates PNG charts from database query results into data/charts."""

    def _output_path(self, prefix):
        os.makedirs(FILE_PATHS["charts_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["charts_dir"], f"{prefix}_{stamp}.png")

    @staticmethod
    def _shorten(text, limit=18):
        text = str(text or "")
        return text if len(text) <= limit else text[: limit - 3] + "..."

    def generate_circulation_bar_chart(self, top_n=10):
        """Bar chart of circulation frequency. Returns the PNG path or None."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("chart", "matplotlib is not installed")
            return None
        try:
            rows = db_manager.execute_query(
                """SELECT b.BookName AS name, COUNT(ub.RecordId) AS times
                   FROM book b
                   LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0
                   GROUP BY b.BookId, b.BookName
                   ORDER BY times DESC, b.BookName
                   LIMIT ?""",
                (int(top_n),),
            )
            if not rows:
                return None
            names = [self._shorten(row["name"]) for row in rows]
            values = [int(row["times"] or 0) for row in rows]
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(names, values, color="steelblue")
            for index, value in enumerate(values):
                ax.text(index, value, str(value), ha="center", va="bottom")
            ax.set_title("Circulation Frequency (Top Books)")
            ax.set_xlabel("Book")
            ax.set_ylabel("Times circulated")
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            path = self._output_path("circulation_bar")
            fig.savefig(path, format="png")
            plt.close(fig)
            log_operation("chart", "system", f"bar chart saved: {path}")
            return path
        except Exception as exc:
            if plt is not None:
                plt.close("all")
            log_error("chart_bar", repr(exc))
            return None

    def generate_loan_status_pie_chart(self):
        """Pie chart of loan status distribution. Returns the PNG path or None."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("chart", "matplotlib is not installed")
            return None
        try:
            status = db_manager.execute_query(
                """SELECT
                       SUM(CASE WHEN BorrowState = 1 THEN 1 ELSE 0 END) AS borrowed,
                       SUM(CASE WHEN BorrowState = 0 AND BookingState = 0 AND ReturnTime IS NOT NULL THEN 1 ELSE 0 END) AS returned,
                       SUM(CASE WHEN BookingState > 0 THEN 1 ELSE 0 END) AS reserved
                   FROM user_book"""
            )[0]
            stock = db_manager.execute_query("SELECT COALESCE(SUM(NumCanBorrow), 0) AS available FROM book")[0]
            data = {
                "Borrowed": int(status["borrowed"] or 0),
                "Returned": int(status["returned"] or 0),
                "Reserved (queued)": int(status["reserved"] or 0),
                "Available on shelf": int(stock["available"] or 0),
            }
            labels = [key for key, value in data.items() if value > 0]
            values = [value for value in data.values() if value > 0]
            if not values:
                return None
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title("Loan Status Distribution")
            ax.axis("equal")
            fig.tight_layout()
            path = self._output_path("loan_status_pie")
            fig.savefig(path, format="png")
            plt.close(fig)
            log_operation("chart", "system", f"pie chart saved: {path}")
            return path
        except Exception as exc:
            if plt is not None:
                plt.close("all")
            log_error("chart_pie", repr(exc))
            return None

    def clean_old_charts(self, days=CHART_RETENTION_DAYS) -> int:
        """Delete PNG charts older than the retention period. Returns the number removed."""
        removed = 0
        cutoff = datetime.now().timestamp() - days * 24 * 60 * 60
        try:
            folder = FILE_PATHS["charts_dir"]
            if not os.path.isdir(folder):
                return 0
            for name in os.listdir(folder):
                path = os.path.join(folder, name)
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("clean_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
