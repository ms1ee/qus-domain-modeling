"""Statistical chart generation with matplotlib (PNG files saved under data/charts)."""
import datetime
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _new_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, filename_prefix="bar_chart"):
        """Return the saved PNG path, or None when there is no data or saving fails."""
        if not labels or not values or len(labels) != len(values):
            return None
        figure = None
        try:
            path = self._new_path(filename_prefix)
            figure, axis = plt.subplots(figsize=(10, 6))
            axis.bar([str(label) for label in labels], values, color="steelblue")
            axis.set_title(title)
            axis.set_ylabel("Count")
            plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
            figure.tight_layout()
            figure.savefig(path, format="png")
            log_system_event("CHART", f"saved {path}")
            return path
        except Exception as exc:
            log_error("CHART_BAR", str(exc))
            return None
        finally:
            if figure is not None:
                plt.close(figure)

    def generate_pie_chart(self, labels, values, title, filename_prefix="pie_chart"):
        """Return the saved PNG path, or None when there is no data or saving fails."""
        if not labels or not values or len(labels) != len(values):
            return None
        figure = None
        try:
            path = self._new_path(filename_prefix)
            figure, axis = plt.subplots(figsize=(8, 8))
            axis.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            axis.axis("equal")
            axis.set_title(title)
            figure.savefig(path, format="png")
            log_system_event("CHART", f"saved {path}")
            return path
        except Exception as exc:
            log_error("CHART_PIE", str(exc))
            return None
        finally:
            if figure is not None:
                plt.close(figure)


chart_generator = ChartGenerator()
