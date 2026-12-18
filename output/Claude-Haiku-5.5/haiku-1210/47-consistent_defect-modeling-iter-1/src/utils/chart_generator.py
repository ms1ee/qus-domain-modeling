"""Statistical chart generation with matplotlib (saved as PNG)."""
import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def bar_chart(self, data, title, name, xlabel="", ylabel="Count"):
        """Save a bar chart of {label: value}. Returns the PNG path or None."""
        if not data:
            return None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            try:
                labels = [str(key) for key in data.keys()]
                values = list(data.values())
                ax.bar(labels, values, color="steelblue")
                ax.set_title(title)
                ax.set_xlabel(xlabel)
                ax.set_ylabel(ylabel)
                plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
                fig.tight_layout()
                path = self._output_path(name)
                fig.savefig(path, format="png")
                log_system_event("CHART", f"Bar chart saved: {path}")
                return path
            finally:
                plt.close(fig)
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_generation", str(exc))
            return None

    def pie_chart(self, data, title, name):
        """Save a pie chart of {label: value}. Returns the PNG path or None."""
        if not data or sum(data.values()) <= 0:
            return None
        try:
            fig, ax = plt.subplots(figsize=(7, 7))
            try:
                ax.pie(list(data.values()), labels=list(data.keys()), autopct="%1.1f%%", startangle=90)
                ax.set_title(title)
                ax.axis("equal")
                fig.tight_layout()
                path = self._output_path(name)
                fig.savefig(path, format="png")
                log_system_event("CHART", f"Pie chart saved: {path}")
                return path
            finally:
                plt.close(fig)
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_generation", str(exc))
            return None


chart_generator = ChartGenerator()
