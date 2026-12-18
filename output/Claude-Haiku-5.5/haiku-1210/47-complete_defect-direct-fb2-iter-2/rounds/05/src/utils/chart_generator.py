"""Statistical chart generation with matplotlib (saved as PNG)."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error, log_system_event


def _truncate(text, limit=25):
    text = "-" if text is None else str(text)
    return text if len(text) <= limit else text[: limit - 3] + "..."


class ChartGenerator:
    def __init__(self):
        self.chart_dir = FILE_PATHS["chart_dir"]

    def _load_pyplot(self):
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            return plt
        except ImportError as exc:
            log_error("CHART", f"matplotlib unavailable: {exc}")
            return None

    def _output_path(self, prefix):
        os.makedirs(self.chart_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.chart_dir, f"{prefix}_{stamp}.png")

    def generate_bar_chart(self, labels, values, title, prefix="bar_chart"):
        """Create a bar chart and return the PNG path, or None on failure."""
        if not labels or not values:
            return None
        plt = self._load_pyplot()
        if plt is None:
            return None
        try:
            path = self._output_path(prefix)
            fig, ax = plt.subplots(figsize=(10, 6))
            positions = range(len(labels))
            ax.bar(positions, values, color="#4C72B0")
            ax.set_xticks(list(positions))
            ax.set_xticklabels(labels, rotation=45, ha="right")
            ax.set_title(title)
            ax.set_ylabel("Count")
            ax.grid(axis="y", linestyle="--", alpha=0.5)
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=100)
            plt.close(fig)
            log_system_event("CHART_CREATED", path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", str(exc))
            plt.close("all")
            return None

    def generate_pie_chart(self, labels, values, title, prefix="pie_chart"):
        """Create a pie chart and return the PNG path, or None on failure."""
        if not labels or not values or sum(values) <= 0:
            return None
        plt = self._load_pyplot()
        if plt is None:
            return None
        try:
            path = self._output_path(prefix)
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path, format="png", dpi=100)
            plt.close(fig)
            log_system_event("CHART_CREATED", path)
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", str(exc))
            plt.close("all")
            return None

    def generate_circulation_bar_chart(self, top_n=10):
        """Bar chart of the most frequently circulated books (from database data)."""
        from services.stats_service import stats_service
        data = stats_service.get_circulation_frequency() or []
        data = [row for row in data if row.get("Times", 0) > 0][:top_n]
        labels = [_truncate(row["BookName"]) for row in data]
        values = [row["Times"] for row in data]
        return self.generate_bar_chart(labels, values, "Top circulated books", prefix="circulation_bar")

    def generate_category_pie_chart(self):
        """Pie chart of book distribution by category (from database data)."""
        from services.stats_service import stats_service
        data = stats_service.get_category_distribution() or []
        labels = [_truncate(row["Category"]) for row in data]
        values = [row["Count"] for row in data]
        return self.generate_pie_chart(labels, values, "Book distribution by category", prefix="category_pie")


chart_generator = ChartGenerator()
