"""System statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager, db_safe


class StatsService:
    """Aggregated figures for administrators."""

    @db_safe(lambda: {"total_books": 0, "total_copies": 0, "available_copies": 0,
                      "total_users": 0, "active_loans": 0, "reservations": 0})
    def get_summary(self):
        book = db_manager.execute_query(
            "SELECT COUNT(*) AS cnt, COALESCE(SUM(NumStorage), 0) AS stock, "
            "COALESCE(SUM(NumCanBorrow), 0) AS available FROM book"
        )[0]
        users = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")[0]["cnt"]
        loans = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1")[0]["cnt"]
        reservations = db_manager.execute_query(
            "SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0"
        )[0]["cnt"]
        return {
            "total_books": book["cnt"],
            "total_copies": book["stock"],
            "available_copies": book["available"],
            "total_users": users,
            "active_loans": loans,
            "reservations": reservations,
        }

    @db_safe(lambda: [])
    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        rows = db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )
        return [{"title": r["BookName"], "book_id": r["BookId"], "stock": r["NumStorage"]} for r in rows]

    @db_safe(lambda: [])
    def get_circulation_frequency(self):
        rows = db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ur.RecordId) AS frequency "
            "FROM book b LEFT JOIN user_book ur ON ur.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY frequency DESC, b.BookName"
        )
        return [{"book_id": r["BookId"], "title": r["BookName"], "frequency": r["frequency"]} for r in rows]

    @db_safe(lambda: [])
    def get_category_stock(self):
        rows = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS cat, SUM(NumStorage) AS total "
            "FROM book GROUP BY cat ORDER BY total DESC"
        )
        return [{"category": r["cat"], "total": r["total"]} for r in rows]

    @db_safe(lambda: [])
    def generate_charts(self):
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            data = {f"{item['title'][:18]} ({item['book_id']})": item["frequency"] for item in frequency}
            paths.append(chart_generator.generate_bar_chart(
                data, "Top 10 Most Circulated Books", "circulation_frequency",
                xlabel="Book", ylabel="Times borrowed"))

        summary = self.get_summary()
        on_loan = max(0, summary["total_copies"] - summary["available_copies"])
        paths.append(chart_generator.generate_pie_chart(
            {"Available": summary["available_copies"], "On loan": on_loan},
            "Copy availability", "copy_availability"))

        categories = self.get_category_stock()
        if categories:
            paths.append(chart_generator.generate_bar_chart(
                {c["category"]: c["total"] for c in categories},
                "Stock by category", "stock_by_category", xlabel="Category", ylabel="Copies"))
        return [p for p in paths if p]


stats_service = StatsService()
