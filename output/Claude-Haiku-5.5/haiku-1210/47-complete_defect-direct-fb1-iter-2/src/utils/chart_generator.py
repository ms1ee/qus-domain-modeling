"""Statistical chart generation with matplotlib, saved as PNG files."""
import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS, ensure_directories  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts and saves them to data/charts."""

    def _output_path(self, name):
        ensure_directories()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["charts_dir"], f"{name}_{stamp}.png")

    def bar_chart(self, labels, values, title, name="bar_chart"):
        """Create a bar chart. Returns the PNG path or None on failure."""
        if not labels:
            log_error("bar_chart", "No data available for chart")
            return None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png")
            log_system_event("chart", f"Bar chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("bar_chart", str(exc))
            return None
        finally:
            plt.close("all")

    def pie_chart(self, data, title, name="pie_chart"):
        """Create a pie chart from a label->value dict. Returns the PNG path or None."""
        labels = list(data.keys())
        values = [float(v) for v in data.values()]
        if not labels or sum(values) <= 0:
            log_error("pie_chart", "No data available for chart")
            return None
        try:
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            path = self._output_path(name)
            fig.savefig(path, format="png")
            log_system_event("chart", f"Pie chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("pie_chart", str(exc))
            return None
        finally:
            plt.close("all")


chart_generator = ChartGenerator()
