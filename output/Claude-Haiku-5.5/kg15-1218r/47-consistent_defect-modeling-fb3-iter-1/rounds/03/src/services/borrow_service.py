"""Circulation service: borrowing, returning, reservations and circulation queries."""
from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_USER, MAX_COPIES_PER_BOOK
from services.common import remove_reservation
from utils.dates import add_days, due_date, is_overdue, today_str
from utils.database import DatabaseError, OperationError, db_manager
from utils.logger import log_operation
from utils.validators import validator


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


def _session_user():
    from services.auth_service import auth_service  # lazy import avoids a circular dependency
    return auth_service.current_user


def _operator() -> str:
    user = _session_user()
    return user.student_id if user else "system"


def _annotate_loan(row: dict) -> dict:
    row["DueDate"] = due_date(row["BorrowTime"])
    row["Overdue"] = "Yes" if is_overdue(row["BorrowTime"]) else "No"
    return row


class BorrowService:
    """Borrowing, returning and reservation rules."""

    # ----- helpers running inside a transaction ----------------------------
    @staticmethod
    def _require_user(tx, sid: str) -> dict:
        rows = tx.query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        if not rows:
            raise OperationError(f"Identity verification failed: student ID {sid} is not registered.")
        return rows[0]

    @staticmethod
    def _require_book(tx, bid: str) -> dict:
        rows = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
        if not rows:
            raise OperationError(f"Book ID {bid} was not found.")
        return rows[0]

    @staticmethod
    def _active_copies(tx, sid: str, bid: str) -> int:
        return int(tx.query(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
            (sid, bid),
        )[0]["c"])

    @staticmethod
    def _active_loans(tx, sid: str) -> int:
        return int(tx.query(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
        )[0]["c"])

    # ----- borrowing -------------------------------------------------------
    def borrow_book(self, student_id, book_id) -> tuple:
        session = _session_user()
        if session is None:
            return False, "Authentication required: please log in before borrowing books."
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        if not session.is_admin_user and session.student_id != sid:
            return False, ("Identity verification failed: regular users can only borrow books "
                           "under their own student ID.")
        today = today_str()
        try:
            with db_manager.transaction() as tx:
                user = self._require_user(tx, sid)
                book = self._require_book(tx, bid)
                title = book["BookName"]
                copies = self._active_copies(tx, sid, bid)
                if copies >= MAX_COPIES_PER_BOOK:
                    raise OperationError(
                        f"Duplicate borrowing blocked: the book has already been borrowed by the current user "
                        f"({copies} copies held; the maximum is {MAX_COPIES_PER_BOOK} per book). "
                        f"This book is already borrowed by you."
                    )
                if int(book["NumCanBorrow"] or 0) <= 0:
                    raise OperationError(
                        f"Insufficient stock: no copies of '{title}' are available. You can reserve it instead."
                    )
                is_admin = int(user["IsAdmin"] or 0) == 1
                limit = MAX_BORROW_ADMIN if is_admin else MAX_BORROW_USER
                if self._active_loans(tx, sid) >= limit:
                    raise OperationError(
                        f"Borrowing limit reached: this account may hold at most {limit} books. "
                        "Please return a book first."
                    )
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
                tx.update(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except OperationError as exc:
            log_operation("borrow_rejected", _operator(), f"Student {sid} book {bid}: {exc}")
            return False, str(exc)
        except DatabaseError:
            return False, "Borrowing failed due to a database error."
        log_operation("borrow_book", _operator(), f"Student {sid} borrowed {bid} '{title}'")
        return True, f"Borrow successful! '{title}' borrowed on {today}. Due date: {add_days(today, LOAN_PERIOD_DAYS)}."

    # ----- returning -------------------------------------------------------
    def return_book(self, student_id, book_id) -> tuple:
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        today = today_str()
        notified = None
        try:
            with db_manager.transaction() as tx:
                rows = tx.query(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                )
                if not rows:
                    raise OperationError("No active loan of this book was found for that student ID.")
                record = rows[0]
                tx.update(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today, record["RecordId"]),
                )
                tx.update(
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                book = self._require_book(tx, bid)
                title = book["BookName"]
                queue = tx.query(
                    "SELECT * FROM user_book WHERE BookId = ? AND BookingState > 0 AND BorrowState = 0 "
                    "ORDER BY BookingState, RecordId LIMIT 1",
                    (bid,),
                )
                if queue:
                    notified = queue[0]["StudentId"]
                    remove_reservation(tx, queue[0])
        except OperationError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Return failed due to a database error."
        log_operation("return_book", _operator(), f"Student {sid} returned {bid} '{title}'")
        message = f"Return successful! '{title}' returned on {today}. Stock updated."
        if notified:
            log_operation("reservation_notified", notified, f"Book {bid} is available for reservation")
            message += f" Reservation queue: student {notified} has been notified the book is available."
        return True, message

    # ----- reservations ----------------------------------------------------
    def reserve_book(self, student_id, book_id) -> tuple:
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        today = today_str()
        try:
            with db_manager.transaction() as tx:
                self._require_user(tx, sid)
                book = self._require_book(tx, bid)
                title = book["BookName"]
                if int(book["NumCanBorrow"] or 0) > 0:
                    raise OperationError(
                        "Copies are currently available. Please borrow the book directly instead of reserving it."
                    )
                if tx.query("SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                            (sid, bid)):
                    raise OperationError("You already have a reservation for this book.")
                booked = int(book["NumBookinged"] or 0)
                stock = int(book["NumStorage"] or 0)
                if booked >= stock:
                    raise OperationError(f"The reservation queue is full ({booked}/{stock}).")
                queue_number = booked + 1
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, queue_number),
                )
                tx.update(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except OperationError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Reservation failed due to a database error."
        log_operation("reserve_book", _operator(), f"Student {sid} reserved {bid} at queue {queue_number}")
        return True, f"Reservation successful! '{title}' is reserved for you. Your queue number is {queue_number}."

    def cancel_reservation(self, student_id, book_id) -> tuple:
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as tx:
                rows = tx.query(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0 "
                    "AND BorrowState = 0 ORDER BY BookingState LIMIT 1",
                    (sid, bid),
                )
                if not rows:
                    raise OperationError("No reservation was found for this student ID and book.")
                remove_reservation(tx, rows[0])
        except OperationError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Cancellation failed due to a database error."
        log_operation("cancel_reservation", _operator(), f"Student {sid} cancelled reservation for {bid}")
        return True, "Reservation cancelled. The queue has been updated."

    # ----- queries ---------------------------------------------------------
    def get_user_history(self, student_id) -> dict:
        """Return current loans, reservations and returned records for a student."""
        sid = _clean(student_id)
        rows = db_manager.execute_query(
            "SELECT ub.*, b.BookName FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.RecordId DESC",
            (sid,),
        )
        result = {"current": [], "reservations": [], "returned": []}
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                result["current"].append(_annotate_loan(row))
            elif int(row["BookingState"] or 0) > 0:
                result["reservations"].append(row)
            else:
                result["returned"].append(row)
        return result

    def get_active_loans(self) -> list:
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "LEFT JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
        )
        return [_annotate_loan(row) for row in rows]

    def get_overdue_loans(self) -> list:
        return [row for row in self.get_active_loans() if row["Overdue"] == "Yes"]

    def get_reservations(self) -> list:
        return db_manager.execute_query(
            "SELECT ub.BookingState AS QueueNumber, ub.BookId, b.BookName, ub.StudentId, u.Name "
            "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        )

    def count_active_loans(self) -> int:
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")
        return int(rows[0]["c"]) if rows else 0

    def count_reservations(self) -> int:
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0")
        return int(rows[0]["c"]) if rows else 0

    def get_circulation_frequency(self) -> list:
        """Books sorted by how many times they have been borrowed (most first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS Times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
        )


borrow_service = BorrowService()
