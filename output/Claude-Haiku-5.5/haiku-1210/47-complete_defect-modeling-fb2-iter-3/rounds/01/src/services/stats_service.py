"""System-wide statistics and chart data."""
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    def _count(self, sql, params=()) -> int:
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["cnt"]) if rows else 0

    def get_overview(self) -> dict:
        return {
            "total_books": self._count("SELECT COUNT(*) AS cnt FROM book"),
            "total_copies": self._count("SELECT COALESCE(SUM(NumStorage), 0) AS cnt FROM book"),
            "total_users": self._count("SELECT COUNT(*) AS cnt FROM user"),
            "active_loans": self._count("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
            "reservations": self._count(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
        }

    def low_stock_books(self, threshold=3) -> list:
        rows = db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )
        return [{"title": r["BookName"], "book_id": r["BookId"], "stock": int(r["NumStorage"] or 0)}
                for r in rows]

    def circulation_frequency(self) -> list:
        """Books sorted by number of borrows (highest first)."""
        rows = db_manager.execute_query(
            "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ub.RecordId) AS times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName ASC"
        )
        return [{"title": r["BookName"], "book_id": r["BookId"], "count": int(r["times"])} for r in rows]

    def generate_charts(self) -> list:
        """Create bar and pie charts from database results. Returns saved PNG paths."""
        paths = []
        freq = [f for f in self.circulation_frequency()[:10] if f["count"] > 0]
        path = chart_generator.bar_chart([f["title"] for f in freq], [f["count"] for f in freq],
                                         "Top 10 books by circulation", "circulation_frequency",
                                         ylabel="Borrow count")
        if path:
            paths.append(path)

        cats = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, COUNT(*) AS cnt "
            "FROM book GROUP BY 1 ORDER BY 1"
        )
        path = chart_generator.pie_chart([c["Category"] for c in cats], [int(c["cnt"]) for c in cats],
                                         "Book distribution by category", "category_distribution")
        if path:
            paths.append(path)

        stock = db_manager.execute_query(
            "SELECT BookName, NumStorage FROM book ORDER BY NumStorage ASC, BookName LIMIT 10"
        )
        path = chart_generator.bar_chart([s["BookName"] for s in stock], [int(s["NumStorage"] or 0) for s in stock],
                                         "Stock levels of the 10 lowest-stock books", "stock_levels",
                                         ylabel="Stock quantity")
        if path:
            paths.append(path)
        return paths


stats_service = StatsService()
