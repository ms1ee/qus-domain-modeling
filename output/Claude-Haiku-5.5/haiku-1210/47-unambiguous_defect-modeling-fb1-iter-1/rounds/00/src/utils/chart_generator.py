"""Statistical chart generation (matplotlib, PNG output to data/charts)."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation


def _stamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


class ChartGenerator:
    def __init__(self):
        self.output_dir = FILE_PATHS["charts_dir"]

    def _pyplot(self):
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            return plt
        except ImportError as exc:
            log_error("chart", f"matplotlib unavailable: {exc}")
            print("matplotlib is not installed; charts cannot be generated.")
            return None

    def _output_path(self, filename):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
        except OSError as exc:
            log_error("chart", f"cannot create chart directory: {exc}")
            return None
        if not filename.lower().endswith(".png"):
            filename += ".png"
        return os.path.join(self.output_dir, filename)

    def generate_bar_chart(self, labels, values, title, filename):
        if not labels or not values:
            return None
        plt = self._pyplot()
        if plt is None:
            return None
        path = self._output_path(filename)
        if path is None:
            return None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"bar chart saved: {path}")
            return path
        except Exception as exc:
            log_error("chart", str(exc))
            return None
        finally:
            plt.close("all")

    def generate_pie_chart(self, labels, values, title, filename):
        if not labels or not values or sum(values) <= 0:
            return None
        plt = self._pyplot()
        if plt is None:
            return None
        path = self._output_path(filename)
        if path is None:
            return None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"pie chart saved: {path}")
            return path
        except Exception as exc:
            log_error("chart", str(exc))
            return None
        finally:
            plt.close("all")

    def generate_category_chart(self):
        rows = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS label, COUNT(*) AS cnt "
            "FROM book GROUP BY label ORDER BY cnt DESC"
        )
        labels = [row["label"] for row in rows]
        values = [row["cnt"] for row in rows]
        return self.generate_pie_chart(labels, values, "Books by Category", f"category_{_stamp()}.png")

    def generate_status_chart(self):
        rows = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumCanBorrow), 0) AS available, "
            "COALESCE(SUM(NumStorage - NumCanBorrow), 0) AS on_loan FROM book"
        )
        if not rows:
            return None
        labels = ["Available", "On loan"]
        values = [rows[0]["available"], rows[0]["on_loan"]]
        return self.generate_bar_chart(labels, values, "Copies: Available vs On Loan", f"status_{_stamp()}.png")

    def generate_circulation_chart(self):
        rows = db_manager.execute_query(
            "SELECT b.BookName AS name, COUNT(u.BookId) AS cnt FROM book b "
            "JOIN user_book u ON u.BookId = b.BookId "
            "WHERE u.BorrowState = 1 OR u.ReturnTime IS NOT NULL "
            "GROUP BY b.BookId, b.BookName ORDER BY cnt DESC LIMIT 10"
        )
        labels = [str(row["name"])[:25] for row in rows]
        values = [row["cnt"] for row in rows]
        return self.generate_bar_chart(labels, values, "Top 10 Most Circulated Books", f"circulation_{_stamp()}.png")

    def generate_all_charts(self):
        """Generate every standard chart and return the list of saved file paths."""
        paths = [
            self.generate_category_chart(),
            self.generate_status_chart(),
            self.generate_circulation_chart(),
        ]
        return [path for path in paths if path]


chart_generator = ChartGenerator()
