"""Circulation services: borrowing, returning, reservation queues and circulation records."""
from datetime import date, datetime, timedelta

from config import settings
from services.auth_service import auth_service
from utils.database import DatabaseError, TransactionAbort, db_manager, fetch_one
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return None if value is None else str(value).strip()


def due_date_for(borrow_time):
    """Return (due_date_text, is_overdue) for a loan that started on borrow_time (YYYY-MM-DD)."""
    try:
        start = datetime.strptime(str(borrow_time)[:10], "%Y-%m-%d").date()
    except ValueError:
        return "", False
    due = start + timedelta(days=settings.LOAN_PERIOD_DAYS)
    return due.isoformat(), date.today() > due


class BorrowService:
    """Borrow, return and reserve books with transactional stock and queue maintenance."""

    @staticmethod
    def _query(sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    @staticmethod
    def _check_ids(student_id, book_id):
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return False, message
        return True, ""

    @staticmethod
    def _authorize(student_id):
        """Regular logged-in users may only act on their own account."""
        actor = auth_service.current_user
        if actor is not None and not auth_service.is_admin() and actor["StudentId"] != student_id:
            return "You can only perform this operation on your own account."
        return None

    @staticmethod
    def _leave_queue(cursor, book_id, position):
        """Remove a reservation at `position` and renumber the queue behind it."""
        cursor.execute(
            "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ? AND NumBookinged > 0",
            (book_id,),
        )
        cursor.execute(
            "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
            (book_id, position),
        )

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (bool success, str message)."""
        student_id, book_id = _clean(student_id) or "", _clean(book_id) or ""
        ok, message = self._check_ids(student_id, book_id)
        if not ok:
            return False, message
        denied = self._authorize(student_id)
        if denied:
            return False, denied
        book_name, due = "", ""
        try:
            with db_manager.transaction() as cursor:
                user = fetch_one(cursor, "SELECT StudentId, Name, IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if user is None:
                    raise TransactionAbort("Identity check failed: this student ID is not registered.")
                book = fetch_one(cursor, "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    raise TransactionAbort(f"Book ID '{book_id}' does not exist.")
                book_name = book["BookName"]
                record = fetch_one(
                    cursor, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
                )
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    raise TransactionAbort(f"Duplicate borrowing: you already have '{book_name}' on loan.")
                active = fetch_one(
                    cursor, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)
                )
                limit = settings.BORROW_LIMIT_ADMIN if int(user["IsAdmin"] or 0) == 1 else settings.BORROW_LIMIT_USER
                if int(active["cnt"]) >= limit:
                    raise TransactionAbort(f"Borrowing limit reached ({limit} books). Return a book first.")
                if int(book["NumCanBorrow"] or 0) <= 0:
                    raise TransactionAbort(
                        f"Insufficient stock for '{book_name}': all copies are on loan. You may reserve it instead."
                    )
                cursor.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                today = date.today().isoformat()
                if record is None:
                    cursor.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (student_id, book_id, today),
                    )
                else:
                    queued = int(record["BookingState"] or 0)
                    if queued > 0:
                        self._leave_queue(cursor, book_id, queued)
                    cursor.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, BookingState = 0, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, student_id, book_id),
                    )
                due = due_date_for(today)[0]
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Borrowing failed because of a database error."
        log_operation("borrow", auth_service.current_actor(), f"student_id={student_id} book_id={book_id}")
        return True, f"Borrow successful: '{book_name}' (ID {book_id}). Due date: {due}."

    def return_book(self, student_id, book_id):
        """Return a borrowed book and hand it to the next reserver. Returns (bool, str)."""
        student_id, book_id = _clean(student_id) or "", _clean(book_id) or ""
        ok, message = self._check_ids(student_id, book_id)
        if not ok:
            return False, message
        denied = self._authorize(student_id)
        if denied:
            return False, denied
        book_name, notice = "", ""
        try:
            with db_manager.transaction() as cursor:
                record = fetch_one(
                    cursor, "SELECT BorrowState FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
                )
                if record is None or int(record["BorrowState"] or 0) != 1:
                    raise TransactionAbort("No active loan of this book was found for this student ID.")
                book = fetch_one(cursor, "SELECT BookName FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    raise TransactionAbort(f"Book ID '{book_id}' does not exist.")
                book_name = book["BookName"]
                today = date.today().isoformat()
                cursor.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today, student_id, book_id),
                )
                cursor.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                head = fetch_one(
                    cursor,
                    "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (book_id,),
                )
                if head is not None:
                    self._leave_queue(cursor, book_id, int(head["BookingState"]))
                    cursor.execute(
                        "UPDATE user_book SET BookingState = 0 WHERE StudentId = ? AND BookId = ?",
                        (head["StudentId"], book_id),
                    )
                    notice = f" Notification: reserved user {head['StudentId']} is first in the queue for this book."
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Return failed because of a database error."
        log_operation("return", auth_service.current_actor(), f"student_id={student_id} book_id={book_id}")
        return True, f"Return successful: '{book_name}' (ID {book_id}).{notice}"

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Message includes the queue number."""
        student_id, book_id = _clean(student_id) or "", _clean(book_id) or ""
        ok, message = self._check_ids(student_id, book_id)
        if not ok:
            return False, message
        denied = self._authorize(student_id)
        if denied:
            return False, denied
        book_name, position = "", 0
        try:
            with db_manager.transaction() as cursor:
                user = fetch_one(cursor, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,))
                if user is None:
                    raise TransactionAbort("Identity check failed: this student ID is not registered.")
                book = fetch_one(
                    cursor,
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (book_id,),
                )
                if book is None:
                    raise TransactionAbort(f"Book ID '{book_id}' does not exist.")
                book_name = book["BookName"]
                record = fetch_one(
                    cursor, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
                )
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    raise TransactionAbort("You already have this book on loan; no reservation is needed.")
                if record is not None and int(record["BookingState"] or 0) > 0:
                    raise TransactionAbort(
                        f"You are already in the reservation queue (queue number {record['BookingState']})."
                    )
                if int(book["NumCanBorrow"] or 0) > 0:
                    raise TransactionAbort("This book is currently available. Please borrow it instead of reserving.")
                loans = fetch_one(
                    cursor, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1", (book_id,)
                )
                capacity = int(book["NumStorage"] or 0) + int(loans["cnt"])
                queued = int(book["NumBookinged"] or 0)
                if queued >= capacity:
                    raise TransactionAbort("The reservation queue for this book is full.")
                position = queued + 1
                cursor.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                if record is None:
                    cursor.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (student_id, book_id, date.today().isoformat(), position),
                    )
                else:
                    cursor.execute(
                        "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (position, student_id, book_id),
                    )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Reservation failed because of a database error."
        log_operation("reserve", auth_service.current_actor(), f"student_id={student_id} book_id={book_id} queue={position}")
        return True, f"Reservation successful! Your queue number for '{book_name}' is {position}."

    def get_user_records(self, student_id):
        """Return a user's records grouped as borrowed, reservations and history."""
        rows = self._query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState, "
            "b.BookName, b.Auth FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.BookId",
            ((student_id or "").strip(),),
        )
        result = {"borrowed": [], "reservations": [], "history": []}
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                due, overdue = due_date_for(row["BorrowTime"])
                row["DueDate"] = due
                row["Status"] = "OVERDUE" if overdue else "BORROWED"
                result["borrowed"].append(row)
            elif int(row["BookingState"] or 0) > 0:
                row["Status"] = f"RESERVED (queue {row['BookingState']})"
                result["reservations"].append(row)
            else:
                row["Status"] = "RETURNED" if row["ReturnTime"] else "READY TO BORROW"
                result["history"].append(row)
        result["reservations"].sort(key=lambda item: int(item["BookingState"] or 0))
        return result

    def get_all_active_loans(self):
        """Return every current loan with due date and overdue status."""
        rows = self._query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
        )
        for row in rows:
            due, overdue = due_date_for(row["BorrowTime"])
            row["DueDate"] = due
            row["Status"] = "OVERDUE" if overdue else "BORROWED"
        return rows

    def get_book_status(self, book_id):
        """Return book details, current borrowers and the reservation queue (or None)."""
        book_id = _clean(book_id) or ""
        books = self._query(
            "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, NumCanBorrow, NumBookinged "
            "FROM book WHERE BookId = ?",
            (book_id,),
        )
        if not books:
            return None
        borrowers = self._query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (book_id,),
        )
        for row in borrowers:
            due, overdue = due_date_for(row["BorrowTime"])
            row["DueDate"] = due
            row["Status"] = "OVERDUE" if overdue else "BORROWED"
        queue = self._query(
            "SELECT ub.BookingState, ub.StudentId, u.Name FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId WHERE ub.BookId = ? AND ub.BookingState > 0 "
            "ORDER BY ub.BookingState",
            (book_id,),
        )
        return {"book": books[0], "borrowers": borrowers, "queue": queue}


borrow_service = BorrowService()
