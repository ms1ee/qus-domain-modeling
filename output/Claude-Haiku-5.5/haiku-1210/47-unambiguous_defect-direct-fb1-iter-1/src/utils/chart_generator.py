"""Matplotlib chart generation from database statistics. Charts are saved as PNG files."""
import os
import time

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS, LOW_STOCK_THRESHOLD
from services.stats_service import stats_service
from utils.logger import log_error, log_operation
from utils.timeutil import file_timestamp


def _short(text, length=20):
    text = "-" if text is None else str(text)
    return text if len(text) <= length else text[: length - 3] + "..."


class ChartGenerator:
    def _pyplot(self):
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        return plt

    def _output_path(self, name):
        os.makedirs(FILE_PATHS["charts_dir"], exist_ok=True)
        return os.path.join(FILE_PATHS["charts_dir"], f"{name}_{file_timestamp()}.png")

    def _save(self, fig, plt, name):
        path = self._output_path(name)
        fig.tight_layout()
        fig.savefig(path, format="png", dpi=100)
        plt.close(fig)
        log_operation("generate_chart", "system", path)
        return path

    def _safe(self, builder, name):
        try:
            return builder()
        except ImportError as exc:
            log_error(name, f"matplotlib unavailable: {exc}")
            print("Charts require matplotlib. Install it with: pip install matplotlib")
        except Exception as exc:  # charts must never crash the program
            log_error(name, f"{type(exc).__name__}: {exc}")
            print("Chart generation failed. See logs/system.log for details.")
        return None

    def generate_circulation_bar_chart(self, top_n=10):
        """Bar chart of the most frequently circulated books."""
        def build():
            rows = [r for r in stats_service.get_circulation_frequency() if r["Frequency"] > 0][:top_n]
            if not rows:
                print("No circulation data available for a bar chart.")
                return None
            plt = self._pyplot()
            fig, ax = plt.subplots(figsize=(10, 6))
            labels = [_short(r["BookName"]) for r in rows]
            ax.bar(labels, [r["Frequency"] for r in rows], color="steelblue")
            ax.set_title("Circulation Frequency (Top Books)")
            ax.set_xlabel("Book")
            ax.set_ylabel("Borrow records")
            ax.tick_params(axis="x", labelrotation=45)
            return self._save(fig, plt, "circulation_frequency")

        return self._safe(build, "circulation_bar_chart")

    def generate_category_pie_chart(self):
        """Pie chart of book counts per category."""
        def build():
            rows = stats_service.get_category_distribution()
            if not rows:
                print("No book data available for a category pie chart.")
                return None
            plt = self._pyplot()
            fig, ax = plt.subplots(figsize=(8, 8))
            ax.pie(
                [r["Count"] for r in rows],
                labels=[_short(r["Category"], 12) for r in rows],
                autopct="%1.0f%%",
                startangle=90,
            )
            ax.set_title("Book Distribution by Category")
            ax.axis("equal")
            return self._save(fig, plt, "category_distribution")

        return self._safe(build, "category_pie_chart")

    def generate_copy_status_pie_chart(self):
        """Pie chart of available vs. on-loan copies."""
        def build():
            status = stats_service.get_copy_status()
            total = status["total"]
            if total <= 0:
                print("No copies recorded for a status pie chart.")
                return None
            available = status["available"]
            on_loan = total - available
            plt = self._pyplot()
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(
                [available, on_loan],
                labels=["Available", "On loan"],
                autopct="%1.0f%%",
                colors=["#6bbf59", "#f2a541"],
                startangle=90,
            )
            ax.set_title("Copy Status")
            ax.axis("equal")
            return self._save(fig, plt, "copy_status")

        return self._safe(build, "copy_status_pie_chart")

    def generate_low_stock_bar_chart(self, threshold=LOW_STOCK_THRESHOLD):
        """Bar chart of books whose stock is below the threshold."""
        def build():
            rows = stats_service.get_low_stock_books(threshold)
            if not rows:
                print("No low-stock books to chart.")
                return None
            plt = self._pyplot()
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.bar([_short(r["BookName"]) for r in rows], [r["NumStorage"] for r in rows], color="indianred")
            ax.set_title(f"Low Stock Books (stock < {threshold})")
            ax.set_xlabel("Book")
            ax.set_ylabel("Stock quantity")
            ax.tick_params(axis="x", labelrotation=45)
            return self._save(fig, plt, "low_stock")

        return self._safe(build, "low_stock_bar_chart")

    def generate_all_charts(self):
        """Generate every chart type and return the list of saved PNG paths."""
        builders = (
            self.generate_circulation_bar_chart,
            self.generate_category_pie_chart,
            self.generate_copy_status_pie_chart,
            self.generate_low_stock_bar_chart,
        )
        return [path for path in (builder() for builder in builders) if path]

    def clear_old_charts(self, days=CHART_RETENTION_DAYS):
        """Delete PNG charts older than the given number of days. Returns the number removed."""
        cutoff = time.time() - days * 86400
        removed = 0
        try:
            for name in os.listdir(FILE_PATHS["charts_dir"]):
                path = os.path.join(FILE_PATHS["charts_dir"], name)
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("clear_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
