"""Statistical chart generation using matplotlib. Charts are saved as PNG files."""
import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.database import DatabaseError, db_manager  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _build_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def _save(self, fig, name):
        try:
            path = self._build_path(name)
            fig.savefig(path, format="png", bbox_inches="tight")
            log_operation("CHART", "system", f"Chart saved: {path}")
            return path
        except (OSError, ValueError) as exc:
            log_error("chart_save", str(exc))
            return None
        finally:
            plt.close(fig)

    @staticmethod
    def _short(text, length=20):
        text = "" if text is None else str(text)
        return text if len(text) <= length else text[:length - 3] + "..."

    def create_bar_chart(self, labels, values, title, ylabel, name):
        """Create and save a bar chart. Returns the PNG path or None."""
        if not labels:
            return None
        fig, ax = plt.subplots(figsize=(10, 6))
        ax.bar(labels, values, color="steelblue")
        ax.set_title(title)
        ax.set_ylabel(ylabel)
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
        return self._save(fig, name)

    def create_pie_chart(self, labels, values, title, name):
        """Create and save a pie chart. Returns the PNG path or None."""
        pairs = [(label, value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            return None
        fig, ax = plt.subplots(figsize=(8, 8))
        ax.pie([value for _, value in pairs], labels=[label for label, _ in pairs],
               autopct="%1.1f%%", startangle=90)
        ax.set_title(title)
        ax.axis("equal")
        return self._save(fig, name)

    def generate_all_charts(self):
        """Query the database and generate the statistical charts. Returns a list of PNG paths."""
        paths = []
        try:
            frequency = db_manager.execute_query(
                "SELECT b.BookName AS BookName, COUNT(h.HistoryId) AS Times "
                "FROM book b LEFT JOIN borrow_history h ON h.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName LIMIT 10")
            categories = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, COUNT(*) AS Total "
                "FROM book GROUP BY 1 ORDER BY Total DESC")
            stock = db_manager.execute_query(
                "SELECT COALESCE(SUM(NumCanBorrow), 0) AS Available, "
                "COALESCE(SUM(NumStorage - NumCanBorrow), 0) AS OnLoan FROM book")[0]
        except DatabaseError:
            return paths

        if frequency:
            path = self.create_bar_chart(
                [self._short(row["BookName"]) for row in frequency],
                [row["Times"] for row in frequency],
                "Top 10 Most Circulated Books", "Times borrowed", "circulation_bar")
            if path:
                paths.append(path)

        if categories:
            path = self.create_pie_chart(
                [row["Category"] for row in categories],
                [row["Total"] for row in categories],
                "Book Distribution by Category", "category_pie")
            if path:
                paths.append(path)

        path = self.create_pie_chart(
            ["Available", "On loan"],
            [stock["Available"], stock["OnLoan"]],
            "Stock Status (Available vs On Loan)", "stock_status_pie")
        if path:
            paths.append(path)
        return paths


chart_generator = ChartGenerator()
