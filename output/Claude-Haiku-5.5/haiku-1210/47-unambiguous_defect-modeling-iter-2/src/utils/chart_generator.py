"""Statistical chart generation with matplotlib (PNG output to data/charts)."""
import os
import time
from datetime import datetime

from config import settings
from utils.database import db_manager, DatabaseError
from utils.logger import log_error

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    _MPL_AVAILABLE = True
except ImportError:
    plt = None
    _MPL_AVAILABLE = False


class ChartGenerator:
    """Generates bar and pie charts from database query results."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or settings.FILE_PATHS["charts_dir"]

    @property
    def available(self) -> bool:
        return _MPL_AVAILABLE

    def _path(self, filename: str) -> str:
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{filename}_{stamp}.png")

    @staticmethod
    def _short(label, length=18) -> str:
        text = str(label)
        return text if len(text) <= length else text[: length - 3] + "..."

    def bar_chart(self, labels, values, title, filename, xlabel="", ylabel=""):
        """Save a bar chart as PNG and return its path (or None on failure)."""
        if not _MPL_AVAILABLE:
            log_error("chart", "matplotlib is not installed; chart skipped.")
            return None
        if not labels or len(labels) != len(values):
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            positions = list(range(len(labels)))
            ax.bar(positions, values, color="steelblue")
            ax.set_xticks(positions)
            ax.set_xticklabels([self._short(label) for label in labels], rotation=45, ha="right")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            fig.tight_layout()
            path = self._path(filename)
            fig.savefig(path, format="png", dpi=100)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_bar", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, labels, values, title, filename):
        """Save a pie chart as PNG and return its path (or None on failure)."""
        if not _MPL_AVAILABLE:
            log_error("chart", "matplotlib is not installed; chart skipped.")
            return None
        if not labels or len(labels) != len(values) or sum(values) <= 0:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=[self._short(label, 24) for label in labels],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            path = self._path(filename)
            fig.savefig(path, format="png", dpi=100)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_pie", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_statistics_charts(self) -> list:
        """Query the database and generate the standard statistics charts."""
        paths = []
        try:
            frequency = db_manager.execute_query(
                "SELECT b.BookName AS name, COUNT(ur.StudentId) AS times "
                "FROM book b LEFT JOIN user_book ur ON ur.BookId = b.BookId AND ur.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, name ASC LIMIT 10"
            )
            frequency = [row for row in frequency if row["times"] > 0]
            if frequency:
                path = self.bar_chart([r["name"] for r in frequency], [r["times"] for r in frequency],
                                      "Top 10 Most Circulated Books", "circulation_frequency",
                                      "Book", "Number of borrows")
                if path:
                    paths.append(path)

            status = db_manager.execute_query(
                "SELECT COALESCE(SUM(NumCanBorrow), 0) AS available, "
                "COALESCE(SUM(NumStorage - NumCanBorrow), 0) AS on_loan FROM book"
            )[0]
            if status["available"] + status["on_loan"] > 0:
                path = self.pie_chart(["Available", "On loan"], [status["available"], status["on_loan"]],
                                      "Copies: Available vs On Loan", "stock_status")
                if path:
                    paths.append(path)

            categories = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS cat, COUNT(*) AS total "
                "FROM book GROUP BY cat ORDER BY total DESC"
            )
            if categories:
                path = self.pie_chart([c["cat"] for c in categories], [c["total"] for c in categories],
                                      "Books by Category", "category_distribution")
                if path:
                    paths.append(path)
        except DatabaseError as exc:
            log_error("chart_data", str(exc))
        return paths

    def clean_old_charts(self, max_age_days=7) -> int:
        """Delete PNG chart files older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 24 * 3600
        try:
            if not os.path.isdir(self.output_dir):
                return 0
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
