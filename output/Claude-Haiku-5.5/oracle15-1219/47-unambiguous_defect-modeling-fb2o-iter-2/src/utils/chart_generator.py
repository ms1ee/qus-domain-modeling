"""Statistical chart generation with matplotlib (saved as PNG in data/charts)."""
import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def _output_path(self, name):
        directory = FILE_PATHS["chart_dir"]
        os.makedirs(directory, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(directory, f"{name}_{stamp}.png")

    def generate_bar_chart(self, title, labels, values, name="bar_chart"):
        """Create a bar chart and return the PNG path, or None on failure."""
        if not labels or not values:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"bar chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("generate_bar_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, title, labels, values, name="pie_chart"):
        """Create a pie chart and return the PNG path, or None on failure."""
        if not labels or not values or sum(values) <= 0:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            path = self._output_path(name)
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"pie chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("generate_pie_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)


chart_generator = ChartGenerator()
