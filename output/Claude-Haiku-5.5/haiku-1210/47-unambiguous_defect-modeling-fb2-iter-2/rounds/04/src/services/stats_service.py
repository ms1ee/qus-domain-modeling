"""System-wide statistics and circulation reports."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.database import db_manager


class StatsService:
    def _scalar(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        return int(rows[0]["value"] or 0)

    def get_overview(self):
        """Totals for books, users, copies, active loans and reservations."""
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS value FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS value FROM user"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS value FROM book"),
            "active_loans": self._scalar("SELECT COUNT(*) AS value FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar("SELECT COUNT(*) AS value FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self):
        """Books sorted by circulation frequency (most circulated first)."""
        return db_manager.execute_query(
            """
            SELECT b.BookId, b.BookName,
                   COUNT(CASE WHEN u.BorrowState = 1 OR u.ReturnTime IS NOT NULL THEN 1 END) AS Frequency
            FROM book b
            LEFT JOIN user_book u ON u.BookId = b.BookId
            GROUP BY b.BookId, b.BookName
            ORDER BY Frequency DESC, b.BookName
            """
        )

    def get_active_loans(self):
        return db_manager.execute_query(
            """
            SELECT u.StudentId, s.Name, u.BookId, b.BookName, u.BorrowTime
            FROM user_book u
            JOIN user s ON s.StudentId = u.StudentId
            JOIN book b ON b.BookId = u.BookId
            WHERE u.BorrowState = 1
            ORDER BY u.BorrowTime, u.StudentId
            """
        )

    def get_overdue_loans(self):
        """Active loans whose loan period has expired, with the number of overdue days."""
        today = date.today()
        overdue = []
        for row in self.get_active_loans():
            borrowed = date.fromisoformat(row["BorrowTime"])
            days_over = (today - borrowed).days - LOAN_PERIOD_DAYS
            if days_over > 0:
                item = dict(row)
                item["DaysOverdue"] = days_over
                item["DueDate"] = (borrowed + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
                overdue.append(item)
        return overdue

    def generate_charts(self):
        """Generate the statistical charts and return the saved PNG paths."""
        from utils.chart_generator import chart_generator

        return chart_generator.generate_all()


stats_service = StatsService()
