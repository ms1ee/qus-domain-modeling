"""System statistics service and chart data preparation."""
from config.settings import LIBRARY_SETTINGS
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.logger import log_error

LOAN_PERIOD_DAYS = LIBRARY_SETTINGS["loan_period_days"]
LOW_STOCK_THRESHOLD = LIBRARY_SETTINGS["low_stock_threshold"]


def _short(text, length=18):
    text = str(text or "")
    return text if len(text) <= length else text[: length - 3] + "..."


class StatsService:
    """Aggregated statistics for administrators."""

    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return rows[0]["c"] if rows else 0

    def get_overview(self):
        rows = db_manager.execute_query(
            "SELECT COUNT(*) AS titles, COALESCE(SUM(NumStorage), 0) AS shelf, "
            "COALESCE(SUM(NumCanBorrow), 0) AS available, "
            "COALESCE(SUM(NumBookinged), 0) AS reserved FROM book")
        books = rows[0] if rows else {"titles": 0, "shelf": 0, "available": 0, "reserved": 0}
        return {
            "books": books["titles"],
            "copies_on_shelf": books["shelf"],
            "available": books["available"],
            "users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "overdue": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1 "
                "AND BorrowTime < date('now', ?)", (f"-{LOAN_PERIOD_DAYS} days",)),
            "reservations": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 "
                "AND ReturnTime IS NULL AND BookingState > 0"),
        }

    def insufficient_stock(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName", (threshold,))

    def circulation_frequency(self, limit=None):
        """Books sorted by number of times they were borrowed (descending)."""
        sql = (
            "SELECT b.BookId, b.BookName, COUNT(ur.RecordId) AS Times "
            "FROM book b LEFT JOIN user_book ur ON ur.BookId = b.BookId "
            "AND (ur.BorrowState = 1 OR ur.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
        )
        rows = db_manager.execute_query(sql)
        return rows[:limit] if limit else rows

    def category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, "
            "COUNT(*) AS Titles FROM book GROUP BY Category ORDER BY Titles DESC")

    def generate_charts(self):
        """Generate statistical charts. Returns a list of saved PNG paths."""
        saved = []
        try:
            freq = self.circulation_frequency(limit=10)
            if freq:
                path = chart_generator.bar_chart(
                    [_short(r["BookName"]) for r in freq], [r["Times"] for r in freq],
                    "Top 10 Most Circulated Books", stem="circulation_frequency",
                    ylabel="Times borrowed")
                saved.append(path)
            categories = self.category_distribution()
            if categories:
                path = chart_generator.bar_chart(
                    [r["Category"] for r in categories], [r["Titles"] for r in categories],
                    "Book Titles per Category", stem="category_distribution",
                    ylabel="Titles")
                saved.append(path)
            overview = self.get_overview()
            path = chart_generator.pie_chart(
                ["Available on shelf", "On loan"],
                [overview["available"], overview["loans"]],
                "Copy Status Distribution", stem="copy_status")
            saved.append(path)
        except Exception as exc:
            log_error("generate_charts", str(exc))
        return [p for p in saved if p]


stats_service = StatsService()
