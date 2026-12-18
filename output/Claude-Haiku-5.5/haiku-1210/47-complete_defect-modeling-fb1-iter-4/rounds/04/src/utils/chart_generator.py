"""Statistical chart generation with matplotlib (PNG output in data/charts)."""
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    def __init__(self, charts_dir=None):
        self.charts_dir = charts_dir or FILE_PATHS["charts_dir"]

    def _new_path(self, prefix):
        os.makedirs(self.charts_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.charts_dir, f"{prefix}_{stamp}.png")

    def bar_chart(self, title, labels, values, prefix="bar_chart"):
        """Create a bar chart PNG. Returns the saved path or None."""
        if not labels or not values or len(labels) != len(values):
            return None
        fig = None
        try:
            path = self._new_path(prefix)
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_system_event("CHART", f"Saved bar chart: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART_BAR", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, title, labels, values, prefix="pie_chart"):
        """Create a pie chart PNG. Returns the saved path or None."""
        if not labels or not values or len(labels) != len(values):
            return None
        if sum(values) <= 0:
            return None
        fig = None
        try:
            path = self._new_path(prefix)
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[str(label) for label in labels],
                   autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_system_event("CHART", f"Saved pie chart: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART_PIE", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def clear_old_charts(self, max_age_days=7):
        """Remove chart PNG files older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 24 * 3600
        try:
            names = os.listdir(self.charts_dir)
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
            return 0
        for name in names:
            path = os.path.join(self.charts_dir, name)
            try:
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
