"""Matplotlib chart generation for circulation and inventory statistics."""

import datetime
import os
import sqlite3
import time

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.database import db_manager
from utils.errors import DatabaseError
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    MATPLOTLIB_AVAILABLE = True
except ImportError:
    plt = None
    MATPLOTLIB_AVAILABLE = False


class ChartGenerator:
    """Generates PNG charts from database query results into data/charts."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    @property
    def available(self):
        return MATPLOTLIB_AVAILABLE

    def _query(self, sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except (DatabaseError, sqlite3.Error):
            return []

    def _output_file(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def _save(self, figure, name):
        try:
            path = self._output_file(name)
            figure.savefig(path, format="png", dpi=110, bbox_inches="tight")
            log_operation("CHART", "system", f"saved {os.path.basename(path)}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart.save", str(exc))
            return None
        finally:
            plt.close(figure)

    def bar_chart(self, labels, values, title, xlabel, ylabel, name):
        """Create and save a bar chart. Returns the PNG path or None."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("chart.bar", "matplotlib is not installed")
            return None
        if not labels:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            ax.tick_params(axis="x", rotation=45)
            return self._save(fig, name)
        except (ValueError, TypeError, RuntimeError) as exc:
            log_error("chart.bar", str(exc))
            if fig is not None:
                plt.close(fig)
            return None

    def pie_chart(self, labels, values, title, name):
        """Create and save a pie chart. Returns the PNG path or None."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("chart.pie", "matplotlib is not installed")
            return None
        if not labels or sum(values) <= 0:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            return self._save(fig, name)
        except (ValueError, TypeError, RuntimeError) as exc:
            log_error("chart.pie", str(exc))
            if fig is not None:
                plt.close(fig)
            return None

    def circulation_frequency_chart(self, limit=10):
        rows = self._query(
            "SELECT b.BookName AS BookName, COUNT(ub.StudentId) AS Frequency "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName LIMIT ?",
            (limit,),
        )
        labels = [str(r["BookName"])[:20] for r in rows]
        values = [int(r["Frequency"] or 0) for r in rows]
        return self.bar_chart(labels, values, "Circulation frequency (top books)",
                              "Book", "Loan records", "circulation_frequency")

    def category_distribution_chart(self):
        rows = self._query(
            "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS Total "
            "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY Total DESC"
        )
        labels = [str(r["Category"]) for r in rows]
        values = [int(r["Total"] or 0) for r in rows]
        return self.pie_chart(labels, values, "Books by category", "category_distribution")

    def loan_status_chart(self):
        rows = self._query(
            "SELECT COALESCE(SUM(NumCanBorrow), 0) AS available, "
            "COALESCE(SUM(NumStorage), 0) - COALESCE(SUM(NumCanBorrow), 0) AS on_loan FROM book"
        )
        if not rows:
            return None
        available = int(rows[0]["available"] or 0)
        on_loan = int(rows[0]["on_loan"] or 0)
        return self.pie_chart(["Available", "On loan"], [available, on_loan],
                              "Copies: available vs on loan", "loan_status")

    def generate_all(self):
        """Generate every supported chart. Returns a list of saved file paths."""
        paths = [
            self.circulation_frequency_chart(),
            self.category_distribution_chart(),
            self.loan_status_chart(),
        ]
        return [p for p in paths if p]

    def cleanup_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete PNG files older than the retention period. Returns the number removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            if not os.path.isdir(self.output_dir):
                return 0
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart.cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
