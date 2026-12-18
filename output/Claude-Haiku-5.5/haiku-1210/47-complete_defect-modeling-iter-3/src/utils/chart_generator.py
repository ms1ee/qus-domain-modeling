"""Statistical chart generation with matplotlib (PNG output to data/charts)."""
import os
import time
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")  # headless rendering
    import matplotlib.pyplot as plt

    MATPLOTLIB_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on environment
    plt = None
    MATPLOTLIB_AVAILABLE = False


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def _check_ready(self, data):
        if not MATPLOTLIB_AVAILABLE:
            log_error("chart", "matplotlib is not installed")
            print("[Chart] matplotlib is not installed; charts cannot be generated.")
            return False
        if not data:
            print("[Chart] There is no data to chart yet.")
            return False
        return True

    def bar_chart_circulation(self, data, title="Top Books by Circulation Frequency"):
        """Bar chart. data: list of (label, value). Returns the PNG path or None."""
        if not self._check_ready(data):
            return None
        fig = None
        try:
            labels = [str(item[0]) for item in data]
            values = [item[1] for item in data]
            fig, ax = plt.subplots(figsize=(10, 6))
            bars = ax.bar(labels, values, color="steelblue")
            for bar, value in zip(bars, values):
                ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                        str(value), ha="center", va="bottom")
            ax.set_title(title)
            ax.set_xlabel("Book")
            ax.set_ylabel("Times borrowed")
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            path = self._output_path("circulation_bar")
            fig.savefig(path, format="png")
            log_operation("chart", "admin", f"bar chart saved: {path}")
            return path
        except Exception as exc:  # chart failures must not stop the program
            log_error("chart_bar", str(exc))
            print(f"[Chart] Could not generate the bar chart: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart_category(self, data, title="Books by Category"):
        """Pie chart. data: list of (label, count). Returns the PNG path or None."""
        if not self._check_ready(data):
            return None
        fig = None
        try:
            labels = [str(item[0]) for item in data]
            values = [item[1] for item in data]
            if sum(values) <= 0:
                print("[Chart] Total value is zero; no pie chart produced.")
                return None
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            path = self._output_path("category_pie")
            fig.savefig(path, format="png")
            log_operation("chart", "admin", f"pie chart saved: {path}")
            return path
        except Exception as exc:
            log_error("chart_pie", str(exc))
            print(f"[Chart] Could not generate the pie chart: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def clear_old_charts(self, days=30):
        """Delete PNG charts older than the given number of days. Returns the count removed."""
        removed = 0
        try:
            if not os.path.isdir(self.output_dir):
                return 0
            cutoff = time.time() - days * 24 * 60 * 60
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
