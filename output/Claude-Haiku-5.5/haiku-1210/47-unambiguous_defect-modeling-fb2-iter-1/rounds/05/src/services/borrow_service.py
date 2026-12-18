"""Circulation service: borrowing, returning, reservations and loan records.

Inventory model:
  NumStorage   - stock quantity on hand (decreases on borrow, increases on return)
  NumCanBorrow - copies currently available to borrow (always <= NumStorage)
  NumBookinged - active reservations in the queue
Total copies owned = NumStorage + copies on loan.
"""
import datetime as dt

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from models.book import Book
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.errors import BusinessRuleError, DatabaseError
from utils.logger import log_operation, log_system_event
from utils.validators import first_error, validator


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


def _today_iso() -> str:
    return dt.date.today().isoformat()


def _due_date(borrow_time: str) -> dt.date:
    return dt.date.fromisoformat(str(borrow_time)[:10]) + dt.timedelta(days=LOAN_PERIOD_DAYS)


def _load_book_tx(tx, book_id: str) -> Book:
    rows = tx.query("SELECT * FROM book WHERE BookId = ?", (book_id,))
    if not rows:
        raise BusinessRuleError("Book not found.")
    return Book.from_row(rows[0])


def _load_record_tx(tx, student_id: str, book_id: str) -> dict | None:
    rows = tx.query("SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id))
    return rows[0] if rows else None


def _count_tx(tx, sql: str, params: tuple) -> int:
    return int(tx.query(sql, params)[0]["c"])


def _renumber_queue(tx, book_id: str) -> None:
    """Keep reservation queue numbers contiguous (1..n) in their existing order."""
    rows = tx.query(
        "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState, rowid",
        (book_id,),
    )
    for index, row in enumerate(rows, 1):
        tx.update(
            "UPDATE user_book SET BookingState = ? WHERE StudentId = ? AND BookId = ?",
            (index, row["StudentId"], book_id),
        )


class BorrowService:
    def _identify(self, student_id):
        """Verify the student identity against the user table. Returns (user, error_message).

        Permission checks are performed by the menus, not by the service layer.
        """
        sid = _clean(student_id)
        err = first_error(validator.validate_student_id(sid))
        if err:
            return None, err
        user = user_service.get_user_by_id(sid)
        if user is None:
            return None, f"Authentication failed: student ID '{sid}' does not exist or is not registered."
        return user, ""

    def _check_book_id(self, book_id) -> tuple[str, str]:
        bid = _clean(book_id)
        return bid, first_error(validator.validate_book_id(bid))

    def _active_loan_count(self, student_id: str) -> int:
        rows = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)
        )
        return int(rows[0]["c"])

    def borrow_book(self, student_id, book_id) -> tuple[bool, str]:
        user, err = self._identify(student_id)
        if user is None:
            return False, err
        bid, err = self._check_book_id(book_id)
        if err:
            return False, err
        sid = user.student_id
        limit = BORROW_LIMITS["admin"] if user.is_admin_user else BORROW_LIMITS["user"]

        # Pre-checks through the service layer (fast rejection before the transaction).
        snapshot = book_service.get_book_by_id(bid)
        if snapshot is None:
            return False, "Book not found."
        if min(snapshot.num_can_borrow, snapshot.num_storage) <= 0:
            return False, (
                "Insufficient stock: no copies of this book are available. "
                "You can reserve it to join the queue."
            )
        try:
            active_before = self._active_loan_count(sid)
        except DatabaseError:
            return False, "Borrowing failed due to a database error. No changes were saved."
        if active_before >= limit:
            return False, (
                f"Borrowing limit reached: {active_before} of {limit} books on loan. "
                "Return a book before borrowing another."
            )

        today = _today_iso()
        try:
            with db_manager.transaction() as tx:
                book = _load_book_tx(tx, bid)
                record = _load_record_tx(tx, sid, bid)
                if record and int(record["BorrowState"] or 0) == 1:
                    raise BusinessRuleError(
                        "Duplicate borrowing: you already have this book on loan. "
                        "Return it before borrowing again."
                    )
                active = _count_tx(
                    tx, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )
                if active >= limit:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: {active} of {limit} books on loan. "
                        "Return a book before borrowing another."
                    )
                own_reserved = bool(record and int(record["BookingState"] or 0) > 0)
                other_reserved = _count_tx(
                    tx,
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0 AND StudentId <> ?",
                    (bid, sid),
                )
                if book.num_can_borrow - other_reserved <= 0:
                    if book.num_can_borrow <= 0:
                        raise BusinessRuleError(
                            "Insufficient stock: no copies of this book are available. "
                            "You can reserve it to join the queue."
                        )
                    raise BusinessRuleError(
                        "All available copies are held for users waiting in the reservation queue. "
                        "Please reserve the book instead."
                    )
                if record:
                    tx.update(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid),
                    )
                else:
                    tx.update(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                if own_reserved:
                    tx.update("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,))
                    _renumber_queue(tx, bid)
                tx.update(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Borrowing failed due to a database error. No changes were saved."
        log_operation("BORROW", sid, f"book_id={bid}")
        due = _due_date(today)
        return True, (
            f"Borrowed '{book.book_name}' successfully. Borrow date: {today}. "
            f"Due date: {due.isoformat()}."
        )

    def return_book(self, student_id, book_id) -> tuple[bool, str]:
        user, err = self._identify(student_id)
        if user is None:
            return False, err
        bid, err = self._check_book_id(book_id)
        if err:
            return False, err
        sid = user.student_id
        today = _today_iso()
        head_student = None
        overdue = False
        try:
            with db_manager.transaction() as tx:
                book = _load_book_tx(tx, bid)
                record = _load_record_tx(tx, sid, bid)
                if record is None or int(record["BorrowState"] or 0) != 1:
                    raise BusinessRuleError("No active loan of this book was found for this student ID.")
                tx.update(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid),
                )
                tx.update(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                head = tx.query(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                if head:
                    head_student = head[0]["StudentId"]
                overdue = dt.date.today() > _due_date(record["BorrowTime"])
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Return failed due to a database error. No changes were saved."
        log_operation("RETURN", sid, f"book_id={bid} overdue={overdue}")
        message = f"Returned '{book.book_name}' successfully on {today}."
        if overdue:
            message += " Note: the book was returned after its due date."
        if head_student:
            log_system_event("RESERVATION_READY", f"book_id={bid} student_id={head_student}")
            message += f" Reservation queue: student {head_student} is first in line and has been notified."
        return True, message

    def reserve_book(self, student_id, book_id) -> tuple[bool, str]:
        user, err = self._identify(student_id)
        if user is None:
            return False, err
        bid, err = self._check_book_id(book_id)
        if err:
            return False, err
        sid = user.student_id
        today = _today_iso()
        position = 0
        try:
            with db_manager.transaction() as tx:
                book = _load_book_tx(tx, bid)
                record = _load_record_tx(tx, sid, bid)
                if record and int(record["BorrowState"] or 0) == 1:
                    raise BusinessRuleError("You currently have this book on loan; a reservation is not needed.")
                if record and int(record["BookingState"] or 0) > 0:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue at position {record['BookingState']}."
                    )
                total_reserved = _count_tx(
                    tx, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)
                )
                if book.num_can_borrow - total_reserved > 0:
                    raise BusinessRuleError("Copies are available now. Please borrow the book directly.")
                loans = _count_tx(
                    tx, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                )
                total_copies = book.num_storage + loans
                if book.num_booked >= total_copies:
                    raise BusinessRuleError("The reservation queue is full (reservations cannot exceed total copies).")
                position = total_reserved + 1
                if record:
                    tx.update(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, position, sid, bid),
                    )
                else:
                    tx.update(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, position),
                    )
                tx.update(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Reservation failed due to a database error. No changes were saved."
        log_operation("RESERVE", sid, f"book_id={bid} queue_no={position}")
        return True, f"Reservation placed for '{book.book_name}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id) -> tuple[bool, str]:
        user, err = self._identify(student_id)
        if user is None:
            return False, err
        bid, err = self._check_book_id(book_id)
        if err:
            return False, err
        sid = user.student_id
        try:
            with db_manager.transaction() as tx:
                book = _load_book_tx(tx, bid)
                record = _load_record_tx(tx, sid, bid)
                if record is None or int(record["BookingState"] or 0) <= 0:
                    raise BusinessRuleError("You do not have an active reservation for this book.")
                tx.update("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                tx.update("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,))
                _renumber_queue(tx, bid)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Cancellation failed due to a database error."
        log_operation("CANCEL_RESERVATION", sid, f"book_id={bid}")
        return True, f"Reservation for '{book.book_name}' cancelled."

    def get_user_circulation(self, student_id) -> dict:
        """Return a user's borrowed, reserved and returned (history) records."""
        sid = _clean(student_id)
        result = {"borrowed": [], "reserved": [], "history": []}
        try:
            rows = db_manager.execute_query(
                "SELECT u.StudentId, u.BookId, u.BorrowTime, u.ReturnTime, u.BorrowState, u.BookingState, "
                "b.BookName, b.NumCanBorrow FROM user_book u LEFT JOIN book b ON b.BookId = u.BookId "
                "WHERE u.StudentId = ? ORDER BY u.BorrowTime DESC, u.BookId",
                (sid,),
            )
        except DatabaseError:
            return result
        for row in rows:
            entry = {
                "book_id": row["BookId"],
                "book_name": row["BookName"] or "(deleted book)",
                "borrow_time": row["BorrowTime"],
                "return_time": row["ReturnTime"] or "-",
            }
            if int(row["BorrowState"] or 0) == 1:
                due = _due_date(row["BorrowTime"])
                entry["due_date"] = due.isoformat()
                entry["overdue"] = dt.date.today() > due
                result["borrowed"].append(entry)
            elif int(row["BookingState"] or 0) > 0:
                entry["queue_no"] = int(row["BookingState"])
                entry["ready"] = int(row["BookingState"]) == 1 and int(row["NumCanBorrow"] or 0) > 0
                result["reserved"].append(entry)
            elif row["ReturnTime"]:
                result["history"].append(entry)
        return result

    def get_all_active_loans(self) -> list[dict]:
        """All current loans with due dates and overdue flags."""
        try:
            rows = db_manager.execute_query(
                "SELECT u.StudentId, u.BookId, u.BorrowTime, usr.Name AS UserName, b.BookName "
                "FROM user_book u JOIN user usr ON usr.StudentId = u.StudentId "
                "JOIN book b ON b.BookId = u.BookId WHERE u.BorrowState = 1 "
                "ORDER BY u.BorrowTime, u.StudentId"
            )
        except DatabaseError:
            return []
        loans = []
        for row in rows:
            due = _due_date(row["BorrowTime"])
            loans.append({
                "student_id": row["StudentId"],
                "user_name": row["UserName"],
                "book_id": row["BookId"],
                "book_name": row["BookName"],
                "borrow_time": row["BorrowTime"],
                "due_date": due.isoformat(),
                "overdue": dt.date.today() > due,
            })
        return loans

    def get_book_circulation(self, book_id) -> dict:
        """Book details plus its current loans and reservation queue."""
        bid = _clean(book_id)
        info = {"book": None, "loans": [], "queue": []}
        try:
            books = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
            if not books:
                return info
            info["book"] = Book.from_row(books[0])
            loans = db_manager.execute_query(
                "SELECT u.StudentId, u.BorrowTime, usr.Name AS UserName FROM user_book u "
                "JOIN user usr ON usr.StudentId = u.StudentId WHERE u.BookId = ? AND u.BorrowState = 1 "
                "ORDER BY u.BorrowTime",
                (bid,),
            )
            queue = db_manager.execute_query(
                "SELECT u.StudentId, u.BookingState, usr.Name AS UserName FROM user_book u "
                "JOIN user usr ON usr.StudentId = u.StudentId WHERE u.BookId = ? AND u.BookingState > 0 "
                "ORDER BY u.BookingState",
                (bid,),
            )
        except DatabaseError:
            return info
        for row in loans:
            due = _due_date(row["BorrowTime"])
            info["loans"].append({
                "student_id": row["StudentId"],
                "user_name": row["UserName"],
                "borrow_time": row["BorrowTime"],
                "due_date": due.isoformat(),
                "overdue": dt.date.today() > due,
            })
        for row in queue:
            info["queue"].append({
                "position": int(row["BookingState"]),
                "student_id": row["StudentId"],
                "user_name": row["UserName"],
            })
        return info


borrow_service = BorrowService()
