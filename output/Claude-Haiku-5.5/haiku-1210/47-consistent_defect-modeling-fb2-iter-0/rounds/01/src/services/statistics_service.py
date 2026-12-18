"""System-wide statistics and chart data."""
from config.settings import BUSINESS_RULES
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


def _short(text, length=20):
    text = str(text)
    return text if len(text) <= length else text[: length - 3] + "..."


def _scalar(sql):
    return db_manager.execute_query(sql)[0]["c"]


class StatisticsService:
    """Computes summary figures, rankings and charts from database data."""

    def get_summary(self):
        try:
            return {
                "Total books": _scalar("SELECT COUNT(*) AS c FROM book"),
                "Total users": _scalar("SELECT COUNT(*) AS c FROM user"),
                "Total copies in stock": _scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
                "Current loans": _scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
                "Current reservations": _scalar(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
            }
        except DatabaseError as exc:
            log_error("get_summary", str(exc))
            return None

    def get_low_stock_books(self, threshold=None):
        limit = BUSINESS_RULES["low_stock_threshold"] if threshold is None else threshold
        try:
            rows = db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName", (limit,))
        except DatabaseError as exc:
            log_error("get_low_stock_books", str(exc))
            return []
        return [{"title": r["BookName"], "book_id": r["BookId"], "stock": r["NumStorage"]}
                for r in rows]

    def get_circulation_frequency(self):
        """Books sorted by how many times they were borrowed (highest first)."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(ub.LoanId) AS times FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName")
        except DatabaseError as exc:
            log_error("get_circulation_frequency", str(exc))
            return []
        return [{"book_id": r["BookId"], "title": r["BookName"], "times": r["times"]}
                for r in rows]

    def get_category_distribution(self):
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, "
                "COUNT(*) AS count FROM book GROUP BY category ORDER BY count DESC, category")
        except DatabaseError as exc:
            log_error("get_category_distribution", str(exc))
            return []
        return [{"category": r["category"], "count": r["count"]} for r in rows]

    def generate_charts(self):
        """Generate PNG charts in data/charts and return the saved file paths."""
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            paths.append(chart_generator.bar_chart(
                labels=[_short(item["title"]) for item in frequency],
                values=[item["times"] for item in frequency],
                title="Top circulated books",
                xlabel="Book",
                ylabel="Circulation count",
                prefix="circulation_bar",
            ))
        distribution = self.get_category_distribution()
        if distribution:
            paths.append(chart_generator.pie_chart(
                labels=[item["category"] for item in distribution],
                values=[item["count"] for item in distribution],
                title="Book distribution by category",
                prefix="category_pie",
            ))
        low_stock = self.get_low_stock_books()
        if low_stock:
            paths.append(chart_generator.bar_chart(
                labels=[_short(item["title"]) for item in low_stock],
                values=[item["stock"] for item in low_stock],
                title="Low stock books",
                xlabel="Book",
                ylabel="Stock quantity",
                prefix="low_stock_bar",
            ))
        return [path for path in paths if path]


statistics_service = StatisticsService()
