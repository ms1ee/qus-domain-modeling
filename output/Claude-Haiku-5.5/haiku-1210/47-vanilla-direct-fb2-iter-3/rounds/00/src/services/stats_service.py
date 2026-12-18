"""System-wide statistics and chart generation."""

from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


def _scalar(sql, params=()):
    rows = db_manager.execute_query(sql, params)
    if not rows:
        return 0
    value = list(rows[0].values())[0]
    return int(value or 0)


class StatsService:
    def get_overview(self):
        return {
            "total_books": _scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": _scalar("SELECT COUNT(*) AS c FROM user"),
            "current_loans": _scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "current_reservations": _scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock_books(self):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (LOW_STOCK_THRESHOLD,),
        )

    def get_circulation_frequency(self):
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.BookId) AS TimesCirculated FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY TimesCirculated DESC, b.BookName"
        )

    def generate_charts(self):
        """Create bar and pie charts from database results. Returns list of PNG paths."""
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            data = {f"{i}. {row['BookName'][:18]}": int(row["TimesCirculated"])
                    for i, row in enumerate(frequency, start=1)}
            path = chart_generator.generate_bar_chart(
                data, "Top Circulated Books", "Book", "Circulation count", "circulation_bar")
            if path:
                paths.append(path)

        category_rows = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS Cat, "
            "COUNT(*) AS Cnt FROM book GROUP BY Cat"
        )
        if category_rows:
            data = {row["Cat"]: int(row["Cnt"]) for row in category_rows}
            path = chart_generator.generate_pie_chart(
                data, "Book Distribution by Category", "category_pie")
            if path:
                paths.append(path)

        inventory = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumCanBorrow), 0) AS available, "
            "COALESCE(SUM(NumStorage - NumCanBorrow), 0) AS on_loan FROM book"
        )
        if inventory:
            data = {"Available": int(inventory[0]["available"]),
                    "On loan": int(inventory[0]["on_loan"])}
            path = chart_generator.generate_pie_chart(
                data, "Inventory Status (Copies)", "inventory_pie")
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
