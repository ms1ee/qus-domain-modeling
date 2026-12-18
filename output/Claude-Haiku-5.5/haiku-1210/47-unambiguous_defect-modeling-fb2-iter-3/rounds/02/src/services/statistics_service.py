"""System-wide statistics and chart data."""
from services.book_service import book_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


class StatisticsService:
    """Aggregates counts and circulation data from the database."""

    def get_summary(self):
        try:
            total_books = book_service.count_books()
            total_users = user_service.count_users()
            loans = int(db_manager.execute_query(
                "SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 1")[0]["n"])
            reservations = int(db_manager.execute_query(
                "SELECT COUNT(*) AS n FROM user_book WHERE BookingState > 0")[0]["n"])
        except DatabaseError:
            return None
        return {
            "total_books": total_books,
            "total_users": total_users,
            "current_loans": loans,
            "current_reservations": reservations,
            "low_stock_books": book_service.get_low_stock_books(),
        }

    def get_circulation_frequency(self, limit=None):
        """Books sorted by circulation frequency (number of circulation records), descending."""
        sql = (
            "SELECT b.BookId AS bookId, b.BookName AS bookName, COUNT(ub.StudentId) AS times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookId"
        )
        params = ()
        if limit:
            sql += " LIMIT ?"
            params = (int(limit),)
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(Category, 'Uncategorized') AS category, COUNT(*) AS total "
                "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY total DESC"
            )
        except DatabaseError:
            return []

    def generate_charts(self):
        """Generate bar and pie charts. Returns the list of saved PNG paths."""
        paths = []
        try:
            freq = self.get_circulation_frequency(limit=10)
            if freq:
                path = chart_generator.generate_bar_chart(
                    [r["bookName"] for r in freq],
                    [r["times"] for r in freq],
                    "Top circulated books",
                    prefix="circulation_bar",
                    xlabel="Book",
                    ylabel="Circulation count",
                )
                if path:
                    paths.append(path)
            dist = self.get_category_distribution()
            if dist:
                path = chart_generator.generate_pie_chart(
                    [r["category"] for r in dist],
                    [r["total"] for r in dist],
                    "Book distribution by category",
                    prefix="category_pie",
                )
                if path:
                    paths.append(path)
            low = book_service.get_low_stock_books()
            if low:
                path = chart_generator.generate_bar_chart(
                    [b.bookName for b in low],
                    [b.numStorage for b in low],
                    "Low stock books",
                    prefix="low_stock_bar",
                    xlabel="Book",
                    ylabel="Stock quantity",
                )
                if path:
                    paths.append(path)
        except DatabaseError as exc:
            log_error("statistics_charts", str(exc))
        return paths


statistics_service = StatisticsService()
