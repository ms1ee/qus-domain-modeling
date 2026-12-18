"""Statistical chart generation with matplotlib. Charts are saved as PNG in data/charts."""
import os
from datetime import datetime

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # matplotlib is optional at runtime; charts are then skipped
    plt = None

from config.settings import FILE_PATHS  # noqa: E402
from services.borrow_service import borrow_service  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


def _short(text, limit=18):
    text = "" if text is None else str(text)
    return text if len(text) <= limit else text[: limit - 3] + "..."


class ChartGenerator:
    """Builds basic statistical charts from database query results."""

    def _ready(self):
        if plt is None:
            print("matplotlib is not installed; charts cannot be generated.")
            return False
        return True

    def _output_path(self, name):
        directory = FILE_PATHS["charts_dir"]
        os.makedirs(directory, exist_ok=True)
        return os.path.join(directory, f"{name}_{datetime.now():%Y%m%d_%H%M%S_%f}.png")

    def _save(self, fig, name):
        try:
            path = self._output_path(name)
            fig.savefig(path, dpi=100, bbox_inches="tight")
            log_operation("CHART", "system", f"Chart saved: {path}")
            return path
        except (OSError, ValueError) as exc:
            log_error("chart", str(exc))
            return None
        finally:
            plt.close(fig)

    def generate_stock_bar_chart(self, limit=10):
        """Bar chart comparing total stock and available copies for the largest-stock books."""
        if not self._ready():
            return None
        rows = db_manager.execute_query(
            "SELECT BookName, NumStorage, NumCanBorrow FROM book ORDER BY NumStorage DESC, BookName LIMIT ?",
            (limit,),
        )
        if not rows:
            return None
        labels = [_short(r["BookName"]) for r in rows]
        positions = list(range(len(rows)))
        width = 0.4
        fig, ax = plt.subplots(figsize=(10, 6))
        ax.bar([p - width / 2 for p in positions], [r["NumStorage"] for r in rows], width, label="Total stock")
        ax.bar([p + width / 2 for p in positions], [r["NumCanBorrow"] for r in rows], width, label="Available")
        ax.set_xticks(positions)
        ax.set_xticklabels(labels, rotation=45, ha="right")
        ax.set_title("Book Stock vs Available Copies")
        ax.set_ylabel("Copies")
        ax.legend()
        return self._save(fig, "stock_bar")

    def generate_circulation_pie_chart(self):
        """Pie chart of current loans, reservations and returned records."""
        if not self._ready():
            return None
        borrowed = self._count("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1")
        reserved = self._count("SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0")
        returned = self._count(
            "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 0 AND BookingState = 0 AND ReturnTime IS NOT NULL"
        )
        pairs = [(label, value) for label, value in
                 (("On loan", borrowed), ("Reserved", reserved), ("Returned", returned)) if value > 0]
        if not pairs:
            return None
        fig, ax = plt.subplots(figsize=(7, 7))
        ax.pie([v for _, v in pairs], labels=[l for l, _ in pairs], autopct="%1.1f%%", startangle=90)
        ax.axis("equal")
        ax.set_title("Circulation Status Distribution")
        return self._save(fig, "circulation_pie")

    def generate_frequency_bar_chart(self, limit=10):
        """Bar chart of the most frequently circulated books."""
        if not self._ready():
            return None
        rows = borrow_service.get_circulation_frequency()[:limit]
        rows = [r for r in rows if r["times"] > 0]
        if not rows:
            return None
        fig, ax = plt.subplots(figsize=(10, 6))
        ax.bar([_short(r["BookName"]) for r in rows], [r["times"] for r in rows], color="steelblue")
        ax.set_title("Most Circulated Books")
        ax.set_ylabel("Circulation count")
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
        return self._save(fig, "circulation_frequency")

    def generate_all_charts(self):
        """Generate every supported chart and return the list of saved PNG paths."""
        results = [
            self.generate_stock_bar_chart(),
            self.generate_circulation_pie_chart(),
            self.generate_frequency_bar_chart(),
        ]
        return [path for path in results if path]

    def cleanup_old_charts(self, keep=20):
        """Delete the oldest PNG charts, keeping the newest `keep` files. Returns deleted count."""
        directory = FILE_PATHS["charts_dir"]
        try:
            files = [os.path.join(directory, name) for name in os.listdir(directory) if name.lower().endswith(".png")]
            files.sort(key=os.path.getmtime, reverse=True)
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
            return 0
        removed = 0
        for path in files[keep:]:
            try:
                os.remove(path)
                removed += 1
            except OSError as exc:
                log_error("chart_cleanup", str(exc))
        return removed

    @staticmethod
    def _count(sql):
        rows = db_manager.execute_query(sql)
        return int(rows[0]["cnt"]) if rows else 0


chart_generator = ChartGenerator()
