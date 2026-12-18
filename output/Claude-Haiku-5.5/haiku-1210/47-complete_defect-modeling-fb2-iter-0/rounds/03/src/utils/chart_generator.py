"""Statistical chart generation with matplotlib (PNG output in data/charts)."""

import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS, ensure_directories  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def _build_path(self, name: str) -> str:
        ensure_directories()
        safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name) or "chart"
        stamp = time.strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["charts_dir"], f"{safe}_{stamp}.png")

    def generate_bar_chart(self, data: dict, title: str, filename: str,
                           xlabel: str = "", ylabel: str = "") -> str | None:
        if not data:
            return None
        fig = None
        try:
            labels = [str(key) for key in data.keys()]
            values = list(data.values())
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            fig.tight_layout()
            path = self._build_path(filename)
            fig.savefig(path, format="png")
            log_operation("CHART", "system", f"bar chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("generate_bar_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, data: dict, title: str, filename: str) -> str | None:
        if not data:
            return None
        fig = None
        try:
            labels = [str(key) for key in data.keys()]
            values = list(data.values())
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            path = self._build_path(filename)
            fig.savefig(path, format="png")
            log_operation("CHART", "system", f"pie chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("generate_pie_chart", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def cleanup_old_charts(self, max_age_days: int = CHART_RETENTION_DAYS) -> int:
        """Delete PNG charts older than the retention period. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        directory = FILE_PATHS["charts_dir"]
        try:
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("cleanup_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
