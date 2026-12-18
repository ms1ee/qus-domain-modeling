"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_overview(self):
        total_copies = self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book")
        available = self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book")
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_copies": total_copies,
            "available_copies": available,
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0 AND BorrowState = 0"
            ),
        }

    def get_low_stock_books(self):
        """Books whose available stock is below the low-stock threshold."""
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumCanBorrow AS CurrentStock, NumStorage "
            "FROM book WHERE NumCanBorrow < ? ORDER BY NumCanBorrow, BookName",
            (LOW_STOCK_THRESHOLD,),
        )

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (highest first)."""
        return db_manager.execute_query(
            "SELECT b.BookName AS BookName, b.BookId AS BookId, COUNT(ub.RecordId) AS Frequency "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
        )

    def generate_charts(self):
        """Create bar and pie charts from database results. Returns list of PNG paths."""
        paths = []
        frequency = [r for r in self.get_circulation_frequency() if r["Frequency"] > 0][:10]
        bar_data = {f"{r['BookName']} ({r['BookId']})": r["Frequency"] for r in frequency}
        bar_path = chart_generator.bar_chart(
            bar_data, "Top 10 Books by Circulation Frequency", "circulation_frequency",
            xlabel="Book", ylabel="Times borrowed",
        )
        if bar_path:
            paths.append(bar_path)

        total = self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book")
        available = self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book")
        pie_path = chart_generator.pie_chart(
            {"Available": available, "On loan": max(total - available, 0)},
            "Copies: Available vs On Loan",
            "loan_status",
        )
        if pie_path:
            paths.append(pie_path)
        return paths


stats_service = StatsService()
