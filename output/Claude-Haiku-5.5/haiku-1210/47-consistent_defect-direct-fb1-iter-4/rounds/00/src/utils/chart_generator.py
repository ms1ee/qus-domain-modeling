"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""
import os
from datetime import datetime

from config.settings import FILE_PATHS, ensure_directories
from utils.logger import log_error, log_system_event

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except Exception:  # matplotlib not installed or unusable
    plt = None


class ChartGenerator:
    def __init__(self):
        self.output_dir = FILE_PATHS["charts_dir"]

    def is_available(self):
        return plt is not None

    def _output_path(self, prefix):
        ensure_directories()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def bar_chart(self, labels, values, title, x_label="", y_label="", prefix="bar_chart"):
        """Create a bar chart. Returns the PNG path, or None on failure."""
        if plt is None:
            log_error("CHART", "matplotlib is not installed; chart skipped")
            return None
        if not labels:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png")
            log_system_event("CHART", f"saved {path}")
            return path
        except Exception as exc:
            log_error("CHART", f"bar chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, labels, values, title, prefix="pie_chart"):
        """Create a pie chart. Returns the PNG path, or None on failure."""
        if plt is None:
            log_error("CHART", "matplotlib is not installed; chart skipped")
            return None
        if not labels or sum(values) <= 0:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png")
            log_system_event("CHART", f"saved {path}")
            return path
        except Exception as exc:
            log_error("CHART", f"pie chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)


chart_generator = ChartGenerator()
