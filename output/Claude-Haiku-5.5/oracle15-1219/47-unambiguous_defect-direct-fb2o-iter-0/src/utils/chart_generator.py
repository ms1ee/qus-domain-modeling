"""Statistical chart generation with matplotlib. Charts are saved as PNG files in data/charts."""
import os
from datetime import datetime

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # matplotlib is optional at runtime; charts are reported as unavailable
    plt = None

from config.settings import FILE_PATHS, ensure_directories
from services.stats_service import stats_service
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_error, log_operation


class ChartGenerator:
    """Builds bar and pie charts from database query results."""

    def _save(self, fig, name):
        ensure_directories()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(FILE_PATHS["charts_dir"], f"{name}_{stamp}.png")
        fig.savefig(path, dpi=100, bbox_inches="tight")
        return path

    def _ready(self):
        if plt is None:
            log_error("chart", "matplotlib is not installed")
            print("matplotlib is not installed; charts are unavailable.")
            return False
        return True

    def generate_category_bar_chart(self):
        """Bar chart of the number of book titles per category."""
        if not self._ready():
            return None
        rows = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category, "
            "COUNT(*) AS cnt FROM book GROUP BY category ORDER BY cnt DESC"
        )
        if not rows:
            print("No book data available for the category chart.")
            return None
        fig, ax = plt.subplots(figsize=(8, 5))
        try:
            ax.bar([r["category"] for r in rows], [r["cnt"] for r in rows], color="steelblue")
            ax.set_title("Book Titles by Category")
            ax.set_xlabel("Category")
            ax.set_ylabel("Number of titles")
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            path = self._save(fig, "category_bar")
            log_operation("chart", "system", f"Generated {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("generate_category_bar_chart", str(exc))
            return None
        finally:
            plt.close(fig)

    def generate_status_pie_chart(self):
        """Pie chart comparing copies available and copies on loan."""
        if not self._ready():
            return None
        counts = stats_service.get_status_counts()
        values = [counts["available"], counts["on_loan"]]
        if sum(values) == 0:
            print("No copy data available for the status chart.")
            return None
        fig, ax = plt.subplots(figsize=(6, 6))
        try:
            ax.pie(values, labels=["Available", "On loan"], autopct="%1.1f%%",
                   colors=["#6fbf73", "#f2a65a"], startangle=90)
            ax.set_title("Copy Status Distribution")
            path = self._save(fig, "status_pie")
            log_operation("chart", "system", f"Generated {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("generate_status_pie_chart", str(exc))
            return None
        finally:
            plt.close(fig)

    def generate_circulation_bar_chart(self, top_n=10):
        """Bar chart of the most frequently circulated books."""
        if not self._ready():
            return None
        rows = [r for r in stats_service.get_circulation_frequency() if r["Frequency"] > 0][:top_n]
        if not rows:
            print("No circulation data available for the frequency chart.")
            return None
        fig, ax = plt.subplots(figsize=(9, 5))
        try:
            ax.bar([r["BookName"][:18] for r in rows], [r["Frequency"] for r in rows], color="indianred")
            ax.set_title("Top Circulated Books")
            ax.set_xlabel("Book title")
            ax.set_ylabel("Circulation count")
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            path = self._save(fig, "circulation_bar")
            log_operation("chart", "system", f"Generated {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("generate_circulation_bar_chart", str(exc))
            return None
        finally:
            plt.close(fig)

    def generate_all_charts(self):
        """Generate every chart type and return the list of saved PNG paths."""
        paths = [
            self.generate_category_bar_chart(),
            self.generate_status_pie_chart(),
            self.generate_circulation_bar_chart(),
        ]
        return [p for p in paths if p]


chart_generator = ChartGenerator()
