"""Statistical chart generation with matplotlib (PNG output)."""
import datetime
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS, ensure_directories  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from query results and saves them as PNG files."""

    @staticmethod
    def _output_path(name):
        ensure_directories()
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(FILE_PATHS["charts_dir"], f"{name}_{stamp}.png")

    def generate_circulation_bar_chart(self, data, title="Circulation Frequency"):
        """Bar chart of (label, value) pairs. Returns the PNG path or None."""
        if not data:
            return None
        path = self._output_path("circulation_bar")
        try:
            labels = [str(label) for label, _ in data]
            values = [value for _, value in data]
            fig, ax = plt.subplots(figsize=(10, 6))
            try:
                ax.bar(labels, values, color="steelblue")
                ax.set_title(title)
                ax.set_xlabel("Book")
                ax.set_ylabel("Number of borrowings")
                plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
                fig.tight_layout()
                fig.savefig(path, format="png")
            finally:
                plt.close(fig)
        except Exception as exc:  # matplotlib raises several exception types
            log_error("chart_bar", str(exc))
            return None
        log_system_event("chart_generated", f"type=bar path={path}")
        return path

    def generate_status_pie_chart(self, data, title="Copy Status"):
        """Pie chart of (label, value) pairs; zero slices are skipped. Returns the PNG path or None."""
        filtered = [(label, value) for label, value in data if value and value > 0]
        if not filtered:
            return None
        path = self._output_path("status_pie")
        try:
            labels = [label for label, _ in filtered]
            values = [value for _, value in filtered]
            fig, ax = plt.subplots(figsize=(7, 7))
            try:
                ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
                ax.axis("equal")
                ax.set_title(title)
                fig.savefig(path, format="png")
            finally:
                plt.close(fig)
        except Exception as exc:
            log_error("chart_pie", str(exc))
            return None
        log_system_event("chart_generated", f"type=pie path={path}")
        return path


chart_generator = ChartGenerator()
