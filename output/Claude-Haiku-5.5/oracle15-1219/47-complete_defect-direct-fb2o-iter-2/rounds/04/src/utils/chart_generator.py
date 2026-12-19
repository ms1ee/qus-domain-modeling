"""Statistical chart generation with matplotlib. Charts are saved as PNG files."""
import os
import time

from config.settings import CHARTS_DIR
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # matplotlib is optional at runtime; charts are then skipped
    plt = None


class ChartGenerator:
    def __init__(self, output_dir=CHARTS_DIR):
        self.output_dir = output_dir

    def _prepare_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def _available(self):
        if plt is None:
            log_error("chart", "matplotlib is not installed")
            print("Charts require matplotlib. Install it with: pip install matplotlib")
            return False
        return True

    def bar_chart(self, title, labels, values, name="bar_chart", xlabel="", ylabel=""):
        """Save a bar chart as PNG and return its path, or None on failure."""
        if not labels or not self._available():
            return None
        try:
            path = self._prepare_path(name)
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("chart", "system", path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("bar_chart", str(exc))
            print(f"Could not create the chart: {exc}")
            return None
        finally:
            plt.close("all")

    def pie_chart(self, title, labels, values, name="pie_chart"):
        """Save a pie chart as PNG and return its path, or None when there is no data."""
        if not labels or sum(values) <= 0 or not self._available():
            return None
        try:
            path = self._prepare_path(name)
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.savefig(path, format="png")
            log_operation("chart", "system", path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("pie_chart", str(exc))
            print(f"Could not create the chart: {exc}")
            return None
        finally:
            plt.close("all")

    def clean_old_charts(self, keep_days=7):
        """Delete PNG charts older than keep_days. Returns the number of removed files."""
        removed = 0
        cutoff = time.time() - keep_days * 86400
        try:
            if not os.path.isdir(self.output_dir):
                return 0
            for filename in os.listdir(self.output_dir):
                if not filename.endswith(".png"):
                    continue
                path = os.path.join(self.output_dir, filename)
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("clean_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
