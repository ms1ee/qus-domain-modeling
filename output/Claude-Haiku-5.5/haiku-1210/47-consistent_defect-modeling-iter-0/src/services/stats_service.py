"""System-wide statistics and chart generation."""
from __future__ import annotations

from typing import Any

from config.settings import LOW_STOCK_THRESHOLD
from services.borrow_service import borrow_service
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    """Aggregates figures for administrators."""

    def get_overview(self) -> dict[str, Any] | None:
        try:
            totals = db_manager.execute_query(
                "SELECT (SELECT COUNT(*) FROM book) AS total_books, "
                "(SELECT COUNT(*) FROM user) AS total_users, "
                "(SELECT COALESCE(SUM(NumStorage), 0) FROM book) AS total_copies, "
                "(SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book) AS available_copies, "
                "(SELECT COUNT(*) FROM user_book WHERE BorrowState = 1) AS active_loans, "
                "(SELECT COUNT(*) FROM user_book WHERE BookingState > 0) AS reservations"
            )[0]
            low_stock = db_manager.execute_query(
                "SELECT BookName AS title, BookId AS bookId, NumStorage AS stock FROM book "
                "WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (LOW_STOCK_THRESHOLD,),
            )
        except DatabaseError:
            return None
        overdue = sum(1 for record in borrow_service.list_active_loans() if record.is_overdue())
        return {
            **totals,
            "overdue": overdue,
            "low_stock": low_stock,
            "circulation": borrow_service.circulation_frequency(),
        }

    def generate_charts(self) -> list[str]:
        overview = self.get_overview()
        if overview is None:
            return []
        on_loan = overview["total_copies"] - overview["available_copies"]
        paths = [
            chart_generator.bar_chart_circulation(overview["circulation"]),
            chart_generator.pie_chart_loan_status(on_loan, overview["available_copies"]),
        ]
        chart_generator.cleanup_old_charts()
        return [path for path in paths if path]


stats_service = StatsService()
