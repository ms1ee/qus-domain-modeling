"""Statistical chart generation with matplotlib. Charts are saved as PNG files."""
import os
import time
from datetime import datetime

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.logger import log_error, log_system_event


class ChartGenerator:
    """Creates bar and pie charts from query results."""

    def __init__(self):
        self.output_dir = FILE_PATHS["chart_dir"]

    @staticmethod
    def _load_pyplot():
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            return plt
        except ImportError as exc:
            log_error("chart_generator", f"matplotlib is not available: {exc}")
            return None

    def _save(self, figure, plt, name):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.output_dir, f"{name}_{stamp}.png")
            figure.savefig(path, format="png", bbox_inches="tight")
            log_system_event("chart", f"saved {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_save", str(exc))
            return None
        finally:
            plt.close(figure)

    def bar_chart(self, data, title, name):
        """Create a bar chart from a list of (label, value) pairs. Returns the PNG path or None."""
        if not data:
            return None
        plt = self._load_pyplot()
        if plt is None:
            return None
        labels = [str(label) for label, _ in data]
        values = [value for _, value in data]
        try:
            figure, axis = plt.subplots(figsize=(10, 6))
            axis.bar(labels, values, color="steelblue")
            axis.set_title(title)
            axis.set_ylabel("Count")
            plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
            figure.tight_layout()
            return self._save(figure, plt, name)
        except Exception as exc:
            log_error("bar_chart", str(exc))
            plt.close("all")
            return None

    def pie_chart(self, data, title, name):
        """Create a pie chart from a list of (label, value) pairs. Returns the PNG path or None."""
        filtered = [(str(label), value) for label, value in data if value and value > 0]
        if not filtered:
            return None
        plt = self._load_pyplot()
        if plt is None:
            return None
        labels = [label for label, _ in filtered]
        values = [value for _, value in filtered]
        try:
            figure, axis = plt.subplots(figsize=(7, 7))
            axis.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            axis.axis("equal")
            axis.set_title(title)
            return self._save(figure, plt, name)
        except Exception as exc:
            log_error("pie_chart", str(exc))
            plt.close("all")
            return None

    def clean_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than the retention period. Returns the number of removed files."""
        removed = 0
        cutoff = time.time() - days * 24 * 60 * 60
        try:
            if not os.path.isdir(self.output_dir):
                return 0
            for filename in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, filename)
                if filename.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("clean_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
