"""Statistical chart generation with matplotlib (PNG output to data/charts)."""

import datetime
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS, ensure_directories  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def _short(label, width=20):
    text = str(label)
    return text if len(text) <= width else text[: width - 2] + ".."


class ChartGenerator:
    """Creates bar and pie charts from data supplied by the statistics service."""

    def _output_path(self, prefix):
        ensure_directories()
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(FILE_PATHS["chart_dir"], f"{prefix}_{stamp}.png")

    def bar_chart(self, labels, values, title, prefix="bar_chart", ylabel="Count"):
        """Save a bar chart as PNG and return its path (None on failure)."""
        if not labels:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(max(6.0, 0.7 * len(labels) + 2), 5.0))
            bars = ax.bar([_short(label) for label in labels], values, color="steelblue")
            for bar, value in zip(bars, values):
                ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(), str(value),
                        ha="center", va="bottom", fontsize=8)
            ax.set_title(title)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png", dpi=100)
            log_system_event("CHART_CREATED", path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("bar_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, labels, values, title, prefix="pie_chart"):
        """Save a pie chart as PNG and return its path (None on failure or empty data)."""
        if not labels or sum(values) <= 0:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(6.5, 6.5))
            ax.pie(values, labels=[_short(label) for label in labels], autopct="%1.1f%%",
                   startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png", dpi=100)
            log_system_event("CHART_CREATED", path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("pie_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_circulation_charts(self, frequency_pairs, availability):
        """Create the standard statistics charts.

        frequency_pairs: list of (title, count) tuples.
        availability: dict of label -> count for the pie chart.
        """
        paths = []
        bar_path = self.bar_chart(
            [title for title, _ in frequency_pairs],
            [count for _, count in frequency_pairs],
            "Circulation frequency (top books)",
            prefix="circulation_frequency",
            ylabel="Times borrowed",
        )
        if bar_path:
            paths.append(bar_path)
        pie_path = self.pie_chart(list(availability.keys()), list(availability.values()),
                                  "Copies: available vs on loan", prefix="availability")
        if pie_path:
            paths.append(pie_path)
        return paths

    def cleanup_old_charts(self, days=30):
        """Delete PNG charts older than the given number of days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - days * 86400
        try:
            for name in os.listdir(FILE_PATHS["chart_dir"]):
                if not name.lower().endswith(".png"):
                    continue
                path = os.path.join(FILE_PATHS["chart_dir"], name)
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("cleanup_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
