"""Statistical chart generation with matplotlib (PNG files saved to data/charts)."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error, log_operation


class ChartGenerator:
    def __init__(self):
        self.chart_dir = FILE_PATHS["chart_dir"]

    def _pyplot(self):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt

    def _target_path(self, name):
        os.makedirs(self.chart_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.chart_dir, f"{name}_{stamp}.png")

    def bar_chart(self, labels, values, title, name="bar_chart"):
        if not labels or not values or sum(values) <= 0:
            return None
        try:
            plt = self._pyplot()
            fig, ax = plt.subplots(figsize=(max(6.0, 0.7 * len(labels) + 2), 5.0))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            path = self._target_path(name)
            fig.savefig(path, format="png")
            plt.close(fig)
            log_operation("CHART", None, f"bar chart saved to {path}")
            return path
        except Exception as exc:
            log_error("CHART", str(exc))
            return None

    def pie_chart(self, labels, values, title, name="pie_chart"):
        if not labels or not values or sum(values) <= 0:
            return None
        try:
            plt = self._pyplot()
            fig, ax = plt.subplots(figsize=(6.0, 6.0))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            path = self._target_path(name)
            fig.savefig(path, format="png")
            plt.close(fig)
            log_operation("CHART", None, f"pie chart saved to {path}")
            return path
        except Exception as exc:
            log_error("CHART", str(exc))
            return None


chart_generator = ChartGenerator()
