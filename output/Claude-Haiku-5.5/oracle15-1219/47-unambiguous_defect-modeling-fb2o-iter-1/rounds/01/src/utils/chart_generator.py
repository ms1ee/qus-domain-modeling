"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""
import os
from datetime import datetime, timedelta

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # matplotlib is a required dependency; handled gracefully anyway
    plt = None


class ChartGenerator:
    def _build_path(self, name):
        os.makedirs(FILE_PATHS["chart_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(FILE_PATHS["chart_dir"], f"{name}_{stamp}.png")

    def _ready(self):
        if plt is None:
            log_error("chart", "matplotlib is not installed")
            print("Charts are unavailable because matplotlib is not installed.")
            return False
        return True

    def generate_bar_chart(self, labels, values, title, name, xlabel="", ylabel=""):
        """Save a bar chart as PNG. Returns the file path, or None on failure."""
        if not labels or not self._ready():
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.7), 5))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            path = self._build_path(name)
            fig.savefig(path, format="png", dpi=100)
            log_operation("CHART", None, f"bar chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart", f"bar chart failed: {exc}")
            print(f"Could not save bar chart: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, labels, values, title, name):
        """Save a pie chart as PNG. Returns the file path, or None on failure."""
        if not labels or not self._ready():
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%")
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            path = self._build_path(name)
            fig.savefig(path, format="png", dpi=100)
            log_operation("CHART", None, f"pie chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart", f"pie chart failed: {exc}")
            print(f"Could not save pie chart: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def clear_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than the retention period. Returns the number removed."""
        removed = 0
        cutoff = datetime.now() - timedelta(days=days)
        try:
            if not os.path.isdir(FILE_PATHS["chart_dir"]):
                return 0
            for filename in os.listdir(FILE_PATHS["chart_dir"]):
                if not filename.lower().endswith(".png"):
                    continue
                path = os.path.join(FILE_PATHS["chart_dir"], filename)
                if datetime.fromtimestamp(os.path.getmtime(path)) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
