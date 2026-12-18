"""Statistical chart generation with matplotlib (saved as PNG)."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error, log_system_event


class ChartGenerator:
    def __init__(self):
        self.output_dir = FILE_PATHS["image_dir"]

    def _pyplot(self):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def bar_chart(self, labels, values, title, name):
        """Create a bar chart and return the saved PNG path, or None on failure."""
        if not labels:
            return None
        try:
            plt = self._pyplot()
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            ax.tick_params(axis="x", rotation=45)
            fig.tight_layout()
            fig.savefig(path, format="png")
            plt.close(fig)
            log_system_event("chart_generated", path)
            return path
        except Exception as exc:
            log_error("bar_chart", str(exc))
            return None

    def pie_chart(self, labels, values, title, name):
        """Create a pie chart and return the saved PNG path, or None on failure."""
        if not labels or not any(values):
            return None
        try:
            plt = self._pyplot()
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, format="png")
            plt.close(fig)
            log_system_event("chart_generated", path)
            return path
        except Exception as exc:
            log_error("pie_chart", str(exc))
            return None


chart_generator = ChartGenerator()
