"""Statistical chart generation with matplotlib (PNG output in data/charts)."""
import os
import time
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    """Creates bar and pie charts from data already retrieved from the database."""

    def _output_path(self, name: str) -> str:
        os.makedirs(FILE_PATHS["charts_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(FILE_PATHS["charts_dir"], f"{name}_{stamp}.png")

    def bar_chart(self, labels, values, title: str, name: str = "bar_chart") -> str | None:
        if not labels:
            return None
        fig = None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            for index, value in enumerate(values):
                ax.annotate(str(value), (index, value), ha="center", va="bottom")
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("chart_generation", "system", f"Saved bar chart {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_generation", str(exc))
            print(f"[ERROR] Could not create chart '{title}': {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def pie_chart(self, labels, values, title: str, name: str = "pie_chart") -> str | None:
        if not labels or not values or sum(values) <= 0:
            return None
        fig = None
        try:
            path = self._output_path(name)
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[str(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("chart_generation", "system", f"Saved pie chart {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_generation", str(exc))
            print(f"[ERROR] Could not create chart '{title}': {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def clear_old_charts(self, keep_days: int = CHART_RETENTION_DAYS) -> int:
        """Delete PNG charts older than keep_days. Returns the number of files removed."""
        removed = 0
        directory = FILE_PATHS["charts_dir"]
        if not os.path.isdir(directory):
            return 0
        cutoff = time.time() - keep_days * 86400
        try:
            names = os.listdir(directory)
        except OSError as exc:
            log_error("clear_charts", str(exc))
            return 0
        for name in names:
            path = os.path.join(directory, name)
            try:
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("clear_charts", f"{path}: {exc}")
        return removed


chart_generator = ChartGenerator()
