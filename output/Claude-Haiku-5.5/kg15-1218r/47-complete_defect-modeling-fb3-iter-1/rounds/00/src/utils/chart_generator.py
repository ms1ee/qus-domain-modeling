"""Statistical chart generation with matplotlib (PNG output in data/charts)."""

import datetime
import os
import time

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS, ensure_directories
from utils.logger import log_error, log_system_event

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    MATPLOTLIB_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on environment
    plt = None
    MATPLOTLIB_AVAILABLE = False


class ChartGenerator:
    def _output_path(self, name):
        ensure_directories()
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(FILE_PATHS["charts_dir"], f"{name}_{stamp}.png")

    def generate_bar_chart(self, data, title, name="bar_chart", xlabel="", ylabel=""):
        """Save a bar chart of {label: value}. Returns the PNG path or None."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("chart generation", "matplotlib is not installed")
            return None
        if not data:
            return None
        labels = [str(key) for key in data.keys()]
        values = list(data.values())
        fig, ax = plt.subplots(figsize=(max(6, 0.8 * len(labels) + 2), 5))
        try:
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            for tick in ax.get_xticklabels():
                tick.set_rotation(30)
                tick.set_ha("right")
            for index, value in enumerate(values):
                ax.text(index, value, str(value), ha="center", va="bottom")
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png")
            log_system_event("chart generated", path)
            return path
        except Exception as exc:
            log_error("chart generation", str(exc))
            return None
        finally:
            plt.close(fig)

    def generate_pie_chart(self, data, title, name="pie_chart"):
        """Save a pie chart of {label: value}. Returns the PNG path or None."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("chart generation", "matplotlib is not installed")
            return None
        items = [(str(k), v) for k, v in data.items() if v and v > 0]
        if not items:
            return None
        labels = [item[0] for item in items]
        values = [item[1] for item in items]
        fig, ax = plt.subplots(figsize=(7, 7))
        try:
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            path = self._output_path(name)
            fig.savefig(path, format="png")
            log_system_event("chart generated", path)
            return path
        except Exception as exc:
            log_error("chart generation", str(exc))
            return None
        finally:
            plt.close(fig)

    def clean_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than the retention period. Returns the number removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            names = os.listdir(FILE_PATHS["charts_dir"])
        except OSError as exc:
            log_error("chart cleanup", str(exc))
            return 0
        for name in names:
            if not name.lower().endswith(".png"):
                continue
            path = os.path.join(FILE_PATHS["charts_dir"], name)
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("chart cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
