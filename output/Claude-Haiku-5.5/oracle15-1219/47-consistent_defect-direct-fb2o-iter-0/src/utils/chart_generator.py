"""Matplotlib chart generation for circulation and inventory statistics."""
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    """Generates PNG charts saved in the chart directory."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _output_path(self, filename):
        os.makedirs(self.output_dir, exist_ok=True)
        return os.path.join(self.output_dir, filename)

    def generate_bar_chart(self, labels, values, title, filename, xlabel="", ylabel=""):
        """Save a bar chart as PNG. Returns the file path, or None on failure."""
        if not labels or not values:
            return None
        try:
            path = self._output_path(filename)
            fig, axis = plt.subplots(figsize=(10, 6))
            axis.bar(labels, values, color="steelblue")
            axis.set_title(title)
            axis.set_xlabel(xlabel)
            axis.set_ylabel(ylabel)
            plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            plt.close(fig)
            log_system_event("chart", f"bar chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            plt.close("all")
            log_error("generate_bar_chart", str(exc))
            return None

    def generate_pie_chart(self, labels, values, title, filename):
        """Save a pie chart as PNG. Returns the file path, or None on failure."""
        if not labels or not values or sum(values) <= 0:
            return None
        try:
            path = self._output_path(filename)
            fig, axis = plt.subplots(figsize=(7, 7))
            axis.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            axis.set_title(title)
            axis.axis("equal")
            fig.savefig(path, format="png")
            plt.close(fig)
            log_system_event("chart", f"pie chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            plt.close("all")
            log_error("generate_pie_chart", str(exc))
            return None

    def generate_circulation_chart(self, frequency_rows, filename, top_n=10):
        """Bar chart of the most frequently circulated books."""
        rows = [row for row in frequency_rows if row.get("Frequency", 0) > 0][:top_n]
        labels = [str(row["BookName"])[:20] for row in rows]
        values = [row["Frequency"] for row in rows]
        return self.generate_bar_chart(labels, values, "Top circulation frequency", filename,
                                       xlabel="Book", ylabel="Times borrowed")

    def generate_loan_pie_chart(self, active_loans, available_copies, filename):
        """Pie chart comparing copies on loan with copies available."""
        return self.generate_pie_chart(["On loan", "Available"],
                                       [max(active_loans, 0), max(available_copies, 0)],
                                       "Copies on loan vs available", filename)

    def cleanup_old_charts(self, days):
        """Delete PNG charts older than the given number of days. Returns the count removed."""
        cutoff = time.time() - days * 86400
        removed = 0
        try:
            for name in os.listdir(self.output_dir):
                if not name.lower().endswith(".png"):
                    continue
                full_path = os.path.join(self.output_dir, name)
                if os.path.getmtime(full_path) < cutoff:
                    os.remove(full_path)
                    removed += 1
        except OSError as exc:
            log_error("cleanup_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
