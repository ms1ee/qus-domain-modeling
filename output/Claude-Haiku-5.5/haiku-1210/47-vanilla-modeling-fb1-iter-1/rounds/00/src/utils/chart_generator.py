"""Statistical chart generation with matplotlib (saved as PNG)."""
import datetime as dt
import os
import time

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    MATPLOTLIB_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on environment
    plt = None
    MATPLOTLIB_AVAILABLE = False


class ChartGenerator:
    def _output_path(self, name):
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["charts_dir"], f"{name}_{stamp}.png")

    def _save_figure(self, fig, name):
        try:
            os.makedirs(FILE_PATHS["charts_dir"], exist_ok=True)
            path = self._output_path(name)
            fig.savefig(path, format="png", bbox_inches="tight")
            log_operation("CHART", "system", f"Chart saved: {path}")
            return path
        except (OSError, ValueError) as exc:
            log_error("save_chart", str(exc))
            return None
        finally:
            plt.close(fig)

    def generate_bar_chart(self, labels, values, title, name="bar_chart"):
        """Create a bar chart PNG. Returns the file path or None."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("bar_chart", "matplotlib is not installed")
            return None
        if not labels or not values or len(labels) != len(values):
            return None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            positions = list(range(len(labels)))
            ax.bar(positions, values, color="steelblue")
            ax.set_xticks(positions)
            ax.set_xticklabels([str(label)[:20] for label in labels], rotation=45, ha="right")
            ax.set_title(title)
            ax.set_ylabel("Count")
            fig.tight_layout()
            return self._save_figure(fig, name)
        except Exception as exc:
            plt.close("all")
            log_error("bar_chart", str(exc))
            return None

    def generate_pie_chart(self, labels, values, title, name="pie_chart"):
        """Create a pie chart PNG. Returns the file path or None."""
        if not MATPLOTLIB_AVAILABLE:
            log_error("pie_chart", "matplotlib is not installed")
            return None
        pairs = [(str(label), value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            return None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie([v for _, v in pairs], labels=[l for l, _ in pairs], autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            return self._save_figure(fig, name)
        except Exception as exc:
            plt.close("all")
            log_error("pie_chart", str(exc))
            return None

    def clear_old_charts(self, days=CHART_RETENTION_DAYS) -> int:
        """Delete PNG charts older than the retention period. Returns the number removed."""
        removed = 0
        cutoff = time.time() - days * 24 * 60 * 60
        try:
            directory = FILE_PATHS["charts_dir"]
            if not os.path.isdir(directory):
                return 0
            for filename in os.listdir(directory):
                path = os.path.join(directory, filename)
                if filename.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("clear_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
