"""Circulation service: borrowing, returning, reserving and the reservation queue."""

from datetime import date, datetime, timedelta

from config.settings import MAX_BORROW_LIMIT, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import db_manager, run_business_transaction, BusinessError
from utils.logger import log_operation, log_system_event
from utils.validators import validator, first_error, clean_text


def today_str():
    return date.today().isoformat()


def due_date_for(borrow_time):
    start = datetime.strptime(borrow_time, "%Y-%m-%d").date()
    return (start + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_time, return_time=None):
    start = datetime.strptime(borrow_time, "%Y-%m-%d").date()
    end = datetime.strptime(return_time, "%Y-%m-%d").date() if return_time else date.today()
    return (end - start).days > LOAN_PERIOD_DAYS


def fetch_one(conn, sql, params=()):
    row = conn.execute(sql, params).fetchone()
    return dict(row) if row else None


def drop_reservation(conn, student_id, book_id):
    """Remove a user's reservation, renumber the queue and update the reserved count.
    Must be called inside a transaction. Returns True if a reservation was removed."""
    row = fetch_one(
        conn,
        "SELECT id, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
        "AND BorrowState = 0 AND BookingState > 0",
        (student_id, book_id),
    )
    if row is None:
        return False
    position = row["BookingState"]
    conn.execute("DELETE FROM user_book WHERE id = ?", (row["id"],))
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
        (book_id, position),
    )
    conn.execute(
        "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND NumBookinged > 0",
        (book_id,),
    )
    return True


def _require_user(conn, student_id):
    user = fetch_one(conn, 'SELECT StudentId, Name FROM "user" WHERE StudentId = ?', (student_id,))
    if user is None:
        raise BusinessError(f"Student ID {student_id} does not exist.")
    return user


def _require_book(conn, book_id):
    book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
    if book is None:
        raise BusinessError(f"Book ID {book_id} does not exist.")
    return book


def _borrow_in_tx(conn, student_id, book_id):
    _require_user(conn, student_id)
    book = _require_book(conn, book_id)
    title = book["BookName"]

    if fetch_one(conn, "SELECT id FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                 (student_id, book_id)):
        raise BusinessError("You already have this book on loan. Return it before borrowing it again.")

    active = fetch_one(conn, "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                       (student_id,))["n"]
    if active >= MAX_BORROW_LIMIT:
        raise BusinessError(f"Borrow limit reached: borrowing limit of {MAX_BORROW_LIMIT} books reached "
                            f"(limit exceeded). Return a book before borrowing another.")

    own_reservation = fetch_one(
        conn,
        "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
        "AND BorrowState = 0 AND BookingState > 0",
        (student_id, book_id),
    )
    available = book["NumCanBorrow"]
    if available <= 0:
        raise BusinessError(f"Insufficient stock: no copies of '{title}' are available. "
                            "You can reserve it to join the queue.")
    if own_reservation is None and available <= book["NumBookinged"]:
        raise BusinessError(f"All available copies of '{title}' are reserved for users in the queue. "
                            "You can reserve it to join the queue.")

    if own_reservation is not None:
        drop_reservation(conn, student_id, book_id)

    cursor = conn.execute(
        "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND NumCanBorrow > 0",
        (book_id,),
    )
    if cursor.rowcount != 1:
        raise BusinessError(f"Insufficient stock: no copies of '{title}' are available.")

    borrow_date = today_str()
    conn.execute(
        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
        "VALUES (?, ?, ?, NULL, 1, 0)",
        (student_id, book_id, borrow_date),
    )
    return (f"Borrow successful: '{title}' (ID {book_id}). Borrow date: {borrow_date}, "
            f"due date: {due_date_for(borrow_date)}. Available copies now: {available - 1}.")


def _return_in_tx(conn, student_id, book_id):
    _require_user(conn, student_id)
    book = _require_book(conn, book_id)
    loan = fetch_one(
        conn,
        "SELECT id, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
        "ORDER BY id LIMIT 1",
        (student_id, book_id),
    )
    if loan is None:
        raise BusinessError("No active loan of this book was found for your account.")

    return_date = today_str()
    conn.execute(
        "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP WHERE id = ?",
        (return_date, loan["id"]),
    )
    conn.execute(
        "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND NumCanBorrow < NumStorage",
        (book_id,),
    )
    message = f"Return successful: '{book['BookName']}'. Return date: {return_date}."
    if is_overdue(loan["BorrowTime"], return_date):
        days_late = (date.fromisoformat(return_date)
                     - datetime.strptime(loan["BorrowTime"], "%Y-%m-%d").date()).days - LOAN_PERIOD_DAYS
        message += f" The book was returned {days_late} day(s) overdue."

    nxt = fetch_one(
        conn,
        "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
        "ORDER BY BookingState, id LIMIT 1",
        (book_id,),
    )
    if nxt is not None:
        message += f" Reservation queue: student {nxt['StudentId']} is next in line for this book."
        log_system_event("RESERVATION_NOTICE",
                         f"book={book_id} next_student={nxt['StudentId']} (notified)")
    return message


def _reserve_in_tx(conn, student_id, book_id):
    _require_user(conn, student_id)
    book = _require_book(conn, book_id)
    title = book["BookName"]

    if book["NumCanBorrow"] > book["NumBookinged"]:
        raise BusinessError(f"Copies of '{title}' are currently available. Please borrow it directly "
                            "instead of reserving.")
    if fetch_one(conn, "SELECT id FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                 (student_id, book_id)):
        raise BusinessError("You already have this book on loan.")
    existing = fetch_one(
        conn,
        "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
        "AND BorrowState = 0 AND BookingState > 0",
        (student_id, book_id),
    )
    if existing is not None:
        raise BusinessError(f"You are already in the reservation queue at position {existing['BookingState']}.")
    if book["NumBookinged"] >= book["NumStorage"]:
        raise BusinessError("The reservation queue is full (reservations cannot exceed the stock quantity).")

    position = book["NumBookinged"] + 1
    conn.execute(
        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
        "VALUES (?, ?, ?, NULL, 0, ?)",
        (student_id, book_id, today_str(), position),
    )
    conn.execute(
        "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (book_id,),
    )
    return f"Reservation successful for '{title}'. Your queue number is {position}."


def _cancel_in_tx(conn, student_id, book_id):
    _require_user(conn, student_id)
    book = _require_book(conn, book_id)
    if not drop_reservation(conn, student_id, book_id):
        raise BusinessError("You have no reservation for this book.")
    return f"Reservation for '{book['BookName']}' has been cancelled."


def _check_authenticated(student_id):
    """Return an error message if no user is logged in as student_id, else None."""
    current = auth_service.current_user
    if current is None:
        return "Authentication required: please log in before using this function."
    if current.get("StudentId") != student_id:
        return "Authentication failed: you can only perform circulation operations for your own account."
    return None


class BorrowService:
    def borrow_book(self, student_id, book_id):
        """Borrow a book for the logged-in user. Returns (success, message)."""
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        err = first_error([validator.validate_student_id(student_id), validator.validate_book_id(book_id)])
        if err:
            return False, err
        err = _check_authenticated(student_id)
        if err:
            return False, err
        ok, msg = run_business_transaction(lambda conn: _borrow_in_tx(conn, student_id, book_id))
        if ok:
            log_operation("BORROW", student_id, f"book={book_id}")
        return ok, msg

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (success, message)."""
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        err = first_error([validator.validate_student_id(student_id), validator.validate_book_id(book_id)])
        if err:
            return False, err
        ok, msg = run_business_transaction(lambda conn: _return_in_tx(conn, student_id, book_id))
        if ok:
            log_operation("RETURN", student_id, f"book={book_id}")
        return ok, msg

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        err = first_error([validator.validate_student_id(student_id), validator.validate_book_id(book_id)])
        if err:
            return False, err
        ok, msg = run_business_transaction(lambda conn: _reserve_in_tx(conn, student_id, book_id))
        if ok:
            log_operation("RESERVE", student_id, f"book={book_id}")
        return ok, msg

    def cancel_reservation(self, student_id, book_id):
        """Cancel a reservation. Returns (success, message)."""
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        err = first_error([validator.validate_student_id(student_id), validator.validate_book_id(book_id)])
        if err:
            return False, err
        ok, msg = run_business_transaction(lambda conn: _cancel_in_tx(conn, student_id, book_id))
        if ok:
            log_operation("CANCEL_RESERVATION", student_id, f"book={book_id}")
        return ok, msg

    def get_user_circulation(self, student_id):
        """Return {'current': [...], 'reservations': [...], 'history': [...]} for a user."""
        rows = db_manager.execute_query(
            "SELECT ub.id, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
            "ub.BorrowState, ub.BookingState FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? ORDER BY ub.id DESC",
            (clean_text(student_id),),
        )
        result = {"current": [], "reservations": [], "history": []}
        for row in rows:
            if row["BorrowState"] == 1:
                row["DueDate"] = due_date_for(row["BorrowTime"])
                row["Overdue"] = is_overdue(row["BorrowTime"])
                result["current"].append(row)
            elif row["BookingState"] > 0:
                result["reservations"].append(row)
            else:
                result["history"].append(row)
        return result

    def get_active_loans(self):
        """All active loans across the library (for administrators)."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            'JOIN "user" u ON u.StudentId = ub.StudentId '
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.id"
        )
        for row in rows:
            row["DueDate"] = due_date_for(row["BorrowTime"])
            row["Overdue"] = is_overdue(row["BorrowTime"])
        return rows

    def get_reservation_queue(self):
        """All reservations ordered by book and queue position (for administrators)."""
        return db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, ub.BookingState AS QueueNumber, ub.StudentId, u.Name, "
            'ub.BorrowTime AS RequestDate FROM user_book ub JOIN book b ON b.BookId = ub.BookId '
            'JOIN "user" u ON u.StudentId = ub.StudentId '
            "WHERE ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        )

    def get_book_status(self, book_id):
        """Detailed book information and circulation status, or None if the book does not exist."""
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (clean_text(book_id),))
        if not rows:
            return None
        book = rows[0]
        borrowers = db_manager.execute_query(
            'SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub '
            'JOIN "user" u ON u.StudentId = ub.StudentId '
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (book["BookId"],),
        )
        for row in borrowers:
            row["DueDate"] = due_date_for(row["BorrowTime"])
        return {
            "book": book,
            "on_loan": book["NumStorage"] - book["NumCanBorrow"],
            "available": book["NumCanBorrow"],
            "reserved": book["NumBookinged"],
            "borrowers": borrowers,
        }


borrow_service = BorrowService()
