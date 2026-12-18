"""Circulation service: borrowing, returning, reserving and history queries."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR
from services.auth_service import auth_service, is_admin_user
from services.errors import BusinessError, guarded
from utils.database import db_manager
from utils.logger import log_operation
from utils.validators import clean_text


def _today_str():
    return date.today().isoformat()


def _due_date(borrow_time):
    try:
        start = datetime.strptime(str(borrow_time), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None
    return start + timedelta(days=LOAN_PERIOD_DAYS)


class BorrowService:
    """Business rules for borrowing, returning and reserving books."""

    # ----- helpers -----------------------------------------------------------
    def get_borrow_limit(self, user):
        """Maximum simultaneous loans for a user row (dict)."""
        return MAX_BORROW_ADMIN if is_admin_user(user) else MAX_BORROW_REGULAR

    def _authorize(self, student_id, allow_admin=False):
        current = auth_service.current_user
        if current is None:
            raise BusinessError("Authentication required: please log in before using circulation functions.")
        if not student_id:
            raise BusinessError("Student ID is required.")
        if student_id == current["StudentId"]:
            return
        if allow_admin and auth_service.is_admin():
            return
        raise BusinessError("Permission denied: you can only perform this operation on your own account.")

    @staticmethod
    def _get_user(tx, student_id):
        user = tx.one("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        if user is None:
            raise BusinessError("User not found.")
        return user

    @staticmethod
    def _get_book(tx, book_id):
        book = tx.one("SELECT * FROM book WHERE BookId = ?", (book_id,))
        if book is None:
            raise BusinessError("Book not found.")
        return book

    @staticmethod
    def _get_record(tx, student_id, book_id):
        return tx.one(
            "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
        )

    @staticmethod
    def _count_active(tx, student_id):
        return int(tx.one(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (student_id,),
        )["c"])

    # ----- borrowing -----------------------------------------------------------
    def _do_borrow(self, student_id, book_id):
        self._authorize(student_id)
        if not book_id:
            raise BusinessError("Book ID is required.")
        today = _today_str()
        with db_manager.transaction() as tx:
            user = self._get_user(tx, student_id)
            book = self._get_book(tx, book_id)
            # 1. Inventory check
            if int(book["NumCanBorrow"]) <= 0:
                raise BusinessError(
                    "Insufficient stock: no copies are available for borrowing. "
                    "You can reserve this book instead."
                )
            # 2. Duplicate borrowing check
            record = self._get_record(tx, student_id, book_id)
            if record is not None and int(record["BorrowState"]) == 1:
                raise BusinessError("You have already borrowed this book.")
            # 3. Borrowing limit check
            limit = self.get_borrow_limit(user)
            if self._count_active(tx, student_id) >= limit:
                raise BusinessError(
                    f"Borrowing limit reached: you can hold at most {limit} books at a time."
                )
            # 4. Atomic inventory decrement (guards against races)
            changed = tx.update(
                "UPDATE book SET NumCanBorrow = NumCanBorrow - 1 WHERE BookId = ? AND NumCanBorrow > 0",
                (book_id,),
            )
            if changed != 1:
                raise BusinessError("Insufficient stock: no copies are available for borrowing.")
            if record is None:
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (student_id, book_id, today),
                )
            else:
                if int(record["BookingState"] or 0) > 0:
                    # Fulfils an existing reservation.
                    tx.update("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (book_id,))
                tx.update(
                    "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, ReturnTime = NULL "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today, student_id, book_id),
                )
        due = _due_date(today)
        log_operation("BOOK_BORROW", student_id, f"book_id={book_id}")
        return (f"Book borrowed successfully. Borrow date: {today}, "
                f"due date: {due.isoformat()}.")

    def borrow_book(self, student_id, book_id):
        """Borrow a book for the logged-in user. Returns (success, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        return guarded("BOOK_BORROW", lambda: self._do_borrow(sid, bid))

    # ----- returning -----------------------------------------------------------
    def _do_return(self, student_id, book_id):
        self._authorize(student_id, allow_admin=True)
        if not book_id:
            raise BusinessError("Book ID is required.")
        today = _today_str()
        with db_manager.transaction() as tx:
            self._get_user(tx, student_id)
            self._get_book(tx, book_id)
            record = self._get_record(tx, student_id, book_id)
            if record is None or int(record["BorrowState"]) != 1:
                raise BusinessError("No active loan was found for this book under this student ID.")
            tx.update(
                "UPDATE user_book SET BorrowState = 0, BookingState = 0, ReturnTime = ? "
                "WHERE StudentId = ? AND BookId = ?",
                (today, student_id, book_id),
            )
            tx.update(
                "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage) WHERE BookId = ?",
                (book_id,),
            )
            next_user = tx.one(
                "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                "ORDER BY BookingState LIMIT 1",
                (book_id,),
            )
        log_operation("BOOK_RETURN", student_id, f"book_id={book_id}")
        message = f"Book returned successfully. Return date: {today}."
        if next_user:
            log_operation("RESERVATION_NOTIFY", next_user["StudentId"],
                          f"book_id={book_id} is available for reserved pickup")
            message += (f" The next user in the reservation queue ({next_user['StudentId']}) "
                        "has been notified.")
        return message

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (success, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        return guarded("BOOK_RETURN", lambda: self._do_return(sid, bid))

    # ----- reservations --------------------------------------------------------
    def _do_reserve(self, student_id, book_id):
        self._authorize(student_id)
        if not book_id:
            raise BusinessError("Book ID is required.")
        today = _today_str()
        with db_manager.transaction() as tx:
            self._get_user(tx, student_id)
            book = self._get_book(tx, book_id)
            if int(book["NumCanBorrow"]) > 0:
                raise BusinessError(
                    "This book is currently available; please borrow it directly instead of reserving."
                )
            record = self._get_record(tx, student_id, book_id)
            if record is not None and int(record["BorrowState"]) == 1:
                raise BusinessError("You currently hold this book; it cannot be reserved.")
            if record is not None and int(record["BookingState"] or 0) > 0:
                raise BusinessError(
                    f"You already hold queue number {record['BookingState']} for this book."
                )
            if int(book["NumBookinged"]) >= int(book["NumStorage"]):
                raise BusinessError("The reservation queue for this book is full.")
            queue_no = int(tx.one(
                "SELECT COALESCE(MAX(BookingState), 0) AS m FROM user_book WHERE BookId = ?",
                (book_id,),
            )["m"]) + 1
            tx.update("UPDATE book SET NumBookinged = NumBookinged + 1 WHERE BookId = ?", (book_id,))
            if record is None:
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (student_id, book_id, today, queue_no),
                )
            else:
                tx.update(
                    "UPDATE user_book SET BorrowState = 0, BookingState = ?, BorrowTime = ?, ReturnTime = NULL "
                    "WHERE StudentId = ? AND BookId = ?",
                    (queue_no, today, student_id, book_id),
                )
        log_operation("BOOK_RESERVE", student_id, f"book_id={book_id}, queue={queue_no}")
        return f"Reservation successful. Your queue number is {queue_no}."

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        return guarded("BOOK_RESERVE", lambda: self._do_reserve(sid, bid))

    def _do_cancel(self, student_id, book_id):
        self._authorize(student_id)
        with db_manager.transaction() as tx:
            self._get_user(tx, student_id)
            record = self._get_record(tx, student_id, book_id)
            if record is None or int(record["BookingState"] or 0) <= 0:
                raise BusinessError("No active reservation was found for this book.")
            tx.update(
                "UPDATE user_book SET BookingState = 0 WHERE StudentId = ? AND BookId = ?",
                (student_id, book_id),
            )
            tx.update(
                "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ? AND NumBookinged > 0",
                (book_id,),
            )
        log_operation("RESERVATION_CANCEL", student_id, f"book_id={book_id}")
        return "Reservation cancelled."

    def cancel_reservation(self, student_id, book_id):
        """Cancel the caller's reservation. Returns (success, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        return guarded("RESERVATION_CANCEL", lambda: self._do_cancel(sid, bid))

    # ----- queries -------------------------------------------------------------
    def get_user_history(self, student_id):
        """Return {'current', 'reservations', 'past'} for a user, or None if not allowed."""
        sid = clean_text(student_id)
        try:
            self._authorize(sid, allow_admin=True)
        except BusinessError:
            return None
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
            "ub.BookingState, b.BookName, b.Auth "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC",
            (sid,),
        )
        today = date.today()
        current, reservations, past = [], [], []
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                due = _due_date(row["BorrowTime"])
                row["DueDate"] = due.isoformat() if due else "-"
                row["Overdue"] = "Yes" if due and today > due else "No"
                current.append(row)
            elif int(row["BookingState"] or 0) > 0:
                reservations.append(row)
            else:
                past.append(row)
        return {"current": current, "reservations": reservations, "past": past}

    def get_active_loans(self):
        """All currently borrowed items with due date and overdue flag."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId"
        )
        today = date.today()
        for row in rows:
            due = _due_date(row["BorrowTime"])
            row["DueDate"] = due.isoformat() if due else "-"
            row["Overdue"] = "Yes" if due and today > due else "No"
        return rows

    def get_active_reservations(self):
        """All reservation queue entries ordered by book and queue position."""
        return db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BookingState "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        )


borrow_service = BorrowService()
