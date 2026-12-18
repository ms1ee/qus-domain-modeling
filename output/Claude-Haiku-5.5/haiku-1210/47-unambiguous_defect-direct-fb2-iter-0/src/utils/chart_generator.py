"""Matplotlib chart generation. Charts are saved as PNG files under data/charts."""
import os
import re
import time

from config.settings import FILE_PATHS
from utils.logger import log_error, log_system_event


class ChartGenerator:
    @staticmethod
    def _pyplot():
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt

    @staticmethod
    def _output_path(name):
        os.makedirs(FILE_PATHS["charts_dir"], exist_ok=True)
        safe_name = re.sub(r"[^A-Za-z0-9_\-]+", "_", name) or "chart"
        stamp = time.strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["charts_dir"], f"{safe_name}_{stamp}.png")

    def bar_chart(self, data, title, name="bar_chart", x_label="", y_label=""):
        """Create a bar chart from {label: value}. Returns the PNG path or None."""
        if not data:
            log_system_event("chart", f"skipped empty bar chart '{title}'")
            return None
        try:
            plt = self._pyplot()
        except ImportError as exc:
            log_error("chart", f"matplotlib unavailable: {exc}")
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            labels = [str(key) for key in data.keys()]
            values = list(data.values())
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            ax.tick_params(axis="x", labelrotation=45)
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png")
            log_system_event("chart", f"bar chart saved to {path}")
            return path
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            log_error("chart", f"bar chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, data, title, name="pie_chart"):
        """Create a pie chart from {label: value}. Zero values are skipped. Returns PNG path or None."""
        values_map = {key: value for key, value in data.items() if value and value > 0}
        if not values_map:
            log_system_event("chart", f"skipped empty pie chart '{title}'")
            return None
        try:
            plt = self._pyplot()
        except ImportError as exc:
            log_error("chart", f"matplotlib unavailable: {exc}")
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(list(values_map.values()), labels=[str(k) for k in values_map.keys()],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png")
            log_system_event("chart", f"pie chart saved to {path}")
            return path
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            log_error("chart", f"pie chart failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)


chart_generator = ChartGenerator()
