"""Statistical chart generation with matplotlib. Charts are saved as PNG files."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error


def _shorten(label, limit=25):
    text = str(label)
    return text if len(text) <= limit else text[: limit - 3] + "..."


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["chart_dir"]

    def _load_pyplot(self):
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            return plt
        except ImportError:
            log_error("chart", "matplotlib is not installed")
            print("Charts require matplotlib. Install it with: pip install matplotlib")
            return None
        except Exception as exc:  # noqa: BLE001
            log_error("chart", f"matplotlib failed to load: {exc}")
            return None

    def _output_path(self, prefix):
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, prefix="bar_chart"):
        """Create a bar chart and return the PNG path, or None on failure."""
        if not labels or not values or len(labels) != len(values):
            return None
        plt = self._load_pyplot()
        if plt is None:
            return None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([_shorten(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            plt.xticks(rotation=45, ha="right")
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart", f"bar chart failed: {exc}")
            return None
        finally:
            plt.close("all")

    def generate_pie_chart(self, labels, values, title, prefix="pie_chart"):
        """Create a pie chart and return the PNG path, or None on failure."""
        if not labels or not values or len(labels) != len(values) or sum(values) <= 0:
            return None
        plt = self._load_pyplot()
        if plt is None:
            return None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=[_shorten(label) for label in labels], autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
            fig.tight_layout()
            path = self._output_path(prefix)
            fig.savefig(path, format="png")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart", f"pie chart failed: {exc}")
            return None
        finally:
            plt.close("all")


chart_generator = ChartGenerator()
