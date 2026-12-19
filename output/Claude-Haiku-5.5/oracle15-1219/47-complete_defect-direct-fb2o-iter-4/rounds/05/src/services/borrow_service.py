"""Circulation service: borrowing, returning, reservation queues and loan history."""
from datetime import date, datetime, timedelta

from config.settings import BORROW_LIMIT, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import BusinessError, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator


def _parse_date(text):
    return datetime.strptime(str(text)[:10], "%Y-%m-%d").date()


def _due_date(borrow_text):
    return _parse_date(borrow_text) + timedelta(days=LOAN_PERIOD_DAYS)


class BorrowService:
    @staticmethod
    def _check_ids(student_id, book_id):
        for ok, message in (validator.validate_student_id(student_id),
                            validator.validate_book_id(book_id)):
            if not ok:
                return False, message
        return True, ""

    @staticmethod
    def _check_session(student_id):
        """Authentication check: a user must be logged in and may only act on their own account."""
        current = auth_service.current_user
        if current is None:
            return False, "Please log in before using circulation functions."
        if not current.is_admin and current.student_id != student_id.strip():
            return False, "You can only perform circulation actions on your own account."
        return True, ""

    @staticmethod
    def _require_user_and_book(conn, sid, bid):
        if db_manager.fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
            raise BusinessError(f"Student ID '{sid}' does not exist.")
        book = db_manager.fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        if book is None:
            raise BusinessError(f"Book ID '{bid}' does not exist.")
        return book

    @staticmethod
    def _active_loan_count(conn, sid):
        row = db_manager.fetch_one(
            conn,
            "SELECT COUNT(*) AS value FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (sid,),
        )
        return int(row["value"])

    # ----- borrowing and returning -----------------------------------------
    def borrow_book(self, student_id, book_id):
        ok, message = self._check_ids(student_id, book_id)
        if not ok:
            return False, message
        ok, message = self._check_session(student_id)
        if not ok:
            return False, message
        sid = student_id.strip()
        bid = book_id.strip()
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                book = self._require_user_and_book(conn, sid, bid)
                active = self._active_loan_count(conn, sid)
                if active >= BORROW_LIMIT:
                    raise BusinessError(
                        f"Borrow limit reached: you have {active} of {BORROW_LIMIT} books on loan. "
                        "Return a book before borrowing another."
                    )
                duplicate = db_manager.fetch_one(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )
                if duplicate is not None:
                    raise BusinessError("You already have this book on loan. Return it before borrowing again.")
                if book["NumCanBorrow"] <= 0:
                    raise BusinessError(
                        "Insufficient stock: no copies are available right now. "
                        "You can reserve the book to join the queue."
                    )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today.isoformat()),
                )
                title = book["BookName"]
                remaining = book["NumCanBorrow"] - 1
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Borrow failed due to a database error. Please try again."
        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("BORROW", sid, f"book={bid}")
        return True, (f"Borrow successful! '{title}' (ID: {bid}). Borrowed on {today.isoformat()}, "
                      f"due on {due.isoformat()}. Copies left in stock: {remaining}.")

    def return_book(self, student_id, book_id):
        ok, message = self._check_ids(student_id, book_id)
        if not ok:
            return False, message
        ok, message = self._check_session(student_id)
        if not ok:
            return False, message
        sid = student_id.strip()
        bid = book_id.strip()
        today = date.today()
        notice = ""
        overdue_days = 0
        title = bid
        try:
            with db_manager.transaction() as conn:
                book = self._require_user_and_book(conn, sid, bid)
                title = book["BookName"]
                loan = db_manager.fetch_one(
                    conn,
                    "SELECT RecordId, BorrowTime FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 ORDER BY RecordId LIMIT 1",
                    (sid, bid),
                )
                if loan is None:
                    raise BusinessError("No active loan of this book was found for your account.")
                overdue_days = max(0, (today - _parse_date(loan["BorrowTime"])).days - LOAN_PERIOD_DAYS)
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today.isoformat(), loan["RecordId"]),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                next_reservation = db_manager.fetch_one(
                    conn,
                    "SELECT RecordId, StudentId FROM user_book "
                    "WHERE BookId = ? AND BookingState > 0 AND BorrowState = 0 "
                    "ORDER BY BookingState, RecordId LIMIT 1",
                    (bid,),
                )
                if next_reservation is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (today.isoformat(), next_reservation["RecordId"]),
                    )
                    conn.execute(
                        "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, NumBookinged = NumBookinged - 1 "
                        "WHERE BookId = ?",
                        (bid,),
                    )
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BookingState > 0",
                        (bid,),
                    )
                    notice = (f" The next user in the reservation queue ({next_reservation['StudentId']}) "
                              "has been assigned this copy and notified.")
                    log_operation("NOTIFY", next_reservation["StudentId"], f"reserved book {bid} is ready")
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Return failed due to a database error. Please try again."
        late = f" Returned {overdue_days} day(s) late (overdue)." if overdue_days > 0 else ""
        log_operation("RETURN", sid, f"book={bid}")
        return True, f"Return successful! '{title}' (ID: {bid}) returned on {today.isoformat()}.{late}{notice}"

    # ----- reservations -----------------------------------------------------
    def reserve_book(self, student_id, book_id):
        ok, message = self._check_ids(student_id, book_id)
        if not ok:
            return False, message
        ok, message = self._check_session(student_id)
        if not ok:
            return False, message
        sid = student_id.strip()
        bid = book_id.strip()
        try:
            with db_manager.transaction() as conn:
                book = self._require_user_and_book(conn, sid, bid)
                if book["NumCanBorrow"] > 0:
                    raise BusinessError(
                        "Copies are available now. Please borrow the book directly instead of reserving it."
                    )
                existing = db_manager.fetch_one(
                    conn,
                    "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid, bid),
                )
                if existing is not None:
                    if existing["BorrowState"] == 1:
                        raise BusinessError("You already have this book on loan.")
                    raise BusinessError(
                        f"You are already in the reservation queue (queue number {existing['BookingState']})."
                    )
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessError(
                        "The reservation queue is full: reservations cannot exceed the stock quantity."
                    )
                position = book["NumBookinged"] + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, date.today().isoformat(), position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Reservation failed due to a database error. Please try again."
        log_operation("RESERVE", sid, f"book={bid} queue={position}")
        return True, (f"Reservation successful! '{title}' is currently out of stock. "
                      f"Your queue number is {position}.")

    def cancel_reservation(self, student_id, book_id):
        ok, message = self._check_ids(student_id, book_id)
        if not ok:
            return False, message
        ok, message = self._check_session(student_id)
        if not ok:
            return False, message
        sid = student_id.strip()
        bid = book_id.strip()
        try:
            with db_manager.transaction() as conn:
                res = db_manager.fetch_one(
                    conn,
                    "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BookingState > 0 AND BorrowState = 0",
                    (sid, bid),
                )
                if res is None:
                    raise BusinessError("No reservation was found for this book and student ID.")
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (res["RecordId"],))
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1 "
                    "WHERE BookId = ? AND BookingState > ?",
                    (bid, res["BookingState"]),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,)
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Cancellation failed due to a database error."
        log_operation("CANCEL_RESERVATION", sid, f"book={bid}")
        return True, "Reservation cancelled. Queue positions have been updated."

    # ----- queries ----------------------------------------------------------
    @staticmethod
    def _annotate(row):
        item = dict(row)
        if item.get("BorrowState") == 1:
            due = _due_date(item["BorrowTime"])
            item["due_date"] = due.isoformat()
            item["overdue"] = date.today() > due
        else:
            item["due_date"] = "-"
            item["overdue"] = False
        return item

    def get_user_history(self, student_id):
        """Return {'current': [...], 'reservations': [...], 'history': [...]} or None on error."""
        sid = str(student_id or "").strip()
        try:
            rows = db_manager.execute_query(
                "SELECT ub.RecordId, ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState, b.BookName, b.Auth "
                "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? ORDER BY ub.RecordId DESC",
                (sid,),
            )
        except DatabaseError:
            return None
        result = {"current": [], "reservations": [], "history": []}
        for row in rows:
            item = self._annotate(row)
            if int(row["BorrowState"] or 0) == 1:
                result["current"].append(item)
            elif int(row["BookingState"] or 0) > 0:
                result["reservations"].append(item)
            else:
                result["history"].append(item)
        return result

    def get_all_active_loans(self):
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, ub.BorrowState, "
                "ub.BookingState, ub.ReturnTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId"
            )
        except DatabaseError:
            return []
        return [self._annotate(row) for row in rows]

    def get_reservation_queue(self):
        try:
            return db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BookingState "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BookingState > 0 AND ub.BorrowState = 0 ORDER BY ub.BookId, ub.BookingState"
            )
        except DatabaseError:
            return []


borrow_service = BorrowService()
