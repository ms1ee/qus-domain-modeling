"""Statistical chart generation with matplotlib. Charts are saved as PNG files."""
import os
import time
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # pragma: no cover - depends on the environment
    plt = None


class ChartGenerator:
    def __init__(self, charts_dir=None):
        self.charts_dir = charts_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, name):
        os.makedirs(self.charts_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.charts_dir, f"{name}_{stamp}.png")

    def bar_chart(self, data, title, name="bar_chart", xlabel="", ylabel=""):
        """Save a bar chart of {label: value}. Returns the PNG path or None."""
        if plt is None:
            log_error("CHART", "matplotlib is not installed")
            return None
        if not data:
            return None
        fig = None
        try:
            labels = [str(k) for k in data.keys()]
            values = list(data.values())
            fig, ax = plt.subplots(figsize=(10, 6))
            bars = ax.bar(labels, values, color="steelblue")
            for bar, value in zip(bars, values):
                ax.annotate(str(value), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                            ha="center", va="bottom")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png", dpi=100)
            return path
        except Exception as exc:
            log_error("CHART", f"Bar chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, data, title, name="pie_chart"):
        """Save a pie chart of {label: value}. Returns the PNG path or None."""
        if plt is None:
            log_error("CHART", "matplotlib is not installed")
            return None
        if not data or sum(data.values()) == 0:
            return None
        fig = None
        try:
            labels = [str(k) for k in data.keys()]
            values = list(data.values())
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png", dpi=100)
            return path
        except Exception as exc:
            log_error("CHART", f"Pie chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def clean_old_charts(self, max_age_days=7):
        """Remove PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 24 * 3600
        try:
            for file_name in os.listdir(self.charts_dir):
                path = os.path.join(self.charts_dir, file_name)
                if file_name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
