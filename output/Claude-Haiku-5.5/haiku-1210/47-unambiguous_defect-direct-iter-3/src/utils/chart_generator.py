"""Statistical chart generation with matplotlib (saved as PNG in data/charts)."""
import os
from datetime import datetime

from config.settings import CHARTS_DIR, ensure_directories
from utils.logger import log_error, log_operation


def _short(text, limit=18):
    text = str(text or "")
    return text if len(text) <= limit else text[:limit - 2] + ".."


class ChartGenerator:
    def __init__(self):
        self._plt = None

    def _pyplot(self):
        if self._plt is None:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            self._plt = plt
        return self._plt

    def _output_path(self, name):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(CHARTS_DIR, f"{name}_{stamp}.png")

    def _render(self, name, draw):
        try:
            ensure_directories()
            plt = self._pyplot()
        except ImportError:
            print("matplotlib is not installed; charts cannot be generated.")
            log_error("chart", "matplotlib not installed")
            return None
        fig, ax = plt.subplots(figsize=(9, 5.5))
        try:
            draw(ax)
            fig.tight_layout()
            path = self._output_path(name)
            fig.savefig(path, format="png", dpi=100)
            log_operation("chart", "system", f"Chart saved: {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart", f"{name}: {exc}")
            print(f"Error: chart '{name}' could not be saved: {exc}")
            return None
        finally:
            plt.close(fig)

    def generate_stock_bar_chart(self, books):
        """Bar chart of stock quantity for the top 10 books."""
        items = sorted(books, key=lambda b: b["NumStorage"] or 0, reverse=True)[:10]
        if not items:
            return None
        names = [_short(b["BookName"]) for b in items]
        values = [b["NumStorage"] or 0 for b in items]

        def draw(ax):
            ax.bar(names, values, color="steelblue")
            ax.set_title("Stock Quantity by Book (Top 10)")
            ax.set_ylabel("Copies")
            ax.tick_params(axis="x", rotation=30)

        return self._render("stock_bar", draw)

    def generate_circulation_bar_chart(self, frequency_rows):
        """Bar chart of circulation frequency for the top 10 books."""
        items = [r for r in frequency_rows if r["times"] > 0][:10]
        if not items:
            return None
        names = [_short(r["BookName"]) for r in items]
        values = [r["times"] for r in items]

        def draw(ax):
            ax.bar(names, values, color="darkorange")
            ax.set_title("Circulation Frequency (Top 10)")
            ax.set_ylabel("Number of loans")
            ax.tick_params(axis="x", rotation=30)

        return self._render("circulation_bar", draw)

    def generate_status_pie_chart(self, on_loan, available, reserved):
        """Pie chart of copy status: on loan, available and reserved."""
        labels, sizes = [], []
        for label, value in (("On loan", on_loan), ("Available", available), ("Reserved", reserved)):
            if value and value > 0:
                labels.append(label)
                sizes.append(value)
        if not sizes:
            return None

        def draw(ax):
            ax.pie(sizes, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title("Copy Status Distribution")
            ax.axis("equal")

        return self._render("status_pie", draw)


chart_generator = ChartGenerator()
