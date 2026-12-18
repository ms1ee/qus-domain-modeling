"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""
import datetime
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from data supplied by the caller."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _save(self, fig, prefix):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(self.output_dir, f"{prefix}_{stamp}.png")
            fig.savefig(path, dpi=100, bbox_inches="tight", format="png")
            log_system_event("chart_generated", path)
            return path
        except (OSError, ValueError) as exc:
            log_error("chart_generation", str(exc))
            return None
        finally:
            plt.close(fig)

    def bar_chart(self, labels, values, title, prefix, xlabel="", ylabel=""):
        """Create a bar chart and return the PNG path, or None if there is no data."""
        if not labels or not values or len(labels) != len(values):
            log_error("chart_generation", f"no data for bar chart '{title}'")
            return None
        fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.8), 5))
        ax.bar([str(label) for label in labels], values, color="steelblue")
        ax.set_title(title)
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
        return self._save(fig, prefix)

    def pie_chart(self, labels, values, title, prefix):
        """Create a pie chart (zero-value slices omitted) and return the PNG path, or None."""
        filtered = [(str(label), value) for label, value in zip(labels, values) if value and value > 0]
        if not filtered:
            log_error("chart_generation", f"no data for pie chart '{title}'")
            return None
        fig, ax = plt.subplots(figsize=(7, 7))
        ax.pie(
            [value for _, value in filtered],
            labels=[label for label, _ in filtered],
            autopct="%1.1f%%",
            startangle=90,
        )
        ax.set_title(title)
        ax.axis("equal")
        return self._save(fig, prefix)

    def cleanup_old_charts(self, days=30):
        """Delete PNG charts older than the given number of days. Returns the number removed."""
        removed = 0
        cutoff = datetime.datetime.now() - datetime.timedelta(days=days)
        try:
            for name in os.listdir(self.output_dir):
                if not name.endswith(".png"):
                    continue
                path = os.path.join(self.output_dir, name)
                if datetime.datetime.fromtimestamp(os.path.getmtime(path)) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
