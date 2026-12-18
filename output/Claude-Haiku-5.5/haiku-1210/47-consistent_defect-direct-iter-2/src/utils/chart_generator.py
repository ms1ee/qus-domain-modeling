"""Statistical chart generation with matplotlib (PNG output)."""
import os
import time
from datetime import datetime

from utils.database import db_manager
from utils.errors import DatabaseError
from utils.logger import log_error
from config import settings

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # matplotlib missing: charts are reported as unavailable
    plt = None


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or settings.FILE_PATHS["chart_dir"]

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, name="bar_chart", x_label="", y_label=""):
        """Save a bar chart as PNG and return its path (or None on failure)."""
        if plt is None:
            log_error("CHART", "matplotlib is not installed")
            return None
        if not labels or len(labels) != len(values):
            return None
        figure = None
        try:
            figure, axis = plt.subplots(figsize=(max(6.0, 0.7 * len(labels) + 3), 5))
            axis.bar([str(label) for label in labels], values, color="steelblue")
            axis.set_title(title)
            axis.set_xlabel(x_label)
            axis.set_ylabel(y_label)
            for tick in axis.get_xticklabels():
                tick.set_rotation(45)
                tick.set_ha("right")
            figure.tight_layout()
            path = self._output_path(name)
            figure.savefig(path, format="png")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", f"bar chart failed: {exc}")
            return None
        finally:
            if figure is not None:
                plt.close(figure)

    def generate_pie_chart(self, labels, values, title, name="pie_chart"):
        """Save a pie chart as PNG and return its path (or None on failure)."""
        if plt is None:
            log_error("CHART", "matplotlib is not installed")
            return None
        if not labels or sum(values) <= 0:
            return None
        figure = None
        try:
            figure, axis = plt.subplots(figsize=(6, 6))
            axis.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            axis.set_title(title)
            axis.axis("equal")
            path = self._output_path(name)
            figure.savefig(path, format="png")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", f"pie chart failed: {exc}")
            return None
        finally:
            if figure is not None:
                plt.close(figure)

    def generate_statistics_charts(self):
        """Query the database and generate the standard statistics charts."""
        try:
            frequency = db_manager.execute_query(
                "SELECT b.BookName AS name, COUNT(u.RecordId) AS times "
                "FROM book b LEFT JOIN user_book u ON u.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName LIMIT 10")
            totals = db_manager.execute_query(
                "SELECT COALESCE(SUM(NumCanBorrow), 0) AS available, "
                "COALESCE(SUM(NumStorage - NumCanBorrow), 0) AS on_loan FROM book")[0]
        except DatabaseError:
            return []

        paths = []
        bar = self.generate_bar_chart(
            [row["name"] for row in frequency], [row["times"] for row in frequency],
            "Top 10 Books by Circulation", "circulation_frequency", "Book", "Circulations")
        if bar:
            paths.append(bar)
        pie = self.generate_pie_chart(
            ["Available", "On loan"], [totals["available"], totals["on_loan"]],
            "Copy Status", "copy_status")
        if pie:
            paths.append(pie)
        return paths

    def clear_old_charts(self, max_age_days=30):
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            with os.scandir(self.output_dir) as entries:
                for entry in entries:
                    if entry.is_file() and entry.name.endswith(".png") and entry.stat().st_mtime < cutoff:
                        os.remove(entry.path)
                        removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
