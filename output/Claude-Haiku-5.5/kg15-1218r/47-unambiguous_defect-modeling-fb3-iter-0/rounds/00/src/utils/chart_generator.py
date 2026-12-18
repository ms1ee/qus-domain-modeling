"""Statistical chart generation with matplotlib. Charts are saved as PNG in data/charts."""

import os
import time
from datetime import datetime

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.logger import log_error, log_operation


class ChartGenerator:
    def __init__(self):
        self.output_dir = FILE_PATHS["charts_dir"]

    def _load_pyplot(self):
        try:
            import matplotlib

            matplotlib.use("Agg")
            import matplotlib.pyplot as plt

            return plt
        except ImportError as exc:
            log_error("chart", f"matplotlib unavailable: {exc}")
            print("matplotlib is not installed, so charts cannot be generated.")
            return None

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def _render(self, name, builder):
        plt = self._load_pyplot()
        if plt is None:
            return None
        fig = None
        try:
            fig = builder(plt)
            if fig is None:
                return None
            path = self._output_path(name)
            fig.savefig(path, format="png", bbox_inches="tight")
            log_operation("CHART", "system", f"saved {path}")
            return path
        except Exception as exc:  # Chart problems must not crash the menu.
            log_error("chart", f"{name}: {exc}")
            print("The chart could not be generated. See the system log for details.")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_circulation_bar(self, rows, top_n=10):
        """rows: list of dicts with keys 'title' and 'count', sorted by count descending."""

        def build(plt):
            data = list(rows)[:top_n]
            if not data:
                print("There is no circulation data to chart.")
                return None
            labels = [str(r["title"])[:18] for r in data]
            values = [int(r["count"]) for r in data]
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title("Circulation Frequency (Top Books)")
            ax.set_xlabel("Book")
            ax.set_ylabel("Times borrowed")
            ax.tick_params(axis="x", rotation=45)
            for label in ax.get_xticklabels():
                label.set_ha("right")
            return fig

        return self._render("circulation_bar", build)

    def generate_category_pie(self, rows):
        """rows: list of dicts with keys 'category' and 'count'."""

        def build(plt):
            data = list(rows)
            if not data:
                print("There is no category data to chart.")
                return None
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(
                [int(r["count"]) for r in data],
                labels=[str(r["category"]) for r in data],
                autopct="%1.1f%%",
                startangle=90,
            )
            ax.set_title("Book Distribution by Category")
            ax.axis("equal")
            return fig

        return self._render("category_pie", build)

    def generate_status_pie(self, status):
        """status: dict with keys 'on_loan' and 'on_shelf'."""

        def build(plt):
            on_loan = int(status.get("on_loan", 0))
            on_shelf = int(status.get("on_shelf", 0))
            if on_loan + on_shelf == 0:
                print("There are no copies to chart.")
                return None
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(
                [on_loan, on_shelf],
                labels=["On loan", "On shelf"],
                autopct="%1.1f%%",
                colors=["#e67e22", "#2ecc71"],
                startangle=90,
            )
            ax.set_title("Copies: On Loan vs On Shelf")
            ax.axis("equal")
            return fig

        return self._render("loan_status_pie", build)

    def cleanup_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete chart PNG files older than the retention period. Returns the number removed."""
        if not os.path.isdir(self.output_dir):
            return 0
        cutoff = time.time() - days * 86400
        removed = 0
        for name in os.listdir(self.output_dir):
            if not name.lower().endswith(".png"):
                continue
            path = os.path.join(self.output_dir, name)
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("chart_cleanup", f"{path}: {exc}")
        return removed


chart_generator = ChartGenerator()
