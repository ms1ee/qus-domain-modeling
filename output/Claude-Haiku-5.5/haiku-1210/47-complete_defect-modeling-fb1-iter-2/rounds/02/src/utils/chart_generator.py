"""Statistical chart generation using matplotlib (saved as PNG)."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.borrow_service import borrow_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_system_event

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    MATPLOTLIB_AVAILABLE = True
except Exception:  # matplotlib missing or broken
    plt = None
    MATPLOTLIB_AVAILABLE = False


def _short(text, limit=25):
    text = str(text or "")
    return text if len(text) <= limit else text[: limit - 3] + "..."


class ChartGenerator:
    """Builds bar and pie charts from database query results."""

    def __init__(self):
        self.output_dir = FILE_PATHS["chart_dir"]

    def _save_figure(self, fig, filename):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            path = os.path.join(self.output_dir, filename)
            fig.savefig(path, format="png", bbox_inches="tight")
            log_system_event("CHART", f"saved {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", f"save failed: {exc}")
            return None
        finally:
            plt.close(fig)

    def generate_bar_chart(self, labels, values, title, filename, xlabel="", ylabel="Count"):
        if not MATPLOTLIB_AVAILABLE:
            log_error("CHART", "matplotlib is not available")
            return None
        if not labels:
            return None
        fig, ax = plt.subplots(figsize=(10, 6))
        ax.bar(labels, values, color="steelblue")
        ax.set_title(title)
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
        fig.tight_layout()
        return self._save_figure(fig, filename)

    def generate_pie_chart(self, labels, values, title, filename):
        if not MATPLOTLIB_AVAILABLE:
            log_error("CHART", "matplotlib is not available")
            return None
        if not labels or sum(values) <= 0:
            return None
        fig, ax = plt.subplots(figsize=(8, 8))
        ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
        ax.axis("equal")
        ax.set_title(title)
        return self._save_figure(fig, filename)

    def fetch_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, "
            "COUNT(*) AS cnt FROM book GROUP BY category ORDER BY cnt DESC"
        )

    def generate_statistics_charts(self):
        """Generate the standard statistical charts. Returns a list of PNG paths."""
        saved = []
        try:
            frequency = borrow_service.get_circulation_frequency(limit=10)
            categories = self.fetch_category_distribution()
        except DatabaseError:
            return saved
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        if frequency:
            path = self.generate_bar_chart(
                [_short(r["bookName"]) for r in frequency],
                [r["times"] for r in frequency],
                "Top 10 most circulated books",
                f"circulation_bar_{stamp}.png",
                xlabel="Book",
                ylabel="Circulation count",
            )
            if path:
                saved.append(path)
        if categories:
            path = self.generate_pie_chart(
                [r["category"] for r in categories],
                [r["cnt"] for r in categories],
                "Book distribution by category",
                f"category_pie_{stamp}.png",
            )
            if path:
                saved.append(path)
        return saved


chart_generator = ChartGenerator()
