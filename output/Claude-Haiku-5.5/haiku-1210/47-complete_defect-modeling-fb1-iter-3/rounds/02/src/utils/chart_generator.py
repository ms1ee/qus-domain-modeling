"""Statistical chart generation with matplotlib, saved as PNG under data/charts."""
import os
import time

from config.settings import FILE_PATHS
from utils.logger import log_error, log_system_event


class ChartGenerator:
    """Creates bar and pie charts from query results."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    @staticmethod
    def _load_pyplot():
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        return plt

    def _target_path(self, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def _save(self, name, title, draw):
        try:
            plt = self._load_pyplot()
        except ImportError as exc:
            log_error("CHART", f"matplotlib is not available: {exc}")
            return None
        fig = None
        try:
            path = self._target_path(name)
            fig, ax = plt.subplots(figsize=(9, 6))
            draw(ax)
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_system_event("CHART", f"Saved chart {path}")
            return path
        except Exception as exc:  # charts must never crash the application
            log_error("CHART", f"{name}: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def bar_chart(self, labels, values, title, name="bar_chart"):
        if not labels or not values:
            return None

        def draw(ax):
            ax.bar(labels, values, color="steelblue")
            ax.set_ylabel("Count")
            ax.tick_params(axis="x", labelrotation=45)

        return self._save(name, title, draw)

    def pie_chart(self, labels, values, title, name="pie_chart"):
        pairs = [(label, value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            return None

        def draw(ax):
            ax.pie(
                [value for _, value in pairs],
                labels=[label for label, _ in pairs],
                autopct="%1.1f%%",
                startangle=90,
            )
            ax.axis("equal")

        return self._save(name, title, draw)

    def cleanup_old_charts(self, max_age_days=30):
        """Delete PNG charts older than ``max_age_days``; return the count removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            for file_name in os.listdir(self.output_dir):
                if not file_name.endswith(".png"):
                    continue
                full_path = os.path.join(self.output_dir, file_name)
                if os.path.getmtime(full_path) < cutoff:
                    os.remove(full_path)
                    removed += 1
        except OSError as exc:
            log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
