"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_summary(self):
        frequency = db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
        )
        low_stock = db_manager.execute_query(
            "SELECT BookId, BookName, NumCanBorrow AS Stock FROM book WHERE NumCanBorrow < ? "
            "ORDER BY NumCanBorrow, BookId",
            (LOW_STOCK_THRESHOLD,),
        )
        total_copies = self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book")
        available = self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book")
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "total_copies": total_copies,
            "copies_on_loan": total_copies - available,
            "low_stock": low_stock,
            "frequency": frequency,
        }

    def generate_charts(self):
        """Create bar and pie charts from database results. Returns saved PNG paths."""
        summary = self.get_summary()
        paths = []

        top = [r for r in summary["frequency"] if r["Times"] > 0][:10]
        if top:
            path = chart_generator.bar_chart(
                [(r["BookName"] or r["BookId"])[:20] for r in top],
                [r["Times"] for r in top],
                "Top Books by Circulation",
                "circulation_frequency",
            )
            if path:
                paths.append(path)

        categories = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS Cat, COUNT(*) AS Cnt "
            "FROM book GROUP BY Cat ORDER BY Cnt DESC"
        )
        if categories:
            path = chart_generator.pie_chart(
                [r["Cat"] for r in categories],
                [r["Cnt"] for r in categories],
                "Book Distribution by Category",
                "category_distribution",
            )
            if path:
                paths.append(path)

        if summary["total_copies"] > 0:
            path = chart_generator.pie_chart(
                ["Available", "On loan"],
                [summary["total_copies"] - summary["copies_on_loan"], summary["copies_on_loan"]],
                "Copies Available vs On Loan",
                "loan_status",
            )
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
