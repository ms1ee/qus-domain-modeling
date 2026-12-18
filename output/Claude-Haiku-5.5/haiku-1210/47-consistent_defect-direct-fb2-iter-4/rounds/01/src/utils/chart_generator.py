"""Matplotlib chart generation for circulation and inventory statistics."""

import datetime
import os
import time

from config.settings import FILE_PATHS
from utils.logger import log_error, log_system_event


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _output_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    @staticmethod
    def _load_pyplot():
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        return plt

    def _render(self, name, draw):
        """Call draw(plt) to build a figure, save it as PNG and return the path (or None)."""
        try:
            plt = self._load_pyplot()
        except ImportError:
            log_error("chart", "matplotlib is not installed")
            return None
        try:
            path = self._output_path(name)
            figure = draw(plt)
            figure.savefig(path, format="png", dpi=100)
            log_system_event("chart_generated", path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart", f"{name}: {exc}")
            return None
        finally:
            plt.close("all")

    def bar_chart(self, labels, values, title, name="bar_chart", ylabel="Count"):
        if not labels:
            return None

        def draw(plt):
            figure, axis = plt.subplots(figsize=(10, 6))
            axis.bar(labels, values, color="steelblue")
            axis.set_title(title)
            axis.set_ylabel(ylabel)
            axis.tick_params(axis="x", labelrotation=30)
            figure.tight_layout()
            return figure

        return self._render(name, draw)

    def pie_chart(self, labels, values, title, name="pie_chart"):
        if not labels or not values or sum(values) <= 0:
            return None

        def draw(plt):
            figure, axis = plt.subplots(figsize=(8, 8))
            axis.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            axis.set_title(title)
            axis.axis("equal")
            figure.tight_layout()
            return figure

        return self._render(name, draw)

    def clean_old_charts(self, days=30):
        """Delete PNG charts older than the given number of days; return the count removed."""
        if not os.path.isdir(self.output_dir):
            return 0
        cutoff = time.time() - days * 86400
        removed = 0
        for filename in os.listdir(self.output_dir):
            if not filename.endswith(".png"):
                continue
            path = os.path.join(self.output_dir, filename)
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("chart_cleanup", f"{path}: {exc}")
        return removed


chart_generator = ChartGenerator()
