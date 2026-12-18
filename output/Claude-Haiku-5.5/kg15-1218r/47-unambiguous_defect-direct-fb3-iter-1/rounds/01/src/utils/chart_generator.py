"""Statistical chart generation with matplotlib (PNG files in data/charts)."""

import glob
import os
import time
from datetime import datetime

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation


class ChartGenerator:
    """Builds charts from database query results and saves them as PNG files."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    @staticmethod
    def _pyplot():
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        return plt

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    @staticmethod
    def _shorten(text, limit=20):
        text = str(text or "")
        return text if len(text) <= limit else text[: limit - 3] + "..."

    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["c"] or 0) if rows else 0

    def generate_stock_bar_chart(self, limit=10):
        """Bar chart of the stock quantity of the books with the lowest stock."""
        rows = db_manager.execute_query(
            "SELECT BookName, NumStorage FROM book ORDER BY NumStorage ASC, BookName ASC LIMIT ?",
            (limit,),
        )
        if not rows:
            return None
        labels = [self._shorten(r["BookName"]) for r in rows]
        values = [int(r["NumStorage"] or 0) for r in rows]
        return self._save_bar(
            "stock_bar", labels, values,
            "Stock Quantity by Book (lowest first)", "Copies", "steelblue",
        )

    def generate_circulation_bar_chart(self, limit=10):
        """Bar chart of the most frequently circulated books."""
        rows = db_manager.execute_query(
            """SELECT b.BookName AS BookName, COUNT(*) AS Frequency
               FROM user_book ub JOIN book b ON b.BookId = ub.BookId
               WHERE ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL
               GROUP BY ub.BookId, b.BookName
               ORDER BY Frequency DESC, b.BookName ASC LIMIT ?""",
            (limit,),
        )
        if not rows:
            return None
        labels = [self._shorten(r["BookName"]) for r in rows]
        values = [int(r["Frequency"]) for r in rows]
        return self._save_bar(
            "circulation_bar", labels, values,
            "Circulation Frequency (top books)", "Circulations", "darkorange",
        )

    def generate_status_pie_chart(self):
        """Pie chart of available copies, copies on loan and reserved copies."""
        available = self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book")
        on_loan = self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")
        reserved = self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0")
        pairs = [("Available", available), ("On loan", on_loan), ("Reserved", reserved)]
        pairs = [(label, value) for label, value in pairs if value > 0]
        if not pairs:
            return None
        plt = self._pyplot()
        fig, ax = plt.subplots(figsize=(7, 7))
        try:
            ax.pie(
                [value for _, value in pairs],
                labels=[label for label, _ in pairs],
                autopct="%1.0f%%",
                startangle=90,
            )
            ax.set_title("Copy Status Overview")
            path = self._output_path("status_pie")
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"saved {path}")
            return path
        finally:
            plt.close(fig)

    def _save_bar(self, name, labels, values, title, ylabel, color):
        plt = self._pyplot()
        fig, ax = plt.subplots(figsize=(10, 6))
        try:
            ax.bar(labels, values, color=color)
            ax.set_title(title)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"saved {path}")
            return path
        finally:
            plt.close(fig)

    def generate_all_charts(self):
        """Generate every available chart and return the list of saved file paths."""
        saved = []
        for generator in (
            self.generate_stock_bar_chart,
            self.generate_circulation_bar_chart,
            self.generate_status_pie_chart,
        ):
            try:
                path = generator()
                if path:
                    saved.append(path)
            except Exception as exc:
                log_error("chart_generation", f"{generator.__name__}: {exc}")
        return saved

    def cleanup_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete chart files older than the retention period. Returns the number removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            for path in glob.glob(os.path.join(self.output_dir, "*.png")):
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
