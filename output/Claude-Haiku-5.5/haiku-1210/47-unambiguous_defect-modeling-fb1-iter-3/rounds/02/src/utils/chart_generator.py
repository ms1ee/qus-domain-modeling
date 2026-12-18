"""Statistical chart generation with matplotlib (saved as PNG under data/charts)."""
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def _save(self, fig, name):
        try:
            path = self._output_path(name)
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=120)
            log_operation("CHART", "system", f"file={path}")
            return path
        except (OSError, ValueError) as exc:
            log_error("CHART", f"{name}: {exc}")
            return None

    def bar_chart(self, labels, values, title, name):
        """Create a bar chart and return the PNG path (or None on failure)."""
        if not labels or not values:
            return None
        fig, ax = plt.subplots(figsize=(10, 6))
        try:
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            ax.tick_params(axis="x", labelrotation=45)
            return self._save(fig, name)
        finally:
            plt.close(fig)

    def pie_chart(self, labels, values, title, name):
        """Create a pie chart and return the PNG path (or None on failure)."""
        if not labels or not values or sum(values) <= 0:
            return None
        fig, ax = plt.subplots(figsize=(8, 8))
        try:
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            return self._save(fig, name)
        finally:
            plt.close(fig)

    def clean_old_charts(self, max_age_days=7):
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            if not os.path.isdir(self.output_dir):
                return 0
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
