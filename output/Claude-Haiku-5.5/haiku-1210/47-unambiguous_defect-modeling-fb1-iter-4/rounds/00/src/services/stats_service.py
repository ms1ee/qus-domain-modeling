"""System-wide statistics and chart generation."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


def _scalar(sql, params=()):
    rows = db_manager.execute_query(sql, params)
    return int(rows[0]["c"] or 0) if rows else 0


def _short(text, limit=20):
    text = str(text or "")
    return text if len(text) <= limit else text[:limit - 3] + "..."


class StatsService:
    def get_summary(self):
        overdue_before = (date.today() - timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        return {
            "total_books": _scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": _scalar("SELECT COUNT(*) AS c FROM user"),
            "current_loans": _scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": _scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "overdue_loans": _scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?",
                (overdue_before,),
            ),
            "low_stock_books": len(self.get_low_stock_books(LOW_STOCK_THRESHOLD)),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumCanBorrow FROM book WHERE NumCanBorrow < ? "
            "ORDER BY NumCanBorrow, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self):
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Frequency "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
        )

    def get_copy_status(self):
        rows = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumStorage), 0) AS total, COALESCE(SUM(NumCanBorrow), 0) AS available FROM book"
        )
        if not rows:
            return {"total": 0, "available": 0}
        return {"total": int(rows[0]["total"]), "available": int(rows[0]["available"])}

    def generate_charts(self):
        paths = []
        top = [row for row in self.get_circulation_frequency() if row["Frequency"] > 0][:10]
        if top:
            path = chart_generator.bar_chart(
                [_short(row["BookName"]) for row in top],
                [row["Frequency"] for row in top],
                "Top 10 books by circulation frequency",
                "circulation_frequency",
            )
            if path:
                paths.append(path)
        status = self.get_copy_status()
        on_loan = max(status["total"] - status["available"], 0)
        path = chart_generator.pie_chart(
            ["Available", "On loan"],
            [status["available"], on_loan],
            "Copy status across the library",
            "copy_status",
        )
        if path:
            paths.append(path)
        return paths


stats_service = StatsService()
