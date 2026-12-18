"""Matplotlib chart generation. Charts are saved as PNG files under data/charts."""
import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Builds bar and pie charts from query results."""

    def __init__(self):
        self.chart_dir = FILE_PATHS["chart_dir"]

    @staticmethod
    def _has_data(labels, values):
        if not labels or not values or len(labels) != len(values):
            return False
        try:
            return sum(float(v) for v in values) > 0
        except (TypeError, ValueError):
            return False

    def _output_path(self, name):
        os.makedirs(self.chart_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.chart_dir, f"{name}_{stamp}.png")

    def _save(self, fig, name):
        path = self._output_path(name)
        fig.savefig(path, format="png", dpi=100, bbox_inches="tight")
        log_operation("CHART", "system", f"saved {path}")
        return path

    def _render(self, name, builder):
        try:
            fig = builder()
            return self._save(fig, name)
        except Exception as exc:  # Chart problems must not crash the menu system.
            log_error("CHART", f"{name}: {exc}")
            return None
        finally:
            plt.close("all")

    def generate_bar_chart(self, labels, values, title, name="bar_chart", x_label="", y_label=""):
        """Save a bar chart PNG. Returns the file path or None."""
        if not self._has_data(labels, values):
            log_error("CHART", f"no data for bar chart '{name}'")
            return None

        def build():
            fig, ax = plt.subplots(figsize=(max(6, 0.7 * len(labels) + 2), 5))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            return fig

        return self._render(name, build)

    def generate_pie_chart(self, labels, values, title, name="pie_chart"):
        """Save a pie chart PNG. Returns the file path or None."""
        if not self._has_data(labels, values):
            log_error("CHART", f"no data for pie chart '{name}'")
            return None

        def build():
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            return fig

        return self._render(name, build)

    def clean_old_charts(self, max_age_days=30):
        """Delete chart PNG files older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = datetime.now().timestamp() - max_age_days * 86400
        try:
            for file_name in os.listdir(self.chart_dir):
                path = os.path.join(self.chart_dir, file_name)
                if file_name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
