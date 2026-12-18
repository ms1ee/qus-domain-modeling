"""Statistical chart generation with matplotlib (PNG output to data/charts)."""

import time
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config import settings  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    """Builds bar and pie charts from database query results."""

    def __init__(self, output_dir=None):
        self.output_dir = Path(output_dir) if output_dir else Path(settings.CHARTS_DIR)

    def _output_path(self, filename: str) -> Path:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return self.output_dir / f"{filename}_{stamp}.png"

    @staticmethod
    def _short(label, limit=20) -> str:
        text = str(label)
        return text if len(text) <= limit else text[: limit - 3] + "..."

    def generate_bar_chart(self, labels, values, title, filename, xlabel="Book", ylabel="Count"):
        """Save a bar chart as PNG and return its path, or None on failure."""
        if not labels or len(labels) != len(values):
            log_error("bar chart", "no data to plot")
            return None
        try:
            path = self._output_path(filename)
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([self._short(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_system_event("chart", f"bar chart saved: {path}")
            return str(path)
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("bar chart", str(exc))
            return None
        finally:
            plt.close("all")

    def generate_pie_chart(self, labels, values, title, filename):
        """Save a pie chart as PNG and return its path, or None on failure."""
        if not labels or len(labels) != len(values) or sum(values) <= 0:
            log_error("pie chart", "no data to plot")
            return None
        try:
            path = self._output_path(filename)
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[self._short(label) for label in labels],
                   autopct="%1.0f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_system_event("chart", f"pie chart saved: {path}")
            return str(path)
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("pie chart", str(exc))
            return None
        finally:
            plt.close("all")

    def generate_statistics_charts(self, overview: dict) -> list:
        """Generate the standard statistics charts from a statistics overview."""
        paths = []
        frequency = (overview.get("circulation_frequency") or [])[:10]
        if frequency:
            path = self.generate_bar_chart(
                [row["book_name"] for row in frequency],
                [row["times"] for row in frequency],
                "Top Books by Circulation Frequency",
                "circulation_frequency",
                ylabel="Circulation count",
            )
            if path:
                paths.append(path)
        categories = overview.get("category_counts") or []
        if categories:
            path = self.generate_pie_chart(
                [row["category"] for row in categories],
                [row["count"] for row in categories],
                "Book Distribution by Category",
                "category_distribution",
            )
            if path:
                paths.append(path)
        low_stock = overview.get("low_stock") or []
        if low_stock:
            path = self.generate_bar_chart(
                [row["book_name"] for row in low_stock],
                [row["num_storage"] for row in low_stock],
                "Books with Insufficient Stock",
                "low_stock",
                ylabel="Stock quantity",
            )
            if path:
                paths.append(path)
        return paths

    def cleanup_old_charts(self, max_age_days=30) -> int:
        """Delete PNG charts older than ``max_age_days``; return how many were removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            for file in self.output_dir.glob("*.png"):
                if file.stat().st_mtime < cutoff:
                    file.unlink()
                    removed += 1
        except OSError as exc:
            log_error("chart cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
