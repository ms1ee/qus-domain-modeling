"""Matplotlib chart generation for circulation and inventory statistics."""
import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error  # noqa: E402


class ChartGenerator:
    def __init__(self, chart_dir: str) -> None:
        self.chart_dir = chart_dir

    def _output_path(self, prefix: str) -> str:
        os.makedirs(self.chart_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.chart_dir, f"{prefix}_{stamp}.png")

    def bar_chart(self, data: dict, title: str, prefix: str = "bar_chart") -> str | None:
        """Save a bar chart (label -> value) as PNG. Returns the file path or None."""
        if not data:
            return None
        fig = None
        try:
            path = self._output_path(prefix)
            fig, ax = plt.subplots(figsize=(max(6.0, 0.8 * len(data) + 2), 5.0))
            ax.bar([str(key) for key in data.keys()], list(data.values()), color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            ax.tick_params(axis="x", labelrotation=30)
            fig.tight_layout()
            fig.savefig(path, format="png")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART_BAR", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, data: dict, title: str, prefix: str = "pie_chart") -> str | None:
        """Save a pie chart (label -> value) as PNG. Returns the file path or None."""
        if not data or sum(data.values()) <= 0:
            return None
        fig = None
        try:
            path = self._output_path(prefix)
            fig, ax = plt.subplots(figsize=(7.0, 7.0))
            ax.pie(list(data.values()), labels=[str(k) for k in data.keys()],
                   autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, format="png")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART_PIE", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)


chart_generator = ChartGenerator(FILE_PATHS["chart_dir"])
