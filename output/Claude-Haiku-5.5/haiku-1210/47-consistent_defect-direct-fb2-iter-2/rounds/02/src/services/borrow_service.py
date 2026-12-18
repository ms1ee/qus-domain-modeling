"""Circulation logic: borrowing, returning, reservation queues and history."""
from datetime import date, datetime, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS, MAX_COPIES_PER_USER_PER_BOOK
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation, log_system_event
from utils.validators import validator


def today_str():
    return date.today().isoformat()


def compute_due_date(borrow_time):
    """Return the due date (YYYY-MM-DD) for a loan starting at borrow_time, or None."""
    try:
        start = datetime.strptime(str(borrow_time)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    return (start + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_time, return_time=None):
    """True when the loan is (or was) past its due date."""
    due = compute_due_date(borrow_time)
    if due is None:
        return False
    return (return_time or today_str()) > due


def _query(sql, params=()):
    try:
        return db_manager.execute_query(sql, params)
    except DatabaseError:
        return []


def _text(value):
    return "" if value is None else str(value).strip()


class BorrowService:
    """Borrow, return and reserve operations. All state changes run in transactions."""

    # ----- borrowing --------------------------------------------------------------
    def _borrow_in_tx(self, tx, student_id, book_id):
        users = tx.query("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (student_id,))
        if not users:
            return False, ("Authentication failed: this student ID is not registered. "
                           "Please log in or register first.")
        limit = BORROW_LIMITS["admin" if users[0]["IsAdmin"] else "user"]

        books = tx.query(
            "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
            (book_id,),
        )
        if not books:
            return False, "Book ID not found."
        book = books[0]

        reservation = tx.query(
            "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
            (student_id, book_id),
        )
        position = reservation[0]["BookingState"] if reservation else 0

        # Duplicate borrowing check comes first so the user always gets the
        # "already borrowed" prompt when they hold the maximum number of copies.
        same_book = tx.query(
            "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
            (student_id, book_id),
        )[0]["n"]
        if same_book >= MAX_COPIES_PER_USER_PER_BOOK:
            return False, (f"Duplicate borrowing blocked: this book is already borrowed by the current user "
                           f"({same_book} copies, maximum {MAX_COPIES_PER_USER_PER_BOOK}). Return a copy first.")

        if position:
            if position > book["NumCanBorrow"]:
                return False, (f"No copy is free for you yet. "
                               f"You are number {position} in the reservation queue.")
        else:
            if book["NumStorage"] <= 0 or book["NumCanBorrow"] <= 0:
                return False, "Insufficient stock: this book is currently out of stock. You can reserve it instead."
            if book["NumCanBorrow"] - book["NumBookinged"] <= 0:
                return False, ("Insufficient stock: all available copies are held for users in the reservation "
                               "queue. Please reserve the book instead.")

        total = tx.query(
            "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)
        )[0]["n"]
        if total >= limit:
            return False, f"Borrowing limit reached: you may hold at most {limit} books at once."

        if position:
            tx.update(
                "DELETE FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                (student_id, book_id),
            )
            tx.update(
                "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ? AND BookingState > ?",
                (book_id, position),
            )
            tx.update(
                "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (book_id,),
            )

        tx.update(
            "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
            "VALUES (?, ?, ?, NULL, 1, 0)",
            (student_id, book_id, today_str()),
        )
        tx.update(
            "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (book_id,),
        )
        due = compute_due_date(today_str())
        return True, f"'{book['BookName']}' borrowed successfully. Due date: {due}."

    def borrow_book(self, student_id, book_id):
        student_id = _text(student_id)
        book_id = _text(book_id)
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as tx:
                success, message = self._borrow_in_tx(tx, student_id, book_id)
        except DatabaseError:
            return False, "Borrowing failed due to a database error. Please try again."
        if success:
            log_operation("borrow_book", student_id, f"book={book_id}")
        return success, message

    # ----- returning --------------------------------------------------------------
    def return_book(self, student_id, book_id):
        student_id = _text(student_id)
        book_id = _text(book_id)
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg

        queue_student = None
        title = book_id
        overdue_note = ""
        try:
            with db_manager.transaction() as tx:
                loans = tx.query(
                    "SELECT Id, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY BorrowTime, Id LIMIT 1",
                    (student_id, book_id),
                )
                if not loans:
                    return False, "No active loan of this book was found for this student ID."
                loan = loans[0]
                returned_on = today_str()
                if is_overdue(loan["BorrowTime"], returned_on):
                    overdue_note = f" Note: returned late (due {compute_due_date(loan['BorrowTime'])})."
                tx.update(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE Id = ?",
                    (returned_on, loan["Id"]),
                )
                tx.update(
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                rows = tx.query("SELECT BookName FROM book WHERE BookId = ?", (book_id,))
                if rows:
                    title = rows[0]["BookName"]
                nxt = tx.query(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (book_id,),
                )
                if nxt:
                    queue_student = nxt[0]["StudentId"]
        except DatabaseError:
            return False, "Return failed due to a database error. Please try again."

        message = f"'{title}' returned successfully on {today_str()}.{overdue_note}"
        if queue_student:
            message += f" The next reservation holder ({queue_student}) has been notified that the book is available."
            log_system_event("reservation_notify", f"book={book_id} student={queue_student}")
        log_operation("return_book", student_id, f"book={book_id}")
        return True, message

    # ----- reservations -----------------------------------------------------------
    def reserve_book(self, student_id, book_id):
        student_id = _text(student_id)
        book_id = _text(book_id)
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        position = None
        try:
            with db_manager.transaction() as tx:
                if not tx.query("SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)):
                    return False, "Authentication failed: this student ID is not registered. Please register first."
                books = tx.query(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (book_id,),
                )
                if not books:
                    return False, "Book ID not found."
                book = books[0]
                existing = tx.query(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (student_id, book_id),
                )
                if existing:
                    return False, (f"You are already in the reservation queue for this book "
                                   f"(number {existing[0]['BookingState']}).")
                free = book["NumCanBorrow"] - book["NumBookinged"]
                if free > 0:
                    return False, "Copies of this book are available now. Please borrow it directly."
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, "The reservation queue for this book is full."
                position = book["NumBookinged"] + 1
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (student_id, book_id, today_str(), position),
                )
                tx.update(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
        except DatabaseError:
            return False, "Reservation failed due to a database error. Please try again."
        log_operation("reserve_book", student_id, f"book={book_id} queue={position}")
        return True, f"Reservation confirmed for '{book['BookName']}'. Your queue number is {position}."

    # ----- queries ----------------------------------------------------------------
    def get_user_history(self, student_id):
        """Return {'borrowed': [...], 'returned': [...], 'reservations': [...]}."""
        result = {"borrowed": [], "returned": [], "reservations": []}
        rows = _query(
            "SELECT ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.Id DESC",
            (_text(student_id),),
        )
        for row in rows:
            base = {"BookId": row["BookId"], "BookName": row["BookName"], "BorrowTime": row["BorrowTime"]}
            if row["BookingState"] > 0:
                result["reservations"].append({
                    **base, "QueueNo": row["BookingState"], "ReservedOn": row["BorrowTime"],
                })
            elif row["BorrowState"]:
                result["borrowed"].append({
                    **base,
                    "DueDate": compute_due_date(row["BorrowTime"]),
                    "Status": "OVERDUE" if is_overdue(row["BorrowTime"]) else "On time",
                })
            else:
                result["returned"].append({
                    **base,
                    "ReturnTime": row["ReturnTime"],
                    "DueDate": compute_due_date(row["BorrowTime"]),
                    "Status": "Returned late" if is_overdue(row["BorrowTime"], row["ReturnTime"]) else "Returned",
                })
        return result

    def get_active_loans(self):
        rows = _query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.Id"
        )
        for row in rows:
            row["DueDate"] = compute_due_date(row["BorrowTime"])
            row["Status"] = "OVERDUE" if is_overdue(row["BorrowTime"]) else "On time"
        return rows

    def get_overdue_loans(self):
        return [row for row in self.get_active_loans() if row["Status"] == "OVERDUE"]

    def get_reservation_queue(self):
        return _query(
            "SELECT ub.BookId, b.BookName, ub.BookingState AS QueueNo, ub.StudentId, u.Name, "
            "ub.BorrowTime AS ReservedOn FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        )

    def count_active_loans(self):
        rows = _query("SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 1")
        return rows[0]["n"] if rows else 0

    def count_active_reservations(self):
        rows = _query("SELECT COUNT(*) AS n FROM user_book WHERE BookingState > 0")
        return rows[0]["n"] if rows else 0


borrow_service = BorrowService()
