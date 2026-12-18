"""Statistical chart generation with matplotlib. Charts are saved as PNG files."""
import datetime
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Builds charts from database query results and saves them to data/charts."""

    def __init__(self, output_dir=FILE_PATHS["charts_dir"]):
        self.output_dir = output_dir

    def _save(self, figure, name):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.output_dir, f"{name}_{stamp}.png")
            figure.savefig(path, format="png", dpi=100, bbox_inches="tight")
            log_operation("CHART", "system", f"chart saved: {path}")
            return path
        except (OSError, ValueError) as exc:
            log_error("CHART_SAVE", str(exc))
            print(f"Could not save chart: {exc}")
            return None
        finally:
            plt.close(figure)

    def generate_category_bar_chart(self):
        rows = db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS cat, COALESCE(SUM(NumStorage), 0) AS total "
            "FROM book GROUP BY cat ORDER BY total DESC"
        )
        if not rows:
            print("No book data available for the category chart.")
            return None
        figure, axis = plt.subplots(figsize=(8, 5))
        axis.bar([str(r["cat"]) for r in rows], [r["total"] for r in rows], color="steelblue")
        axis.set_title("Book Stock by Category")
        axis.set_xlabel("Category")
        axis.set_ylabel("Copies")
        plt.setp(axis.get_xticklabels(), rotation=30, ha="right")
        return self._save(figure, "category_stock_bar")

    def generate_loan_status_pie_chart(self):
        rows = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumCanBorrow), 0) AS available, "
            "COALESCE(SUM(NumStorage), 0) - COALESCE(SUM(NumCanBorrow), 0) AS on_loan FROM book"
        )
        if not rows:
            print("No data available for the loan status chart.")
            return None
        available, on_loan = rows[0]["available"], rows[0]["on_loan"]
        if (available or 0) + (on_loan or 0) == 0:
            print("No copies registered; loan status chart skipped.")
            return None
        labels, values = [], []
        for label, value in (("Available", available), ("On loan", on_loan)):
            if value and value > 0:
                labels.append(label)
                values.append(value)
        figure, axis = plt.subplots(figsize=(6, 6))
        axis.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
        axis.set_title("Copies: Available vs On Loan")
        return self._save(figure, "loan_status_pie")

    def generate_circulation_bar_chart(self, top_n=10):
        rows = db_manager.execute_query(
            "SELECT b.BookName AS name, COUNT(ub.RecordId) AS times FROM book b "
            "LEFT JOIN user_book ub ON b.BookId = ub.BookId "
            "GROUP BY b.BookId ORDER BY times DESC, name LIMIT ?",
            (int(top_n),),
        )
        if not rows:
            print("No book data available for the circulation chart.")
            return None
        figure, axis = plt.subplots(figsize=(9, 6))
        names = [str(r["name"]) for r in rows][::-1]
        counts = [r["times"] for r in rows][::-1]
        axis.barh(names, counts, color="darkorange")
        axis.set_title(f"Top {top_n} Books by Circulation Frequency")
        axis.set_xlabel("Times circulated")
        return self._save(figure, "circulation_frequency_bar")

    def generate_low_stock_chart(self):
        rows = db_manager.execute_query(
            "SELECT BookName AS name, NumStorage AS stock FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, name",
            (LOW_STOCK_THRESHOLD,),
        )
        if not rows:
            print("No low-stock books; chart skipped.")
            return None
        figure, axis = plt.subplots(figsize=(8, 5))
        axis.bar([str(r["name"]) for r in rows], [r["stock"] for r in rows], color="indianred")
        axis.set_title(f"Low-Stock Books (fewer than {LOW_STOCK_THRESHOLD} copies)")
        axis.set_ylabel("Copies")
        plt.setp(axis.get_xticklabels(), rotation=30, ha="right")
        return self._save(figure, "low_stock_bar")

    def generate_all_charts(self) -> list:
        paths = [
            self.generate_category_bar_chart(),
            self.generate_loan_status_pie_chart(),
            self.generate_circulation_bar_chart(),
            self.generate_low_stock_chart(),
        ]
        return [p for p in paths if p]


chart_generator = ChartGenerator()
