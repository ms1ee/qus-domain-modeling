"""Statistical chart generation with matplotlib, saved as PNG files."""
import datetime
import os
import time

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.logger import log_error

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # pragma: no cover - depends on the environment
    plt = None


class ChartGenerator:
    """Creates bar and pie charts from data already queried from the database."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _save(self, figure, name):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(self.output_dir, f"{name}_{stamp}.png")
        figure.savefig(path, format="png", dpi=100)
        return path

    def circulation_bar_chart(self, data):
        """Bar chart. ``data`` is a list of (label, value). Returns the PNG path or None."""
        if plt is None or not data:
            return None
        labels = [str(label) for label, _ in data]
        values = [value for _, value in data]
        figure, axis = plt.subplots(figsize=(10, 6))
        try:
            axis.bar(labels, values, color="steelblue")
            axis.set_title("Circulation Frequency by Book")
            axis.set_xlabel("Book")
            axis.set_ylabel("Times circulated")
            plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
            figure.tight_layout()
            return self._save(figure, "circulation_bar")
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART_BAR", str(exc))
            return None
        finally:
            plt.close(figure)

    def status_pie_chart(self, data, title="Book Copy Status"):
        """Pie chart. ``data`` is a list of (label, value). Returns the PNG path or None."""
        if plt is None:
            return None
        data = [(label, value) for label, value in data if value > 0]
        if not data:
            return None
        figure, axis = plt.subplots(figsize=(7, 7))
        try:
            axis.pie(
                [value for _, value in data],
                labels=[label for label, _ in data],
                autopct="%1.1f%%",
                startangle=90,
            )
            axis.set_title(title)
            axis.axis("equal")
            return self._save(figure, "status_pie")
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART_PIE", str(exc))
            return None
        finally:
            plt.close(figure)

    def cleanup_old_charts(self, days=CHART_RETENTION_DAYS):
        """Remove PNG charts older than ``days``. Returns the number removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            names = os.listdir(self.output_dir)
        except OSError:
            return 0
        for name in names:
            if not name.endswith(".png"):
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
