"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # matplotlib is optional at runtime; charts are simply unavailable
    plt = None


class ChartGenerator:
    def __init__(self):
        self.output_dir = FILE_PATHS["charts_dir"]

    def _output_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def generate_bar_chart(self, data, title, prefix, ylabel="Count"):
        """data: list of (label, value). Returns the PNG path or None."""
        if plt is None:
            log_error("chart", "matplotlib is not installed")
            return None
        cleaned = [(str(label)[:30], value or 0) for label, value in data]
        if not cleaned:
            return None
        figure = None
        try:
            path = self._output_path(prefix)
            figure, axis = plt.subplots(figsize=(10, 6))
            labels = [item[0] for item in cleaned]
            values = [item[1] for item in cleaned]
            axis.bar(labels, values, color="steelblue")
            axis.set_title(title)
            axis.set_ylabel(ylabel)
            plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
            figure.tight_layout()
            figure.savefig(path, format="png", dpi=100)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_bar", str(exc))
            return None
        finally:
            if figure is not None:
                plt.close(figure)

    def generate_pie_chart(self, data, title, prefix):
        """data: list of (label, value). Returns the PNG path or None."""
        if plt is None:
            log_error("chart", "matplotlib is not installed")
            return None
        cleaned = [(str(label)[:30], value) for label, value in data if (value or 0) > 0]
        if not cleaned:
            return None
        figure = None
        try:
            path = self._output_path(prefix)
            figure, axis = plt.subplots(figsize=(8, 8))
            labels = [item[0] for item in cleaned]
            values = [item[1] for item in cleaned]
            axis.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            axis.axis("equal")
            axis.set_title(title)
            figure.tight_layout()
            figure.savefig(path, format="png", dpi=100)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_pie", str(exc))
            return None
        finally:
            if figure is not None:
                plt.close(figure)


chart_generator = ChartGenerator()
