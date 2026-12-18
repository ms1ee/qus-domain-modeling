"""Matplotlib chart generation. Charts are saved as PNG files under data/images."""
import datetime
import os
import time

from config.settings import FILE_PATHS
from utils.logger import log_error, log_system_event

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # pragma: no cover - matplotlib is a declared dependency
    plt = None


class ChartGenerator:
    """Builds bar and pie charts from (label, value) pairs."""

    def __init__(self, output_dir: str | None = None) -> None:
        self.output_dir = output_dir or FILE_PATHS["image_dir"]

    def _output_path(self, prefix: str) -> str:
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def generate_bar_chart(self, items, title: str, prefix: str = "bar_chart",
                           x_label: str = "", y_label: str = "") -> str | None:
        """items: list of (label, numeric value). Returns the PNG path or None."""
        if plt is None:
            log_error("chart_generation", "matplotlib is not installed")
            return None
        if not items:
            return None
        fig = None
        try:
            labels = [str(label) for label, _ in items]
            values = [value for _, value in items]
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)
            ax.tick_params(axis="x", rotation=45)
            for label in ax.get_xticklabels():
                label.set_ha("right")
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png", dpi=100)
            log_system_event("chart_generated", path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_generation", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def generate_pie_chart(self, items, title: str, prefix: str = "pie_chart") -> str | None:
        """items: list of (label, numeric value). Zero-valued slices are skipped."""
        if plt is None:
            log_error("chart_generation", "matplotlib is not installed")
            return None
        filtered = [(str(label), value) for label, value in items if value and value > 0]
        if not filtered:
            return None
        fig = None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie([value for _, value in filtered], labels=[label for label, _ in filtered],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            path = self._output_path(prefix)
            fig.savefig(path, format="png", dpi=100)
            log_system_event("chart_generated", path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_generation", str(exc))
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def cleanup_old_charts(self, max_age_days: int = 30) -> int:
        """Delete PNG charts older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            names = os.listdir(self.output_dir)
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
            return 0
        for name in names:
            path = os.path.join(self.output_dir, name)
            try:
                if name.endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
