"""Matplotlib chart generation for circulation statistics. Charts are saved as PNG in data/charts."""
import os
import time
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # pragma: no cover - matplotlib is a declared dependency
    plt = None


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _new_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def bar_chart(self, labels, values, title, prefix="bar_chart", xlabel="", ylabel=""):
        """Save a bar chart and return its path (None on failure)."""
        if plt is None or not labels:
            return None
        try:
            path = self._new_path(prefix)
            fig, ax = plt.subplots(figsize=(10, 6))
            try:
                bars = ax.bar([str(label) for label in labels], values, color="steelblue")
                ax.set_title(title)
                ax.set_xlabel(xlabel)
                ax.set_ylabel(ylabel)
                ax.tick_params(axis="x", labelrotation=45)
                for bar, value in zip(bars, values):
                    ax.annotate(str(value), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                                ha="center", va="bottom", fontsize=8)
                fig.tight_layout()
                fig.savefig(path, format="png", dpi=100)
            finally:
                plt.close(fig)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", str(exc))
            return None

    def pie_chart(self, labels, values, title, prefix="pie_chart"):
        """Save a pie chart and return its path (None on failure or when all values are zero)."""
        if plt is None or not labels or sum(values) <= 0:
            return None
        try:
            path = self._new_path(prefix)
            fig, ax = plt.subplots(figsize=(7, 7))
            try:
                ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
                ax.set_title(title)
                ax.axis("equal")
                fig.tight_layout()
                fig.savefig(path, format="png", dpi=100)
            finally:
                plt.close(fig)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", str(exc))
            return None

    def generate_statistics_charts(self, frequency_rows, status_counts):
        """Create the circulation bar chart and the availability pie chart. Returns saved paths."""
        paths = []
        top = list(frequency_rows or [])[:10]
        if top:
            path = self.bar_chart(
                [str(row["BookName"])[:25] for row in top],
                [row["Frequency"] for row in top],
                "Top 10 Books by Circulation Frequency",
                prefix="circulation_frequency",
                xlabel="Book",
                ylabel="Times circulated",
            )
            if path:
                paths.append(path)
        if status_counts and sum(status_counts.values()) > 0:
            path = self.pie_chart(
                list(status_counts.keys()),
                list(status_counts.values()),
                "Copies: Available vs On Loan",
                prefix="availability_pie",
            )
            if path:
                paths.append(path)
        return paths

    def clean_old_charts(self, max_age_days=7):
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        cutoff = time.time() - max_age_days * 86400
        removed = 0
        try:
            for name in os.listdir(self.output_dir):
                full = os.path.join(self.output_dir, name)
                if name.endswith(".png") and os.path.getmtime(full) < cutoff:
                    os.remove(full)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
