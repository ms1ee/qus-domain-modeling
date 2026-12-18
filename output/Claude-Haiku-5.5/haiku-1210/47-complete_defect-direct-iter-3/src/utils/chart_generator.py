"""Statistical chart generation with matplotlib (PNG output to data/charts)."""
import os
from datetime import datetime

from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from utils.database import DatabaseError, db_manager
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

    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["cnt"] or 0) if rows else 0

    def _save(self, plt, figure, name):
        os.makedirs(self.output_dir, exist_ok=True)
        path = os.path.join(self.output_dir, f"{name}_{datetime.now():%Y%m%d_%H%M%S}.png")
        figure.savefig(path, dpi=120, bbox_inches="tight")
        plt.close(figure)
        log_operation("CHART", "system", f"saved {path}")
        return path

    def _run(self, name, builder):
        try:
            plt = self._pyplot()
        except ImportError as exc:
            log_error("CHART", f"matplotlib is not available: {exc}")
            return None
        try:
            figure = builder(plt)
            if figure is None:
                return None
            return self._save(plt, figure, name)
        except (DatabaseError, OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", f"{name} failed: {exc}")
            plt.close("all")
            return None

    # ----- builders --------------------------------------------------------
    def _circulation_figure(self, plt, limit=10):
        rows = db_manager.execute_query(
            "SELECT b.BookName AS BookName, COUNT(ub.rowid) AS Frequency "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName LIMIT ?",
            (limit,),
        )
        if not rows:
            return None
        labels = [str(r["BookName"])[:18] for r in rows]
        values = [int(r["Frequency"] or 0) for r in rows]
        figure, axis = plt.subplots(figsize=(10, 5))
        axis.bar(labels, values, color="steelblue")
        axis.set_title("Top books by circulation frequency")
        axis.set_ylabel("Times borrowed")
        axis.tick_params(axis="x", labelrotation=45)
        return figure

    def _stock_figure(self, plt, limit=15):
        rows = db_manager.execute_query(
            "SELECT BookName, NumStorage FROM book ORDER BY NumStorage ASC, BookName LIMIT ?",
            (limit,),
        )
        if not rows:
            return None
        labels = [str(r["BookName"])[:25] for r in rows]
        values = [int(r["NumStorage"] or 0) for r in rows]
        colors = ["firebrick" if v < LOW_STOCK_THRESHOLD else "seagreen" for v in values]
        figure, axis = plt.subplots(figsize=(10, max(4, 0.45 * len(rows))))
        axis.barh(labels, values, color=colors)
        axis.invert_yaxis()
        axis.set_xlabel("Stock quantity")
        axis.set_title(f"Stock levels (red = below {LOW_STOCK_THRESHOLD})")
        return figure

    def _category_figure(self, plt):
        rows = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorised') AS Category, COUNT(*) AS cnt "
            "FROM book GROUP BY 1 ORDER BY cnt DESC"
        )
        if not rows:
            return None
        figure, axis = plt.subplots(figsize=(7, 7))
        axis.pie(
            [int(r["cnt"]) for r in rows],
            labels=[str(r["Category"]) for r in rows],
            autopct="%1.1f%%",
            startangle=90,
        )
        axis.set_title("Books by category")
        axis.axis("equal")
        return figure

    def _loan_status_figure(self, plt):
        available = int(self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS cnt FROM book") or 0)
        on_loan = self._scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1")
        reserved = self._scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 0 AND BookingState > 0")
        pairs = [(label, value) for label, value in
                 (("Available", available), ("On loan", on_loan), ("Reserved", reserved)) if value > 0]
        if not pairs:
            return None
        figure, axis = plt.subplots(figsize=(7, 7))
        axis.pie([v for _, v in pairs], labels=[l for l, _ in pairs], autopct="%1.1f%%", startangle=90)
        axis.set_title("Loan status overview")
        axis.axis("equal")
        return figure

    # ----- public API ------------------------------------------------------
    def generate_circulation_bar_chart(self, limit=10):
        return self._run("circulation_bar", lambda plt: self._circulation_figure(plt, limit))

    def generate_stock_bar_chart(self, limit=15):
        return self._run("stock_bar", lambda plt: self._stock_figure(plt, limit))

    def generate_category_pie_chart(self):
        return self._run("category_pie", self._category_figure)

    def generate_loan_status_pie_chart(self):
        return self._run("loan_status_pie", self._loan_status_figure)

    def generate_all_charts(self):
        """Generate every chart type and return the list of saved file paths."""
        results = [
            self.generate_circulation_bar_chart(),
            self.generate_stock_bar_chart(),
            self.generate_category_pie_chart(),
            self.generate_loan_status_pie_chart(),
        ]
        return [path for path in results if path]


chart_generator = ChartGenerator()
