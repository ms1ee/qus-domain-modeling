"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


def _scalar(sql, params=()):
    rows = db_manager.execute_query(sql, params)
    return rows[0]["v"] if rows else 0


class StatsService:
    """Computes statistics for administrators and produces charts."""

    def get_overview(self):
        try:
            return {
                "total_books": _scalar("SELECT COUNT(*) AS v FROM book"),
                "total_users": _scalar("SELECT COUNT(*) AS v FROM user"),
                "total_copies": _scalar("SELECT COALESCE(SUM(NumStorage), 0) AS v FROM book"),
                "available_copies": _scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS v FROM book"),
                "current_loans": _scalar("SELECT COUNT(*) AS v FROM user_book WHERE BorrowState = 1"),
                "current_reservations": _scalar(
                    "SELECT COUNT(*) AS v FROM user_book WHERE BookingState > 0 AND BorrowState = 0 AND ReturnTime IS NULL"
                ),
            }
        except DatabaseError as exc:
            log_error("STATS", str(exc))
            return None

    def get_low_stock_books(self):
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (LOW_STOCK_THRESHOLD,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS times "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
            )
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT cat AS category, COUNT(*) AS cnt FROM "
                "(SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS cat FROM book) GROUP BY cat"
            )
        except DatabaseError:
            return []

    def generate_charts(self):
        """Generate PNG charts into data/charts. Returns a list of saved file paths."""
        saved = []
        frequency = [row for row in self.get_circulation_frequency()[:10] if row["times"] > 0]
        bar = chart_generator.generate_bar_chart(
            {row["BookName"]: row["times"] for row in frequency},
            "Top circulated books",
            "Book title",
            "Number of circulations",
            prefix="circulation_bar",
        )
        if bar:
            saved.append(bar)
        categories = {row["category"]: row["cnt"] for row in self.get_category_distribution()}
        pie = chart_generator.generate_pie_chart(categories, "Book distribution by category", prefix="category_pie")
        if pie:
            saved.append(pie)
        overview = self.get_overview()
        if overview:
            status = {
                "Available": overview["available_copies"],
                "On loan": overview["current_loans"],
            }
            loan_pie = chart_generator.generate_pie_chart(status, "Copy status", prefix="loan_status_pie")
            if loan_pie:
                saved.append(loan_pie)
        return saved


stats_service = StatsService()
