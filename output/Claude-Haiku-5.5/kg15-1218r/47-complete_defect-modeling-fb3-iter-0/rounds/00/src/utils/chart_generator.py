"""Statistical chart generation with matplotlib (saved as PNG under data/charts)."""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from query results."""

    def __init__(self):
        self.output_dir = FILE_PATHS["charts_dir"]

    def _save(self, fig, filename):
        os.makedirs(self.output_dir, exist_ok=True)
        path = os.path.join(self.output_dir, filename)
        fig.savefig(path, format="png", dpi=100)
        return path

    def bar_chart(self, labels, values, title, filename="bar_chart.png"):
        """Save a bar chart. Returns the PNG path, or None on failure."""
        if not labels or not values:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(label) for label in labels], list(values), color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            for tick in ax.get_xticklabels():
                tick.set_rotation(45)
                tick.set_ha("right")
            fig.tight_layout()
            return self._save(fig, filename)
        except Exception as exc:
            log_error("chart", f"bar chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, labels, values, title, filename="pie_chart.png"):
        """Save a pie chart. Returns the PNG path, or None on failure."""
        pairs = [(str(label), value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie([v for _, v in pairs], labels=[l for l, _ in pairs],
                   autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            return self._save(fig, filename)
        except Exception as exc:
            log_error("chart", f"pie chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)


chart_generator = ChartGenerator()
