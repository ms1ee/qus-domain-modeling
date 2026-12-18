"""Statistical chart generation with matplotlib (PNG output in data/charts)."""
import os
import re
import time
from datetime import datetime

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.logger import log_error, log_system_event

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except Exception:  # matplotlib missing or unusable: charts are disabled gracefully
    plt = None


class ChartGenerator:
    """Creates bar and pie charts and saves them as PNG files."""

    def __init__(self, chart_dir=None):
        self.chart_dir = chart_dir or FILE_PATHS["chart_dir"]

    def is_available(self):
        return plt is not None

    def _build_path(self, name):
        os.makedirs(self.chart_dir, exist_ok=True)
        safe_name = re.sub(r"[^A-Za-z0-9_\-]+", "_", name) or "chart"
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.chart_dir, f"{safe_name}_{stamp}.png")

    def bar_chart(self, labels, values, title, xlabel, ylabel, name):
        """Save a bar chart and return its PNG path, or None on failure."""
        if plt is None:
            log_error("chart generation", "matplotlib is not available")
            return None
        if not labels or not values or len(labels) != len(values):
            return None
        fig = None
        try:
            width = max(6.0, 0.8 * len(labels) + 2)
            fig, ax = plt.subplots(figsize=(width, 5.5))
            bars = ax.bar(range(len(labels)), values, color="steelblue")
            ax.set_xticks(range(len(labels)))
            ax.set_xticklabels(labels, rotation=30, ha="right")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            for bar, value in zip(bars, values):
                ax.annotate(str(value), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                            ha="center", va="bottom", fontsize=8)
            fig.tight_layout()
            path = self._build_path(name)
            fig.savefig(path, format="png")
            log_system_event("chart generated", path)
            return path
        except Exception as exc:
            log_error("chart generation", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, labels, values, title, name):
        """Save a pie chart and return its PNG path, or None on failure."""
        if plt is None:
            log_error("chart generation", "matplotlib is not available")
            return None
        pairs = [(label, value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(8, 6))
            ax.pie([value for _, value in pairs], labels=[label for label, _ in pairs],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            path = self._build_path(name)
            fig.savefig(path, format="png")
            log_system_event("chart generated", path)
            return path
        except Exception as exc:
            log_error("chart generation", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def clean_old_charts(self, max_age_days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than the retention period. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            names = os.listdir(self.chart_dir)
        except OSError:
            return 0
        for name in names:
            if not name.lower().endswith(".png"):
                continue
            path = os.path.join(self.chart_dir, name)
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError:
                continue
        return removed


chart_generator = ChartGenerator()
