"""Statistical chart generation with matplotlib. Charts are saved as PNG files."""
import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD, ensure_directories  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    def _output_path(self, name):
        ensure_directories()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(FILE_PATHS["charts_dir"], f"{name}_{stamp}.png")

    @staticmethod
    def _short(text, length=20):
        text = str(text or "")
        return text if len(text) <= length else text[: length - 3] + "..."

    def _save(self, fig, name):
        try:
            path = self._output_path(name)
            fig.savefig(path, format="png", bbox_inches="tight")
            log_system_event("chart_generated", path)
            return path
        except Exception as exc:  # matplotlib / filesystem errors must not crash the menu
            log_error("chart_generation", str(exc))
            return None
        finally:
            plt.close(fig)

    def generate_category_pie_chart(self):
        """Pie chart of book distribution by category."""
        rows = db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS Total "
            "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY Total DESC"
        )
        if not rows:
            return None
        labels = [str(r["Category"]) for r in rows]
        values = [r["Total"] for r in rows]
        fig, ax = plt.subplots(figsize=(7, 7))
        ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
        ax.axis("equal")
        ax.set_title("Book distribution by category")
        return self._save(fig, "category_pie")

    def generate_circulation_bar_chart(self, top_n=10):
        """Bar chart of the most frequently circulated books."""
        rows = db_manager.execute_query(
            "SELECT b.BookName AS BookName, COUNT(u.BookId) AS Times "
            "FROM book b LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName LIMIT ?",
            (int(top_n),),
        )
        if not rows:
            return None
        names = [self._short(r["BookName"]) for r in rows]
        values = [r["Times"] for r in rows]
        fig, ax = plt.subplots(figsize=(10, 6))
        ax.bar(names, values, color="steelblue")
        ax.set_ylabel("Times borrowed")
        ax.set_title("Circulation frequency (top books)")
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
        return self._save(fig, "circulation_bar")

    def generate_stock_bar_chart(self, bottom_n=10):
        """Horizontal bar chart of the books with the lowest on-shelf stock."""
        rows = db_manager.execute_query(
            "SELECT BookName, NumStorage FROM book ORDER BY NumStorage ASC, BookName LIMIT ?",
            (int(bottom_n),),
        )
        if not rows:
            return None
        names = [self._short(r["BookName"]) for r in rows]
        values = [int(r["NumStorage"] or 0) for r in rows]
        fig, ax = plt.subplots(figsize=(9, 6))
        ax.barh(names, values, color="darkorange")
        ax.axvline(LOW_STOCK_THRESHOLD, color="red", linestyle="--", label=f"Low-stock threshold ({LOW_STOCK_THRESHOLD})")
        ax.invert_yaxis()
        ax.set_xlabel("On-shelf stock")
        ax.set_title("Stock levels (lowest first)")
        ax.legend()
        return self._save(fig, "stock_bar")

    def generate_all_charts(self):
        """Generate every supported chart. Returns the list of saved file paths."""
        results = [
            self.generate_category_pie_chart(),
            self.generate_circulation_bar_chart(),
            self.generate_stock_bar_chart(),
        ]
        return [path for path in results if path]


chart_generator = ChartGenerator()
