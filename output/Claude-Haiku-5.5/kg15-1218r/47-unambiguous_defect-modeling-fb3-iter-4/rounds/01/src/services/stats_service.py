"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import GENERIC_DB_ERROR, db_manager, db_safe


class StatsService:
    def __init__(self):
        self.db = db_manager

    @db_safe(None)
    def get_summary(self):
        def scalar(sql, params=()):
            return int(self.db.execute_query(sql, params)[0]["c"])

        summary = {
            "total_books": scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "total_copies": scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "available_copies": scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
        }
        summary["low_stock"] = self.db.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (LOW_STOCK_THRESHOLD,),
        )
        summary["circulation"] = self.db.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )
        return summary

    @db_safe([])
    def generate_charts(self):
        """Generate a bar chart (circulation frequency) and a pie chart (loan status)."""
        summary = self.get_summary()
        if summary is None:
            return []
        paths = []
        top = [item for item in summary["circulation"] if item["times"]][:10]
        if top:
            path = chart_generator.generate_bar_chart(
                [str(item["BookName"])[:20] for item in top],
                [int(item["times"]) for item in top],
                "Top circulated books",
                "circulation_bar",
            )
            if path:
                paths.append(path)
        on_loan = summary["active_loans"]
        available = summary["available_copies"]
        if on_loan + available > 0:
            path = chart_generator.generate_pie_chart(
                ["On loan", "Available"],
                [on_loan, available],
                "Copy status: on loan vs available",
                "loan_status_pie",
            )
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
