"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    """Aggregated statistics for administrators."""

    def get_summary(self):
        """Totals for books, stock, users, loans and reservations, or None on error."""
        try:
            books = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt, COALESCE(SUM(NumStorage), 0) AS stock FROM book"
            )[0]
            users = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")[0]["cnt"]
            loans = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"
            )[0]["cnt"]
            reservations = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0 "
                "AND BorrowState = 0 AND ReturnTime IS NULL"
            )[0]["cnt"]
        except DatabaseError:
            return None
        return {
            "total_books": books["cnt"],
            "total_stock": books["stock"],
            "total_users": users,
            "current_loans": loans,
            "current_reservations": reservations,
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (most first)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookName, b.BookId, COUNT(ub.RecordId) AS Times FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
                "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
            )
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS Count FROM book "
                "GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY Count DESC"
            )
        except DatabaseError:
            return []

    def generate_charts(self):
        """Generate bar and pie charts from query results. Returns list of saved PNG paths."""
        paths = []
        frequency = self.get_circulation_frequency()
        top = [row for row in frequency if row["Times"] > 0][:10]
        if top:
            path = chart_generator.generate_bar_chart(
                [row["BookName"] for row in top],
                [row["Times"] for row in top],
                "Top circulated books",
                name="circulation_bar",
            )
            if path:
                paths.append(path)
        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.generate_pie_chart(
                [row["Category"] for row in categories],
                [row["Count"] for row in categories],
                "Books by category",
                name="category_pie",
            )
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
