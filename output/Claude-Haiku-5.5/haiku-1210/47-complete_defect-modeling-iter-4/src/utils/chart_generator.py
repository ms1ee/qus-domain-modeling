"""Statistical chart generation with matplotlib. Charts are saved as PNG files."""
import os
import time
from datetime import datetime

from config import settings
from utils.logger import log_error


class ChartGenerator:
    """Creates bar and pie charts from query results."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or settings.CHARTS_DIR

    def _pyplot(self):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt

    def _build_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def bar_chart(self, labels, values, title, prefix):
        """Create a bar chart and return the PNG path, or None on failure or no data."""
        if not labels or not values:
            return None
        try:
            plt = self._pyplot()
            fig, ax = plt.subplots(figsize=(10, 6))
            positions = list(range(len(values)))
            ax.bar(positions, values, color="steelblue")
            ax.set_xticks(positions)
            ax.set_xticklabels([str(label)[:20] for label in labels], rotation=30, ha="right")
            ax.set_title(title)
            ax.set_ylabel("Count")
            for position, value in zip(positions, values):
                ax.annotate(str(value), (position, value), ha="center", va="bottom")
            fig.tight_layout()
            path = self._build_path(prefix)
            fig.savefig(path, format="png")
            plt.close(fig)
            return path
        except Exception as exc:
            log_error("bar_chart", str(exc))
            return None

    def pie_chart(self, labels, values, title, prefix):
        """Create a pie chart and return the PNG path, or None on failure or no data."""
        pairs = [(str(l), v) for l, v in zip(labels, values) if v]
        if not pairs:
            return None
        try:
            plt = self._pyplot()
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie([v for _, v in pairs], labels=[l[:25] for l, _ in pairs],
                   autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            path = self._build_path(prefix)
            fig.savefig(path, format="png")
            plt.close(fig)
            return path
        except Exception as exc:
            log_error("pie_chart", str(exc))
            return None

    def cleanup_old_charts(self, days=settings.CHART_RETENTION_DAYS):
        """Delete PNG charts older than the retention period. Returns number removed."""
        removed = 0
        cutoff = time.time() - days * 24 * 60 * 60
        try:
            if not os.path.isdir(self.output_dir):
                return 0
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("cleanup_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
