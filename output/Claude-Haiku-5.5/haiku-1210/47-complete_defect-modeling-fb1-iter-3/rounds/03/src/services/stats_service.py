"""System-wide statistics and chart generation."""
from datetime import date, timedelta

from config.settings import DATE_FORMAT, LOAN_PERIOD_DAYS
from services.book_service import book_service
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


def _shorten(text, width=20):
    text = text or ""
    return text if len(text) <= width else text[: width - 2] + ".."


class StatsService:
    """Computes library statistics for administrators."""

    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_summary(self):
        try:
            cutoff = (date.today() - timedelta(days=LOAN_PERIOD_DAYS)).strftime(DATE_FORMAT)
            return {
                "Total books (titles)": self._scalar("SELECT COUNT(*) AS c FROM book"),
                "Total copies in stock": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
                "Copies available now": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
                "Total users": self._scalar("SELECT COUNT(*) AS c FROM user"),
                "Current loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
                "Overdue loans": self._scalar(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?",
                    (cutoff,),
                ),
                "Current reservations": self._scalar(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
                ),
            }
        except DatabaseError as exc:
            log_error("STATS_SUMMARY", str(exc))
            return {}

    def get_low_stock_books(self):
        return book_service.get_low_stock_books()

    def get_circulation_frequency(self):
        return book_service.get_circulation_frequency()

    def generate_charts(self):
        """Create bar and pie charts from database results. Returns saved file paths."""
        paths = []
        try:
            frequency = [row for row in book_service.get_circulation_frequency() if row["Frequency"] > 0][:10]
            if frequency:
                path = chart_generator.bar_chart(
                    [_shorten(row["BookName"]) for row in frequency],
                    [row["Frequency"] for row in frequency],
                    "Top circulated books",
                    name="circulation_bar",
                )
                paths.append(path)

            categories = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS cat, COUNT(*) AS c "
                "FROM book GROUP BY cat ORDER BY c DESC"
            )
            if categories:
                path = chart_generator.pie_chart(
                    [row["cat"] for row in categories],
                    [row["c"] for row in categories],
                    "Book distribution by category",
                    name="category_pie",
                )
                paths.append(path)

            available = self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book")
            on_loan = self._scalar(
                "SELECT COALESCE(SUM(NumStorage - NumCanBorrow), 0) AS c FROM book"
            )
            path = chart_generator.pie_chart(
                ["Available", "On loan"],
                [available, on_loan],
                "Copy availability",
                name="availability_pie",
            )
            paths.append(path)
        except DatabaseError as exc:
            log_error("STATS_CHARTS", str(exc))
        chart_generator.cleanup_old_charts()
        return [path for path in paths if path]


stats_service = StatsService()
