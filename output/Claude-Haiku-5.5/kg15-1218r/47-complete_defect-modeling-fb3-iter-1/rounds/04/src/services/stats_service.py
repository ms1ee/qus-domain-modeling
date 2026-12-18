"""System-wide statistics and chart generation."""

from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


def _first_value(rows, key, default=0):
    if not rows:
        return default
    value = rows[0].get(key)
    return default if value is None else value


class StatsService:
    def get_summary(self):
        book_rows = db_manager.execute_query(
            "SELECT COUNT(*) AS total, COALESCE(SUM(NumStorage), 0) AS copies, "
            "COALESCE(SUM(NumCanBorrow), 0) AS available FROM book"
        )
        user_rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM user")
        loan_rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 1")
        reservation_rows = db_manager.execute_query(
            "SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
        )
        return {
            "total_books": int(_first_value(book_rows, "total")),
            "total_copies": int(_first_value(book_rows, "copies")),
            "available_copies": int(_first_value(book_rows, "available")),
            "total_users": int(_first_value(user_rows, "total")),
            "active_loans": int(_first_value(loan_rows, "total")),
            "pending_reservations": int(_first_value(reservation_rows, "total")),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self):
        """Books with their number of loans, sorted by frequency (descending)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(u.RecordId) AS times FROM book b "
            "LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS Category, "
            "COUNT(*) AS total FROM book GROUP BY 1 ORDER BY total DESC"
        )

    def generate_statistics_charts(self):
        """Generate bar and pie charts (PNG). Returns the list of saved file paths."""
        paths = []
        frequency = [row for row in self.get_circulation_frequency() if row["times"] > 0][:10]
        if frequency:
            data = {f"{row['BookName']} ({row['BookId']})": row["times"] for row in frequency}
            path = chart_generator.generate_bar_chart(
                data,
                "Top circulated books",
                name="circulation_frequency",
                xlabel="Book",
                ylabel="Times borrowed",
            )
            if path:
                paths.append(path)

        categories = {row["Category"]: row["total"] for row in self.get_category_distribution()}
        path = chart_generator.generate_pie_chart(categories, "Books by category", name="category_distribution")
        if path:
            paths.append(path)

        summary = self.get_summary()
        status = {
            "Available copies": summary["available_copies"],
            "On loan": summary["active_loans"],
        }
        path = chart_generator.generate_pie_chart(status, "Copy status", name="copy_status")
        if path:
            paths.append(path)
        return paths


stats_service = StatsService()
