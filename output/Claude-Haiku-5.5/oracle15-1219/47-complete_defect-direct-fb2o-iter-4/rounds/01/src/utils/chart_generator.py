"""Statistical chart generation with matplotlib. Charts are saved as PNG files in data/charts."""
import os
import time

from config.settings import FILE_PATHS
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # matplotlib is required, but the system must not crash without it
    plt = None


class ChartGenerator:
    def __init__(self):
        self.charts_dir = FILE_PATHS["charts_dir"]

    def _output_path(self, name):
        os.makedirs(self.charts_dir, exist_ok=True)
        safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in name)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.charts_dir, f"{safe_name}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, filename="bar_chart"):
        return self._draw(labels, values, title, filename, kind="bar")

    def generate_pie_chart(self, labels, values, title, filename="pie_chart"):
        return self._draw(labels, values, title, filename, kind="pie")

    def _draw(self, labels, values, title, filename, kind):
        if plt is None:
            print("matplotlib is not installed; charts are unavailable.")
            return None
        if not labels or not values or sum(values) <= 0:
            print("No data available for this chart.")
            return None
        fig = None
        try:
            path = self._output_path(filename)
            fig, ax = plt.subplots(figsize=(10, 6))
            if kind == "bar":
                ax.bar(labels, values, color="steelblue")
                ax.set_ylabel("Count")
                plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
            else:
                ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
                ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, format="png")
            log_operation("CHART", "system", f"{kind} chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", str(exc))
            print(f"Chart generation failed: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def cleanup_old_charts(self, days=30):
        """Delete PNG charts older than the given number of days. Returns the count removed."""
        import glob

        removed = 0
        cutoff = time.time() - days * 24 * 60 * 60
        for path in glob.glob(os.path.join(self.charts_dir, "*.png")):
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as exc:
                log_error("CHART_CLEANUP", str(exc))
        return removed


chart_generator = ChartGenerator()
