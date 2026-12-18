"""Circulation service: borrowing, returning, reservation queue and circulation queries.

Inventory model:
  NumStorage    - stock quantity (copies held by the library); decreases by 1 on borrow,
                  increases by 1 on return.
  NumCanBorrow  - copies available for loan (kept <= NumStorage); moves together with stock.
  NumBookinged  - pending reservations (kept <= NumStorage).
"""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.book_service import book_service
from utils.database import DatabaseError, db_manager, fetch_one, fetch_scalar
from utils.logger import log_operation, log_system_event
from utils.validators import clean_text, validator


def _parse_day(text):
    return date.fromisoformat(str(text)[:10])


def _due_date(borrow_time):
    return (_parse_day(borrow_time) + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def _status_for(row):
    if row.get("BorrowState") == 1:
        if date.today() > _parse_day(row["BorrowTime"]) + timedelta(days=LOAN_PERIOD_DAYS):
            return "Overdue"
        return "Borrowed"
    queue = row.get("BookingState") or 0
    if queue > 0:
        return f"Reserved (queue {queue})"
    return "Returned"


def _enrich(rows):
    for row in rows:
        row["Status"] = _status_for(row)
        row["DueDate"] = _due_date(row["BorrowTime"]) if row.get("BorrowState") == 1 else ""
    return rows


def _renumber_queue(conn, book_id):
    rows = conn.execute(
        "SELECT RecordId FROM user_book WHERE BookId = ? AND BookingState > 0 AND BorrowState = 0 "
        "ORDER BY BookingState, RecordId",
        (book_id,),
    ).fetchall()
    for position, row in enumerate(rows, start=1):
        conn.execute("UPDATE user_book SET BookingState = ? WHERE RecordId = ?", (position, row[0]))


class BorrowService:
    def __init__(self):
        self.db = db_manager

    def _check_ids(self, student_id, book_id):
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message, sid, bid
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message, sid, bid
        return True, "", sid, bid

    def borrow_book(self, student_id, book_id):
        ok, message, sid, bid = self._check_ids(student_id, book_id)
        if not ok:
            return False, message
        try:
            with self.db.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                    return False, "Student ID not found."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book ID not found."
                active = int(fetch_scalar(
                    conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ) or 0)
                if active >= MAX_BORROW_LIMIT:
                    return False, (f"Borrow limit reached: you already have {active} of "
                                   f"{MAX_BORROW_LIMIT} books. Return one before borrowing again.")
                if fetch_one(conn,
                             "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                             (sid, bid)) is not None:
                    return False, "You already have this book on loan."
                reservation = fetch_one(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BookingState > 0 AND BorrowState = 0",
                    (sid, bid),
                )
                if book["NumCanBorrow"] <= 0:
                    return False, "Insufficient stock: no copies are available. Please reserve the book instead."
                if reservation is None and book["NumCanBorrow"] - book["NumBookinged"] <= 0:
                    return False, ("All available copies are held for members of the reservation queue. "
                                   "Please reserve the book instead.")
                booking = book["NumBookinged"]
                if reservation is not None:
                    conn.execute("DELETE FROM user_book WHERE RecordId = ?", (reservation["RecordId"],))
                    booking = max(0, booking - 1)
                    _renumber_queue(conn, bid)
                today = date.today().isoformat()
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 1, 0)",
                    (sid, bid, today),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (booking, bid),
                )
                title = book["BookName"]
        except DatabaseError:
            return False, "Borrow failed because of a database error. No changes were made."
        due = _due_date(today)
        log_operation("BORROW", sid, f"book={bid}")
        return True, f"Borrow successful: '{title}' (ID {bid}). Due date: {due}."

    def return_book(self, student_id, book_id):
        ok, message, sid, bid = self._check_ids(student_id, book_id)
        if not ok:
            return False, message
        try:
            with self.db.transaction() as conn:
                record = fetch_one(
                    conn,
                    "SELECT RecordId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY RecordId LIMIT 1",
                    (sid, bid),
                )
                if record is None:
                    return False, "No active loan of this book was found for this student ID."
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book ID not found."
                today = date.today()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today.isoformat(), record["RecordId"]),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_reserver = fetch_one(
                    conn,
                    "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? "
                    "AND BookingState > 0 AND BorrowState = 0 ORDER BY BookingState, RecordId LIMIT 1",
                    (bid,),
                )
                title = book["BookName"]
        except DatabaseError:
            return False, "Return failed because of a database error. No changes were made."
        overdue_days = (today - _parse_day(record["BorrowTime"])).days - LOAN_PERIOD_DAYS
        message = f"Return successful: '{title}' returned on {today.isoformat()}."
        if overdue_days > 0:
            message += f" The book was overdue by {overdue_days} day(s)."
        if next_reserver is not None:
            message += (f" Reservation queue: student {next_reserver['StudentId']} "
                        f"(queue position {next_reserver['BookingState']}) has been notified.")
            log_system_event("RESERVATION_NOTIFY",
                             f"book={bid} student={next_reserver['StudentId']} "
                             f"queue={next_reserver['BookingState']}")
        log_operation("RETURN", sid, f"book={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        ok, message, sid, bid = self._check_ids(student_id, book_id)
        if not ok:
            return False, message
        try:
            with self.db.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                    return False, "Student ID not found."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book ID not found."
                if fetch_one(conn,
                             "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                             (sid, bid)) is not None:
                    return False, "You already have this book on loan."
                existing = fetch_one(
                    conn,
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BookingState > 0 AND BorrowState = 0",
                    (sid, bid),
                )
                if existing is not None:
                    return False, (f"You are already in the reservation queue for this book "
                                   f"at position {existing['BookingState']}.")
                if book["NumCanBorrow"] - book["NumBookinged"] > 0:
                    return False, "Copies are currently available. Please borrow the book directly."
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, "The reservation queue is full (reservations cannot exceed the stock quantity)."
                queue = int(fetch_scalar(
                    conn,
                    "SELECT COALESCE(MAX(BookingState), 0) + 1 FROM user_book "
                    "WHERE BookId = ? AND BookingState > 0 AND BorrowState = 0",
                    (bid,),
                ))
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 0, ?)",
                    (sid, bid, date.today().isoformat(), queue),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except DatabaseError:
            return False, "Reservation failed because of a database error. No changes were made."
        log_operation("RESERVE", sid, f"book={bid} queue={queue}")
        return True, f"Reservation successful for '{title}'. Your queue number is {queue}."

    def cancel_reservation(self, student_id, book_id):
        ok, message, sid, bid = self._check_ids(student_id, book_id)
        if not ok:
            return False, message
        try:
            with self.db.transaction() as conn:
                record = fetch_one(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BookingState > 0 AND BorrowState = 0",
                    (sid, bid),
                )
                if record is None:
                    return False, "No reservation was found for this book."
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (record["RecordId"],))
                conn.execute(
                    "UPDATE book SET NumBookinged = MAX(0, NumBookinged - 1), UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                _renumber_queue(conn, bid)
        except DatabaseError:
            return False, "Cancellation failed because of a database error. No changes were made."
        log_operation("CANCEL_RESERVATION", sid, f"book={bid}")
        return True, "Your reservation has been cancelled."

    def get_user_circulation(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'history': [...]} for a user."""
        sid = clean_text(student_id)
        result = {"borrowed": [], "reserved": [], "history": []}
        try:
            rows = self.db.execute_query(
                "SELECT ub.RecordId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
                "ub.BookingState, b.BookName FROM user_book ub "
                "LEFT JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.RecordId DESC",
                (sid,),
            )
        except DatabaseError:
            return result
        for row in _enrich(rows):
            if row["BorrowState"] == 1:
                result["borrowed"].append(row)
            elif (row["BookingState"] or 0) > 0:
                result["reserved"].append(row)
            else:
                result["history"].append(row)
        return result

    def get_active_loans(self):
        try:
            rows = self.db.execute_query(
                "SELECT ub.RecordId, ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, "
                "ub.BorrowState, ub.BookingState FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId"
            )
        except DatabaseError:
            return []
        return _enrich(rows)

    def get_reservation_queue(self, book_id):
        bid = clean_text(book_id)
        try:
            rows = self.db.execute_query(
                "SELECT ub.BookingState, ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 AND ub.BorrowState = 0 "
                "ORDER BY ub.BookingState, ub.RecordId",
                (bid,),
            )
        except DatabaseError:
            return []
        return rows

    def get_book_status(self, book_id):
        """Return {'book': Book, 'loans': [...], 'queue': [...]} or None if the book does not exist."""
        from services.book_service import book_service as _book_service

        bid = clean_text(book_id)
        book = _book_service.get_book_by_id(bid)
        if book is None:
            return None
        try:
            loans = self.db.execute_query(
                "SELECT ub.RecordId, ub.StudentId, u.Name, ub.BookId, ub.BorrowTime, "
                "ub.BorrowState, ub.BookingState FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (bid,),
            )
        except DatabaseError:
            loans = []
        return {"book": book, "loans": _enrich(loans), "queue": self.get_reservation_queue(bid)}


borrow_service = BorrowService()
