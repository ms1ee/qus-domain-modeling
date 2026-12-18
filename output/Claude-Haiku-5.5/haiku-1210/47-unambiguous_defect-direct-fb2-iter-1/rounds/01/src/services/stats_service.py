"""System-wide statistics for administrators."""

import sqlite3

from config.settings import LOW_STOCK_THRESHOLD
from services.borrow_service import borrow_service
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.errors import DatabaseError

_DB_ERRORS = (DatabaseError, sqlite3.Error)


class StatsService:
    """Aggregates counts, inventory warnings and circulation frequency."""

    def _count(self, sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
            return int(rows[0]["total"] or 0) if rows else 0
        except _DB_ERRORS:
            return 0

    def get_overview(self):
        overdue = len([row for row in borrow_service.list_active_loans() if row.get("Overdue") == "Yes"])
        return {
            "Total books": self._count("SELECT COUNT(*) AS total FROM book"),
            "Total book copies": self._count("SELECT COALESCE(SUM(NumStorage), 0) AS total FROM book"),
            "Total users": self._count("SELECT COUNT(*) AS total FROM user"),
            "Current loans": self._count("SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 1"),
            "Current reservations": self._count("SELECT COUNT(*) AS total FROM user_book WHERE BookingState > 0"),
            "Overdue loans": overdue,
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        try:
            rows = db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except _DB_ERRORS:
            return []
        return [dict(r) for r in rows]

    def get_circulation_frequency(self, limit=None):
        """Books sorted by the number of loan records (descending)."""
        sql = (
            "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Frequency "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
        )
        params = ()
        if limit is not None:
            sql += " LIMIT ?"
            params = (int(limit),)
        try:
            return [dict(r) for r in db_manager.execute_query(sql, params)]
        except _DB_ERRORS:
            return []

    def generate_charts(self):
        """Generate the statistical charts and remove outdated ones. Returns saved paths."""
        chart_generator.cleanup_old_charts()
        return chart_generator.generate_all()


stats_service = StatsService()
