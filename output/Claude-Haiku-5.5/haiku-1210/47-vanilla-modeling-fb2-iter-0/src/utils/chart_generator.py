"""Statistical chart generation with matplotlib. Charts are saved as PNG files."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class ChartGenerator:
    def __init__(self):
        self.output_dir = FILE_PATHS["charts_dir"]

    @staticmethod
    def _load_pyplot():
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            return plt
        except Exception as exc:
            log_error("chart", f"matplotlib unavailable: {exc}")
            return None

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, filename, xlabel="", ylabel=""):
        """Bar chart. Returns the saved PNG path, or None on failure."""
        if not labels or len(labels) != len(values):
            return None
        plt = self._load_pyplot()
        if plt is None:
            return None
        figure = None
        try:
            figure, axis = plt.subplots(figsize=(10, 6))
            axis.bar([str(label) for label in labels], values, color="steelblue")
            axis.set_title(title)
            axis.set_xlabel(xlabel)
            axis.set_ylabel(ylabel)
            for tick in axis.get_xticklabels():
                tick.set_rotation(45)
                tick.set_horizontalalignment("right")
            figure.tight_layout()
            path = self._output_path(filename)
            figure.savefig(path, dpi=100)
            log_system_event("CHART", f"saved {path}")
            return path
        except Exception as exc:
            log_error("chart_bar", str(exc))
            return None
        finally:
            if figure is not None:
                plt.close(figure)

    def generate_pie_chart(self, labels, values, title, filename):
        """Pie chart (zero-valued slices are omitted). Returns the PNG path or None."""
        pairs = [(label, value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            return None
        plt = self._load_pyplot()
        if plt is None:
            return None
        figure = None
        try:
            figure, axis = plt.subplots(figsize=(8, 8))
            axis.pie([value for _, value in pairs], labels=[str(label) for label, _ in pairs],
                     autopct="%1.1f%%", startangle=90)
            axis.axis("equal")
            axis.set_title(title)
            path = self._output_path(filename)
            figure.savefig(path, dpi=100)
            log_system_event("CHART", f"saved {path}")
            return path
        except Exception as exc:
            log_error("chart_pie", str(exc))
            return None
        finally:
            if figure is not None:
                plt.close(figure)

    def generate_circulation_frequency_chart(self, top_n=10):
        rows = db_manager.execute_query(
            "SELECT b.BookName AS BookName, COUNT(ub.BookId) AS Frequency FROM book b "
            "LEFT JOIN user_book ub ON b.BookId = ub.BookId "
            "AND (ub.ReturnTime IS NOT NULL OR ub.BorrowState = 1) "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName LIMIT ?",
            (int(top_n),))
        rows = [r for r in rows if r["Frequency"] > 0]
        return self.generate_bar_chart(
            [str(r["BookName"])[:20] for r in rows], [r["Frequency"] for r in rows],
            "Top circulated books", "circulation_frequency",
            xlabel="Book", ylabel="Circulation count")

    def generate_category_stock_chart(self):
        rows = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, "
            "SUM(NumStorage) AS Total FROM book GROUP BY Category ORDER BY Total DESC")
        return self.generate_bar_chart(
            [r["Category"] for r in rows], [int(r["Total"] or 0) for r in rows],
            "Stock quantity by category", "stock_by_category",
            xlabel="Category", ylabel="Copies")

    def generate_loan_status_chart(self):
        on_loan = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")
        reserved = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0")
        available = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book")
        labels = ["On loan", "Reserved", "Available"]
        values = [
            int(on_loan[0]["c"]) if on_loan else 0,
            int(reserved[0]["c"]) if reserved else 0,
            int(available[0]["c"]) if available else 0,
        ]
        return self.generate_pie_chart(labels, values, "Copy status overview", "loan_status")

    def generate_all_statistics_charts(self):
        """Generate every statistics chart. Returns a list of saved PNG paths."""
        paths = [
            self.generate_circulation_frequency_chart(),
            self.generate_category_stock_chart(),
            self.generate_loan_status_chart(),
        ]
        return [p for p in paths if p]


chart_generator = ChartGenerator()
