"""Statistical chart generation with matplotlib (PNG output)."""
import os
from datetime import datetime

from config.settings import CHARTS_DIR
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # matplotlib missing: chart functions return None
    plt = None


class ChartGenerator:
    def __init__(self, output_dir=CHARTS_DIR):
        self.output_dir = output_dir

    @staticmethod
    def _shorten(label, length=25) -> str:
        text = str(label)
        return text if len(text) <= length else text[: length - 3] + "..."

    def _output_path(self, name) -> str:
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def _save(self, fig, name):
        try:
            path = self._output_path(name)
            fig.savefig(path, format="png", dpi=100, bbox_inches="tight")
            log_operation("chart_generated", "system", f"{name} -> {path}")
            return path
        except Exception as exc:
            log_error("chart_save", str(exc))
            return None
        finally:
            plt.close(fig)

    def bar_chart_circulation(self, data, title="Circulation Frequency by Book"):
        """data: iterable of (label, count). Saves a vertical bar chart and returns the PNG path."""
        if plt is None:
            log_error("chart", "matplotlib is not installed")
            return None
        items = [(str(label), int(value)) for label, value in data if int(value) > 0]
        if not items:
            return None
        labels = [self._shorten(label) for label, _ in items]
        values = [value for _, value in items]
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            positions = list(range(len(values)))
            ax.bar(positions, values, color="#4C72B0")
            ax.set_xticks(positions)
            ax.set_xticklabels(labels, rotation=45, ha="right")
            ax.set_ylabel("Times borrowed")
            ax.set_title(title)
            for position, value in zip(positions, values):
                ax.text(position, value, str(value), ha="center", va="bottom")
            fig.tight_layout()
        except Exception as exc:
            log_error("chart_bar", str(exc))
            return None
        return self._save(fig, "circulation_bar")

    def pie_chart_category(self, data, title="Book Distribution by Category"):
        """data: iterable of (category, count). Saves a pie chart and returns the PNG path."""
        if plt is None:
            log_error("chart", "matplotlib is not installed")
            return None
        items = [(str(label), int(value)) for label, value in data if int(value) > 0]
        if not items:
            return None
        labels = [self._shorten(label, 20) for label, _ in items]
        values = [value for _, value in items]
        try:
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
        except Exception as exc:
            log_error("chart_pie", str(exc))
            return None
        return self._save(fig, "category_pie")

    def bar_chart_low_stock(self, data, title="Books with Insufficient Stock"):
        """data: iterable of (title, stock). Saves a horizontal bar chart and returns the PNG path."""
        if plt is None:
            log_error("chart", "matplotlib is not installed")
            return None
        items = [(str(label), int(value)) for label, value in data]
        if not items:
            return None
        labels = [self._shorten(label) for label, _ in items]
        values = [value for _, value in items]
        try:
            fig, ax = plt.subplots(figsize=(9, max(3, 0.5 * len(items) + 2)))
            ax.barh(range(len(values)), values, color="#DD8452")
            ax.set_yticks(range(len(values)))
            ax.set_yticklabels(labels)
            ax.invert_yaxis()
            ax.set_xlabel("Stock quantity")
            ax.set_title(title)
            fig.tight_layout()
        except Exception as exc:
            log_error("chart_low_stock", str(exc))
            return None
        return self._save(fig, "low_stock_bar")


chart_generator = ChartGenerator()
