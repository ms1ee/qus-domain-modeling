"""Statistical chart generation (matplotlib, saved as PNG in data/charts)."""

import os
from datetime import datetime

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_system_event


class ChartGenerator:
    def __init__(self):
        self._pyplot = None
        self._checked = False

    def _get_pyplot(self):
        if not self._checked:
            self._checked = True
            try:
                import matplotlib
                matplotlib.use("Agg")
                import matplotlib.pyplot as plt
                self._pyplot = plt
            except ImportError as exc:
                log_error("chart", f"matplotlib unavailable: {exc}")
        return self._pyplot

    def _output_path(self, name):
        os.makedirs(FILE_PATHS["charts_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(FILE_PATHS["charts_dir"], f"{name}_{stamp}.png")

    def _save(self, plt, fig, name):
        path = self._output_path(name)
        try:
            fig.savefig(path, dpi=100, bbox_inches="tight", format="png")
            return path
        except OSError as exc:
            log_error("chart_save", str(exc))
            return None
        finally:
            plt.close(fig)

    def _run(self, func, *args):
        plt = self._get_pyplot()
        if plt is None:
            return None
        try:
            return func(plt, *args)
        except (DatabaseError, RuntimeError, ValueError, OSError) as exc:
            log_error("chart", f"{type(exc).__name__}: {exc}")
            return None

    # ----- chart drawing ---------------------------------------------------
    def _draw_circulation(self, plt, top_n):
        rows = db_manager.execute_query(
            "SELECT COALESCE(b.BookName, x.BookId) AS BookName, x.Times "
            "FROM (SELECT BookId, COUNT(*) AS Times FROM ("
            "  SELECT BookId FROM borrow_history "
            "  UNION ALL SELECT BookId FROM user_book WHERE BorrowState = 1"
            ") h GROUP BY BookId) x "
            "LEFT JOIN book b ON b.BookId = x.BookId "
            "ORDER BY x.Times DESC LIMIT ?",
            (top_n,),
        )
        if not rows:
            return None
        names = [str(r["BookName"])[:18] for r in rows]
        values = [int(r["Times"]) for r in rows]
        fig, ax = plt.subplots(figsize=(9, 5))
        ax.bar(range(len(names)), values, color="steelblue")
        ax.set_xticks(range(len(names)))
        ax.set_xticklabels(names, rotation=45, ha="right")
        ax.set_title("Circulation frequency (top books)")
        ax.set_ylabel("Times borrowed")
        return self._save(plt, fig, "circulation_bar")

    def _draw_category_pie(self, plt):
        rows = db_manager.execute_query("SELECT Category, NumStorage FROM book")
        totals = {}
        for row in rows:
            key = (row["Category"] or "").strip() or "Uncategorized"
            totals[key] = totals.get(key, 0) + int(row["NumStorage"] or 0)
        totals = {k: v for k, v in totals.items() if v > 0}
        if not totals:
            return None
        fig, ax = plt.subplots(figsize=(7, 7))
        ax.pie(list(totals.values()), labels=list(totals.keys()), autopct="%1.1f%%", startangle=90)
        ax.set_title("Stock distribution by category")
        ax.axis("equal")
        return self._save(plt, fig, "category_pie")

    def _draw_stock_status(self, plt, top_n):
        rows = db_manager.execute_query(
            "SELECT BookName, NumCanBorrow, NumStorage FROM book "
            "ORDER BY NumStorage DESC, BookName LIMIT ?",
            (top_n,),
        )
        if not rows:
            return None
        names = [str(r["BookName"])[:18] for r in rows]
        available = [int(r["NumCanBorrow"] or 0) for r in rows]
        on_loan = [int(r["NumStorage"] or 0) - int(r["NumCanBorrow"] or 0) for r in rows]
        fig, ax = plt.subplots(figsize=(9, 5))
        positions = range(len(names))
        ax.bar(positions, available, label="Available", color="seagreen")
        ax.bar(positions, on_loan, bottom=available, label="On loan", color="darkorange")
        ax.set_xticks(list(positions))
        ax.set_xticklabels(names, rotation=45, ha="right")
        ax.set_title("Stock status by book")
        ax.set_ylabel("Copies")
        ax.legend()
        return self._save(plt, fig, "stock_status_bar")

    # ----- public API ------------------------------------------------------
    def circulation_bar_chart(self, top_n=10):
        """Bar chart of the most frequently borrowed books. Returns PNG path or None."""
        return self._run(self._draw_circulation, top_n)

    def category_pie_chart(self):
        """Pie chart of stock distribution by category. Returns PNG path or None."""
        return self._run(self._draw_category_pie)

    def stock_status_bar_chart(self, top_n=10):
        """Stacked bar chart of available vs on-loan copies. Returns PNG path or None."""
        return self._run(self._draw_stock_status, top_n)

    def generate_all(self):
        """Generate every chart that has data. Returns a list of PNG paths."""
        paths = [
            self.circulation_bar_chart(),
            self.category_pie_chart(),
            self.stock_status_bar_chart(),
        ]
        created = [p for p in paths if p]
        log_system_event("CHARTS", f"generated {len(created)} chart(s)")
        return created

    def cleanup_old_charts(self, max_age_days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than max_age_days. Returns count removed, or False on error."""
        try:
            cutoff = datetime.now().timestamp() - max_age_days * 86400
            removed = 0
            directory = FILE_PATHS["charts_dir"]
            if not os.path.isdir(directory):
                return 0
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            return removed
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
            return False


chart_generator = ChartGenerator()
