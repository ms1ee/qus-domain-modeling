"""Circulation service: borrowing, returning, reservation queue and circulation queries."""

import datetime

from config.settings import (
    ADMIN_BORROW_LIMIT,
    LOAN_PERIOD_DAYS,
    MAX_COPIES_PER_USER,
    REGULAR_BORROW_LIMIT,
)
from services.auth_service import auth_service
from services.errors import BusinessRuleError
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator


def _operator():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


def _today():
    return datetime.date.today()


def _to_date(value):
    return datetime.date.fromisoformat(str(value)[:10])


def due_date_for(borrow_time):
    return _to_date(borrow_time) + datetime.timedelta(days=LOAN_PERIOD_DAYS)


class BorrowService:
    # ----- helpers ---------------------------------------------------------
    @staticmethod
    def _normalize(student_id, book_id):
        sid = "" if student_id is None else str(student_id).strip()
        bid = "" if book_id is None else str(book_id).strip()
        ok, error = validator.validate_student_id(sid)
        if not ok:
            raise BusinessRuleError(error)
        ok, error = validator.validate_book_id(bid)
        if not ok:
            raise BusinessRuleError(error)
        return sid, bid

    @staticmethod
    def _require_user(conn, sid):
        rows = db_manager.fetch(conn, "SELECT StudentId, Name, IsAdmin FROM user WHERE StudentId = ?", (sid,))
        if not rows:
            raise BusinessRuleError(f"Student ID '{sid}' is not registered.")
        return rows[0]

    @staticmethod
    def _require_book(conn, bid):
        rows = db_manager.fetch(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        if not rows:
            raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
        return rows[0]

    @staticmethod
    def _count(conn, sql, params):
        return db_manager.fetch(conn, sql, params)[0]["n"]

    @staticmethod
    def _renumber_queue(conn, bid):
        """Re-assign consecutive queue positions and refresh the book's reservation count."""
        rows = db_manager.fetch(
            conn,
            "SELECT RecordId FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState, RecordId",
            (bid,),
        )
        for position, row in enumerate(rows, 1):
            db_manager.run(conn, "UPDATE user_book SET BookingState = ? WHERE RecordId = ?",
                           (position, row["RecordId"]))
        db_manager.run(conn, "UPDATE book SET NumBookinged = ? WHERE BookId = ?", (len(rows), bid))

    @staticmethod
    def _annotate_due(rows):
        today = _today()
        for row in rows:
            due = due_date_for(row["BorrowTime"])
            row["DueDate"] = due.isoformat()
            row["Status"] = "OVERDUE" if today > due else "On time"
        return rows

    @staticmethod
    def _circulation_query(where, params, order):
        sql = (
            "SELECT ub.RecordId, ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, "
            "ub.ReturnTime, ub.BookingState AS QueuePosition "
            "FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId "
            f"WHERE {where} ORDER BY {order}"
        )
        return db_manager.execute_query(sql, params)

    # ----- borrowing -------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        """Borrow one copy. Returns (success, message)."""
        if auth_service.current_user is None:
            return False, "Authentication required: please log in before borrowing books."
        try:
            sid, bid = self._normalize(student_id, book_id)
            with db_manager.transaction() as conn:
                user = self._require_user(conn, sid)
                book = self._require_book(conn, bid)
                copies = self._count(
                    conn,
                    "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )
                if copies >= MAX_COPIES_PER_USER:
                    raise BusinessRuleError(
                        f"Duplicate borrowing: this book is already borrowed by the current user "
                        f"({copies} copies; the maximum is {MAX_COPIES_PER_USER} per user)."
                    )
                if int(book["NumCanBorrow"]) <= 0:
                    raise BusinessRuleError(
                        f"Insufficient stock: no copies of '{book['BookName']}' are available. "
                        "You can reserve it instead."
                    )
                own_reservation = db_manager.fetch(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                reserved_by_others = int(book["NumBookinged"]) - (1 if own_reservation else 0)
                if int(book["NumCanBorrow"]) - reserved_by_others <= 0:
                    raise BusinessRuleError(
                        "All available copies are held for readers in the reservation queue. "
                        "Please reserve the book instead."
                    )
                limit = ADMIN_BORROW_LIMIT if int(user["IsAdmin"] or 0) == 1 else REGULAR_BORROW_LIMIT
                total = self._count(
                    conn,
                    "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )
                if total >= limit:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: you may hold at most {limit} books at a time."
                    )
                if own_reservation:
                    db_manager.run(conn, "DELETE FROM user_book WHERE RecordId = ?",
                                   (own_reservation[0]["RecordId"],))
                    self._renumber_queue(conn, bid)
                today = _today()
                db_manager.run(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today.isoformat()),
                )
                db_manager.run(
                    conn,
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Borrowing failed because of a database error. Please try again."
        due = due_date_for(today)
        log_operation("borrow_book", sid, f"book_id={bid} due={due.isoformat()}")
        return True, (
            f"Borrow successful! '{book['BookName']}' (ID: {bid}) borrowed on {today.isoformat()}. "
            f"Due date: {due.isoformat()}."
        )

    # ----- returning -------------------------------------------------------
    def return_book(self, student_id, book_id):
        """Return one borrowed copy. Returns (success, message)."""
        try:
            sid, bid = self._normalize(student_id, book_id)
            with db_manager.transaction() as conn:
                book = self._require_book(conn, bid)
                loans = db_manager.fetch(
                    conn,
                    "SELECT RecordId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY RecordId LIMIT 1",
                    (sid, bid),
                )
                if not loans:
                    raise BusinessRuleError(f"Student '{sid}' has no active loan of book '{bid}'.")
                loan = loans[0]
                today = _today()
                db_manager.run(
                    conn,
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today.isoformat(), loan["RecordId"]),
                )
                db_manager.run(
                    conn,
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_rows = db_manager.fetch(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "AND BorrowState = 0 ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Return failed because of a database error. Please try again."

        overdue = today > due_date_for(loan["BorrowTime"])
        message = f"Return successful! '{book['BookName']}' (ID: {bid}) returned on {today.isoformat()}."
        if overdue:
            message += " The book was returned after its due date."
        if next_rows:
            next_student = next_rows[0]["StudentId"]
            message += f" Reservation queue: student {next_student} is next and has been notified."
            log_operation("reservation_notify", next_student, f"book_id={bid} ready for collection")
        log_operation("return_book", sid, f"book_id={bid}")
        return True, message

    # ----- reservations ----------------------------------------------------
    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book with no free copies. Returns (success, message)."""
        try:
            sid, bid = self._normalize(student_id, book_id)
            with db_manager.transaction() as conn:
                self._require_user(conn, sid)
                book = self._require_book(conn, bid)
                existing = db_manager.fetch(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if existing:
                    raise BusinessRuleError("You are already in the reservation queue for this book.")
                if int(book["NumStorage"]) <= 0:
                    raise BusinessRuleError(f"'{book['BookName']}' has no stock and cannot be reserved.")
                free = int(book["NumCanBorrow"]) - int(book["NumBookinged"])
                if free > 0:
                    raise BusinessRuleError(
                        f"'{book['BookName']}' has {free} free copy(ies). Please borrow it directly."
                    )
                if int(book["NumBookinged"]) >= int(book["NumStorage"]):
                    raise BusinessRuleError(
                        "The reservation queue for this book is full (queue length equals stock quantity)."
                    )
                position = int(book["NumBookinged"]) + 1
                db_manager.run(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, _today().isoformat(), position),
                )
                db_manager.run(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Reservation failed because of a database error. Please try again."
        log_operation("reserve_book", sid, f"book_id={bid} queue_number={position}")
        return True, (
            f"Reservation successful! You are number {position} in the queue for "
            f"'{book['BookName']}' (ID: {bid})."
        )

    def cancel_reservation(self, student_id, book_id):
        try:
            sid, bid = self._normalize(student_id, book_id)
            with db_manager.transaction() as conn:
                rows = db_manager.fetch(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if not rows:
                    raise BusinessRuleError("No reservation found for this student and book.")
                db_manager.run(conn, "DELETE FROM user_book WHERE RecordId = ?", (rows[0]["RecordId"],))
                self._renumber_queue(conn, bid)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Cancellation failed because of a database error."
        log_operation("cancel_reservation", sid, f"book_id={bid}")
        return True, "Reservation cancelled. The queue has been updated."

    # ----- queries ---------------------------------------------------------
    def get_user_history(self, student_id):
        """Return {'current', 'reservations', 'past'} lists, or None on database error."""
        sid = "" if student_id is None else str(student_id).strip()
        try:
            rows = db_manager.execute_query(
                "SELECT ub.RecordId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
                "ORDER BY ub.BorrowTime, ub.RecordId",
                (sid,),
            )
        except DatabaseError:
            return None
        today = _today()
        current, reservations, past = [], [], []
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                due = due_date_for(row["BorrowTime"])
                current.append({
                    "BookId": row["BookId"],
                    "BookName": row["BookName"],
                    "BorrowTime": row["BorrowTime"],
                    "DueDate": due.isoformat(),
                    "Status": "OVERDUE" if today > due else "On time",
                })
            elif int(row["BookingState"] or 0) > 0:
                reservations.append({
                    "BookId": row["BookId"],
                    "BookName": row["BookName"],
                    "QueuePosition": row["BookingState"],
                    "ReservedOn": row["BorrowTime"],
                })
            else:
                past.append({
                    "BookId": row["BookId"],
                    "BookName": row["BookName"],
                    "BorrowTime": row["BorrowTime"],
                    "ReturnTime": row["ReturnTime"],
                })
        return {"current": current, "reservations": reservations, "past": past}

    def get_active_loans(self):
        try:
            return self._annotate_due(self._circulation_query(
                "ub.BorrowState = 1", (), "ub.BorrowTime, ub.RecordId"))
        except DatabaseError:
            return []

    def get_reservations(self):
        try:
            return self._circulation_query(
                "ub.BorrowState = 0 AND ub.BookingState > 0", (), "b.BookId, ub.BookingState")
        except DatabaseError:
            return []

    def get_book_status(self, book_id):
        """Return {'book', 'loans', 'queue'} for a book, or None if it does not exist."""
        bid = "" if book_id is None else str(book_id).strip()
        try:
            books = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
            if not books:
                return None
            loans = self._annotate_due(self._circulation_query(
                "ub.BorrowState = 1 AND ub.BookId = ?", (bid,), "ub.BorrowTime, ub.RecordId"))
            queue = self._circulation_query(
                "ub.BorrowState = 0 AND ub.BookingState > 0 AND ub.BookId = ?",
                (bid,), "ub.BookingState")
        except DatabaseError:
            return None
        return {"book": books[0], "loans": loans, "queue": queue}

    def get_circulation_frequency(self, limit=None):
        """Books sorted by number of times they have been borrowed (most first)."""
        sql = (
            "SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS Times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
        )
        params = ()
        if limit:
            sql += " LIMIT ?"
            params = (int(limit),)
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def count_active_loans(self):
        try:
            return db_manager.execute_query(
                "SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 1")[0]["n"]
        except DatabaseError:
            return 0

    def count_reservations(self):
        try:
            return db_manager.execute_query(
                "SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 0 AND BookingState > 0")[0]["n"]
        except DatabaseError:
            return 0


borrow_service = BorrowService()
