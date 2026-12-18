"""Statistical chart generation with matplotlib (saved as PNG files)."""

import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import get_current_operator, log_error, log_operation  # noqa: E402


class ChartGenerator:
    def _output_path(self, name):
        directory = FILE_PATHS["chart_dir"]
        os.makedirs(directory, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(directory, f"{name}_{stamp}.png")

    def _save(self, figure, name):
        try:
            path = self._output_path(name)
            figure.savefig(path, format="png", dpi=100, bbox_inches="tight")
            log_operation("chart_generate", get_current_operator(), f"chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_generate", f"failed to save {name}: {exc}")
            return None
        finally:
            plt.close(figure)

    def circulation_bar_chart(self, limit=10):
        """Bar chart of the most frequently circulated books."""
        try:
            rows = db_manager.execute_query(
                """
                SELECT b.BookName AS BookName, COUNT(ub.RecordId) AS times
                FROM book b JOIN user_book ub ON ub.BookId = b.BookId
                GROUP BY b.BookId, b.BookName
                ORDER BY times DESC, b.BookId
                LIMIT ?
                """,
                (limit,),
            )
            if not rows:
                print("No circulation data available for a bar chart.")
                return None
            names = [str(r["BookName"])[:18] for r in rows]
            values = [r["times"] for r in rows]
            figure, axis = plt.subplots(figsize=(10, 6))
            axis.bar(names, values, color="steelblue")
            axis.set_title("Most circulated books")
            axis.set_xlabel("Book")
            axis.set_ylabel("Times circulated")
            plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
            return self._save(figure, "circulation_bar")
        except Exception as exc:
            log_error("chart_generate", f"circulation chart failed: {exc}")
            return None

    def category_pie_chart(self):
        """Pie chart of book distribution by category."""
        try:
            rows = db_manager.execute_query(
                """
                SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category,
                       COUNT(*) AS total
                FROM book
                GROUP BY category
                ORDER BY total DESC
                """
            )
            if not rows:
                print("No book data available for a pie chart.")
                return None
            labels = [str(r["category"]) for r in rows]
            sizes = [r["total"] for r in rows]
            figure, axis = plt.subplots(figsize=(8, 8))
            axis.pie(sizes, labels=labels, autopct="%1.1f%%", startangle=90)
            axis.set_title("Book distribution by category")
            axis.axis("equal")
            return self._save(figure, "category_pie")
        except Exception as exc:
            log_error("chart_generate", f"pie chart failed: {exc}")
            return None

    def stock_status_chart(self, limit=15):
        """Grouped bar chart comparing total copies and available copies."""
        try:
            rows = db_manager.execute_query(
                """
                SELECT BookName, NumStorage, NumCanBorrow
                FROM book
                ORDER BY NumCanBorrow ASC, BookId
                LIMIT ?
                """,
                (limit,),
            )
            if not rows:
                print("No book data available for a stock chart.")
                return None
            labels = [str(r["BookName"])[:18] for r in rows]
            totals = [r["NumStorage"] for r in rows]
            available = [r["NumCanBorrow"] for r in rows]
            positions = list(range(len(rows)))
            width = 0.4
            figure, axis = plt.subplots(figsize=(10, 6))
            axis.bar([p - width / 2 for p in positions], totals, width, label="Total copies")
            axis.bar([p + width / 2 for p in positions], available, width, label="Available")
            axis.set_xticks(positions)
            axis.set_xticklabels(labels, rotation=45, ha="right")
            axis.set_title("Stock status (lowest availability first)")
            axis.set_ylabel("Copies")
            axis.legend()
            return self._save(figure, "stock_status")
        except Exception as exc:
            log_error("chart_generate", f"stock chart failed: {exc}")
            return None

    def generate_all(self):
        """Generate every chart type. Returns the list of created PNG paths."""
        paths = [
            self.circulation_bar_chart(),
            self.category_pie_chart(),
            self.stock_status_chart(),
        ]
        return [p for p in paths if p]


chart_generator = ChartGenerator()
