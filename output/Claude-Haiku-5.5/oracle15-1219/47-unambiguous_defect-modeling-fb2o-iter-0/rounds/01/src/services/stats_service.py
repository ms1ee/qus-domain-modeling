"""System statistics: totals, low stock, circulation frequency and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    """Read-only statistics computed from database queries."""

    @staticmethod
    def _count(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_summary(self):
        return {
            "total_books": self._count("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._count("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._count("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": self._count("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "total_stock": self._count("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "available_copies": self._count("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold: list of dicts with BookName and NumStorage."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self, limit=None):
        """Books sorted by circulation frequency (descending). Each item: (BookName, frequency)."""
        sql = (
            "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Frequency FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName ASC"
        )
        params = ()
        if limit is not None:
            sql += " LIMIT ?"
            params = (int(limit),)
        return [(row["BookName"], int(row["Frequency"])) for row in db_manager.execute_query(sql, params)]

    def get_category_distribution(self):
        rows = db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS Cat, COUNT(*) AS Total FROM book "
            "GROUP BY Cat ORDER BY Total DESC"
        )
        return [(row["Cat"], int(row["Total"])) for row in rows]

    def get_loan_status_counts(self):
        return {
            "On loan": self._count("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "Available": self._count("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
        }

    def generate_charts(self):
        """Create bar and pie charts as PNG files in data/charts. Returns the list of saved paths."""
        paths = []
        frequency = self.get_circulation_frequency(limit=10)
        bar = chart_generator.bar_chart(frequency, "Top 10 Books by Circulation Frequency", "circulation_frequency")
        if bar:
            paths.append(bar)
        categories = self.get_category_distribution()
        pie_categories = chart_generator.pie_chart(categories, "Book Distribution by Category", "category_distribution")
        if pie_categories:
            paths.append(pie_categories)
        status = list(self.get_loan_status_counts().items())
        pie_status = chart_generator.pie_chart(status, "Copies: On Loan vs Available", "loan_status")
        if pie_status:
            paths.append(pie_status)
        return paths


stats_service = StatsService()
