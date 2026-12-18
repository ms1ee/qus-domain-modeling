"""Statistical chart generation with matplotlib (saved as PNG under data/charts)."""

import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.statistics_service import statistics_service
from utils.database import db_manager, DatabaseError
from utils.logger import log_error, log_operation


class ChartGenerator:
    """Builds bar and pie charts from database query results."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _save_figure(self, name, draw):
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except ImportError as exc:
            log_error("CHART", f"matplotlib unavailable: {exc}")
            print("[CHART] matplotlib is not installed. Install it with: pip install matplotlib")
            return None

        fig = None
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.output_dir, f"{name}_{stamp}.png")
            fig, ax = plt.subplots(figsize=(8, 5))
            draw(ax)
            fig.savefig(path, dpi=120, bbox_inches="tight")
            log_operation("CHART", "system", f"chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("CHART", str(exc))
            print(f"[CHART] Unable to create chart: {exc}")
            return None
        finally:
            if fig is not None:
                plt.close(fig)

    def create_bar_chart(self, labels, values, title, name):
        if not values or sum(values) <= 0:
            return None

        def draw(ax):
            ax.bar(labels, values, color="steelblue")
            ax.set_title(title)
            ax.set_ylabel("Count")
            ax.tick_params(axis="x", rotation=30)

        return self._save_figure(name, draw)

    def create_pie_chart(self, labels, values, title, name):
        if not values or sum(values) <= 0:
            return None

        def draw(ax):
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
            ax.set_title(title)

        return self._save_figure(name, draw)

    def circulation_frequency_chart(self, top_n=10):
        rows = [r for r in statistics_service.get_circulation_frequency(limit=top_n) if r["times"] > 0]
        labels = [str(r["BookName"])[:20] for r in rows]
        values = [r["times"] for r in rows]
        return self.create_bar_chart(
            labels, values, f"Top {top_n} Books by Circulation", "circulation_frequency"
        )

    def category_distribution_chart(self):
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category, "
                "COUNT(*) AS total FROM book GROUP BY category ORDER BY total DESC"
            )
        except DatabaseError:
            return None
        return self.create_pie_chart(
            [r["category"] for r in rows],
            [r["total"] for r in rows],
            "Book Titles by Category",
            "category_distribution",
        )

    def loan_status_chart(self):
        try:
            overview = statistics_service.get_overview()
        except DatabaseError:
            return None
        on_loan = max(overview["total_copies"] - overview["available_copies"], 0)
        return self.create_pie_chart(
            ["On loan", "Available"],
            [on_loan, overview["available_copies"]],
            "Copies On Loan vs Available",
            "loan_status",
        )

    def generate_all_charts(self):
        """Generate every statistical chart and return the list of saved paths."""
        results = [
            self.circulation_frequency_chart(),
            self.category_distribution_chart(),
            self.loan_status_chart(),
        ]
        return [path for path in results if path]


chart_generator = ChartGenerator()
