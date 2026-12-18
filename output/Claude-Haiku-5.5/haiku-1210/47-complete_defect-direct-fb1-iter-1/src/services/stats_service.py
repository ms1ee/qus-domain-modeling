"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import DatabaseError, db_manager


def _scalar(sql):
    return db_manager.execute_query(sql)[0]["cnt"]


class StatsService:
    """Read-only statistics computed from the database."""

    def get_overview(self):
        try:
            return {
                "total_books": _scalar("SELECT COUNT(*) AS cnt FROM book"),
                "total_users": _scalar("SELECT COUNT(*) AS cnt FROM user"),
                "current_loans": _scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
                "current_reservations": _scalar(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
                ),
                "total_copies": _scalar("SELECT COALESCE(SUM(NumStorage), 0) AS cnt FROM book"),
                "available_copies": _scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS cnt FROM book"),
            }
        except DatabaseError:
            return {
                "total_books": 0, "total_users": 0, "current_loans": 0,
                "current_reservations": 0, "total_copies": 0, "available_copies": 0,
            }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose current stock (copies available for loan) is below the threshold."""
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage, NumCanBorrow FROM book "
                "WHERE NumCanBorrow < ? ORDER BY NumCanBorrow, BookName",
                (int(threshold),),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self, limit=None):
        """Books sorted by how many times they have been borrowed (descending)."""
        sql = (
            "SELECT b.BookId, b.BookName, COUNT(ub.id) AS times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )
        params = ()
        if limit:
            sql += " LIMIT ?"
            params = (int(limit),)
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def generate_charts(self):
        """Create bar and pie charts from database results. Returns saved PNG paths."""
        from utils.chart_generator import chart_generator

        frequency = self.get_circulation_frequency(limit=10)
        bar = chart_generator.bar_chart_circulation(
            [(row["BookName"], row["times"]) for row in frequency if row["times"] > 0]
        )
        low_stock = self.get_low_stock_books()
        low_chart = chart_generator.bar_chart_low_stock(
            [(row["BookName"], row["NumCanBorrow"]) for row in low_stock]
        )
        overview = self.get_overview()
        pie = chart_generator.pie_chart_loan_status(
            overview["current_loans"], overview["available_copies"]
        )
        return [path for path in (bar, low_chart, pie) if path]


stats_service = StatsService()
