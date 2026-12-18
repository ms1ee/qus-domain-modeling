"""Statistical chart generation with matplotlib (PNG output)."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error, log_system_event

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    MATPLOTLIB_AVAILABLE = True
except ImportError:
    plt = None
    MATPLOTLIB_AVAILABLE = False


class ChartGenerator:
    def is_available(self):
        if not MATPLOTLIB_AVAILABLE:
            log_error("chart generation", "matplotlib is not installed")
            return False
        return True

    @staticmethod
    def _output_path(prefix):
        os.makedirs(FILE_PATHS["charts_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(FILE_PATHS["charts_dir"], f"{prefix}_{stamp}.png")

    def _save(self, fig, prefix):
        try:
            path = self._output_path(prefix)
            fig.savefig(path, format="png", dpi=100, bbox_inches="tight")
            log_system_event("chart generated", path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart save", f"{prefix}: {exc}")
            return None
        finally:
            plt.close(fig)

    def generate_bar_chart(self, labels, values, title, prefix, ylabel="Count"):
        """Create a horizontal bar chart and return the PNG path (or None)."""
        if not labels or not self.is_available():
            return None
        try:
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.barh([str(label) for label in labels], values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel(ylabel)
            ax.invert_yaxis()
            fig.tight_layout()
        except (ValueError, TypeError, RuntimeError) as exc:
            log_error("bar chart", f"{prefix}: {exc}")
            return None
        return self._save(fig, prefix)

    def generate_pie_chart(self, labels, values, title, prefix):
        """Create a pie chart and return the PNG path (or None)."""
        if not self.is_available():
            return None
        pairs = [(str(label), value) for label, value in zip(labels, values) if value and value > 0]
        if not pairs:
            log_error("pie chart", f"{prefix}: no data to plot")
            return None
        try:
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie([value for _, value in pairs], labels=[label for label, _ in pairs],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title(title)
            ax.axis("equal")
        except (ValueError, TypeError, RuntimeError) as exc:
            log_error("pie chart", f"{prefix}: {exc}")
            return None
        return self._save(fig, prefix)

    def generate_all_charts(self, overview, category_rows):
        """Generate the standard statistical charts from query results.

        overview: dict from statistics_service.get_overview()
        category_rows: rows from statistics_service.category_distribution()
        Returns the list of generated PNG paths.
        """
        paths = []
        frequency = [row for row in overview.get("frequency", []) if row.get("Times", 0) > 0][:10]
        if frequency:
            paths.append(self.generate_bar_chart(
                [row["BookName"] for row in frequency],
                [row["Times"] for row in frequency],
                "Top 10 Most Circulated Books", "circulation_frequency", "Times borrowed"))

        total = overview.get("total_copies", 0)
        available = overview.get("available_copies", 0)
        paths.append(self.generate_pie_chart(
            ["Available", "On loan"], [available, max(total - available, 0)],
            "Copy Availability", "copy_status"))

        if category_rows:
            paths.append(self.generate_pie_chart(
                [row["Category"] for row in category_rows],
                [row["Total"] for row in category_rows],
                "Books by Category", "category_distribution"))

        low_stock = overview.get("low_stock", [])
        if low_stock:
            paths.append(self.generate_bar_chart(
                [row["BookName"] for row in low_stock[:10]],
                [row["NumStorage"] for row in low_stock[:10]],
                "Books with Low Stock", "low_stock", "Copies in stock"))
        return [path for path in paths if path]


chart_generator = ChartGenerator()
