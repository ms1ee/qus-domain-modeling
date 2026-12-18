"""Statistical chart generation with matplotlib. Charts are saved as PNG files."""
import os
import time
from datetime import datetime

from config.settings import FILE_PATHS, ensure_directories
from utils.database import DatabaseOperationError, db_manager
from utils.logger import log_error, log_operation


class ChartGenerator:
    def _load_pyplot(self):
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            return plt
        except ImportError:
            log_error("chart", "matplotlib is not installed")
            print("  matplotlib is not installed; charts are unavailable.")
            return None

    def _output_path(self, prefix):
        ensure_directories()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(FILE_PATHS["chart_dir"], f"{prefix}_{stamp}.png")

    def _save(self, fig, plt, path):
        try:
            fig.savefig(path, format="png", bbox_inches="tight")
            log_operation("CHART_CREATE", "system", f"Chart saved: {path}")
            return path
        except OSError as exc:
            log_error("chart save", f"{path}: {exc}")
            return None
        finally:
            plt.close(fig)

    def bar_chart(self, labels, values, title, xlabel="", ylabel="Count", prefix="bar_chart"):
        if not labels:
            return None
        plt = self._load_pyplot()
        if plt is None:
            return None
        try:
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.6), 5))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            return self._save(fig, plt, self._output_path(prefix))
        except Exception as exc:
            log_error("bar chart", str(exc))
            return None

    def pie_chart(self, labels, values, title, prefix="pie_chart"):
        if not labels:
            return None
        plt = self._load_pyplot()
        if plt is None:
            return None
        try:
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            return self._save(fig, plt, self._output_path(prefix))
        except Exception as exc:
            log_error("pie chart", str(exc))
            return None

    def generate_statistics_charts(self) -> list:
        """Query the database and generate a bar chart and a pie chart. Returns saved paths."""
        try:
            freq = db_manager.execute_query(
                "SELECT b.BookName AS Name, COUNT(ub.Id) AS Times FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName LIMIT 10"
            )
            categories = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS CategoryName, "
                "COUNT(*) AS Total FROM book GROUP BY 1 ORDER BY Total DESC"
            )
        except DatabaseOperationError:
            return []
        paths = []
        if freq:
            path = self.bar_chart(
                [str(r["Name"])[:20] for r in freq],
                [r["Times"] for r in freq],
                "Top 10 Books by Circulation Frequency",
                xlabel="Book",
                ylabel="Times borrowed",
                prefix="circulation_bar",
            )
            if path:
                paths.append(path)
        if categories:
            path = self.pie_chart(
                [r["CategoryName"] for r in categories],
                [r["Total"] for r in categories],
                "Book Distribution by Category",
                prefix="category_pie",
            )
            if path:
                paths.append(path)
        return paths

    def cleanup_old_charts(self, days=30) -> int:
        """Delete PNG charts older than the given number of days. Returns the count removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            for name in os.listdir(FILE_PATHS["chart_dir"]):
                path = os.path.join(FILE_PATHS["chart_dir"], name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
