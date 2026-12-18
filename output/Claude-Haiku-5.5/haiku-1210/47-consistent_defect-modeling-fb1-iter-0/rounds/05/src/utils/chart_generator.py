"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""
import os
from datetime import datetime

from config.settings import CHART_DIR
from utils.logger import log_error, log_system_event


class ChartGenerator:
    def __init__(self, output_dir=CHART_DIR):
        self.output_dir = output_dir

    @staticmethod
    def _pyplot():
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt

    def _output_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def bar_chart(self, labels, values, title, prefix="bar_chart", xlabel="", ylabel="Count"):
        """Create a bar chart and return the PNG path, or None on failure."""
        if not labels:
            return None
        fig = None
        try:
            plt = self._pyplot()
            fig, ax = plt.subplots(figsize=(max(6.0, 0.8 * len(labels) + 2), 5))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            for tick in ax.get_xticklabels():
                tick.set_rotation(30)
                tick.set_ha("right")
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png", dpi=100)
            log_system_event("chart generated", path)
            return path
        except Exception as exc:
            log_error("chart generation", f"{type(exc).__name__}: {exc}")
            return None
        finally:
            if fig is not None:
                import matplotlib.pyplot as plt_close
                plt_close.close(fig)

    def pie_chart(self, labels, values, title, prefix="pie_chart"):
        """Create a pie chart (zero slices omitted) and return the PNG path, or None."""
        pairs = [(str(label), value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            return None
        fig = None
        try:
            plt = self._pyplot()
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie([value for _, value in pairs], labels=[label for label, _ in pairs],
                   autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png", dpi=100)
            log_system_event("chart generated", path)
            return path
        except Exception as exc:
            log_error("chart generation", f"{type(exc).__name__}: {exc}")
            return None
        finally:
            if fig is not None:
                import matplotlib.pyplot as plt_close
                plt_close.close(fig)


chart_generator = ChartGenerator()
