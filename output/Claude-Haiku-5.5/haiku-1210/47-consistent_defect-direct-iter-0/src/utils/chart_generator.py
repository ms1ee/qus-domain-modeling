"""Statistical chart generation with matplotlib (saved as PNG files)."""
import datetime
import os

from config.settings import FILE_PATHS
from utils.logger import log_error, log_system_event


class ChartGenerator:
    """Creates bar and pie charts from query-result data and saves them as PNG."""

    def __init__(self, chart_dir):
        self.chart_dir = chart_dir

    @staticmethod
    def _pyplot():
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt

    def _save(self, plt, figure, name):
        try:
            os.makedirs(self.chart_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.chart_dir, f"{name}_{stamp}.png")
            figure.savefig(path, format="png", dpi=100)
            log_system_event("chart_generated", path)
            return path
        except Exception as exc:  # noqa: BLE001
            log_error("chart_generation", str(exc))
            return None
        finally:
            plt.close(figure)

    def bar_chart(self, data, title, name, xlabel="", ylabel=""):
        """Create a bar chart from [(label, value), ...]. Returns the PNG path or None."""
        if not data:
            log_error("chart_generation", f"no data for chart '{name}'")
            return None
        try:
            plt = self._pyplot()
        except Exception as exc:  # noqa: BLE001
            log_error("chart_generation", f"matplotlib unavailable: {exc}")
            return None
        labels = [str(label)[:20] for label, _ in data]
        values = [float(value or 0) for _, value in data]
        figure, axis = plt.subplots(figsize=(10, 6))
        axis.bar(labels, values, color="steelblue")
        axis.set_title(title)
        axis.set_xlabel(xlabel)
        axis.set_ylabel(ylabel)
        plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
        figure.tight_layout()
        return self._save(plt, figure, name)

    def pie_chart(self, data, title, name):
        """Create a pie chart from [(label, value), ...]. Returns the PNG path or None."""
        items = [(str(label), float(value or 0)) for label, value in (data or []) if value]
        if not items:
            log_error("chart_generation", f"no positive values for chart '{name}'")
            return None
        try:
            plt = self._pyplot()
        except Exception as exc:  # noqa: BLE001
            log_error("chart_generation", f"matplotlib unavailable: {exc}")
            return None
        figure, axis = plt.subplots(figsize=(8, 8))
        axis.pie([v for _, v in items], labels=[l for l, _ in items], autopct="%1.1f%%", startangle=90)
        axis.set_title(title)
        axis.axis("equal")
        figure.tight_layout()
        return self._save(plt, figure, name)


chart_generator = ChartGenerator(FILE_PATHS["chart_dir"])
