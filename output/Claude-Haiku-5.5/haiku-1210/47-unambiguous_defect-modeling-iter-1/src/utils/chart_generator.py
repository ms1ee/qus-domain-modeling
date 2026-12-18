"""Statistical chart generation with matplotlib (PNG output to data/charts)."""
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
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _save(self, fig, name):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.output_dir, f"{name}_{stamp}.png")
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=100)
            log_operation("CHART", "system", f"saved {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_generation", f"{name}: {exc}")
            return None
        finally:
            plt.close(fig)

    def _bar_chart(self, data, title, ylabel, name):
        fig, ax = plt.subplots(figsize=(10, 6))
        labels = [str(label) for label, _ in data]
        values = [value for _, value in data]
        if not data or sum(values) == 0:
            ax.text(0.5, 0.5, "No data available", ha="center", va="center", transform=ax.transAxes)
            ax.set_axis_off()
        else:
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel(ylabel)
            ax.set_xlabel("Book")
            ax.tick_params(axis="x", labelrotation=30)
        return self._save(fig, name)

    def generate_circulation_bar_chart(self, data):
        """Bar chart of circulation counts. data: list of (book_name, count)."""
        return self._bar_chart(data, "Circulation Frequency by Book", "Circulation count", "circulation_bar")

    def generate_stock_bar_chart(self, data):
        """Bar chart of stock levels. data: list of (book_name, stock)."""
        return self._bar_chart(data, "Stock Level by Book", "Stock quantity", "stock_bar")

    def generate_category_pie_chart(self, data):
        """Pie chart of book distribution by category. data: list of (category, count)."""
        fig, ax = plt.subplots(figsize=(8, 8))
        labels = [str(label) for label, _ in data]
        values = [value for _, value in data]
        if not data or sum(values) <= 0:
            ax.text(0.5, 0.5, "No data available", ha="center", va="center", transform=ax.transAxes)
            ax.set_axis_off()
        else:
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title("Book Distribution by Category")
            ax.axis("equal")
        return self._save(fig, "category_pie")

    def generate_database_charts(self):
        """Query the database and generate all standard charts. Returns list of PNG paths."""
        paths = []
        try:
            frequency = db_manager.execute_query(
                "SELECT b.BookName AS name, COUNT(ub.StudentId) AS cnt "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
                "GROUP BY b.BookId, b.BookName ORDER BY cnt DESC LIMIT 10"
            )
            categories = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category, "
                "COUNT(*) AS total FROM book GROUP BY category ORDER BY total DESC"
            )
            stock = db_manager.execute_query(
                "SELECT BookName, NumStorage FROM book ORDER BY NumStorage ASC LIMIT 10"
            )
        except DatabaseError as exc:
            log_error("chart_data", str(exc))
            return paths

        results = (
            self.generate_circulation_bar_chart([(r["name"], r["cnt"]) for r in frequency]),
            self.generate_category_pie_chart([(r["category"], r["total"]) for r in categories]),
            self.generate_stock_bar_chart([(r["BookName"], r["NumStorage"]) for r in stock]),
        )
        for path in results:
            if path:
                paths.append(path)
        return paths


chart_generator = ChartGenerator()
