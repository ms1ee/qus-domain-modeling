"""Matplotlib chart generation. Charts are saved as PNG files under data/charts."""
import os
import time
from datetime import datetime

from config.settings import CHART_DIR
from utils.logger import log_error, log_operation


class ChartGenerator:
    def __init__(self, chart_dir=CHART_DIR):
        self.chart_dir = chart_dir

    @staticmethod
    def _pyplot():
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            return plt
        except ImportError:
            log_error("chart", "matplotlib is not installed")
            return None

    def _output_path(self, prefix):
        os.makedirs(self.chart_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.chart_dir, f"{prefix}_{stamp}.png")

    def bar_chart(self, data, title, prefix="bar_chart", x_label="", y_label=""):
        """Save a bar chart of {label: value}. Returns the PNG path or None."""
        if not data:
            return None
        plt = self._pyplot()
        if plt is None:
            return None
        fig = None
        try:
            labels = [str(k) for k in data.keys()]
            values = list(data.values())
            fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.8), 5))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"bar chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("bar_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, data, title, prefix="pie_chart"):
        """Save a pie chart of {label: value}. Returns the PNG path or None."""
        if not data or sum(data.values()) <= 0:
            return None
        plt = self._pyplot()
        if plt is None:
            return None
        fig = None
        try:
            labels = [str(k) for k in data.keys()]
            values = list(data.values())
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"pie chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("pie_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def cleanup_old_charts(self, days=30):
        """Delete PNG charts older than the given number of days. Returns the count removed."""
        removed = 0
        try:
            if not os.path.isdir(self.chart_dir):
                return 0
            limit = time.time() - days * 86400
            for name in os.listdir(self.chart_dir):
                path = os.path.join(self.chart_dir, name)
                if name.endswith(".png") and os.path.getmtime(path) < limit:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("cleanup_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
