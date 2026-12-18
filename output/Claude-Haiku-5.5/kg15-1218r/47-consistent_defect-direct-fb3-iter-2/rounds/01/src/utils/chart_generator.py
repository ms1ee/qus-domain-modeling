"""Statistical chart generation with matplotlib (PNG output)."""

import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts and saves them as PNG files."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _save(self, fig, name):
        os.makedirs(self.output_dir, exist_ok=True)
        path = os.path.join(self.output_dir, f"{name}_{datetime.now():%Y%m%d_%H%M%S}.png")
        fig.savefig(path, dpi=100, bbox_inches="tight")
        log_system_event("CHART", f"Chart saved: {path}")
        return path

    def bar_chart(self, title, labels, values, name, ylabel="Count"):
        """Create a bar chart. Returns the PNG path, or None on failure or empty data."""
        if not labels:
            log_system_event("CHART", f"Skipped {name}: no data")
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            return self._save(fig, name)
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", f"bar chart {name} failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, title, labels, values, name):
        """Create a pie chart. Returns the PNG path, or None on failure or empty data."""
        pairs = [(str(label), value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            log_system_event("CHART", f"Skipped {name}: no data")
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie([value for _, value in pairs], labels=[label for label, _ in pairs], autopct="%1.1f%%")
            ax.set_title(title)
            return self._save(fig, name)
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", f"pie chart {name} failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)


chart_generator = ChartGenerator()
