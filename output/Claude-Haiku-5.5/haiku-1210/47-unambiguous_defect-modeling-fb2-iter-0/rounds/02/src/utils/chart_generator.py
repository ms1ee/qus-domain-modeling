"""Statistical chart generation with matplotlib (saved as PNG files)."""
import glob
import os
import time
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHARTS_DIR, CHART_RETENTION_DAYS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from query results."""

    def __init__(self, output_dir=None):
        self.output_dir = Path(output_dir or CHARTS_DIR)

    def _output_path(self, name: str) -> Path:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return self.output_dir / f"{name}_{stamp}.png"

    def bar_chart(self, labels, values, title, name="bar_chart", xlabel="", ylabel=""):
        """Create a bar chart and return the PNG path, or None on failure."""
        if not labels:
            return None
        try:
            self.output_dir.mkdir(parents=True, exist_ok=True)
            fig, ax = plt.subplots(figsize=(10, 6))
            positions = list(range(len(labels)))
            ax.bar(positions, values, color="steelblue")
            ax.set_xticks(positions)
            ax.set_xticklabels([str(label)[:20] for label in labels], rotation=45, ha="right")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png", dpi=100)
            log_operation("CHART", "system", f"bar chart saved to {path}")
            return str(path)
        except Exception as exc:  # charts must never crash the program
            log_error("chart_bar", str(exc))
            return None
        finally:
            plt.close("all")

    def pie_chart(self, labels, values, title, name="pie_chart"):
        """Create a pie chart and return the PNG path, or None on failure."""
        if not labels or not values or sum(values) <= 0:
            return None
        try:
            self.output_dir.mkdir(parents=True, exist_ok=True)
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            path = self._output_path(name)
            fig.savefig(path, format="png", dpi=100)
            log_operation("CHART", "system", f"pie chart saved to {path}")
            return str(path)
        except Exception as exc:
            log_error("chart_pie", str(exc))
            return None
        finally:
            plt.close("all")

    def generate_circulation_charts(self, frequency, categories) -> list:
        """Generate the standard statistics charts from query results."""
        paths = []
        if frequency:
            labels = [item["BookName"] for item in frequency]
            values = [item["Frequency"] for item in frequency]
            path = self.bar_chart(labels, values, "Circulation Frequency (Top 10)",
                                  "circulation_frequency", "Book", "Times circulated")
            if path:
                paths.append(path)
        if categories:
            labels = [item["Category"] for item in categories]
            values = [item["Count"] for item in categories]
            path = self.pie_chart(labels, values, "Books by Category", "category_distribution")
            if path:
                paths.append(path)
        return paths

    def clean_old_charts(self, days: int = CHART_RETENTION_DAYS) -> int:
        """Remove PNG charts older than the given number of days. Returns the count removed."""
        removed = 0
        cutoff = time.time() - days * 24 * 60 * 60
        try:
            for file_name in glob.glob(str(self.output_dir / "*.png")):
                try:
                    if os.path.getmtime(file_name) < cutoff:
                        os.remove(file_name)
                        removed += 1
                except OSError as exc:
                    log_error("chart_cleanup", str(exc))
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
