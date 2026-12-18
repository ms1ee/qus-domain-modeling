"""Statistical chart generation with matplotlib. Charts are saved as PNG files in data/charts."""
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def __init__(self, charts_dir=None):
        self.charts_dir = charts_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, prefix):
        os.makedirs(self.charts_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.charts_dir, f"{prefix}_{stamp}.png")

    def generate_circulation_bar_chart(self, data):
        """Bar chart of circulation frequency. data: list of {'label': str, 'value': int}."""
        if not data:
            return None
        items = data[:10]
        labels = [str(item["label"])[:20] for item in items]
        values = [int(item["value"] or 0) for item in items]
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title("Circulation Frequency (Top 10 Books)")
            ax.set_xlabel("Book title")
            ax.set_ylabel("Number of loans")
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            fig.tight_layout()
            path = self._output_path("circulation_bar")
            fig.savefig(path, format="png", dpi=100)
            log_operation("CHART", "system", f"bar chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart generation", str(exc))
            return None
        finally:
            plt.close("all")

    def generate_category_pie_chart(self, data):
        """Pie chart of book distribution. data: list of {'label': str, 'value': int}."""
        if not data:
            return None
        labels = [str(item["label"])[:20] for item in data]
        values = [int(item["value"] or 0) for item in data]
        if sum(values) <= 0:
            return None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title("Book Distribution by Category")
            ax.axis("equal")
            path = self._output_path("category_pie")
            fig.savefig(path, format="png", dpi=100)
            log_operation("CHART", "system", f"pie chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart generation", str(exc))
            return None
        finally:
            plt.close("all")

    def cleanup_old_charts(self, max_age_days=30):
        """Delete PNG chart files older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            if not os.path.isdir(self.charts_dir):
                return 0
            for name in os.listdir(self.charts_dir):
                path = os.path.join(self.charts_dir, name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("chart cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
