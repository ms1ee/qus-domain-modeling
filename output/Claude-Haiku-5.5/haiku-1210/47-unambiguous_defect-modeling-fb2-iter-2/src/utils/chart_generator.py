"""Statistical chart generation with matplotlib. Charts are saved as PNG in data/charts."""
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS, ensure_directories  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Builds charts from database query results and saves them as PNG files."""

    def __init__(self):
        self.chart_dir = FILE_PATHS["chart_dir"]

    def _build_path(self, name):
        ensure_directories()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.chart_dir, f"{name}_{stamp}.png")

    def _scalar(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        return int(rows[0]["value"] or 0)

    def _render(self, name, builder):
        fig = None
        try:
            fig = builder()
            if fig is None:
                return None
            fig.tight_layout()
            path = self._build_path(name)
            fig.savefig(path, format="png", dpi=100)
            log_operation("CHART", "system", f"saved chart {path}")
            return path
        except Exception as exc:
            log_error(f"chart_{name}", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def _build_circulation_bar(self, top_n=10):
        rows = db_manager.execute_query(
            """
            SELECT b.BookName AS name,
                   COUNT(CASE WHEN u.BorrowState = 1 OR u.ReturnTime IS NOT NULL THEN 1 END) AS value
            FROM book b
            LEFT JOIN user_book u ON u.BookId = b.BookId
            GROUP BY b.BookId, b.BookName
            ORDER BY value DESC, b.BookName
            LIMIT ?
            """,
            (top_n,),
        )
        if not rows:
            return None
        names = [str(r["name"])[:20] for r in rows]
        values = [int(r["value"]) for r in rows]
        fig, ax = plt.subplots(figsize=(10, 6))
        ax.bar(names, values, color="steelblue")
        ax.set_title("Top Books by Circulation Frequency")
        ax.set_xlabel("Book")
        ax.set_ylabel("Circulation count")
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
        return fig

    def _build_category_pie(self):
        rows = db_manager.execute_query(
            """
            SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS name, COUNT(*) AS value
            FROM book
            GROUP BY name
            ORDER BY value DESC
            """
        )
        if not rows:
            return None
        labels = [str(r["name"]) for r in rows]
        values = [int(r["value"]) for r in rows]
        fig, ax = plt.subplots(figsize=(8, 8))
        ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
        ax.set_title("Book Distribution by Category")
        ax.axis("equal")
        return fig

    def _build_loan_status_pie(self):
        on_shelf = self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS value FROM book")
        on_loan = self._scalar("SELECT COUNT(*) AS value FROM user_book WHERE BorrowState = 1")
        if on_shelf + on_loan == 0:
            return None
        fig, ax = plt.subplots(figsize=(7, 7))
        ax.pie(
            [on_shelf, on_loan],
            labels=["Available copies", "On loan"],
            autopct="%1.1f%%",
            colors=["#6cbf6c", "#e07b53"],
            startangle=90,
        )
        ax.set_title("Copy Circulation Status")
        ax.axis("equal")
        return fig

    def generate_circulation_bar_chart(self, top_n=10):
        """Bar chart of the most frequently circulated books. Returns PNG path or None."""
        return self._render("circulation_bar", lambda: self._build_circulation_bar(top_n))

    def generate_category_pie_chart(self):
        """Pie chart of book distribution by category. Returns PNG path or None."""
        return self._render("category_pie", self._build_category_pie)

    def generate_loan_status_pie_chart(self):
        """Pie chart of available versus on-loan copies. Returns PNG path or None."""
        return self._render("loan_status_pie", self._build_loan_status_pie)

    def generate_all(self):
        """Generate all supported charts and return the list of saved PNG paths."""
        paths = []
        for generator in (
            self.generate_circulation_bar_chart,
            self.generate_category_pie_chart,
            self.generate_loan_status_pie_chart,
        ):
            path = generator()
            if path:
                paths.append(path)
        return paths

    def clean_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete chart files older than the retention period. Returns number removed."""
        cutoff = time.time() - days * 86400
        removed = 0
        try:
            names = os.listdir(self.chart_dir)
        except OSError as exc:
            log_error("clean_old_charts", str(exc))
            return 0
        for name in names:
            if not name.lower().endswith(".png"):
                continue
            path = os.path.join(self.chart_dir, name)
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("clean_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
