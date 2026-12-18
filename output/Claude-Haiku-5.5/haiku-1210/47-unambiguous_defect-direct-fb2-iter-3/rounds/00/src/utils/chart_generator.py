"""Matplotlib chart generation based on database query results (saved as PNG)."""
import os
import time

from config import settings
from utils.database import db_manager
from utils.logger import log_error, log_system_event


def _short(text, limit=18):
    text = "" if text is None else str(text)
    return text if len(text) <= limit else text[: limit - 3] + "..."


class ChartGenerator:
    """Generates bar and pie charts and stores them under data/charts."""

    def __init__(self):
        self.output_dir = settings.FILE_PATHS["charts_dir"]

    @staticmethod
    def _pyplot():
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        return plt

    def _save(self, figure, plt, name):
        os.makedirs(self.output_dir, exist_ok=True)
        path = os.path.join(self.output_dir, f"{name}_{time.strftime('%Y%m%d_%H%M%S')}.png")
        figure.savefig(path, format="png", dpi=100, bbox_inches="tight")
        plt.close(figure)
        log_system_event("chart", f"saved {path}")
        return path

    def generate_stock_bar_chart(self):
        """Grouped bar chart of stock vs available copies for the top 15 titles."""
        try:
            rows = db_manager.execute_query(
                "SELECT BookName, NumStorage, NumCanBorrow FROM book "
                "ORDER BY NumStorage DESC, BookName LIMIT 15"
            )
            if not rows:
                log_system_event("chart", "no book data available for stock chart")
                return None
            plt = self._pyplot()
            figure, axis = plt.subplots(figsize=(10, 6))
            positions = list(range(len(rows)))
            width = 0.4
            axis.bar([p - width / 2 for p in positions], [r["NumStorage"] for r in rows], width, label="Stock")
            axis.bar([p + width / 2 for p in positions], [r["NumCanBorrow"] for r in rows], width, label="Available")
            axis.set_xticks(positions)
            axis.set_xticklabels([_short(r["BookName"]) for r in rows], rotation=45, ha="right")
            axis.set_title("Stock vs Available Copies (top 15 titles)")
            axis.set_ylabel("Copies")
            axis.legend()
            return self._save(figure, plt, "stock_bar")
        except Exception as exc:
            log_error("chart_stock_bar", repr(exc))
            return None

    def generate_category_pie_chart(self):
        """Pie chart of the number of titles per category."""
        try:
            rows = db_manager.execute_query(
                "SELECT CASE WHEN Category IS NULL OR Category = '' THEN 'Uncategorized' "
                "ELSE Category END AS Category, COUNT(*) AS Total "
                "FROM book GROUP BY 1 ORDER BY 2 DESC"
            )
            if not rows:
                log_system_event("chart", "no book data available for category chart")
                return None
            plt = self._pyplot()
            figure, axis = plt.subplots(figsize=(8, 8))
            axis.pie(
                [r["Total"] for r in rows],
                labels=[_short(r["Category"], 14) for r in rows],
                autopct="%1.1f%%",
                startangle=90,
            )
            axis.set_title("Titles by Category")
            axis.axis("equal")
            return self._save(figure, plt, "category_pie")
        except Exception as exc:
            log_error("chart_category_pie", repr(exc))
            return None

    def generate_circulation_bar_chart(self):
        """Horizontal bar chart of the ten most frequently circulated titles."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookName, COUNT(ub.StudentId) AS Frequency FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
                "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName LIMIT 10"
            )
            if not rows:
                log_system_event("chart", "no book data available for circulation chart")
                return None
            plt = self._pyplot()
            figure, axis = plt.subplots(figsize=(10, 6))
            labels = [_short(r["BookName"], 30) for r in rows]
            axis.barh(labels, [r["Frequency"] for r in rows], color="steelblue")
            axis.invert_yaxis()
            axis.set_xlabel("Circulation count")
            axis.set_title("Circulation Frequency (top 10)")
            return self._save(figure, plt, "circulation_bar")
        except Exception as exc:
            log_error("chart_circulation_bar", repr(exc))
            return None

    def cleanup_old_charts(self, max_age_days=None):
        """Delete PNG charts older than the retention period. Returns the number removed."""
        days = settings.CHART_RETENTION_DAYS if max_age_days is None else max_age_days
        removed = 0
        try:
            if not os.path.isdir(self.output_dir):
                return 0
            cutoff = time.time() - days * 86400
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
