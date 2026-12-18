"""Statistical chart generation with matplotlib (PNG files in data/charts)."""
import glob
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import APP_SETTINGS, FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from already-queried data."""

    def __init__(self, charts_dir=None):
        self.charts_dir = charts_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, name):
        os.makedirs(self.charts_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.charts_dir, f"{name}_{stamp}.png")

    def generate_bar_chart(self, title, labels, values, name="bar_chart", ylabel="Count"):
        """Save a bar chart as PNG and return its path (None on failure or no data)."""
        if not labels or not values:
            return None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel(ylabel)
            ax.tick_params(axis="x", labelrotation=45)
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"bar chart saved to {path}")
            return path
        except Exception as exc:  # noqa: BLE001
            log_error("generate_bar_chart", str(exc))
            return None
        finally:
            plt.close("all")

    def generate_pie_chart(self, title, labels, values, name="pie_chart"):
        """Save a pie chart as PNG and return its path (None on failure or no data)."""
        pairs = [(str(label), value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            return None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie([value for _, value in pairs], labels=[label for label, _ in pairs],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"pie chart saved to {path}")
            return path
        except Exception as exc:  # noqa: BLE001
            log_error("generate_pie_chart", str(exc))
            return None
        finally:
            plt.close("all")

    def cleanup_old_charts(self, max_age_days=None):
        """Delete PNG charts older than the retention period; returns number removed."""
        days = max_age_days or APP_SETTINGS["chart_retention_days"]
        cutoff = time.time() - days * 86400
        removed = 0
        try:
            for path in glob.glob(os.path.join(self.charts_dir, "*.png")):
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("cleanup_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
