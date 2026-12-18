"""Matplotlib chart generation. Charts are saved as PNG files in data/charts."""
import os
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import CHARTS_DIR  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


class ChartGenerator:
    def __init__(self, output_dir=CHARTS_DIR):
        self.output_dir = output_dir

    def _save(self, figure, prefix):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.output_dir, f"{prefix}_{stamp}.png")
            figure.savefig(path, format="png", bbox_inches="tight")
            log_system_event("chart", f"Saved chart {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart save", str(exc))
            return None
        finally:
            plt.close(figure)

    def bar_chart(self, labels, values, title, xlabel, ylabel, prefix="bar_chart"):
        if not labels:
            return None
        figure, axis = plt.subplots(figsize=(10, 6))
        axis.bar(labels, values, color="steelblue")
        axis.set_title(title)
        axis.set_xlabel(xlabel)
        axis.set_ylabel(ylabel)
        plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
        return self._save(figure, prefix)

    def pie_chart(self, labels, values, title, prefix="pie_chart"):
        if not labels:
            return None
        figure, axis = plt.subplots(figsize=(8, 8))
        axis.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
        axis.set_title(title)
        axis.axis("equal")
        return self._save(figure, prefix)

    def circulation_bar_chart(self, rows, top_n=10):
        """Bar chart of the most frequently circulated books. rows: dicts with BookName, BookId, Times."""
        subset = rows[:top_n]
        labels = [str(r.get("BookName") or r.get("BookId"))[:25] for r in subset]
        values = [int(r["Times"]) for r in subset]
        return self.bar_chart(labels, values, "Top circulated books", "Book", "Times borrowed",
                              prefix="circulation_bar")

    def category_pie_chart(self, rows):
        """Pie chart of book distribution by category. rows: dicts with Category, Total."""
        labels = [str(r["Category"]) for r in rows]
        values = [int(r["Total"]) for r in rows]
        return self.pie_chart(labels, values, "Book distribution by category", prefix="category_pie")


chart_generator = ChartGenerator()
