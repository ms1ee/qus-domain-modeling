"""Statistical chart generation with matplotlib. Charts are saved as PNG files in data/charts."""

import os
import time
from datetime import datetime
from typing import Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Builds charts from database query results."""

    def _output_path(self, name: str) -> str:
        charts_dir = FILE_PATHS["charts"]
        os.makedirs(charts_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(charts_dir, f"{name}_{stamp}.png")

    def _save(self, fig, name: str) -> Optional[str]:
        try:
            path = self._output_path(name)
            fig.savefig(path, format="png", dpi=100)
            log_operation("CHART", "system", f"Generated chart {path}")
            return path
        except (OSError, ValueError) as exc:
            log_error("CHART", str(exc))
            return None
        finally:
            plt.close(fig)

    def generate_circulation_bar_chart(self, top_n: int = 10) -> Optional[str]:
        """Bar chart of the most frequently borrowed books. Returns the PNG path or None."""
        try:
            rows = db_manager.execute_query(
                """SELECT b.BookName AS name, COUNT(h.Id) AS times
                   FROM book b
                   LEFT JOIN borrow_history h ON b.BookId = h.BookId AND h.Action = 'BORROW'
                   GROUP BY b.BookId, b.BookName
                   ORDER BY times DESC, b.BookName
                   LIMIT ?""",
                (top_n,),
            )
            if not rows:
                return None
            names = [str(row["name"])[:20] for row in rows]
            values = [int(row["times"]) for row in rows]
            fig, ax = plt.subplots(figsize=(10, 6))
            bars = ax.bar(range(len(names)), values, color="steelblue")
            ax.set_xticks(range(len(names)))
            ax.set_xticklabels(names, rotation=45, ha="right")
            ax.set_title("Circulation Frequency (Top Books)")
            ax.set_ylabel("Number of borrows")
            for bar, value in zip(bars, values):
                ax.annotate(str(value), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                            ha="center", va="bottom")
            fig.tight_layout()
            return self._save(fig, "circulation_bar")
        except Exception as exc:
            log_error("CHART_BAR", str(exc))
            return None

    def generate_book_status_pie_chart(self) -> Optional[str]:
        """Pie chart of copies available versus copies on loan. Returns the PNG path or None."""
        try:
            rows = db_manager.execute_query(
                """SELECT COALESCE(SUM(NumCanBorrow), 0) AS available,
                          COALESCE(SUM(NumStorage - NumCanBorrow), 0) AS on_loan
                   FROM book"""
            )
            if not rows:
                return None
            available = int(rows[0]["available"])
            on_loan = int(rows[0]["on_loan"])
            if available + on_loan == 0:
                return None
            fig, ax = plt.subplots(figsize=(6, 6))
            ax.pie(
                [available, on_loan],
                labels=["Available", "On loan"],
                autopct="%1.1f%%",
                colors=["#6abf69", "#ef8354"],
                startangle=90,
            )
            ax.set_title("Copies Available vs On Loan")
            return self._save(fig, "status_pie")
        except Exception as exc:
            log_error("CHART_PIE", str(exc))
            return None

    def cleanup_old_charts(self, days: int = 30) -> int:
        """Delete PNG charts older than the given number of days. Returns the number removed."""
        cutoff = time.time() - days * 86400
        removed = 0
        charts_dir = FILE_PATHS["charts"]
        try:
            for name in os.listdir(charts_dir):
                if not name.lower().endswith(".png"):
                    continue
                path = os.path.join(charts_dir, name)
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
