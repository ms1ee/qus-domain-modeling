"""System-wide statistics and chart data."""
from config.settings import LOW_STOCK_THRESHOLD
from services.borrow_service import borrow_service  # noqa: F401  (keeps circulation logic importable)
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


class StatsService:
    """Builds statistics for administrators."""

    def get_summary(self):
        try:
            book = db_manager.execute_query(
                "SELECT COUNT(*) AS titles, COALESCE(SUM(NumStorage), 0) AS copies, "
                "COALESCE(SUM(NumCanBorrow), 0) AS available, COALESCE(SUM(NumBookinged), 0) AS reserved "
                "FROM book"
            )[0]
            users = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"]
            loans = db_manager.execute_query("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")[0]["c"]
            reservations = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
            )[0]["c"]
        except DatabaseError as exc:
            log_error("stats_summary", str(exc))
            return None
        return {
            "total_titles": int(book["titles"]),
            "total_copies": int(book["copies"]),
            "available_copies": int(book["available"]),
            "reserved_requests": int(book["reserved"]),
            "total_users": int(users),
            "current_loans": int(loans),
            "current_reservations": int(reservations),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage, NumCanBorrow FROM book "
                "WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(ub.LoanId) AS Frequency FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
            )
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS Titles "
                "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY Titles DESC"
            )
        except DatabaseError:
            return []

    def generate_charts(self):
        """Create charts from database results. Returns a list of saved PNG paths."""
        paths = []
        frequency = [row for row in self.get_circulation_frequency()[:10] if row["Frequency"]]
        if frequency:
            path = chart_generator.bar_chart(
                [str(row["BookName"])[:20] for row in frequency],
                [int(row["Frequency"]) for row in frequency],
                "Top circulated books",
                "Book",
                "Times borrowed",
                "circulation_frequency",
            )
            if path:
                paths.append(path)

        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.pie_chart(
                [str(row["Category"]) for row in categories],
                [int(row["Titles"]) for row in categories],
                "Book distribution by category",
                "category_distribution",
            )
            if path:
                paths.append(path)

        summary = self.get_summary()
        if summary and summary["total_copies"] > 0:
            on_loan = summary["total_copies"] - summary["available_copies"]
            path = chart_generator.pie_chart(
                ["On loan", "Available"],
                [on_loan, summary["available_copies"]],
                "Copy circulation status",
                "copy_status",
            )
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
