"""Matplotlib chart generation for circulation and inventory statistics.

Charts are always rendered and saved as PNG files in data/charts. When the
database holds no data for a chart, the chart still gets saved and displays
a "No data available" message.
"""

import datetime
import glob
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.database import DatabaseError, db_manager  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402

CHART_PREFIX = "library_chart_"


class ChartGenerator:
    """Creates PNG charts from database query results and stores them in data/charts."""

    def __init__(self, charts_dir=None):
        self.charts_dir = charts_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, kind):
        os.makedirs(self.charts_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.charts_dir, f"{CHART_PREFIX}{kind}_{stamp}.png")

    def _save(self, figure, kind):
        path = None
        try:
            path = self._output_path(kind)
            figure.savefig(path, format="png", dpi=100, bbox_inches="tight")
            log_operation("CHART", "system", f"chart saved: {path}")
            return path
        except Exception as exc:  # matplotlib and OS errors must not crash the app
            log_error("chart generation", f"{kind}: {exc}")
            return None
        finally:
            plt.close(figure)

    @staticmethod
    def _query(sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    @staticmethod
    def _empty_figure(title, figsize=(8, 5)):
        figure, axis = plt.subplots(figsize=figsize)
        axis.set_title(title)
        axis.text(0.5, 0.5, "No data available", ha="center", va="center",
                  fontsize=14, transform=axis.transAxes)
        axis.set_xticks([])
        axis.set_yticks([])
        return figure

    def generate_category_bar_chart(self):
        """Bar chart of stock quantity per category. Returns the PNG path or None on error."""
        rows = self._query(
            "SELECT COALESCE(Category, 'Uncategorized') AS Category, "
            "COALESCE(SUM(NumStorage), 0) AS Stock FROM book "
            "GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY Stock DESC"
        )
        if not rows:
            return self._save(self._empty_figure("Book Stock by Category"), "category_bar")
        labels = [str(row["Category"]) for row in rows]
        values = [int(row["Stock"] or 0) for row in rows]
        figure, axis = plt.subplots(figsize=(8, 5))
        bars = axis.bar(labels, values, color="steelblue")
        axis.bar_label(bars)
        axis.set_title("Book Stock by Category")
        axis.set_xlabel("Category")
        axis.set_ylabel("Stock quantity")
        plt.setp(axis.get_xticklabels(), rotation=30, ha="right")
        return self._save(figure, "category_bar")

    def generate_status_pie_chart(self):
        """Pie chart of available copies versus copies on loan. Returns the PNG path or None on error."""
        available_rows = self._query("SELECT COALESCE(SUM(NumCanBorrow), 0) AS V FROM book")
        loan_rows = self._query("SELECT COUNT(*) AS V FROM user_book WHERE BorrowState = 1")
        available = int(available_rows[0]["V"] or 0) if available_rows else 0
        on_loan = int(loan_rows[0]["V"] or 0) if loan_rows else 0
        if available + on_loan == 0:
            return self._save(self._empty_figure("Copy Status Overview", figsize=(6, 6)),
                              "status_pie")
        figure, axis = plt.subplots(figsize=(6, 6))
        axis.pie([available, on_loan], labels=["Available", "On loan"],
                 autopct="%1.1f%%", startangle=90)
        axis.set_title("Copy Status Overview")
        axis.axis("equal")
        return self._save(figure, "status_pie")

    def generate_circulation_bar_chart(self, top_n=10):
        """Horizontal bar chart of the most frequently borrowed books."""
        rows = self._query(
            "SELECT b.BookName AS BookName, COUNT(u.RecordId) AS Times FROM book b "
            "JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC LIMIT ?",
            (int(top_n),),
        )
        if not rows:
            return self._save(self._empty_figure("Circulation Frequency (Top Books)", figsize=(9, 6)),
                              "circulation_bar")
        names = [str(row["BookName"]) for row in rows][::-1]
        counts = [int(row["Times"] or 0) for row in rows][::-1]
        figure, axis = plt.subplots(figsize=(9, 6))
        bars = axis.barh(names, counts, color="darkorange")
        axis.bar_label(bars)
        axis.set_title("Circulation Frequency (Top Books)")
        axis.set_xlabel("Number of borrow records")
        return self._save(figure, "circulation_bar")

    def generate_all_charts(self):
        """Generate every supported chart and return the list of created file paths."""
        generated = [
            self.generate_category_bar_chart(),
            self.generate_status_pie_chart(),
            self.generate_circulation_bar_chart(),
        ]
        return [path for path in generated if path]

    def cleanup_old_charts(self, keep=20):
        """Delete the oldest generated charts, keeping the newest ``keep`` files."""
        removed = 0
        try:
            files = glob.glob(os.path.join(self.charts_dir, f"{CHART_PREFIX}*.png"))
            files.sort(key=os.path.getmtime, reverse=True)
            for path in files[max(keep, 0):]:
                try:
                    os.remove(path)
                    removed += 1
                except OSError as exc:
                    log_error("chart cleanup", f"{path}: {exc}")
        except OSError as exc:
            log_error("chart cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
