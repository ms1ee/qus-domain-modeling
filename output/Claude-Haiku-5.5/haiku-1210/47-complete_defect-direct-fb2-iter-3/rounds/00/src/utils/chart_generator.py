"""Statistical chart generation (matplotlib, saved as PNG in data/charts)."""
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_DIR  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = str(output_dir or CHART_DIR)

    def _new_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def generate_circulation_bar_chart(self, top_n=10):
        """Bar chart of the most frequently circulated books. Returns PNG path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookName AS name, COUNT(ub.rowid) AS cnt FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY cnt DESC, b.BookName LIMIT ?",
                (int(top_n),),
            )
            if not rows:
                return None
            names = [str(r["name"])[:20] for r in rows]
            counts = [r["cnt"] for r in rows]
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(names, counts, color="steelblue")
            ax.set_title("Circulation Frequency (Top Books)")
            ax.set_xlabel("Book")
            ax.set_ylabel("Circulation count")
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            path = self._new_path("circulation_bar")
            fig.savefig(path, format="png")
            plt.close(fig)
            log_operation("chart_generate", "system", f"bar chart saved to {path}")
            return path
        except Exception as exc:  # noqa: BLE001
            plt.close("all")
            log_error("chart_bar", str(exc))
            return None

    def generate_category_pie_chart(self):
        """Pie chart of stock distribution by category. Returns PNG path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, "
                "SUM(NumStorage) AS total FROM book GROUP BY category ORDER BY total DESC"
            )
            rows = [r for r in rows if r["total"] and r["total"] > 0]
            if not rows:
                return None
            labels = [str(r["category"]) for r in rows]
            sizes = [r["total"] for r in rows]
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(sizes, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title("Book Stock by Category")
            path = self._new_path("category_pie")
            fig.savefig(path, format="png")
            plt.close(fig)
            log_operation("chart_generate", "system", f"pie chart saved to {path}")
            return path
        except Exception as exc:  # noqa: BLE001
            plt.close("all")
            log_error("chart_pie", str(exc))
            return None

    def cleanup_old_charts(self, max_age_days=30):
        """Delete PNG charts older than max_age_days. Returns number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
