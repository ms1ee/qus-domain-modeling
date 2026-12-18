"""Matplotlib chart generation for circulation statistics (saved as PNG)."""

import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts and saves them as PNG files."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _build_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def bar_chart(self, labels, values, title, prefix="bar_chart", x_label="", y_label=""):
        """Create a bar chart. Returns the PNG path or None on failure."""
        if not labels:
            return None
        try:
            path = self._build_path(prefix)
            fig, ax = plt.subplots(figsize=(10, 6))
            bars = ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            ax.tick_params(axis="x", rotation=45)
            for bar, value in zip(bars, values):
                ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(), str(value),
                        ha="center", va="bottom")
            fig.tight_layout()
            fig.savefig(path, format="png")
            plt.close(fig)
            log_system_event("CHART_CREATED", path)
            return path
        except Exception as exc:  # chart failures must not crash the program
            log_error("bar_chart", str(exc))
            return None

    def pie_chart(self, labels, values, title, prefix="pie_chart"):
        """Create a pie chart. Returns the PNG path or None on failure."""
        pairs = [(label, value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            return None
        try:
            path = self._build_path(prefix)
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie([v for _, v in pairs], labels=[str(l) for l, _ in pairs],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            fig.savefig(path, format="png")
            plt.close(fig)
            log_system_event("CHART_CREATED", path)
            return path
        except Exception as exc:
            log_error("pie_chart", str(exc))
            return None

    def cleanup_old_charts(self, max_age_days=30):
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            names = os.listdir(self.output_dir)
        except OSError as exc:
            log_error("cleanup_old_charts", str(exc))
            return 0
        for name in names:
            path = os.path.join(self.output_dir, name)
            try:
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("cleanup_old_charts", f"{path}: {exc}")
        return removed


chart_generator = ChartGenerator()
