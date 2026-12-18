"""Circulation service: borrowing, returning, reserving and circulation queries."""
from dataclasses import asdict
from datetime import date, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS, MAX_COPIES_PER_USER_PER_BOOK
from models.entities import CirculationRecord
from services.auth_service import auth_service
from services.book_service import book_service
from utils.database import GENERIC_DB_MESSAGE, DatabaseError, TransactionAbort, db_manager
from utils.logger import log_operation
from utils.validators import validator

RECORD_QUERY = (
    "SELECT ub.*, b.BookName AS BookName, u.Name AS UserName "
    "FROM user_book ub "
    "LEFT JOIN book b ON b.BookId = ub.BookId "
    "LEFT JOIN user u ON u.StudentId = ub.StudentId "
    "WHERE {where} ORDER BY ub.BorrowTime DESC, ub.RecordId DESC"
)


def _clean(value):
    return "" if value is None else str(value).strip()


def _operator():
    user = auth_service.current_user
    return user.student_id if user else "system"


def _today_iso():
    return date.today().isoformat()


def _due_info(record):
    if not record.borrow_state:
        return None, False
    try:
        borrowed = date.fromisoformat(str(record.borrow_time)[:10])
    except ValueError:
        return None, False
    due = borrowed + timedelta(days=LOAN_PERIOD_DAYS)
    return due.isoformat(), date.today() > due


class BorrowService:
    @staticmethod
    def _count(tx, sql, params):
        return int(tx.query(sql, params)[0]["c"] or 0)

    def _check_ids(self, student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return msg
        return ""

    def borrow_book(self, student_id, book_id):
        """Borrow one copy. Returns (bool success, str message)."""
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        due = (date.today() + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        today = _today_iso()
        try:
            with db_manager.transaction() as tx:
                users = tx.query("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if not users:
                    raise TransactionAbort(f"Student ID '{student_id}' is not registered.")
                limit = BORROW_LIMITS["admin"] if users[0]["IsAdmin"] == 1 else BORROW_LIMITS["user"]

                books = tx.query("SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (book_id,))
                if not books:
                    raise TransactionAbort(f"Book ID '{book_id}' does not exist.")
                title = books[0]["BookName"]
                if (books[0]["NumCanBorrow"] or 0) <= 0:
                    raise TransactionAbort(
                        f"Insufficient stock: no copies of '{title}' are available. You can reserve it instead."
                    )

                same = self._count(
                    tx,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (student_id, book_id),
                )
                if same >= MAX_COPIES_PER_USER_PER_BOOK:
                    raise TransactionAbort(
                        f"This book has already been borrowed by you (maximum {MAX_COPIES_PER_USER_PER_BOOK} copies)."
                    )

                active = self._count(
                    tx,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (student_id,),
                )
                if active >= limit:
                    raise TransactionAbort(f"Borrowing limit reached: at most {limit} books can be borrowed at once.")

                tx.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 1, 0)",
                    (student_id, book_id, today),
                )
                tx.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (book_id,),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_MESSAGE
        log_operation("BORROW", student_id, f"Borrowed book {book_id} '{title}'")
        return True, f"Borrowing successful! '{title}' ({book_id}) borrowed on {today}, due {due}."

    def return_book(self, student_id, book_id):
        """Return one copy and process the reservation queue. Returns (bool, str)."""
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        today = _today_iso()
        notified = None
        try:
            with db_manager.transaction() as tx:
                loans = tx.query(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY BorrowTime, RecordId LIMIT 1",
                    (student_id, book_id),
                )
                if not loans:
                    raise TransactionAbort(f"No active loan of book {book_id} was found for student {student_id}.")
                tx.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today, loans[0]["RecordId"]),
                )
                tx.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (book_id,),
                )
                title_rows = tx.query("SELECT BookName FROM book WHERE BookId = ?", (book_id,))
                title = title_rows[0]["BookName"] if title_rows else book_id

                queue = tx.query(
                    "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "AND BorrowState = 0 ORDER BY BookingState, RecordId LIMIT 1",
                    (book_id,),
                )
                if queue:
                    tx.execute(
                        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (queue[0]["RecordId"],),
                    )
                    tx.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BookingState > 0 AND BorrowState = 0",
                        (book_id,),
                    )
                    tx.execute(
                        "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ? AND NumBookinged > 0",
                        (book_id,),
                    )
                    notified = queue[0]["StudentId"]
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_MESSAGE
        log_operation("RETURN", student_id, f"Returned book {book_id}")
        message = f"Return successful! '{title}' ({book_id}) returned on {today}. Stock updated."
        if notified:
            message += f" Reservation queue: student {notified} is next in line and has been notified."
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool, str)."""
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        position = 0
        title = book_id
        try:
            with db_manager.transaction() as tx:
                if not tx.query("SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)):
                    raise TransactionAbort(f"Student ID '{student_id}' is not registered.")
                books = tx.query("SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                                 (book_id,))
                if not books:
                    raise TransactionAbort(f"Book ID '{book_id}' does not exist.")
                book = books[0]
                title = book["BookName"]
                if (book["NumCanBorrow"] or 0) > 0:
                    raise TransactionAbort(
                        "Copies are currently available. Please borrow the book instead of reserving it."
                    )
                pending = self._count(
                    tx,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (student_id, book_id),
                )
                if pending:
                    raise TransactionAbort("You are already in the reservation queue for this book.")
                booked = book["NumBookinged"] or 0
                if booked >= (book["NumStorage"] or 0):
                    raise TransactionAbort("The reservation queue is full for this book.")
                position = booked + 1
                tx.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 0, ?)",
                    (student_id, book_id, _today_iso(), position),
                )
                tx.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (book_id,),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_MESSAGE
        log_operation("RESERVE", student_id, f"Reserved book {book_id}, queue number {position}")
        return True, f"Reservation successful! You are number {position} in the queue for '{title}' ({book_id})."

    def _fetch_records(self, where, params=()):
        rows = db_manager.execute_query(RECORD_QUERY.format(where=where), params)
        result = []
        for row in rows:
            record = CirculationRecord.from_row(row)
            data = asdict(record)
            data["book_name"] = row.get("BookName") or ""
            data["user_name"] = row.get("UserName") or ""
            data["due_date"], data["overdue"] = _due_info(record)
            result.append(data)
        return result

    def get_user_history(self, student_id):
        """Return {'borrowed': [...], 'reservations': [...], 'past': [...]} for a student."""
        records = self._fetch_records("ub.StudentId = ?", (_clean(student_id),))
        history = {"borrowed": [], "reservations": [], "past": []}
        for item in records:
            if item["borrow_state"]:
                history["borrowed"].append(item)
            elif item["booking_state"] > 0:
                history["reservations"].append(item)
            else:
                history["past"].append(item)
        return history

    def get_all_active_loans(self):
        return self._fetch_records("ub.BorrowState = 1", ())

    def get_book_status(self, book_id):
        """Return book details with its circulation status, or None if not found."""
        book = book_service.get_book_by_id(_clean(book_id))
        if book is None:
            return None
        records = self._fetch_records("ub.BookId = ?", (book.book_id,))
        return {
            "book": book,
            "active": [r for r in records if r["borrow_state"]],
            "reservations": [r for r in records if not r["borrow_state"] and r["booking_state"] > 0],
            "history": [r for r in records if not r["borrow_state"] and r["booking_state"] == 0],
        }


borrow_service = BorrowService()
