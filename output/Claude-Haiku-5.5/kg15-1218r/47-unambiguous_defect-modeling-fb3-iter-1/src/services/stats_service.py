"""System-wide statistics, overdue tracking and chart generation."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.logger import log_operation


class StatsService:
    @staticmethod
    def _scalar(sql, params=(), key="c"):
        rows = db_manager.execute_query(sql, params)
        if not rows or rows[0].get(key) is None:
            return 0
        return rows[0][key]

    def get_summary(self):
        rows = db_manager.execute_query(
            "SELECT COUNT(*) AS titles, COALESCE(SUM(NumStorage), 0) AS copies, "
            "COALESCE(SUM(NumCanBorrow), 0) AS available FROM book")
        book_row = rows[0] if rows else {"titles": 0, "copies": 0, "available": 0}
        return {
            "total_books": book_row["titles"],
            "total_copies": book_row["copies"],
            "available_copies": book_row["available"],
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "overdue_loans": len(self.get_overdue_loans()),
            "low_stock_titles": len(self.get_low_stock_books()),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        rows = db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName", (threshold,))
        return [{"book_id": r["BookId"], "title": r["BookName"], "stock": r["NumStorage"]} for r in rows]

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (highest first)."""
        rows = db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName")
        data = [{"book_id": r["BookId"], "title": r["BookName"], "times": r["times"]} for r in rows]
        return sorted(data, key=lambda item: item["times"], reverse=True)

    def get_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, b.BookName FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        return rows

    def get_overdue_loans(self):
        cutoff = (date.today() - timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, b.BookName FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 AND ub.BorrowTime < ? "
            "ORDER BY ub.BorrowTime", (cutoff,))
        return rows

    def generate_charts(self):
        """Generate bar and pie charts from database results. Returns a list of PNG paths."""
        paths = []
        frequency = [f for f in self.get_circulation_frequency() if f["times"] > 0][:10]
        if frequency:
            path = chart_generator.bar_chart(
                [f["title"] for f in frequency], [f["times"] for f in frequency],
                "Top Books by Circulation Frequency", "circulation_frequency")
            if path:
                paths.append(path)
        summary = self.get_summary()
        on_loan = summary["total_copies"] - summary["available_copies"]
        pie = chart_generator.pie_chart(
            ["Available copies", "On loan"], [summary["available_copies"], on_loan],
            "Copy Availability", "availability_pie")
        if pie:
            paths.append(pie)
        low = self.get_low_stock_books()
        if low:
            bar = chart_generator.bar_chart(
                [item["title"] for item in low], [item["stock"] for item in low],
                f"Low Stock Books (fewer than {LOW_STOCK_THRESHOLD} copies)", "low_stock")
            if bar:
                paths.append(bar)
        log_operation("CHARTS", "system", f"generated {len(paths)} chart(s)")
        return paths


stats_service = StatsService()
