"""Statistical chart generation with matplotlib (PNG files in data/charts)."""
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from data dictionaries built from database results."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _new_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def bar_chart(self, data, title, prefix="bar_chart", xlabel="", ylabel="Count"):
        """Save a bar chart of {label: value}. Returns the PNG path or None."""
        if not data:
            log_system_event("chart", f"skipped '{title}': no data")
            return None
        try:
            figure, axis = plt.subplots(figsize=(10, 6))
            labels = [str(key) for key in data.keys()]
            values = list(data.values())
            axis.bar(labels, values, color="steelblue")
            axis.set_title(title)
            axis.set_xlabel(xlabel)
            axis.set_ylabel(ylabel)
            for tick in axis.get_xticklabels():
                tick.set_rotation(45)
                tick.set_ha("right")
            figure.tight_layout()
            path = self._new_path(prefix)
            figure.savefig(path, format="png")
            log_system_event("chart", f"bar chart saved: {path}")
            return path
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            log_error("chart_bar", str(exc))
            return None
        finally:
            plt.close("all")

    def pie_chart(self, data, title, prefix="pie_chart"):
        """Save a pie chart of {label: value}. Returns the PNG path or None."""
        items = [(str(key), value) for key, value in data.items() if value and value > 0]
        if not items:
            log_system_event("chart", f"skipped '{title}': no data")
            return None
        try:
            figure, axis = plt.subplots(figsize=(8, 8))
            axis.pie([value for _, value in items], labels=[label for label, _ in items],
                     autopct="%1.1f%%", startangle=90)
            axis.set_title(title)
            axis.axis("equal")
            path = self._new_path(prefix)
            figure.savefig(path, format="png")
            log_system_event("chart", f"pie chart saved: {path}")
            return path
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            log_error("chart_pie", str(exc))
            return None
        finally:
            plt.close("all")

    def remove_old_charts(self, max_age_days=30):
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            for name in os.listdir(self.output_dir):
                if not name.endswith(".png"):
                    continue
                path = os.path.join(self.output_dir, name)
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
