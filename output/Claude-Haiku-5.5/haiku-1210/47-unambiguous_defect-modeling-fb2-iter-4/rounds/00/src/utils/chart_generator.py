"""Statistical chart generation with matplotlib (saved as PNG)."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # pragma: no cover
    plt = None


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _available(self):
        if plt is None:
            log_error("CHART", "matplotlib is not installed")
            print("matplotlib is not installed; charts cannot be generated.")
            return False
        return True

    def _save(self, fig, name):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.output_dir, f"{name}_{stamp}.png")
            fig.savefig(path, dpi=100, bbox_inches="tight")
            log_operation("CHART", "system", f"saved {path}")
            return path
        except (OSError, ValueError) as exc:
            log_error("CHART_SAVE", str(exc))
            print(f"Could not save chart: {exc}")
            return None
        finally:
            plt.close(fig)

    def generate_circulation_bar_chart(self, top_n=10):
        """Horizontal bar chart of the most frequently circulated books."""
        if not self._available():
            return None
        rows = db_manager.execute_query(
            """SELECT b.BookName AS title, COUNT(ub.StudentId) AS times
               FROM book b LEFT JOIN user_book ub
                    ON ub.BookId = b.BookId AND ub.BookingState = 0
               GROUP BY b.BookId, b.BookName
               ORDER BY times DESC, b.BookName LIMIT ?""", (int(top_n),))
        if not rows:
            print("No circulation data available for a chart.")
            return None
        labels = [str(r["title"])[:20] for r in rows][::-1]
        values = [r["times"] for r in rows][::-1]
        fig, ax = plt.subplots(figsize=(10, 6))
        ax.barh(labels, values, color="steelblue")
        ax.set_title("Circulation frequency (top books)")
        ax.set_xlabel("Number of loans")
        return self._save(fig, "circulation_bar")

    def generate_category_pie_chart(self):
        """Pie chart of stock distribution by category."""
        if not self._available():
            return None
        rows = db_manager.execute_query(
            """SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category,
                      SUM(NumStorage) AS total
               FROM book GROUP BY 1 ORDER BY total DESC""")
        rows = [r for r in rows if r["total"]]
        if not rows:
            print("No stock data available for a pie chart.")
            return None
        fig, ax = plt.subplots(figsize=(8, 8))
        ax.pie([r["total"] for r in rows], labels=[r["category"] for r in rows],
               autopct="%1.1f%%", startangle=90)
        ax.set_title("Stock distribution by category")
        return self._save(fig, "category_pie")

    def generate_stock_bar_chart(self):
        """Grouped bar chart of total stock versus available copies per book."""
        if not self._available():
            return None
        rows = db_manager.execute_query(
            """SELECT BookName, NumStorage, NumCanBorrow FROM book
               ORDER BY NumStorage DESC, BookName LIMIT 15""")
        if not rows:
            print("No books available for a stock chart.")
            return None
        labels = [str(r["BookName"])[:15] for r in rows]
        xs = list(range(len(rows)))
        fig, ax = plt.subplots(figsize=(12, 6))
        ax.bar([x - 0.2 for x in xs], [r["NumStorage"] for r in rows], width=0.4,
               label="Stock", color="seagreen")
        ax.bar([x + 0.2 for x in xs], [r["NumCanBorrow"] for r in rows], width=0.4,
               label="Available", color="orange")
        ax.set_xticks(xs)
        ax.set_xticklabels(labels, rotation=45, ha="right")
        ax.set_title("Stock versus available copies")
        ax.legend()
        return self._save(fig, "stock_bar")

    def cleanup_old_charts(self, days=7):
        """Delete PNG charts older than the given number of days. Returns count removed."""
        removed = 0
        try:
            if not os.path.isdir(self.output_dir):
                return 0
            cutoff = datetime.now().timestamp() - days * 86400
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
