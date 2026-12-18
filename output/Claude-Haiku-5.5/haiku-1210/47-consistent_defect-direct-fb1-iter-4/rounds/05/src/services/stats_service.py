"""System statistics and chart data."""
import datetime as dt

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


def _short(text, limit=18):
    text = str(text or "")
    return text if len(text) <= limit else text[: limit - 3] + "..."


class StatsService:
    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return rows[0]["n"] if rows else 0

    def get_summary(self):
        today = dt.date.today().isoformat()
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS n FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS n FROM book"),
            "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS n FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS n FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 1"),
            "overdue_loans": self._scalar(
                f"SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 1 "
                f"AND date(BorrowTime, '+{LOAN_PERIOD_DAYS} days') < ?",
                (today,),
            ),
            "pending_reservations": self._scalar(
                "SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
            "low_stock_titles": self._scalar(
                "SELECT COUNT(*) AS n FROM book WHERE NumStorage < ?", (LOW_STOCK_THRESHOLD,)),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage, NumCanBorrow FROM book "
            "WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self):
        """All books with their number of borrow records, most circulated first."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.LoanId) AS CirculationCount "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY CirculationCount DESC, b.BookName"
        )

    def generate_charts(self):
        """Create statistical charts in data/charts. Returns a list of PNG paths."""
        paths = []
        frequency = [row for row in self.get_circulation_frequency() if row["CirculationCount"] > 0][:10]
        if frequency:
            path = chart_generator.bar_chart(
                [_short(row["BookName"]) for row in frequency],
                [row["CirculationCount"] for row in frequency],
                "Top circulated books", "Book", "Number of loans", prefix="circulation_bar")
            if path:
                paths.append(path)
        summary = self.get_summary()
        on_loan = summary["total_copies"] - summary["available_copies"]
        path = chart_generator.pie_chart(
            ["Available", "On loan"],
            [summary["available_copies"], on_loan],
            "Copy availability", prefix="availability_pie")
        if path:
            paths.append(path)
        low_stock = self.get_low_stock_books()
        if low_stock:
            path = chart_generator.bar_chart(
                [_short(row["BookName"]) for row in low_stock],
                [row["NumStorage"] for row in low_stock],
                f"Low stock titles (fewer than {LOW_STOCK_THRESHOLD} copies)",
                "Book", "Copies", prefix="low_stock_bar")
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
