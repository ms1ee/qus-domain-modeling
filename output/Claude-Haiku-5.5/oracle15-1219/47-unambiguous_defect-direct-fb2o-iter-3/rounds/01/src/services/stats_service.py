"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    def get_overview(self):
        """Totals of books, copies, users, active loans and reservations, or None on error."""
        try:
            titles = db_manager.execute_query(
                "SELECT COUNT(*) AS n, COALESCE(SUM(NumStorage), 0) AS copies FROM book")[0]
            users = db_manager.execute_query("SELECT COUNT(*) AS n FROM user")[0]["n"]
            loans = db_manager.execute_query(
                "SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 1")[0]["n"]
            reservations = db_manager.execute_query(
                "SELECT COUNT(*) AS n FROM user_book WHERE BookingState > 0")[0]["n"]
        except DatabaseError:
            return None
        return {
            "titles": titles["n"],
            "copies": titles["copies"],
            "users": users,
            "active_loans": loans,
            "reservations": reservations,
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        try:
            return db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName", (threshold,))
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (most first)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Times FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName")
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS Count "
                "FROM book GROUP BY Category ORDER BY Count DESC")
        except DatabaseError:
            return []

    def generate_charts(self):
        """Generate PNG charts into data/charts. Returns the list of saved file paths."""
        paths = []
        frequency = [row for row in self.get_circulation_frequency() if row["Times"] > 0][:10]
        if frequency:
            paths.append(chart_generator.bar_chart(
                [row["BookName"] for row in frequency], [row["Times"] for row in frequency],
                "Top Books by Circulation", "circulation_frequency.png"))
        categories = self.get_category_distribution()
        if categories:
            paths.append(chart_generator.pie_chart(
                [row["Category"] for row in categories], [row["Count"] for row in categories],
                "Book Distribution by Category", "category_distribution.png"))
        low_stock = self.get_low_stock_books()
        if low_stock:
            paths.append(chart_generator.bar_chart(
                [row["BookName"] for row in low_stock], [row["NumStorage"] for row in low_stock],
                f"Low Stock Books (fewer than {LOW_STOCK_THRESHOLD} copies)", "low_stock.png"))
        return [path for path in paths if path]


stats_service = StatsService()
