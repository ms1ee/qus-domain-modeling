"""Statistical chart generation with matplotlib (PNG output to data/charts)."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation


class ChartGenerator:
    """Generates bar and pie charts from database query results."""

    def _pyplot(self):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt

    def _save(self, fig, plt, name):
        os.makedirs(FILE_PATHS["charts_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(FILE_PATHS["charts_dir"], f"{name}_{stamp}.png")
        fig.savefig(path, format="png", dpi=100)
        plt.close(fig)
        log_operation("chart", "system", f"saved {path}")
        return path

    def generate_circulation_bar_chart(self, top_n=10):
        """Bar chart of circulation frequency for the most-circulated books."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookName AS name, COUNT(u.StudentId) AS cnt FROM book b "
                "LEFT JOIN user_book u ON u.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY cnt DESC, b.BookName LIMIT ?",
                (top_n,),
            )
            if not rows:
                return None
            plt = self._pyplot()
            labels = [str(r["name"])[:20] for r in rows]
            values = [r["cnt"] for r in rows]
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar(labels, values, color="steelblue")
            ax.set_title("Circulation Frequency (Top Books)")
            ax.set_ylabel("Circulation records")
            ax.tick_params(axis="x", labelrotation=45)
            fig.tight_layout()
            return self._save(fig, plt, "circulation_bar")
        except (DatabaseError, Exception) as exc:
            log_error("chart_bar", str(exc))
            return None

    def generate_category_pie_chart(self):
        """Pie chart of stock distribution by category."""
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category, "
                "SUM(NumStorage) AS total FROM book GROUP BY category ORDER BY total DESC"
            )
            rows = [r for r in rows if r["total"] and r["total"] > 0]
            if not rows:
                return None
            plt = self._pyplot()
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie([r["total"] for r in rows], labels=[r["category"] for r in rows],
                   autopct="%1.1f%%", startangle=90)
            ax.set_title("Stock Distribution by Category")
            ax.axis("equal")
            return self._save(fig, plt, "category_pie")
        except (DatabaseError, Exception) as exc:
            log_error("chart_pie", str(exc))
            return None

    def generate_loan_status_pie_chart(self):
        """Pie chart of available versus on-loan copies."""
        try:
            row = db_manager.execute_query(
                "SELECT COALESCE(SUM(NumCanBorrow), 0) AS available, "
                "COALESCE(SUM(NumStorage - NumCanBorrow), 0) AS on_loan FROM book"
            )[0]
            labels, values = [], []
            for label, key in (("Available", "available"), ("On loan", "on_loan")):
                if row[key] and row[key] > 0:
                    labels.append(label)
                    values.append(row[key])
            if not values:
                return None
            plt = self._pyplot()
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90,
                   colors=["#4CAF50", "#FF9800"])
            ax.set_title("Copy Status Distribution")
            ax.axis("equal")
            return self._save(fig, plt, "loan_status_pie")
        except (DatabaseError, Exception) as exc:
            log_error("chart_status", str(exc))
            return None

    def generate_all_charts(self):
        """Generate all supported charts and return the list of saved PNG paths."""
        results = [
            self.generate_circulation_bar_chart(),
            self.generate_category_pie_chart(),
            self.generate_loan_status_pie_chart(),
        ]
        return [path for path in results if path]


chart_generator = ChartGenerator()
