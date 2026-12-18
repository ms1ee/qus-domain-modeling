"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from services.book_service import book_service
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


def _short(text, limit=18):
    text = text or ""
    return text if len(text) <= limit else text[:limit - 2] + ".."


class StatsService:
    """Aggregates counts, low-stock lists and circulation frequency."""

    @staticmethod
    def _count(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["cnt"] or 0) if rows else 0

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been circulated (highest first)."""
        rows = db_manager.execute_query(
            "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ur.Id) AS Frequency "
            "FROM book b LEFT JOIN user_book ur ON ur.BookId = b.BookId "
            "AND (ur.BorrowState = 1 OR ur.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName ASC"
        )
        return [
            {"book_id": r["BookId"], "book_name": r["BookName"], "frequency": int(r["Frequency"])}
            for r in rows
        ]

    def get_overview(self):
        """Totals, current loans, reservations, low-stock books and frequency ranking."""
        try:
            return {
                "total_books": self._count("SELECT COUNT(*) AS cnt FROM book"),
                "total_users": self._count("SELECT COUNT(*) AS cnt FROM user"),
                "current_loans": self._count("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
                "reservations": self._count(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0 "
                    "AND BorrowState = 0 AND ReturnTime IS NULL"
                ),
                "available_copies": self._count(
                    "SELECT COALESCE(SUM(NumCanBorrow), 0) AS cnt FROM book"
                ),
                "low_stock": book_service.get_low_stock_books(LOW_STOCK_THRESHOLD),
                "frequency": self.get_circulation_frequency(),
            }
        except DatabaseError as exc:
            log_error("statistics overview", str(exc))
            return None

    def generate_charts(self):
        """Create a bar chart (circulation frequency) and a pie chart (copy status).

        Returns the list of saved PNG paths.
        """
        paths = []
        try:
            top = [f for f in self.get_circulation_frequency() if f["frequency"] > 0][:10]
            if top:
                paths.append(chart_generator.generate_bar_chart(
                    [_short(f["book_name"]) for f in top],
                    [f["frequency"] for f in top],
                    "Top Books by Circulation Frequency",
                    name="circulation_frequency",
                    xlabel="Book",
                    ylabel="Times circulated",
                ))
            available = self._count("SELECT COALESCE(SUM(NumCanBorrow), 0) AS cnt FROM book")
            on_loan = self._count("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1")
            if available + on_loan > 0:
                paths.append(chart_generator.generate_pie_chart(
                    ["On shelf", "On loan"],
                    [available, on_loan],
                    "Copies: On Shelf vs On Loan",
                    name="copy_status",
                ))
        except DatabaseError as exc:
            log_error("chart data", str(exc))
        return [p for p in paths if p]


stats_service = StatsService()
