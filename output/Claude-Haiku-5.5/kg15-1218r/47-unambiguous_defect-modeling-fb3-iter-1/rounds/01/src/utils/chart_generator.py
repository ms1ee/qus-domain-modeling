"""Statistical chart generation with matplotlib, saved as PNG in data/charts."""
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error  # noqa: E402


class ChartGenerator:
    def __init__(self):
        self.output_dir = FILE_PATHS["charts_dir"]

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def bar_chart(self, labels, values, title, name="bar_chart"):
        """Create a bar chart and return the PNG path, or None on failure."""
        if not labels or not values or len(labels) != len(values):
            return None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            try:
                ax.bar([str(label) for label in labels], values, color="steelblue")
                ax.set_title(title)
                ax.set_ylabel("Count")
                ax.tick_params(axis="x", labelrotation=45)
                fig.tight_layout()
                path = self._output_path(name)
                fig.savefig(path, format="png")
                return path
            finally:
                plt.close(fig)
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", f"bar chart failed: {exc}")
            return None

    def pie_chart(self, labels, values, title, name="pie_chart"):
        """Create a pie chart and return the PNG path, or None on failure."""
        if not labels or not values or len(labels) != len(values) or sum(values) <= 0:
            return None
        try:
            fig, ax = plt.subplots(figsize=(7, 7))
            try:
                ax.pie(values, labels=[str(label) for label in labels],
                       autopct="%1.1f%%", startangle=90)
                ax.axis("equal")
                ax.set_title(title)
                path = self._output_path(name)
                fig.savefig(path, format="png")
                return path
            finally:
                plt.close(fig)
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", f"pie chart failed: {exc}")
            return None

    def cleanup_old_charts(self, max_age_days=30):
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            names = os.listdir(self.output_dir)
        except OSError:
            return 0
        for name in names:
            path = os.path.join(self.output_dir, name)
            try:
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("CHART", f"cleanup failed for {name}: {exc}")
        return removed


chart_generator = ChartGenerator()
