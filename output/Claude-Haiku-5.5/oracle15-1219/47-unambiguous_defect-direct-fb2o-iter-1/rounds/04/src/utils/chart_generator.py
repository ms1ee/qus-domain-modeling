"""Statistical chart generation with matplotlib; charts are saved as PNG files."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error, log_system_event

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # matplotlib is required; charts are disabled if it is missing.
    plt = None


class ChartGenerator:
    def __init__(self):
        self.output_dir = FILE_PATHS["chart_dir"]

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    @staticmethod
    def _short(label):
        text = str(label)
        return text if len(text) <= 20 else text[:17] + "..."

    def generate_bar_chart(self, labels, values, title, name="bar_chart"):
        """Create a bar chart PNG. Returns the saved path, or None on failure."""
        if plt is None or not labels:
            return None
        try:
            path = self._output_path(name)
            figure, axis = plt.subplots(figsize=(10, 6))
            try:
                axis.bar([self._short(label) for label in labels], values, color="steelblue")
                axis.set_title(title)
                axis.set_ylabel("Count")
                axis.tick_params(axis="x", labelrotation=45)
                figure.tight_layout()
                figure.savefig(path, format="png")
            finally:
                plt.close(figure)
            log_system_event("chart_generated", path)
            return path
        except Exception as exc:
            log_error("bar_chart", str(exc))
            return None

    def generate_pie_chart(self, labels, values, title, name="pie_chart"):
        """Create a pie chart PNG. Returns the saved path, or None on failure."""
        if plt is None or not labels or sum(values) <= 0:
            return None
        try:
            path = self._output_path(name)
            figure, axis = plt.subplots(figsize=(8, 8))
            try:
                axis.pie(values, labels=[self._short(label) for label in labels], autopct="%1.1f%%")
                axis.set_title(title)
                axis.axis("equal")
                figure.tight_layout()
                figure.savefig(path, format="png")
            finally:
                plt.close(figure)
            log_system_event("chart_generated", path)
            return path
        except Exception as exc:
            log_error("pie_chart", str(exc))
            return None


chart_generator = ChartGenerator()
