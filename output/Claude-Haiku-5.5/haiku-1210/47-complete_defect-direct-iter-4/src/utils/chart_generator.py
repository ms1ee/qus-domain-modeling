"""Statistical chart generation with matplotlib (saved as PNG under data/charts)."""
import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config import settings  # noqa: E402
from utils.database import db_manager, DatabaseError  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Builds charts from database query results."""

    def __init__(self):
        self.charts_dir = settings.FILE_PATHS["charts_dir"]

    def _query(self, sql):
        try:
            return db_manager.execute_query(sql)
        except DatabaseError:
            return []

    def _output_path(self, name):
        os.makedirs(self.charts_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.charts_dir, f"{name}_{stamp}.png")

    def _save(self, fig, name):
        try:
            path = self._output_path(name)
            fig.savefig(path, format="png", bbox_inches="tight")
            log_operation("CHART", "system", f"saved {path}")
            return path
        except Exception as exc:
            log_error("chart", f"could not save {name}: {exc}")
            return None

    @staticmethod
    def _short(text, limit=18):
        text = str(text or "")
        return text if len(text) <= limit else text[:limit - 1] + "..."

    def generate_stock_bar_chart(self):
        """Bar chart of total vs. available copies for the top 10 books by stock."""
        rows = self._query(
            "SELECT BookName, NumStorage, NumCanBorrow FROM book "
            "ORDER BY NumStorage DESC, BookName LIMIT 10")
        if not rows:
            return None
        fig = None
        try:
            names = [self._short(r["BookName"]) for r in rows]
            stock = [int(r["NumStorage"] or 0) for r in rows]
            available = [int(r["NumCanBorrow"] or 0) for r in rows]
            fig, ax = plt.subplots(figsize=(10, 6))
            positions = range(len(names))
            ax.bar([p - 0.2 for p in positions], stock, width=0.4, label="Stock", color="steelblue")
            ax.bar([p + 0.2 for p in positions], available, width=0.4, label="Available",
                   color="seagreen")
            ax.set_xticks(list(positions))
            ax.set_xticklabels(names, rotation=30, ha="right")
            ax.set_ylabel("Copies")
            ax.set_title("Stock vs. Available Copies (Top 10 Books)")
            ax.legend()
            fig.tight_layout()
            return self._save(fig, "stock_bar")
        except Exception as exc:
            log_error("chart", f"stock bar chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_circulation_pie_chart(self):
        """Pie chart of loan share among the 8 most-circulated books."""
        rows = self._query(
            "SELECT b.BookName AS BookName, COUNT(u.RecordId) AS times FROM book b "
            "JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName LIMIT 8")
        if not rows:
            return None
        fig = None
        try:
            labels = [self._short(r["BookName"]) for r in rows]
            values = [int(r["times"] or 0) for r in rows]
            if sum(values) == 0:
                return None
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title("Circulation Share by Book (Top 8)")
            fig.tight_layout()
            return self._save(fig, "circulation_pie")
        except Exception as exc:
            log_error("chart", f"circulation pie chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_loan_status_pie_chart(self):
        """Pie chart of borrowed / returned / reserved records."""
        rows = self._query(
            "SELECT SUM(CASE WHEN BorrowState = 1 THEN 1 ELSE 0 END) AS borrowed, "
            "SUM(CASE WHEN BorrowState = 0 AND BookingState = 0 THEN 1 ELSE 0 END) AS returned, "
            "SUM(CASE WHEN BookingState > 0 THEN 1 ELSE 0 END) AS reserved FROM user_book")
        if not rows:
            return None
        row = rows[0]
        values = [int(row.get(key) or 0) for key in ("borrowed", "returned", "reserved")]
        if sum(values) == 0:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=["Borrowed", "Returned", "Reserved"], autopct="%1.1f%%",
                   startangle=90)
            ax.set_title("Circulation Status Overview")
            fig.tight_layout()
            return self._save(fig, "loan_status_pie")
        except Exception as exc:
            log_error("chart", f"loan status chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_all_charts(self):
        """Generate every chart type. Returns the list of saved file paths."""
        paths = []
        for builder in (self.generate_stock_bar_chart,
                        self.generate_circulation_pie_chart,
                        self.generate_loan_status_pie_chart):
            path = builder()
            if path:
                paths.append(path)
        return paths


chart_generator = ChartGenerator()
