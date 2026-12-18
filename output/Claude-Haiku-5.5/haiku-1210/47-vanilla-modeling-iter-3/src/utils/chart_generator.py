"""Statistical chart generation with matplotlib (PNG output)."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    _MPL_IMPORT_ERROR = None
except ImportError as _exc:  # pragma: no cover - depends on environment
    plt = None
    _MPL_IMPORT_ERROR = str(_exc)


class ChartGenerator:
    """Creates bar and pie charts and saves them to data/charts as PNG files."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, base_name):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{base_name}_{stamp}.png")

    def _save(self, figure, base_name):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            path = self._output_path(base_name)
            figure.savefig(path, format="png", bbox_inches="tight")
            log_operation("CHART_GENERATE", "system", path)
            return path
        except (OSError, ValueError) as exc:
            log_error("CHART_SAVE", f"{type(exc).__name__}: {exc}")
            return None
        finally:
            plt.close(figure)

    def bar_chart(self, labels, values, title, base_name, xlabel="", ylabel=""):
        """Save a vertical bar chart. Returns the PNG path or None."""
        if plt is None:
            log_error("CHART_GENERATE", f"matplotlib unavailable: {_MPL_IMPORT_ERROR}")
            return None
        if not labels:
            return None
        figure, axis = plt.subplots(figsize=(10, 6))
        axis.bar([str(label) for label in labels], values, color="steelblue")
        axis.set_title(title)
        axis.set_xlabel(xlabel)
        axis.set_ylabel(ylabel)
        plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
        figure.tight_layout()
        return self._save(figure, base_name)

    def pie_chart(self, labels, values, title, base_name):
        """Save a pie chart. Returns the PNG path or None."""
        if plt is None:
            log_error("CHART_GENERATE", f"matplotlib unavailable: {_MPL_IMPORT_ERROR}")
            return None
        if not labels or not values or sum(values) <= 0:
            return None
        figure, axis = plt.subplots(figsize=(7, 7))
        axis.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
        axis.axis("equal")
        axis.set_title(title)
        return self._save(figure, base_name)


chart_generator = ChartGenerator()
