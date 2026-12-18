"""Matplotlib chart generation for circulation and inventory statistics (saved as PNG)."""
import os
import time

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.logger import log_error, log_system_event


class ChartGenerator:
    """Creates bar and pie charts and saves them into data/charts."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    @staticmethod
    def _pyplot():
        try:
            import matplotlib

            matplotlib.use("Agg")
            import matplotlib.pyplot as plt

            return plt
        except ImportError as exc:
            log_error("CHART", f"matplotlib is not available: {exc}")
            return None

    def _output_path(self, filename):
        os.makedirs(self.output_dir, exist_ok=True)
        if not filename.lower().endswith(".png"):
            filename += ".png"
        return os.path.join(self.output_dir, filename)

    def create_bar_chart(self, labels, values, title, filename, xlabel="", ylabel=""):
        """Save a bar chart. Returns the PNG path, or None on failure."""
        if not labels or not values:
            log_error("CHART", f"no data for bar chart '{title}'")
            return None
        plt = self._pyplot()
        if plt is None:
            return None
        try:
            path = self._output_path(filename)
            fig, ax = plt.subplots(figsize=(10, 6))
            bars = ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            ax.tick_params(axis="x", rotation=45)
            for bar, value in zip(bars, values):
                ax.annotate(
                    str(value),
                    (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                    ha="center",
                    va="bottom",
                    fontsize=8,
                )
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_system_event("CHART", f"saved bar chart {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", str(exc))
            return None
        finally:
            plt.close("all")

    def create_pie_chart(self, labels, values, title, filename):
        """Save a pie chart. Returns the PNG path, or None on failure or when there is no data."""
        if not labels or not values or sum(values) <= 0:
            log_error("CHART", f"no data for pie chart '{title}'")
            return None
        plt = self._pyplot()
        if plt is None:
            return None
        try:
            path = self._output_path(filename)
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_system_event("CHART", f"saved pie chart {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", str(exc))
            return None
        finally:
            plt.close("all")

    def remove_old_charts(self, max_age_days=CHART_RETENTION_DAYS) -> int:
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            names = os.listdir(self.output_dir)
        except FileNotFoundError:
            return 0
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
            return 0
        for name in names:
            if not name.lower().endswith(".png"):
                continue
            path = os.path.join(self.output_dir, name)
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
