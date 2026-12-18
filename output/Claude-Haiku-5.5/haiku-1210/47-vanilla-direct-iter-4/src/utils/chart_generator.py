"""Statistical chart generation with matplotlib. Charts are saved as PNG files."""
import datetime
import os

from config.settings import FILE_PATHS
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_system_event


class ChartGenerator:
    """Builds bar and pie charts from database query results."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    @staticmethod
    def _pyplot():
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        return plt

    def _save(self, figure, plt, filename):
        os.makedirs(self.output_dir, exist_ok=True)
        path = os.path.join(self.output_dir, filename)
        figure.savefig(path, format="png", bbox_inches="tight")
        plt.close(figure)
        log_system_event("CHART_CREATED", path)
        return path

    @staticmethod
    def _timestamped(prefix):
        return f"{prefix}_{datetime.datetime.now():%Y%m%d_%H%M%S}.png"

    @staticmethod
    def _short(text, length=20):
        text = str(text or "")
        return text if len(text) <= length else text[: length - 3] + "..."

    def generate_top_books_bar_chart(self, limit=10):
        """Bar chart of the most frequently circulated books. Returns the PNG path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookName AS BookName, COUNT(h.LoanId) AS Times "
                "FROM loan_history h JOIN book b ON b.BookId = h.BookId "
                "GROUP BY h.BookId ORDER BY Times DESC, b.BookName LIMIT ?",
                (int(limit),),
            )
            plt = self._pyplot()
            figure, axis = plt.subplots(figsize=(10, 6))
            if rows:
                labels = [self._short(row["BookName"]) for row in rows]
                values = [row["Times"] for row in rows]
                axis.bar(labels, values, color="steelblue")
                axis.set_ylabel("Number of loans")
                plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
            else:
                axis.text(0.5, 0.5, "No circulation data", ha="center", va="center")
                axis.set_xticks([])
                axis.set_yticks([])
            axis.set_title("Top circulated books")
            return self._save(figure, plt, self._timestamped("top_books_bar"))
        except (ImportError, OSError, DatabaseError, ValueError) as exc:
            log_error("CHART_BAR", str(exc))
            return None

    def _pie(self, title, labels, values, filename):
        try:
            plt = self._pyplot()
            figure, axis = plt.subplots(figsize=(8, 8))
            if values and sum(values) > 0:
                axis.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
                axis.axis("equal")
            else:
                axis.text(0.5, 0.5, "No data", ha="center", va="center")
                axis.set_xticks([])
                axis.set_yticks([])
            axis.set_title(title)
            return self._save(figure, plt, self._timestamped(filename))
        except (ImportError, OSError, ValueError) as exc:
            log_error("CHART_PIE", str(exc))
            return None

    def generate_category_pie_chart(self):
        """Pie chart of title counts per category. Returns the PNG path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS Category, "
                "COUNT(*) AS Titles FROM book GROUP BY 1 ORDER BY Titles DESC"
            )
        except DatabaseError as exc:
            log_error("CHART_CATEGORY", str(exc))
            return None
        labels = [row["Category"] for row in rows]
        values = [row["Titles"] for row in rows]
        return self._pie("Books by category", labels, values, "category_pie")

    def generate_stock_status_pie_chart(self):
        """Pie chart of available versus on-loan copies. Returns the PNG path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(SUM(NumCanBorrow), 0) AS available, "
                "COALESCE(SUM(NumStorage), 0) AS total FROM book"
            )
        except DatabaseError as exc:
            log_error("CHART_STOCK", str(exc))
            return None
        available = int(rows[0]["available"])
        total = int(rows[0]["total"])
        return self._pie(
            "Copy availability",
            ["Available", "On loan"],
            [available, max(total - available, 0)],
            "stock_status_pie",
        )

    def generate_all(self):
        """Generate every chart type. Returns a list of successfully created paths."""
        results = [
            self.generate_top_books_bar_chart(),
            self.generate_category_pie_chart(),
            self.generate_stock_status_pie_chart(),
        ]
        return [path for path in results if path]


chart_generator = ChartGenerator()
