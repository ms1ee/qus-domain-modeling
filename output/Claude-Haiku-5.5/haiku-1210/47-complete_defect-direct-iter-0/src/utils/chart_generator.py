"""Statistical chart generation with matplotlib. Charts are saved as PNG files."""
import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config import settings  # noqa: E402
from utils.logger import log_error, log_operation  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or settings.FILE_PATHS["charts_dir"]

    def _save(self, figure, prefix):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(self.output_dir, f"{prefix}_{stamp}.png")
            figure.savefig(path, format="png", bbox_inches="tight")
            log_operation("CHART", "system", f"saved {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_generation", str(exc))
            return None
        finally:
            plt.close(figure)

    def bar_chart_circulation(self, data, title="Book Circulation Frequency"):
        """Bar chart. data: list of (book_name, borrow_count)."""
        items = [(str(name), int(value)) for name, value in data]
        if not items:
            return None
        figure, axis = plt.subplots(figsize=(10, 6))
        axis.bar([name for name, _ in items], [value for _, value in items], color="steelblue")
        axis.set_title(title)
        axis.set_ylabel("Number of borrowings")
        axis.tick_params(axis="x", rotation=45)
        for label in axis.get_xticklabels():
            label.set_ha("right")
        figure.tight_layout()
        return self._save(figure, "circulation_bar")

    def pie_chart_categories(self, data, title="Book Distribution by Category"):
        """Pie chart. data: list of (category, book_count)."""
        items = [(str(label), int(value)) for label, value in data if int(value) > 0]
        if not items:
            return None
        figure, axis = plt.subplots(figsize=(8, 8))
        axis.pie([value for _, value in items], labels=[label for label, _ in items],
                 autopct="%1.1f%%", startangle=90)
        axis.set_title(title)
        axis.axis("equal")
        return self._save(figure, "category_pie")

    def bar_chart_stock(self, data, title="Current Stock by Book"):
        """Bar chart. data: list of (book_name, stock_quantity)."""
        items = [(str(name), int(value)) for name, value in data]
        if not items:
            return None
        figure, axis = plt.subplots(figsize=(10, 6))
        axis.bar([name for name, _ in items], [value for _, value in items], color="darkseagreen")
        axis.axhline(settings.LOW_STOCK_THRESHOLD, color="red", linestyle="--",
                     label=f"Low-stock threshold ({settings.LOW_STOCK_THRESHOLD})")
        axis.set_title(title)
        axis.set_ylabel("Stock quantity")
        axis.tick_params(axis="x", rotation=45)
        axis.legend()
        for label in axis.get_xticklabels():
            label.set_ha("right")
        figure.tight_layout()
        return self._save(figure, "stock_bar")

    def clear_old_charts(self, keep=None):
        """Delete the oldest PNG charts, keeping the most recent `keep` files."""
        keep = settings.CHART_RETENTION_COUNT if keep is None else keep
        try:
            files = [os.path.join(self.output_dir, name)
                     for name in os.listdir(self.output_dir) if name.lower().endswith(".png")]
        except OSError as exc:
            log_error("clear_old_charts", str(exc))
            return 0
        files.sort(key=lambda p: os.path.getmtime(p) if os.path.exists(p) else 0, reverse=True)
        removed = 0
        for path in files[keep:]:
            try:
                os.remove(path)
                removed += 1
            except OSError as exc:
                log_error("clear_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
