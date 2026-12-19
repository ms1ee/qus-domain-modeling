"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    _MATPLOTLIB_OK = True
except ImportError:  # pragma: no cover - depends on the environment
    plt = None
    _MATPLOTLIB_OK = False


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    @property
    def available(self) -> bool:
        return _MATPLOTLIB_OK

    def _output_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    @staticmethod
    def _shorten(text, limit=25):
        text = str(text)
        return text if len(text) <= limit else text[: limit - 3] + "..."

    def generate_bar_chart(self, labels, values, title, prefix="bar_chart"):
        """Create a bar chart PNG. Returns the file path or None."""
        if not _MATPLOTLIB_OK or not labels:
            return None
        figure = None
        try:
            figure, axis = plt.subplots(figsize=(10, 6))
            axis.bar(labels, values, color="steelblue")
            axis.set_title(title)
            axis.set_ylabel("Count")
            plt.setp(axis.get_xticklabels(), rotation=30, ha="right")
            figure.tight_layout()
            path = self._output_path(prefix)
            figure.savefig(path, format="png")
            log_operation("CHART_CREATED", None, path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_bar", str(exc))
            return None
        finally:
            if figure is not None:
                plt.close(figure)

    def generate_pie_chart(self, labels, values, title, prefix="pie_chart"):
        """Create a pie chart PNG (zero-valued slices are skipped). Returns path or None."""
        if not _MATPLOTLIB_OK:
            return None
        pairs = [(label, value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            return None
        figure = None
        try:
            figure, axis = plt.subplots(figsize=(8, 8))
            axis.pie(
                [value for _, value in pairs],
                labels=[label for label, _ in pairs],
                autopct="%1.1f%%",
                startangle=90,
            )
            axis.axis("equal")
            axis.set_title(title)
            path = self._output_path(prefix)
            figure.savefig(path, format="png")
            log_operation("CHART_CREATED", None, path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_pie", str(exc))
            return None
        finally:
            if figure is not None:
                plt.close(figure)

    def generate_circulation_charts(self):
        """Query the database and generate the standard circulation charts. Returns paths."""
        if not _MATPLOTLIB_OK:
            log_error("chart", "matplotlib is not installed")
            return []
        try:
            top_books = db_manager.execute_query(
                "SELECT b.BookName AS name, COUNT(ub.id) AS times "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName LIMIT 10"
            )
            categories = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, "
                "COALESCE(SUM(NumStorage), 0) AS total FROM book GROUP BY category ORDER BY total DESC"
            )
            status_rows = db_manager.execute_query(
                "SELECT "
                "COALESCE(SUM(CASE WHEN BorrowState = 1 THEN 1 ELSE 0 END), 0) AS borrowed, "
                "COALESCE(SUM(CASE WHEN BookingState > 0 THEN 1 ELSE 0 END), 0) AS reserved, "
                "COALESCE(SUM(CASE WHEN BorrowState = 0 AND BookingState = 0 AND ReturnTime IS NOT NULL "
                "THEN 1 ELSE 0 END), 0) AS returned FROM user_book"
            )
        except DatabaseError:
            return []

        paths = []
        if top_books:
            path = self.generate_bar_chart(
                [self._shorten(row["name"]) for row in top_books],
                [row["times"] for row in top_books],
                "Top circulated books",
                "circulation_bar",
            )
            if path:
                paths.append(path)
        if categories:
            path = self.generate_pie_chart(
                [row["category"] for row in categories],
                [row["total"] for row in categories],
                "Book collection by category",
                "category_pie",
            )
            if path:
                paths.append(path)
        if status_rows:
            row = status_rows[0]
            path = self.generate_pie_chart(
                ["Borrowed", "Reserved", "Returned"],
                [row["borrowed"], row["reserved"], row["returned"]],
                "Circulation status",
                "status_pie",
            )
            if path:
                paths.append(path)
        return paths


chart_generator = ChartGenerator()
