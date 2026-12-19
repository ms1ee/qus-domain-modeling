"""Chart generation with matplotlib, based on database query results."""
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, CHARTS_DIR, LOW_STOCK_THRESHOLD  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


def _short(text, length=22):
    text = str(text or "")
    return text if len(text) <= length else text[: length - 3] + "..."


class ChartGenerator:
    """Creates PNG charts in data/charts. Each method returns the saved path or None."""

    def __init__(self, charts_dir=CHARTS_DIR):
        self.charts_dir = charts_dir

    def _output_path(self, name):
        os.makedirs(self.charts_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.charts_dir, f"{name}_{stamp}.png")

    def _save(self, fig, path):
        try:
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=120)
            log_operation("generate_chart", "system", path)
            return path
        except (OSError, ValueError) as exc:
            log_error("generate_chart", str(exc))
            return None
        finally:
            plt.close(fig)

    def generate_circulation_bar_chart(self, top_n=10):
        """Bar chart of circulation frequency for the most circulated books."""
        rows = db_manager.execute_query(
            "SELECT b.BookName AS name, COUNT(ub.StudentId) AS freq "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY freq DESC, b.BookName LIMIT ?",
            (int(top_n),),
        )
        if not rows:
            return None
        labels = [_short(row["name"]) for row in rows]
        values = [int(row["freq"]) for row in rows]
        fig, ax = plt.subplots(figsize=(10, 6))
        bars = ax.bar(labels, values, color="steelblue")
        for bar, value in zip(bars, values):
            ax.annotate(str(value), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                        ha="center", va="bottom", fontsize=8)
        ax.set_title("Circulation Frequency by Book")
        ax.set_ylabel("Circulation records")
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
        return self._save(fig, self._output_path("circulation_bar"))

    def generate_stock_pie_chart(self):
        """Pie chart showing available copies versus copies on loan."""
        rows = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumCanBorrow), 0) AS available, "
            "COALESCE(SUM(NumStorage), 0) AS total FROM book"
        )
        if not rows or int(rows[0]["total"]) == 0:
            return None
        total = int(rows[0]["total"])
        available = int(rows[0]["available"])
        on_loan = max(total - available, 0)
        labels, values = [], []
        for label, value in (("Available", available), ("On loan", on_loan)):
            if value > 0:
                labels.append(label)
                values.append(value)
        fig, ax = plt.subplots(figsize=(7, 7))
        ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
        ax.axis("equal")
        ax.set_title("Copies: Available vs On Loan")
        return self._save(fig, self._output_path("stock_pie"))

    def generate_low_stock_chart(self, threshold=LOW_STOCK_THRESHOLD):
        """Bar chart of books whose stock is below the threshold."""
        rows = db_manager.execute_query(
            "SELECT BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (int(threshold),),
        )
        if not rows:
            return None
        labels = [_short(row["BookName"]) for row in rows]
        values = [int(row["NumStorage"]) for row in rows]
        fig, ax = plt.subplots(figsize=(10, 6))
        bars = ax.bar(labels, values, color="indianred")
        for bar, value in zip(bars, values):
            ax.annotate(str(value), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                        ha="center", va="bottom", fontsize=8)
        ax.set_title(f"Low-Stock Books (stock < {threshold})")
        ax.set_ylabel("Stock quantity")
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
        return self._save(fig, self._output_path("low_stock_bar"))

    def clean_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than the retention period; returns the number removed."""
        if not os.path.isdir(self.charts_dir):
            return 0
        cutoff = time.time() - days * 86400
        removed = 0
        try:
            for name in os.listdir(self.charts_dir):
                path = os.path.join(self.charts_dir, name)
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("clean_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
