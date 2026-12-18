"""Statistical chart generation with matplotlib (PNG output in data/charts)."""
import os
import time

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_system_event


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _pyplot(self):
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            return plt
        except ImportError as exc:
            log_error("chart_generation", f"matplotlib is unavailable: {exc}")
            return None

    def _output_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    @staticmethod
    def _short(text, length=20):
        text = "" if text is None else str(text)
        return text if len(text) <= length else text[: length - 3] + "..."

    def generate_circulation_bar_chart(self, limit=10):
        """Bar chart of the most frequently circulated books. Returns the PNG path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookName AS BookName, COUNT(ub.StudentId) AS Frequency "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
                "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName LIMIT ?",
                (int(limit),),
            )
        except DatabaseError:
            return None
        rows = [row for row in rows if row["Frequency"] > 0]
        if not rows:
            log_error("chart_generation", "no circulation data available for bar chart")
            return None
        plt = self._pyplot()
        if plt is None:
            return None
        try:
            path = self._output_path("circulation_bar")
            labels = [self._short(row["BookName"]) for row in rows]
            values = [row["Frequency"] for row in rows]
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title("Most Circulated Books")
            ax.set_xlabel("Book")
            ax.set_ylabel("Circulation count")
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            plt.close(fig)
            log_system_event("chart_generated", path)
            return path
        except Exception as exc:
            log_error("chart_generation", str(exc))
            return None

    def generate_stock_pie_chart(self):
        """Pie chart of copies on loan versus copies available. Returns the PNG path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(SUM(NumStorage - NumCanBorrow), 0) AS OnLoan, "
                "COALESCE(SUM(NumCanBorrow), 0) AS Available FROM book"
            )
        except DatabaseError:
            return None
        on_loan = rows[0]["OnLoan"] if rows else 0
        available = rows[0]["Available"] if rows else 0
        labels = ["On loan", "Available"]
        values = [on_loan, available]
        if sum(values) <= 0:
            log_error("chart_generation", "no stock data available for pie chart")
            return None
        plt = self._pyplot()
        if plt is None:
            return None
        try:
            path = self._output_path("stock_pie")
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title("Copies: On Loan vs Available")
            fig.tight_layout()
            fig.savefig(path, format="png")
            plt.close(fig)
            log_system_event("chart_generated", path)
            return path
        except Exception as exc:
            log_error("chart_generation", str(exc))
            return None

    def generate_all_charts(self):
        """Generate every supported chart and return the list of created file paths."""
        results = []
        for path in (self.generate_circulation_bar_chart(), self.generate_stock_pie_chart()):
            if path:
                results.append(path)
        return results

    def cleanup_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than the retention period. Returns the number removed."""
        if not os.path.isdir(self.output_dir):
            return 0
        cutoff = time.time() - days * 86400
        removed = 0
        try:
            names = os.listdir(self.output_dir)
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
            return 0
        for name in names:
            if not name.lower().endswith(".png"):
                continue
            path = os.path.join(self.output_dir, name)
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("chart_cleanup", f"{path}: {exc}")
        return removed


chart_generator = ChartGenerator()
