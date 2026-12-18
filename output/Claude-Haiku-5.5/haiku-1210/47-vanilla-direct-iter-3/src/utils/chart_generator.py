"""Matplotlib chart generation for statistics. Charts are saved as PNG files."""
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _output_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    @staticmethod
    def _clean_data(data):
        labels, values = [], []
        for label, value in (data or {}).items():
            try:
                number = float(value)
            except (TypeError, ValueError):
                continue
            if number < 0:
                continue
            labels.append(str(label))
            values.append(number)
        return labels, values

    def generate_bar_chart(self, data, title, prefix="bar_chart"):
        """Save a bar chart of label -> value. Returns the PNG path or None."""
        labels, values = self._clean_data(data)
        if not labels:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png", dpi=100)
            log_operation("CHART", "system", f"bar chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART bar", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, data, title, prefix="pie_chart"):
        """Save a pie chart of label -> value. Returns the PNG path or None."""
        labels, values = self._clean_data(data)
        pairs = [(label, value) for label, value in zip(labels, values) if value > 0]
        if not pairs:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie([v for _, v in pairs], labels=[l for l, _ in pairs],
                   autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            path = self._output_path(prefix)
            fig.savefig(path, format="png", dpi=100)
            log_operation("CHART", "system", f"pie chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART pie", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def remove_old_charts(self, max_age_days=30):
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            for name in os.listdir(self.output_dir):
                if not name.lower().endswith(".png"):
                    continue
                full_path = os.path.join(self.output_dir, name)
                if os.path.getmtime(full_path) < cutoff:
                    os.remove(full_path)
                    removed += 1
        except OSError as exc:
            log_error("CHART cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
