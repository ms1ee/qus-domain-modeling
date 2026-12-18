"""Statistical chart generation with matplotlib (PNG files in data/charts)."""
import glob
import os
import time
from datetime import datetime

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.logger import log_error, log_system_event


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    @staticmethod
    def _pyplot():
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        return os.path.join(self.output_dir, f"{name}_{datetime.now():%Y%m%d_%H%M%S_%f}.png")

    @staticmethod
    def _shorten(text, length=18):
        text = str(text or "")
        return text if len(text) <= length else text[:length - 2] + ".."

    def _save(self, fig, plt, name):
        try:
            path = self._output_path(name)
            fig.savefig(path, format="png", dpi=100)
            log_system_event("CHART", f"saved {path}")
            return path
        except Exception as exc:
            log_error("chart_save", str(exc))
            return None
        finally:
            plt.close(fig)

    def generate_circulation_bar_chart(self, records, top_n=10):
        """records: dicts with 'BookName' and 'times'. Returns PNG path or None."""
        data = [r for r in records if r.get("times", 0) > 0][:top_n]
        if not data:
            log_error("chart", "no circulation data for bar chart")
            return None
        try:
            plt = self._pyplot()
        except ImportError as exc:
            log_error("chart", f"matplotlib unavailable: {exc}")
            return None
        try:
            labels = [self._shorten(r["BookName"]) for r in data]
            values = [r["times"] for r in data]
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(f"Circulation Frequency (Top {len(data)})")
            ax.set_xlabel("Book")
            ax.set_ylabel("Times circulated")
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            return self._save(fig, plt, "circulation_bar")
        except Exception as exc:
            log_error("chart_bar", str(exc))
            plt.close("all")
            return None

    def generate_stock_pie_chart(self, available, on_loan):
        """Pie chart of available copies versus copies on loan. Returns PNG path or None."""
        if available + on_loan <= 0:
            log_error("chart", "no stock data for pie chart")
            return None
        try:
            plt = self._pyplot()
        except ImportError as exc:
            log_error("chart", f"matplotlib unavailable: {exc}")
            return None
        try:
            fig, ax = plt.subplots(figsize=(6, 6))
            ax.pie([available, on_loan], labels=["Available", "On loan"],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title("Inventory Status")
            return self._save(fig, plt, "stock_pie")
        except Exception as exc:
            log_error("chart_pie", str(exc))
            plt.close("all")
            return None

    def generate_category_pie_chart(self, records):
        """records: dicts with 'category' and 'c'. Returns PNG path or None."""
        data = [r for r in records if r.get("c", 0) > 0]
        if not data:
            log_error("chart", "no category data for pie chart")
            return None
        try:
            plt = self._pyplot()
        except ImportError as exc:
            log_error("chart", f"matplotlib unavailable: {exc}")
            return None
        try:
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie([r["c"] for r in data], labels=[self._shorten(r["category"], 12) for r in data],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title("Book Distribution by Category")
            return self._save(fig, plt, "category_pie")
        except Exception as exc:
            log_error("chart_category", str(exc))
            plt.close("all")
            return None

    def clean_old_charts(self, max_age_days=CHART_RETENTION_DAYS):
        """Delete chart files older than max_age_days. Returns number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            for path in glob.glob(os.path.join(self.output_dir, "*.png")):
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("clean_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
