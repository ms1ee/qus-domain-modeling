"""Statistical chart generation with matplotlib, saved as PNG files in data/charts."""
import datetime
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config import settings  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or settings.FILE_PATHS["charts_dir"]

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def bar_chart(self, labels, values, title, name, xlabel="", ylabel="Count"):
        """Save a bar chart. Returns the PNG path, or None if nothing could be drawn."""
        if not labels:
            return None
        fig, ax = plt.subplots(figsize=(10, 6))
        try:
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart generation", str(exc))
            return None
        finally:
            plt.close(fig)

    def pie_chart(self, labels, values, title, name):
        """Save a pie chart. Returns the PNG path, or None if there is no data."""
        if not labels or sum(values) == 0:
            return None
        fig, ax = plt.subplots(figsize=(8, 8))
        try:
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart generation", str(exc))
            return None
        finally:
            plt.close(fig)

    def generate_statistics_charts(self, summary):
        """Generate the standard statistics charts from a stats summary dict."""
        paths = []
        ranking = [item for item in summary.get("circulation_ranking", [])[:10] if item["count"] > 0]
        if ranking:
            path = self.bar_chart(
                [item["title"] for item in ranking],
                [item["count"] for item in ranking],
                "Circulation frequency (top 10 books)",
                "circulation_bar",
                xlabel="Book",
                ylabel="Times circulated",
            )
            if path:
                paths.append(path)

        pie = self.pie_chart(
            ["Available copies", "On-loan copies"],
            [summary.get("available_copies", 0), summary.get("on_loan_copies", 0)],
            "Copy availability",
            "copies_pie",
        )
        if pie:
            paths.append(pie)

        low_stock = summary.get("low_stock", [])
        if low_stock:
            path = self.bar_chart(
                [item["title"] for item in low_stock],
                [item["stock"] for item in low_stock],
                "Books with insufficient stock",
                "low_stock_bar",
                xlabel="Book",
                ylabel="Available copies",
            )
            if path:
                paths.append(path)

        log_operation("chart generation", "system", f"{len(paths)} chart(s) saved")
        return paths

    def cleanup_old_charts(self, days=settings.CHART_RETENTION_DAYS):
        """Delete PNG charts older than `days`. Returns the number of files removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            if not os.path.isdir(self.output_dir):
                return 0
            for name in os.listdir(self.output_dir):
                if not name.lower().endswith(".png"):
                    continue
                path = os.path.join(self.output_dir, name)
                try:
                    if os.path.getmtime(path) < cutoff:
                        os.remove(path)
                        removed += 1
                except OSError as exc:
                    log_error("chart cleanup", str(exc))
        except OSError as exc:
            log_error("chart cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
