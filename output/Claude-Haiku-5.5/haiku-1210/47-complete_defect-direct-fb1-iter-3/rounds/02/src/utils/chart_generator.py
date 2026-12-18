"""Statistical chart generation with matplotlib, saved as PNG in data/charts."""
import datetime
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def __init__(self):
        self.output_dir = FILE_PATHS["charts_dir"]

    def _save(self, fig, name):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.output_dir, f"{name}_{stamp}.png")
            fig.savefig(path, format="png", bbox_inches="tight")
            log_operation("CHART", "system", f"Saved chart {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART_SAVE", str(exc))
            return None
        finally:
            plt.close(fig)

    def generate_bar_chart(self, title, labels, values, name, xlabel="", ylabel=""):
        """Create a bar chart and return the saved PNG path, or None on failure."""
        if not labels or not values or len(labels) != len(values):
            log_error("CHART", f"No data available for chart '{title}'")
            return None
        try:
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.6), 5))
            bars = ax.bar(range(len(labels)), values, color="steelblue")
            ax.set_xticks(range(len(labels)))
            ax.set_xticklabels([str(label)[:20] for label in labels], rotation=45, ha="right")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            for bar, value in zip(bars, values):
                ax.annotate(str(value), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                            ha="center", va="bottom", fontsize=8)
            fig.tight_layout()
            return self._save(fig, name)
        except (ValueError, TypeError, RuntimeError) as exc:
            log_error("CHART", str(exc))
            return None

    def generate_pie_chart(self, title, labels, values, name):
        """Create a pie chart and return the saved PNG path, or None on failure."""
        if not labels or not values or len(labels) != len(values) or sum(values) <= 0:
            log_error("CHART", f"No data available for chart '{title}'")
            return None
        try:
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=[str(label)[:20] for label in labels],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            return self._save(fig, name)
        except (ValueError, TypeError, RuntimeError) as exc:
            log_error("CHART", str(exc))
            return None


chart_generator = ChartGenerator()
