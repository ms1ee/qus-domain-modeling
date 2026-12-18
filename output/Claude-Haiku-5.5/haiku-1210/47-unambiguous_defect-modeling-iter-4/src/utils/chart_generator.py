"""Statistical chart generation with matplotlib (PNG output to data/charts)."""
import datetime
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config.settings import FILE_PATHS  # noqa: E402
from utils.logger import log_error, log_system_event  # noqa: E402


def _short(text, limit=18) -> str:
    text = str(text or "")
    return text if len(text) <= limit else text[: limit - 3] + "..."


class ChartGenerator:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or FILE_PATHS["charts_dir"]

    def _new_path(self, name) -> str:
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.output_dir, f"{name}_{stamp}.png")

    def _render(self, name, draw):
        """Create a figure, let draw() fill it, save it as PNG and return the path (or None)."""
        try:
            fig, ax = plt.subplots(figsize=(9, 5))
            try:
                draw(fig, ax)
                path = self._new_path(name)
                fig.savefig(path, dpi=100, bbox_inches="tight")
                log_system_event("chart_generated", path)
                return path
            finally:
                plt.close(fig)
        except Exception as exc:  # report chart problems without crashing
            log_error("chart", f"{name}: {type(exc).__name__}: {exc}")
            return None

    def generate_stock_bar_chart(self, books):
        """books: list of dicts with BookName and NumStorage."""
        if not books:
            return None
        top = books[:10]
        names = [_short(b["BookName"]) for b in top]
        values = [int(b["NumStorage"] or 0) for b in top]

        def draw(fig, ax):
            ax.bar(names, values, color="steelblue")
            ax.set_title("Stock Quantity of Top Books")
            ax.set_ylabel("Copies")
            for label in ax.get_xticklabels():
                label.set_rotation(45)
                label.set_ha("right")

        return self._render("stock_bar", draw)

    def generate_circulation_pie_chart(self, frequency):
        """frequency: list of dicts with BookName and times, sorted descending."""
        rows = [r for r in frequency if int(r["times"] or 0) > 0]
        if not rows:
            return None
        top = rows[:6]
        labels = [_short(r["BookName"]) for r in top]
        sizes = [int(r["times"]) for r in top]
        others = sum(int(r["times"]) for r in rows[6:])
        if others:
            labels.append("Others")
            sizes.append(others)

        def draw(fig, ax):
            ax.pie(sizes, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title("Circulation Share by Book")
            ax.axis("equal")

        return self._render("circulation_pie", draw)

    def generate_loan_status_bar_chart(self, overview):
        """overview: dict with available_copies, total_copies, active_loans, reservations."""
        total = int(overview.get("total_copies") or 0)
        available = int(overview.get("available_copies") or 0)
        on_loan = max(total - available, 0)
        labels = ["Available", "On loan", "Reservations"]
        values = [available, on_loan, int(overview.get("reservations") or 0)]

        def draw(fig, ax):
            ax.bar(labels, values, color=["seagreen", "darkorange", "slateblue"])
            ax.set_title("Copies Status and Reservations")
            ax.set_ylabel("Count")

        return self._render("loan_status_bar", draw)

    def cleanup_old_charts(self, max_age_days=30) -> int:
        """Delete chart PNG files older than max_age_days. Returns the number removed."""
        removed = 0
        cutoff = time.time() - max_age_days * 86400
        try:
            for name in os.listdir(self.output_dir):
                path = os.path.join(self.output_dir, name)
                if name.endswith(".png") and os.path.isfile(path) and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except FileNotFoundError:
            return 0
        except OSError as exc:
            log_error("chart_cleanup", str(exc))
        return removed


chart_generator = ChartGenerator()
