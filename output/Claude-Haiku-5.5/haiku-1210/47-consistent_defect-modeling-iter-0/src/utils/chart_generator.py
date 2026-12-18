"""Statistical chart generation with matplotlib (PNG output to data/charts)."""
from __future__ import annotations

import os
import time
from datetime import datetime
from typing import Optional

from config.settings import FILE_PATHS, ensure_directories
from utils.logger import log_error, log_system_event

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # charts are optional; the rest of the system keeps working
    plt = None


class ChartGenerator:
    """Creates bar and pie charts from query results."""

    def __init__(self) -> None:
        self.output_dir = FILE_PATHS["charts_dir"]

    def _output_path(self, name: str) -> str:
        ensure_directories()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def bar_chart_circulation(self, frequency_rows: list[dict], top_n: int = 10) -> Optional[str]:
        """Bar chart of the most frequently circulated books. Returns the PNG path."""
        if plt is None:
            log_error("chart", "matplotlib is not installed")
            return None
        rows = [row for row in frequency_rows if row.get("count", 0) > 0][:top_n]
        if not rows:
            return None
        try:
            labels = [(row["title"] or row["bookId"])[:20] for row in rows]
            values = [row["count"] for row in rows]
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title("Top Books by Circulation Frequency")
            ax.set_ylabel("Number of loans")
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            path = self._output_path("circulation_bar")
            fig.savefig(path, format="png")
            plt.close(fig)
            log_system_event("CHART", f"bar chart saved: {path}")
            return path
        except Exception as exc:
            log_error("bar_chart_circulation", str(exc))
            return None

    def pie_chart_loan_status(self, on_loan: int, available: int) -> Optional[str]:
        """Pie chart of copies on loan versus available. Returns the PNG path."""
        if plt is None:
            log_error("chart", "matplotlib is not installed")
            return None
        if on_loan + available <= 0:
            return None
        try:
            fig, ax = plt.subplots(figsize=(6, 6))
            ax.pie([on_loan, available], labels=["On loan", "Available"],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title("Copy Availability")
            path = self._output_path("loan_status_pie")
            fig.savefig(path, format="png")
            plt.close(fig)
            log_system_event("CHART", f"pie chart saved: {path}")
            return path
        except Exception as exc:
            log_error("pie_chart_loan_status", str(exc))
            return None

    def cleanup_old_charts(self, days: int = 30) -> int:
        """Delete chart files older than the given number of days. Returns the count removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("cleanup_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
