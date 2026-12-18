"""Circulation logic: borrowing, returning, reservation queues and loan history.

Inventory model used here:
  NumStorage    - copies currently in stock (decreases on borrow, increases on return)
  NumCanBorrow  - copies available for loan (kept equal to NumStorage)
  NumBookinged  - reservations waiting in the queue
  total copies  - NumStorage + active loans of the book
"""
from datetime import date, timedelta

from config.settings import LOAN_LIMIT, LOAN_PERIOD_DAYS
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def due_date_for(borrow_time):
    """Return the due date for a loan that started on borrow_time (str or date)."""
    start = date.fromisoformat(borrow_time) if isinstance(borrow_time, str) else borrow_time
    return start + timedelta(days=LOAN_PERIOD_DAYS)


def is_overdue(borrow_time, today=None):
    """True when the loan period has expired."""
    return (today or date.today()) > due_date_for(borrow_time)


def remove_reservation_entry(conn, row_id, book_id, position):
    """Remove a pending reservation from the queue and close the gap behind it."""
    db_manager.update_on(
        conn,
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE id = ?",
        (row_id,),
    )
    db_manager.update_on(
        conn,
        "UPDATE user_book SET BookingState = BookingState - 1 "
        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
        (book_id, position),
    )
    db_manager.update_on(
        conn,
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
        "WHERE BookId = ?",
        (book_id,),
    )


def _clean_ids(student_id, book_id):
    ok, msg = validator.validate_student_id(student_id)
    if not ok:
        return None, None, msg
    ok, msg = validator.validate_book_id(book_id)
    if not ok:
        return None, None, msg
    return str(student_id).strip(), str(book_id).strip(), ""


def _db_failure(operation, exc):
    log_error(operation, str(exc))
    return False, "A database error occurred. The operation was not completed."


def _active_loan_count(conn, book_id):
    return db_manager.query_on(
        conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1", (book_id,)
    )[0]["cnt"]


class BorrowService:
    """Business rules for loans and reservations."""

    def borrow_book(self, student_id, book_id):
        sid, bid, msg = _clean_ids(student_id, book_id)
        if sid is None:
            return False, msg
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                if not db_manager.query_on(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"Student ID '{sid}' does not exist."
                rows = db_manager.query_on(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, f"Book ID '{bid}' does not exist."
                book = rows[0]
                loans = db_manager.query_on(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )[0]["cnt"]
                if loans >= LOAN_LIMIT:
                    return False, (f"Borrowing limit reached: you already have {loans} book(s) on loan "
                                   f"(maximum {LOAN_LIMIT}). Please return a book first.")
                if db_manager.query_on(
                    conn, "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (sid, bid)
                ):
                    return False, "You have already borrowed this book and have not returned it yet."

                own_rows = db_manager.query_on(
                    conn,
                    "SELECT id, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                own = own_rows[0] if own_rows else None
                position = own["BookingState"] if own else book["NumBookinged"] + 1
                ahead = position - 1
                if book["NumStorage"] <= ahead:
                    if own:
                        return False, (f"No copy is free for you yet: {ahead} reservation(s) are ahead of you "
                                       f"(queue number {position}).")
                    if book["NumStorage"] <= 0:
                        return False, (f"Insufficient stock: no copies of '{book['BookName']}' are available. "
                                       "You can join the reservation queue instead.")
                    return False, (f"Insufficient stock: {book['NumBookinged']} reservation(s) are waiting for "
                                   "the available copies. You can join the reservation queue instead.")

                changed = db_manager.update_on(
                    conn,
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND NumStorage > 0",
                    (bid,),
                )
                if changed != 1:
                    return False, "Insufficient stock: no copy is available right now."

                if own:
                    remove_reservation_entry(conn, own["id"], bid, position)
                    db_manager.update_on(
                        conn,
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE id = ?",
                        (today, own["id"]),
                    )
                else:
                    db_manager.update_on(
                        conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                due = due_date_for(today).isoformat()
                remaining = book["NumStorage"] - 1
                log_operation("BORROW", sid, f"Borrowed book {bid}, due {due}")
                return True, (f"Borrowing successful! '{book['BookName']}' (ID: {bid}). "
                              f"Due date: {due}. Copies still in stock: {remaining}.")
        except DatabaseError as exc:
            return _db_failure("BORROW", exc)

    def return_book(self, student_id, book_id):
        sid, bid, msg = _clean_ids(student_id, book_id)
        if sid is None:
            return False, msg
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                loans = db_manager.query_on(
                    conn,
                    "SELECT id, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )
                if not loans:
                    return False, "No active loan of this book was found for this student ID."
                db_manager.update_on(
                    conn,
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP WHERE id = ?",
                    (today, loans[0]["id"]),
                )
                db_manager.update_on(
                    conn,
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                book = db_manager.query_on(
                    conn, "SELECT BookName, NumStorage FROM book WHERE BookId = ?", (bid,)
                )[0]
                message = (f"Return successful! '{book['BookName']}' (ID: {bid}) was returned on {today}. "
                           f"Copies in stock now: {book['NumStorage']}.")
                next_rows = db_manager.query_on(
                    conn,
                    "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                    "AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                if next_rows:
                    nxt = next_rows[0]
                    message += (f" Reservation notice: student {nxt['StudentId']} is first in the queue "
                                f"(queue number {nxt['BookingState']}) and has been notified.")
                    log_operation("RESERVATION_NOTICE", nxt["StudentId"],
                                  f"Book {bid} returned; queue number {nxt['BookingState']} notified")
                log_operation("RETURN", sid, f"Returned book {bid}")
                return True, message
        except DatabaseError as exc:
            return _db_failure("RETURN", exc)

    def reserve_book(self, student_id, book_id):
        sid, bid, msg = _clean_ids(student_id, book_id)
        if sid is None:
            return False, msg
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                if not db_manager.query_on(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"Student ID '{sid}' does not exist."
                rows = db_manager.query_on(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, f"Book ID '{bid}' does not exist."
                book = rows[0]
                if db_manager.query_on(
                    conn, "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (sid, bid)
                ):
                    return False, "You are currently borrowing this book; it cannot be reserved by you as well."
                pending = db_manager.query_on(
                    conn,
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if pending:
                    return False, f"You are already in the reservation queue (queue number {pending[0]['BookingState']})."
                if book["NumStorage"] > book["NumBookinged"]:
                    return False, "Copies are available now. Please borrow the book directly instead of reserving it."
                total = book["NumStorage"] + _active_loan_count(conn, bid)
                if book["NumBookinged"] >= total:
                    return False, "The reservation queue for this book is full."
                position = book["NumBookinged"] + 1
                db_manager.update_on(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                db_manager.update_on(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, position),
                )
                log_operation("RESERVE", sid, f"Reserved book {bid}, queue number {position}")
                return True, (f"Reservation successful for '{book['BookName']}' (ID: {bid}). "
                              f"Your queue number is {position}.")
        except DatabaseError as exc:
            return _db_failure("RESERVE", exc)

    def cancel_reservation(self, student_id, book_id):
        sid, bid, msg = _clean_ids(student_id, book_id)
        if sid is None:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(
                    conn,
                    "SELECT id, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if not rows:
                    return False, "You do not have a pending reservation for this book."
                remove_reservation_entry(conn, rows[0]["id"], bid, rows[0]["BookingState"])
                db_manager.update_on(conn, "DELETE FROM user_book WHERE id = ?", (rows[0]["id"],))
                log_operation("RESERVE_CANCEL", sid, f"Cancelled reservation for {bid}")
                return True, "Your reservation has been cancelled and the queue has been updated."
        except DatabaseError as exc:
            return _db_failure("RESERVE_CANCEL", exc)

    def get_user_history(self, student_id):
        """Return {'borrowing': [...], 'reservations': [...], 'returned': [...]}."""
        result = {"borrowing": [], "reservations": [], "returned": []}
        sid = str(student_id or "").strip()
        if not sid:
            return result
        try:
            rows = db_manager.execute_query(
                "SELECT ub.id, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? ORDER BY ub.id DESC",
                (sid,),
            )
        except DatabaseError:
            return result
        for row in rows:
            row["due_date"] = None
            row["overdue"] = False
            if row["BorrowState"] == 1:
                row["due_date"] = due_date_for(row["BorrowTime"]).isoformat()
                row["overdue"] = is_overdue(row["BorrowTime"])
                result["borrowing"].append(row)
            elif row["BookingState"] and row["BookingState"] > 0:
                result["reservations"].append(row)
            elif row["ReturnTime"]:
                result["returned"].append(row)
        return result

    def get_active_loans(self):
        """All current loans with borrower, title, due date and overdue flag."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.id"
            )
        except DatabaseError:
            return []
        for row in rows:
            row["due_date"] = due_date_for(row["BorrowTime"]).isoformat()
            row["overdue"] = is_overdue(row["BorrowTime"])
        return rows

    def get_reservation_queues(self):
        """All pending reservations ordered by book and queue position."""
        try:
            return db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BookingState AS QueueNo, ub.StudentId, u.Name "
                "FROM user_book ub JOIN book b ON b.BookId = ub.BookId JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
            )
        except DatabaseError:
            return []

    def count_active_loans(self):
        try:
            return db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"
            )[0]["cnt"]
        except DatabaseError:
            return 0

    def count_pending_reservations(self):
        try:
            return db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
            )[0]["cnt"]
        except DatabaseError:
            return 0


borrow_service = BorrowService()
