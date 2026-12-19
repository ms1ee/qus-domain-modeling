"""System statistics and chart data."""

from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


def _short(text, length=20):
    text = str(text or "")
    return text if len(text) <= length else text[:length - 3] + "..."


class StatsService:
    def _scalar(self, sql, params=()):
        return db_manager.execute_query(sql, params)[0]["n"]

    def get_overview(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS n FROM book"),
            "total_users": self._scalar('SELECT COUNT(*) AS n FROM "user"'),
            "current_loans": self._scalar("SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 1"),
            "reservations": self._scalar(
                "SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
            "total_stock": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS n FROM book"),
        }

    def low_stock_books(self):
        """Books whose stock quantity is below the low-stock threshold."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (LOW_STOCK_THRESHOLD,),
        )

    def circulation_frequency(self):
        """Books sorted by number of circulation records (most circulated first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.id) AS times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )

    def generate_charts(self):
        """Generate bar and pie charts from database results. Returns the saved PNG paths."""
        paths = []
        top = [r for r in self.circulation_frequency() if r["times"] > 0][:10]
        if top:
            path = chart_generator.bar_chart([_short(r["BookName"]) for r in top],
                                             [r["times"] for r in top],
                                             "Top circulated books", "circulation_frequency")
            if path:
                paths.append(path)

        status = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumStorage - NumCanBorrow), 0) AS on_loan, "
            "COALESCE(SUM(NumCanBorrow), 0) AS available FROM book"
        )[0]
        if status["on_loan"] + status["available"] > 0:
            path = chart_generator.pie_chart(["On loan", "Available"],
                                             [status["on_loan"], status["available"]],
                                             "Copies on loan vs available", "loan_status")
            if path:
                paths.append(path)

        low = self.low_stock_books()
        if low:
            path = chart_generator.bar_chart([_short(r["BookName"]) for r in low],
                                             [r["NumStorage"] for r in low],
                                             f"Books with stock below {LOW_STOCK_THRESHOLD}",
                                             "low_stock")
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
