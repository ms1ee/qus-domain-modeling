"""Statistical chart generation with matplotlib (saved as PNG files)."""
import datetime
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def __init__(self, charts_dir=None):
        self.charts_dir = charts_dir or FILE_PATHS["charts_dir"]

    def _new_path(self, name):
        os.makedirs(self.charts_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.charts_dir, f"{name}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, name="bar_chart",
                           x_label="", y_label=""):
        """Save a bar chart as PNG. Returns the file path or None on failure."""
        if not labels:
            log_error("chart generation", f"no data for chart '{title}'")
            return None
        try:
            path = self._new_path(name)
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.6), 5))
            ax.bar([str(lbl) for lbl in labels], list(values))
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=100)
            plt.close(fig)
            log_operation("chart generated", None, path)
            return path
        except Exception as exc:
            plt.close("all")
            log_error("chart generation", str(exc))
            return None

    def generate_pie_chart(self, labels, values, title, name="pie_chart"):
        """Save a pie chart as PNG. Returns the file path or None on failure."""
        if not labels or sum(values) <= 0:
            log_error("chart generation", f"no data for chart '{title}'")
            return None
        try:
            path = self._new_path(name)
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(list(values), labels=[str(lbl) for lbl in labels],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=100)
            plt.close(fig)
            log_operation("chart generated", None, path)
            return path
        except Exception as exc:
            plt.close("all")
            log_error("chart generation", str(exc))
            return None

    def generate_circulation_chart(self, frequency_rows, top_n=10):
        """Bar chart of the most frequently borrowed books (query result rows)."""
        rows = list(frequency_rows)[:top_n]
        labels = [(r.get("BookName") or r.get("BookId") or "?")[:20] for r in rows]
        values = [r.get("times", 0) for r in rows]
        return self.generate_bar_chart(labels, values, "Top circulation frequency",
                                       name="circulation_bar", x_label="Book",
                                       y_label="Times borrowed")

    def generate_inventory_pie_chart(self, available, on_loan):
        """Pie chart of available copies versus copies on loan."""
        return self.generate_pie_chart(["Available", "On loan"],
                                       [available, on_loan],
                                       "Inventory status", name="inventory_pie")

    def clear_old_charts(self, keep_days=CHART_RETENTION_DAYS):
        """Remove PNG charts older than keep_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - keep_days * 86400
        try:
            if not os.path.isdir(self.charts_dir):
                return 0
            for fname in os.listdir(self.charts_dir):
                full = os.path.join(self.charts_dir, fname)
                if fname.endswith(".png") and os.path.getmtime(full) < cutoff:
                    os.remove(full)
                    removed += 1
        except OSError as exc:
            log_error("chart cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
