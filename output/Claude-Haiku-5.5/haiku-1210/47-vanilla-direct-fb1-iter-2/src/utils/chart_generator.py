"""Statistical chart generation with matplotlib (PNG output to data/charts)."""
import datetime
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Builds bar and pie charts from statistics produced by the query service."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _save(self, fig, prefix):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(self.output_dir, f"{prefix}_{stamp}.png")
            fig.savefig(path, format="png", dpi=100, bbox_inches="tight")
            log_operation("chart_generated", None, path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_save", str(exc))
            return None
        finally:
            plt.close(fig)

    def bar_chart(self, title, labels, values, prefix, ylabel="Count"):
        """Save a bar chart as PNG. Returns the file path or None."""
        if not labels:
            return None
        fig, ax = plt.subplots(figsize=(10, 6))
        ax.bar(labels, values, color="steelblue")
        ax.set_title(title)
        ax.set_ylabel(ylabel)
        plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
        return self._save(fig, prefix)

    def pie_chart(self, title, labels, values, prefix):
        """Save a pie chart as PNG. Returns the file path or None."""
        if not labels or sum(values) <= 0:
            return None
        fig, ax = plt.subplots(figsize=(8, 8))
        ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
        ax.set_title(title)
        ax.axis("equal")
        return self._save(fig, prefix)

    def generate_statistics_charts(self, stats: dict) -> list:
        """Generate the standard statistics charts and return the saved file paths."""
        paths = []
        frequency = stats.get("circulation_frequency", [])[:10]
        if frequency:
            paths.append(self.bar_chart(
                "Top 10 Books by Circulation Frequency",
                [str(r["BookName"]) for r in frequency],
                [int(r["times"]) for r in frequency],
                "circulation_frequency",
                "Times circulated",
            ))
        categories = stats.get("category_distribution", [])
        if categories:
            paths.append(self.pie_chart(
                "Book Distribution by Category",
                [str(r["Category"]) for r in categories],
                [int(r["count"]) for r in categories],
                "category_distribution",
            ))
        loan_values = [
            int(stats.get("active_loans", 0)),
            int(stats.get("active_reservations", 0)),
            int(stats.get("available_copies", 0)),
        ]
        paths.append(self.pie_chart(
            "Loan Status Overview", ["On loan", "Reserved", "Available"],
            loan_values, "loan_status"))
        return [p for p in paths if p]


chart_generator = ChartGenerator()
