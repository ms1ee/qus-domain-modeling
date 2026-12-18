"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error


class ChartGenerator:
    """Creates basic statistical charts from query-result data."""

    def _output_path(self, name):
        os.makedirs(FILE_PATHS["chart_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(FILE_PATHS["chart_dir"], f"{name}_{stamp}.png")

    def _render(self, name, builder):
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except ImportError as exc:
            log_error("CHART", f"matplotlib is not available: {exc}")
            return None
        try:
            figure = builder(plt)
            path = self._output_path(name)
            figure.savefig(path, format="png", dpi=100)
            return path
        except Exception as exc:  # Charts must never crash the program.
            log_error("CHART", f"{name} failed: {exc!r}")
            return None
        finally:
            plt.close("all")

    def _bar(self, name, data, title, ylabel):
        if not data:
            return None

        def build(plt):
            labels = [str(label)[:18] for label, _ in data]
            values = [int(value) for _, value in data]
            figure, axis = plt.subplots(figsize=(10, 6))
            axis.bar(labels, values, color="steelblue")
            axis.set_title(title)
            axis.set_xlabel("Book")
            axis.set_ylabel(ylabel)
            plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
            figure.tight_layout()
            return figure

        return self._render(name, build)

    def bar_chart_circulation(self, data, title="Most Borrowed Books"):
        """data: list of (book title, borrow count)."""
        return self._bar("bar_circulation", data, title, "Times borrowed")

    def bar_chart_low_stock(self, data, title="Books with Low Stock"):
        """data: list of (book title, current stock)."""
        return self._bar("bar_low_stock", data, title, "Current stock")

    def pie_chart_loan_status(self, on_loan, available):
        """Pie chart of copies on loan versus copies available."""
        if int(on_loan) + int(available) <= 0:
            return None

        def build(plt):
            figure, axis = plt.subplots(figsize=(7, 7))
            axis.pie(
                [int(on_loan), int(available)],
                labels=["On loan", "Available"],
                autopct="%1.1f%%",
                startangle=90,
                colors=["#e07a5f", "#81b29a"],
            )
            axis.set_title("Copies: On Loan vs Available")
            axis.axis("equal")
            return figure

        return self._render("pie_loan_status", build)


chart_generator = ChartGenerator()
