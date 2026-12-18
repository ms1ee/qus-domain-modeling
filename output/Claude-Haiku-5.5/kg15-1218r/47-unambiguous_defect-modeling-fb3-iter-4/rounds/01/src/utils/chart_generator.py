"""Statistical chart generation with matplotlib (charts saved as PNG)."""
import datetime
import os

from config.settings import FILE_PATHS
from utils.logger import log_error, log_system_event


class ChartGenerator:
    def __init__(self):
        self.output_dir = FILE_PATHS["charts_dir"]

    def _build_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, prefix="bar_chart"):
        """Create a bar chart and return the PNG path (None on failure)."""
        if not labels or not values:
            return None
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt

            path = self._build_path(prefix)
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.7), 5))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, dpi=100)
            plt.close(fig)
            log_system_event("CHART", f"Bar chart saved: {path}")
            return path
        except Exception as exc:
            log_error("CHART", f"bar chart failed: {exc}")
            return None

    def generate_pie_chart(self, labels, values, title, prefix="pie_chart"):
        """Create a pie chart and return the PNG path (None on failure)."""
        if not labels or not values or sum(values) <= 0:
            return None
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt

            path = self._build_path(prefix)
            fig, ax = plt.subplots(figsize=(6, 6))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            fig.savefig(path, dpi=100)
            plt.close(fig)
            log_system_event("CHART", f"Pie chart saved: {path}")
            return path
        except Exception as exc:
            log_error("CHART", f"pie chart failed: {exc}")
            return None


chart_generator = ChartGenerator()
