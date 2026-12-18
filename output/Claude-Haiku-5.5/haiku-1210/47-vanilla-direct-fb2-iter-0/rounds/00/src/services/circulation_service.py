"""Circulation queries: personal history, book status and admin circulation views."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS
from services.book_service import book_service
from utils.database import db_manager


def parse_date(value):
    """Parse a stored YYYY-MM-DD value into a date, or return None."""
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def due_date(borrow_value):
    borrowed = parse_date(borrow_value)
    return borrowed + timedelta(days=LOAN_PERIOD_DAYS) if borrowed else None


def _annotate(rows):
    today = date.today()
    for row in rows:
        due = due_date(row.get("BorrowTime"))
        row["DueDate"] = due.isoformat() if due else "-"
        row["Overdue"] = bool(due and int(row.get("BorrowState") or 0) == 1 and today > due)
    return rows


class CirculationService:
    def get_user_circulation(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'history': [...]} for a user."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
            "ub.BookingState, b.BookName FROM user_book ub "
            "LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.BookId",
            (str(student_id).strip(),))
        result = {"borrowed": [], "reserved": [], "history": []}
        for row in _annotate(rows):
            if int(row["BorrowState"] or 0) == 1:
                result["borrowed"].append(row)
            elif int(row["BookingState"] or 0) > 0:
                result["reserved"].append(row)
            elif row["ReturnTime"]:
                result["history"].append(row)
        return result

    def get_book_status(self, book_id):
        """Return book details, current loans and reservation queue, or None if not found."""
        book = book_service.get_book_by_id(book_id)
        if book is None:
            return None
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime, ub.BorrowState, ub.BookingState "
            "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (book["BookId"],))
        reservations = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime, ub.BookingState "
            "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (book["BookId"],))
        return {"book": book, "loans": _annotate(loans), "reservations": reservations}

    def get_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name AS UserName, ub.BookId, b.BookName, ub.BorrowTime, ub.BorrowState "
            "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId")
        return _annotate(rows)

    def get_overdue_loans(self):
        return [row for row in self.get_active_loans() if row["Overdue"]]

    def get_all_reservations(self):
        return db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, ub.BookingState, ub.StudentId, u.Name AS UserName, ub.BorrowTime "
            "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState")


circulation_service = CirculationService()
