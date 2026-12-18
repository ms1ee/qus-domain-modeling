"""Circulation service: borrowing, returning and reserving books.

Stock model:
  NumStorage    - stock quantity (decreases by 1 on borrow, increases by 1 on return)
  NumCanBorrow  - copies currently available for loan (kept equal to NumStorage)
  NumBookinged  - number of users waiting in the reservation queue
A reservation is accepted when no copy is free and the queue is shorter than the total
number of copies (copies in stock plus copies on loan). A book with no copies at all
may hold a single reservation so that out-of-stock books can still be queued.

All stateful operations run inside a database transaction.
"""
from datetime import date, datetime, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import BusinessRuleError, db_manager
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


def _today():
    return date.today().isoformat()


def _parse_date(text):
    try:
        return datetime.strptime(str(text), "%Y-%m-%d").date()
    except ValueError:
        return date.today()


def _due_date(borrow_time):
    return (_parse_date(borrow_time) + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def _is_overdue(borrow_time):
    return date.today() > _parse_date(borrow_time) + timedelta(days=LOAN_PERIOD_DAYS)


def _fetch_user(tx, student_id):
    rows = tx.query("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (student_id,))
    if not rows:
        raise BusinessRuleError("Student ID not found. Please check the ID or register first.")
    return rows[0]


def _fetch_book(tx, book_id):
    rows = tx.query("SELECT * FROM book WHERE BookId = ?", (book_id,))
    if not rows:
        raise BusinessRuleError("Book ID not found. Please check the ID.")
    return rows[0]


def _fetch_record(tx, student_id, book_id):
    rows = tx.query("SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id))
    return rows[0] if rows else None


def _record_state(record):
    return int(record["BorrowState"] or 0)


def _record_queue(record):
    return int(record["BookingState"] or 0)


class BorrowService:
    def _run(self, operation, student_id, book_id, work, formatter):
        ok, result = db_manager.run_transaction(work)
        actor = auth_service.current_actor()
        if not ok:
            log_operation(f"{operation}_FAILED", actor, f"student={student_id} book={book_id} reason={result}")
            return False, result
        log_operation(operation, actor, f"student={student_id} book={book_id}")
        return True, formatter(result)

    def borrow_book(self, student_id, book_id):
        student_id, book_id = _clean(student_id), _clean(book_id)
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return False, message

        def work(tx):
            user = _fetch_user(tx, student_id)
            book = _fetch_book(tx, book_id)
            is_admin = int(user["IsAdmin"] or 0) == 1
            limit = BORROW_LIMITS["admin" if is_admin else "user"]

            record = _fetch_record(tx, student_id, book_id)
            if record is not None and _record_state(record) == 1:
                raise BusinessRuleError("You have already borrowed this book. Return it before borrowing again.")

            active = tx.query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)
            )[0]["cnt"]
            if active >= limit:
                raise BusinessRuleError(
                    f"Borrowing limit reached: you can hold at most {limit} books at a time. Return a book first."
                )

            available = int(book["NumCanBorrow"] or 0)
            reserved = int(book["NumBookinged"] or 0)
            queued = record is not None and _record_queue(record) > 0

            if queued:
                if available <= 0:
                    raise BusinessRuleError(
                        "Your reserved copy is not available yet. You will be notified when it is returned."
                    )
                position = _record_queue(record)
                tx.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND BookingState > ?",
                    (book_id, position),
                )
                tx.execute(
                    "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
            else:
                if available <= 0:
                    raise BusinessRuleError("This book is out of stock. You can reserve it instead.")
                if available - reserved <= 0:
                    raise BusinessRuleError(
                        f"All available copies are held for {reserved} reserving user(s). "
                        "Please reserve the book instead."
                    )

            today = _today()
            if record is None:
                tx.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (student_id, book_id, today),
                )
            else:
                tx.execute(
                    "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, BookingState = 0, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today, student_id, book_id),
                )
            tx.execute(
                "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (book_id,),
            )
            return {"title": book["BookName"], "due": _due_date(today), "remaining": available - 1}

        return self._run(
            "BORROW", student_id, book_id, work,
            lambda r: (f"Borrowed '{r['title']}' successfully. Due date: {r['due']}. "
                       f"Copies still available: {r['remaining']}."),
        )

    def return_book(self, student_id, book_id):
        student_id, book_id = _clean(student_id), _clean(book_id)
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return False, message

        def work(tx):
            record = _fetch_record(tx, student_id, book_id)
            if record is None or _record_state(record) != 1:
                raise BusinessRuleError("No active loan of this book was found under your student ID.")
            book = _fetch_book(tx, book_id)
            today = _today()
            overdue_days = (date.today() - _parse_date(record["BorrowTime"])).days - LOAN_PERIOD_DAYS
            tx.execute(
                "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, BookingState = 0, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (today, student_id, book_id),
            )
            tx.execute(
                "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (book_id,),
            )
            queue = tx.query(
                "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
                "ORDER BY BookingState LIMIT 1",
                (book_id,),
            )
            return {
                "title": book["BookName"],
                "overdue_days": max(0, overdue_days),
                "next_student": queue[0]["StudentId"] if queue else None,
            }

        def formatter(result):
            text = f"'{result['title']}' returned successfully."
            if result["overdue_days"] > 0:
                text += f" The book was {result['overdue_days']} day(s) overdue."
            if result["next_student"]:
                text += (f" Reservation notice: student {result['next_student']} is first in the queue "
                         "and has been notified.")
                log_operation("RESERVATION_NOTICE", result["next_student"], f"book={book_id} available")
            return text

        return self._run("RETURN", student_id, book_id, work, formatter)

    def reserve_book(self, student_id, book_id):
        student_id, book_id = _clean(student_id), _clean(book_id)
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return False, message

        def work(tx):
            _fetch_user(tx, student_id)
            book = _fetch_book(tx, book_id)
            record = _fetch_record(tx, student_id, book_id)
            if record is not None and _record_state(record) == 1:
                raise BusinessRuleError("You currently have this book on loan.")
            if record is not None and _record_queue(record) > 0:
                raise BusinessRuleError(
                    f"You are already in the reservation queue (position {_record_queue(record)})."
                )
            available = int(book["NumCanBorrow"] or 0)
            reserved = int(book["NumBookinged"] or 0)
            if available - reserved > 0:
                raise BusinessRuleError("Copies are currently available. Please borrow the book directly.")
            on_loan = tx.query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1", (book_id,)
            )[0]["cnt"]
            total_copies = int(book["NumStorage"] or 0) + int(on_loan)
            capacity = max(total_copies, 1)
            if reserved >= capacity:
                raise BusinessRuleError(
                    "The reservation queue is full (reservations cannot exceed the number of copies)."
                )

            position = tx.query(
                "SELECT COALESCE(MAX(BookingState), 0) AS m FROM user_book WHERE BookId = ? AND BorrowState = 0",
                (book_id,),
            )[0]["m"] + 1
            today = _today()
            if record is None:
                tx.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (student_id, book_id, today, position),
                )
            else:
                tx.execute(
                    "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, BookingState = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today, position, student_id, book_id),
                )
            tx.execute(
                "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (book_id,),
            )
            return {"title": book["BookName"], "position": position}

        return self._run(
            "RESERVE", student_id, book_id, work,
            lambda r: (f"Reservation successful for '{r['title']}'. Your queue number is {r['position']}. "
                       "You will be notified when a copy is returned."),
        )

    def get_user_circulation(self, student_id):
        """Return the user's active loans, reservations and past records, grouped."""
        rows = db_manager.execute_query(
            "SELECT u.BookId, u.BorrowTime, u.ReturnTime, u.BorrowState, u.BookingState, b.BookName "
            "FROM user_book u JOIN book b ON u.BookId = b.BookId "
            "WHERE u.StudentId = ? ORDER BY u.BorrowTime DESC, u.BookId",
            (_clean(student_id),),
        )
        result = {"active": [], "reservations": [], "history": []}
        for row in rows:
            if _record_state(row) == 1:
                result["active"].append({
                    "BookId": row["BookId"],
                    "BookName": row["BookName"],
                    "BorrowTime": row["BorrowTime"],
                    "DueDate": _due_date(row["BorrowTime"]),
                    "Overdue": "Yes" if _is_overdue(row["BorrowTime"]) else "No",
                })
            elif _record_queue(row) > 0:
                result["reservations"].append({
                    "BookId": row["BookId"],
                    "BookName": row["BookName"],
                    "QueuePosition": _record_queue(row),
                    "BorrowTime": row["BorrowTime"],
                })
            else:
                result["history"].append({
                    "BookId": row["BookId"],
                    "BookName": row["BookName"],
                    "BorrowTime": row["BorrowTime"],
                    "ReturnTime": row["ReturnTime"] or "-",
                })
        return result

    def get_book_circulation(self, book_id):
        """Return book details with current loans and reservation queue, or None if not found."""
        book_rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (_clean(book_id),))
        if not book_rows:
            return None
        book = book_rows[0]
        loan_rows = db_manager.execute_query(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime",
            (book["BookId"],),
        )
        queue_rows = db_manager.execute_query(
            "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BorrowState = 0 "
            "AND BookingState > 0 ORDER BY BookingState",
            (book["BookId"],),
        )
        loans = [{
            "StudentId": r["StudentId"],
            "BorrowTime": r["BorrowTime"],
            "DueDate": _due_date(r["BorrowTime"]),
            "Overdue": "Yes" if _is_overdue(r["BorrowTime"]) else "No",
        } for r in loan_rows]
        queue = [{"QueuePosition": r["BookingState"], "StudentId": r["StudentId"]} for r in queue_rows]
        on_loan = len(loans)
        return {"book": book, "on_loan": on_loan, "loans": loans, "queue": queue}

    def list_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT u.StudentId, u.BookId, u.BorrowTime, b.BookName FROM user_book u "
            "JOIN book b ON u.BookId = b.BookId WHERE u.BorrowState = 1 ORDER BY u.BorrowTime, u.StudentId"
        )
        return [{
            "StudentId": r["StudentId"],
            "BookId": r["BookId"],
            "BookName": r["BookName"],
            "BorrowTime": r["BorrowTime"],
            "DueDate": _due_date(r["BorrowTime"]),
            "Overdue": "Yes" if _is_overdue(r["BorrowTime"]) else "No",
        } for r in rows]


borrow_service = BorrowService()
