"""System statistics and chart data generation."""
from config.settings import LOW_STOCK_THRESHOLD
from services.book_service import book_service
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    """Aggregated statistics for administrators."""

    def get_overview(self):
        """Totals of books, copies, users, active loans and reservations, or None on error."""
        try:
            books = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt, COALESCE(SUM(NumStorage), 0) AS stock FROM book")[0]
            users = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")[0]
            loans = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1")[0]
            reservations = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0")[0]
        except DatabaseError:
            return None
        return {
            "total_books": books["cnt"],
            "total_copies": books["stock"],
            "total_users": users["cnt"],
            "active_loans": loans["cnt"],
            "active_reservations": reservations["cnt"],
        }

    def get_low_stock_books(self):
        return book_service.get_low_stock_books(LOW_STOCK_THRESHOLD)

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (most first)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS times FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName")
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(Category, 'Uncategorized') AS category, COUNT(*) AS cnt "
                "FROM book GROUP BY category ORDER BY cnt DESC")
        except DatabaseError:
            return []

    def generate_charts(self):
        """Create PNG charts in data/charts. Returns a list of created file paths."""
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            path = chart_generator.generate_bar_chart(
                [row["BookName"] for row in frequency], [row["times"] for row in frequency],
                "Top circulated books", name="circulation_frequency", y_label="Times borrowed")
            if path:
                paths.append(path)
        distribution = self.get_category_distribution()
        if distribution:
            path = chart_generator.generate_pie_chart(
                [row["category"] for row in distribution], [row["cnt"] for row in distribution],
                "Book distribution by category", name="category_distribution")
            if path:
                paths.append(path)
        try:
            stock = db_manager.execute_query(
                "SELECT COALESCE(SUM(NumCanBorrow), 0) AS available, COALESCE(SUM(NumStorage), 0) AS total "
                "FROM book")[0]
        except DatabaseError:
            stock = None
        if stock and stock["total"] > 0:
            on_loan = stock["total"] - stock["available"]
            path = chart_generator.generate_pie_chart(
                ["Available", "On loan"], [stock["available"], on_loan],
                "Copies available vs on loan", name="stock_status")
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
