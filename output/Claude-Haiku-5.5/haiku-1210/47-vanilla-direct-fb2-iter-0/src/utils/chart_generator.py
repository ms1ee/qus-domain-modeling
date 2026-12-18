"""Statistical chart generation with matplotlib. Charts are saved as PNG files."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error, log_operation


class ChartGenerator:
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
            log_error("chart", f"matplotlib is not available: {exc}")
            return None

    def _output_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    @staticmethod
    def _shorten(label, limit=22):
        text = str(label)
        return text if len(text) <= limit else text[:limit - 3] + "..."

    def generate_bar_chart(self, items, title, prefix, xlabel="", ylabel=""):
        """items: list of (label, value). Returns the PNG path or None."""
        items = [(str(label), value) for label, value in items if value]
        if not items:
            return None
        plt = self._pyplot()
        if plt is None:
            return None
        fig = None
        try:
            labels = [self._shorten(label) for label, _ in items]
            values = [value for _, value in items]
            fig, ax = plt.subplots(figsize=(10, 6))
            bars = ax.bar(labels, values, color="steelblue")
            for bar, value in zip(bars, values):
                ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(), str(value),
                        ha="center", va="bottom")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"bar chart saved to {path}")
            return path
        except Exception as exc:  # chart failures must not crash the program
            log_error("chart", repr(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, items, title, prefix):
        """items: list of (label, value). Returns the PNG path or None."""
        items = [(str(label), value) for label, value in items if value]
        if not items:
            return None
        plt = self._pyplot()
        if plt is None:
            return None
        fig = None
        try:
            labels = [self._shorten(label) for label, _ in items]
            values = [value for _, value in items]
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png")
            log_operation("chart", "system", f"pie chart saved to {path}")
            return path
        except Exception as exc:
            log_error("chart", repr(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)


chart_generator = ChartGenerator()
