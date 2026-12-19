"""Statistical chart generation with matplotlib (saved as PNG files)."""
import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from query-result dictionaries."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _save(self, figure, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(self.output_dir, f"{prefix}_{stamp}.png")
        figure.savefig(path, format="png", dpi=100, bbox_inches="tight")
        return path

    def generate_bar_chart(self, data, title, x_label, y_label, prefix="bar_chart"):
        """Create a bar chart from {label: value}. Returns the PNG path or None."""
        if not data:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            labels = [str(key) for key in data.keys()]
            values = list(data.values())
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            return self._save(fig, prefix)
        except Exception as exc:
            log_error("chart_bar", f"{type(exc).__name__}: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, data, title, prefix="pie_chart"):
        """Create a pie chart from {label: value}. Returns the PNG path or None."""
        filtered = {key: value for key, value in (data or {}).items() if value and value > 0}
        if not filtered:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(list(filtered.values()), labels=[str(k) for k in filtered.keys()], autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            return self._save(fig, prefix)
        except Exception as exc:
            log_error("chart_pie", f"{type(exc).__name__}: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)


chart_generator = ChartGenerator()
