"""System-wide statistics and chart data."""
from config.settings import LOW_STOCK_THRESHOLD
from services.borrow_service import borrow_service
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    def get_overview(self):
        book_row = db_manager.execute_query(
            "SELECT COUNT(*) AS books, COALESCE(SUM(NumStorage), 0) AS copies, "
            "COALESCE(SUM(NumCanBorrow), 0) AS available FROM book")[0]
        return {
            "total_books": book_row["books"],
            "total_copies": book_row["copies"],
            "available_copies": book_row["available"],
            "total_users": db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"],
            "active_loans": db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")[0]["c"],
            "active_reservations": db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0")[0]["c"],
            "overdue_loans": len(borrow_service.get_overdue_loans()),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,))

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (most first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.LoanId) AS times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName")

    def generate_charts(self):
        """Create a bar chart (circulation frequency) and a pie chart (loan status).
        Returns {'bar': path or None, 'pie': path or None}."""
        frequency = self.get_circulation_frequency()
        top = {row["BookId"]: row["times"] for row in frequency[:10]}
        overview = self.get_overview()
        bar = chart_generator.generate_bar_chart(
            top, "Top 10 Books by Circulation Frequency",
            name="circulation_frequency", xlabel="Book ID", ylabel="Times circulated")
        pie = chart_generator.generate_pie_chart(
            {"On loan": overview["active_loans"],
             "Available": overview["available_copies"]},
            "Copies: On Loan vs Available", name="loan_status")
        return {"bar": bar, "pie": pie}


stats_service = StatsService()
