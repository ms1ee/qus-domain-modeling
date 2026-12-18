"""Matplotlib-based statistical chart generation saved as PNG files."""
import datetime
import os
import time

from config.settings import CHART_RETENTION_DAYS, FILE_PATHS, ensure_directories
from utils.logger import log_error, log_operation

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # matplotlib missing: charts are reported as unavailable
    plt = None


class ChartGenerator:
    @staticmethod
    def _unavailable():
        log_error("chart_generation", "matplotlib is not installed")
        print("Charts are unavailable: matplotlib is not installed.")
        return None

    @staticmethod
    def _output_path(name):
        ensure_directories()
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(FILE_PATHS["chart_dir"], f"{name}_{stamp}.png")

    def _save(self, figure, name):
        try:
            path = self._output_path(name)
            figure.savefig(path, format="png", bbox_inches="tight")
            log_operation("CHART", "system", f"chart saved to {path}")
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            log_error("chart_generation", str(exc))
            return None
        finally:
            plt.close(figure)

    def bar_chart(self, labels, values, title, name, x_label="Item", y_label="Count"):
        if plt is None:
            return self._unavailable()
        if not labels:
            log_error("chart_generation", f"no data for chart '{title}'")
            return None
        try:
            figure, axis = plt.subplots(figsize=(max(6.0, 0.6 * len(labels) + 2), 5))
            axis.bar([str(item) for item in labels], [float(v or 0) for v in values], color="steelblue")
            axis.set_title(title)
            axis.set_xlabel(x_label)
            axis.set_ylabel(y_label)
            axis.tick_params(axis="x", labelrotation=45)
            for tick in axis.get_xticklabels():
                tick.set_ha("right")
            figure.tight_layout()
        except (ValueError, TypeError) as exc:
            plt.close("all")
            log_error("chart_generation", str(exc))
            return None
        return self._save(figure, name)

    def pie_chart(self, labels, values, title, name):
        if plt is None:
            return self._unavailable()
        numbers = [float(v or 0) for v in values]
        if not labels or sum(numbers) <= 0:
            log_error("chart_generation", f"no data for chart '{title}'")
            return None
        try:
            figure, axis = plt.subplots(figsize=(6, 6))
            axis.pie(numbers, labels=[str(item) for item in labels],
                     autopct="%1.1f%%", startangle=90)
            axis.set_title(title)
            axis.axis("equal")
        except (ValueError, TypeError) as exc:
            plt.close("all")
            log_error("chart_generation", str(exc))
            return None
        return self._save(figure, name)

    def stock_bar_chart(self, rows):
        labels = [row.get("BookName", "") for row in rows]
        values = [row.get("NumStorage", 0) for row in rows]
        return self.bar_chart(labels, values, "Stock quantity by book", "stock_bar",
                              x_label="Book", y_label="Copies")

    def circulation_bar_chart(self, rows):
        labels = [row.get("BookName", "") for row in rows]
        values = [row.get("Frequency", 0) for row in rows]
        return self.bar_chart(labels, values, "Circulation frequency by book", "circulation_bar",
                              x_label="Book", y_label="Circulations")

    def loan_status_pie_chart(self, on_loan, available):
        return self.pie_chart(["On loan", "Available"], [on_loan, available],
                              "Loan status of library copies", "loan_status_pie")

    def cleanup_old_charts(self):
        """Delete chart PNG files older than the retention period. Returns the count removed."""
        removed = 0
        cutoff = time.time() - CHART_RETENTION_DAYS * 24 * 60 * 60
        try:
            ensure_directories()
            for file_name in os.listdir(FILE_PATHS["chart_dir"]):
                if not file_name.lower().endswith(".png"):
                    continue
                path = os.path.join(FILE_PATHS["chart_dir"], file_name)
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("cleanup_old_charts", str(exc))
        return removed


chart_generator = ChartGenerator()
