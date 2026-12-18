"""System-wide statistics and chart generation."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        return int(list(rows[0].values())[0] or 0)

    def _count_overdue(self):
        cutoff = date.today() - timedelta(days=LOAN_PERIOD_DAYS)
        count = 0
        for row in db_manager.execute_query("SELECT BorrowTime FROM user_book WHERE BorrowState = 1"):
            try:
                if datetime.strptime(row["BorrowTime"], "%Y-%m-%d").date() < cutoff:
                    count += 1
            except (TypeError, ValueError):
                continue
        return count

    def get_summary(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
            "overdue_loans": self._count_overdue(),
            "reservations": self._scalar("SELECT COUNT(*) FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock_books(self):
        return db_manager.execute_query(
            "SELECT BookId AS book_id, BookName AS title, NumStorage AS stock FROM book "
            "WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (LOW_STOCK_THRESHOLD,),
        )

    def get_circulation_frequency(self):
        """Books sorted by how many times they were borrowed (highest first)."""
        return db_manager.execute_query(
            "SELECT b.BookId AS book_id, b.BookName AS title, COUNT(ub.BookId) AS times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )

    def get_category_distribution(self):
        rows = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS label, "
            "COALESCE(SUM(NumStorage), 0) AS value FROM book GROUP BY label ORDER BY value DESC"
        )
        return [(row["label"], row["value"]) for row in rows]

    def get_status_distribution(self):
        rows = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumCanBorrow), 0) AS available, "
            "COALESCE(SUM(NumStorage - NumCanBorrow), 0) AS on_loan FROM book"
        )
        if not rows:
            return []
        return [("Available", rows[0]["available"]), ("On loan", rows[0]["on_loan"])]

    def generate_charts(self):
        """Generate the statistical charts (PNG) into data/charts. Returns the list of saved paths."""
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        bar = chart_generator.generate_bar_chart(
            [(item["title"], item["times"]) for item in frequency],
            "Top 10 most circulated books",
            "circulation_bar",
            ylabel="Times borrowed",
        )
        if bar:
            paths.append(bar)
        pie = chart_generator.generate_pie_chart(
            self.get_category_distribution(), "Stock distribution by category", "category_pie"
        )
        if pie:
            paths.append(pie)
        status = chart_generator.generate_pie_chart(
            self.get_status_distribution(), "Copies available vs on loan", "status_pie"
        )
        if status:
            paths.append(status)
        return paths


stats_service = StatsService()
