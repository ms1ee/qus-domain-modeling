"""Circulation service: borrowing, returning, reservation queues and loan queries."""
from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_error, log_operation
from utils.timeutil import add_days, due_date_for, is_overdue, today_str
from utils.validators import clean_text, validator

DB_FAILURE_MESSAGE = "A database error occurred. Please try again later."


def _get_user(conn, student_id):
    row = conn.execute("SELECT StudentId, Name, IsAdmin FROM user WHERE StudentId = ?", (student_id,)).fetchone()
    return dict(row) if row else None


def _get_book(conn, book_id):
    row = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
    return dict(row) if row else None


def _get_record(conn, student_id, book_id):
    row = conn.execute(
        "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
    ).fetchone()
    return dict(row) if row else None


def _loan_count(conn, book_id):
    return conn.execute(
        "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (book_id,)
    ).fetchone()["c"]


class BorrowService:
    @staticmethod
    def borrow_limit_for(is_admin):
        return BORROW_LIMITS["admin"] if is_admin else BORROW_LIMITS["user"]

    def _check_identity(self, student_id):
        """Return (True, '') if the logged-in account may act for student_id, else (False, message)."""
        current = auth_service.current_user
        if current is None:
            return False, "Identity check failed: please log in before borrowing books."
        if current["StudentId"] != student_id and current["IsAdmin"] != 1:
            return False, "Identity check failed: you can only borrow books for your own account."
        return True, ""

    def borrow_book(self, student_id, book_id):
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        ok, error = self._check_identity(student_id)
        if not ok:
            return False, error

        try:
            with db_manager.transaction() as conn:
                # Identity verification (account must exist)
                user = _get_user(conn, student_id)
                if user is None:
                    return False, f"Identity check failed: student ID {student_id} is not registered."
                book = _get_book(conn, book_id)
                if book is None:
                    return False, f"Book ID {book_id} does not exist."
                title = book["BookName"]

                # Duplicate borrowing check
                record = _get_record(conn, student_id, book_id)
                if record is not None and record["BorrowState"] == 1:
                    return False, (
                        f"Duplicate borrow: you already have '{title}' on loan. "
                        "Return it before borrowing it again."
                    )
                queue_position = record["BookingState"] if record else 0

                # Borrowing limit check
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)
                ).fetchone()["c"]
                limit = self.borrow_limit_for(user["IsAdmin"] == 1)
                if active >= limit:
                    return False, f"Borrowing limit reached: at most {limit} books can be on loan for your account type."

                # Inventory check
                if book["NumCanBorrow"] <= 0 or book["NumStorage"] <= 0:
                    return False, f"Insufficient stock: '{title}' has no available copies. You may reserve it instead."

                # Reservation priority
                if queue_position > 0:
                    earliest = conn.execute(
                        "SELECT MIN(BookingState) AS m FROM user_book WHERE BookId = ? AND BookingState > 0",
                        (book_id,),
                    ).fetchone()["m"]
                    if earliest != queue_position:
                        return False, (
                            f"Your reservation is queue #{queue_position}. "
                            f"Earlier reservations for '{title}' must be served first."
                        )
                elif book["NumCanBorrow"] <= book["NumBookinged"]:
                    return False, (
                        f"All available copies of '{title}' are reserved for queued users. "
                        "Please reserve it instead."
                    )

                today = today_str()
                due = add_days(today, LOAN_PERIOD_DAYS)
                if record is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, student_id, book_id),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (student_id, book_id, today),
                    )
                reserved_delta = 0
                if queue_position > 0:
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE BookId = ? AND BookingState > ?",
                        (book_id, queue_position),
                    )
                    reserved_delta = 1
                # Stock decreases by 1 on borrow (stock and available copies move together).
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "NumBookinged = NumBookinged - ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (reserved_delta, book_id),
                )
                remaining = book["NumStorage"] - 1
        except DB_ERRORS as exc:
            log_error("borrow_book", f"{student_id} {book_id}: {exc}")
            return False, DB_FAILURE_MESSAGE

        log_operation("borrow", student_id, f"book={book_id} due={due}")
        return True, (
            f"Borrow successful! '{title}' (ID: {book_id}) was borrowed on {today}. "
            f"Due date: {due}. Remaining stock: {remaining}."
        )

    def return_book(self, student_id, book_id):
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error

        try:
            with db_manager.transaction() as conn:
                record = _get_record(conn, student_id, book_id)
                if record is None or record["BorrowState"] != 1:
                    return False, "Return failed: you do not currently have this book on loan."
                book = _get_book(conn, book_id)
                if book is None:
                    return False, f"Book ID {book_id} does not exist."
                today = today_str()
                overdue = is_overdue(record["BorrowTime"], today)
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today, student_id, book_id),
                )
                # Stock increases by 1 on return.
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                next_row = conn.execute(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (book_id,),
                ).fetchone()
                next_student = next_row["StudentId"] if next_row else None
                title = book["BookName"]
                new_stock = book["NumStorage"] + 1
        except DB_ERRORS as exc:
            log_error("return_book", f"{student_id} {book_id}: {exc}")
            return False, DB_FAILURE_MESSAGE

        message = f"Return successful! '{title}' (ID: {book_id}) was returned on {today}. Stock is now {new_stock}."
        if overdue:
            message += " Note: the book was returned after its due date."
        if next_student:
            message += f" Notification: the next reader in the queue ({next_student}) can now borrow this book."
        log_operation("return", student_id, f"book={book_id} overdue={overdue} next={next_student}")
        return True, message

    def reserve_book(self, student_id, book_id):
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error

        try:
            with db_manager.transaction() as conn:
                user = _get_user(conn, student_id)
                if user is None:
                    return False, f"Identity check failed: student ID {student_id} is not registered."
                book = _get_book(conn, book_id)
                if book is None:
                    return False, f"Book ID {book_id} does not exist."
                title = book["BookName"]
                record = _get_record(conn, student_id, book_id)
                if record is not None and record["BorrowState"] == 1:
                    return False, f"You currently have '{title}' on loan; no reservation is needed."
                if record is not None and record["BookingState"] > 0:
                    return False, (
                        f"You are already in the reservation queue for '{title}' "
                        f"(queue number {record['BookingState']})."
                    )
                if book["NumCanBorrow"] > 0:
                    return False, f"'{title}' is currently available. Please borrow it directly."
                total_copies = book["NumStorage"] + _loan_count(conn, book_id)
                if total_copies == 0:
                    return False, f"'{title}' has no copies in the library and cannot be reserved."
                if book["NumBookinged"] >= total_copies:
                    return False, f"The reservation queue for '{title}' is full."

                position = book["NumBookinged"] + 1
                if record is not None:
                    conn.execute(
                        "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (position, student_id, book_id),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (student_id, book_id, today_str(), position),
                    )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
        except DB_ERRORS as exc:
            log_error("reserve_book", f"{student_id} {book_id}: {exc}")
            return False, DB_FAILURE_MESSAGE

        log_operation("reserve", student_id, f"book={book_id} queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        try:
            with db_manager.transaction() as conn:
                record = _get_record(conn, student_id, book_id)
                if record is None or record["BookingState"] <= 0:
                    return False, "You do not have an active reservation for this book."
                position = record["BookingState"]
                conn.execute(
                    "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (student_id, book_id),
                )
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND BookingState > ?",
                    (book_id, position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
        except DB_ERRORS as exc:
            log_error("cancel_reservation", f"{student_id} {book_id}: {exc}")
            return False, DB_FAILURE_MESSAGE

        log_operation("cancel_reservation", student_id, f"book={book_id} queue={position}")
        return True, "Your reservation has been cancelled."

    def get_user_circulation(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'history': [...]} for one user."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
                "ub.BookingState, b.BookName, b.Auth FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
                "ORDER BY ub.BorrowTime DESC, ub.BookId",
                (clean_text(student_id),),
            )
        except DB_ERRORS:
            return {"borrowed": [], "reserved": [], "history": []}

        result = {"borrowed": [], "reserved": [], "history": []}
        for row in rows:
            if row["BorrowState"] == 1:
                row["DueDate"] = due_date_for(row["BorrowTime"])
                row["Overdue"] = is_overdue(row["BorrowTime"])
                row["Status"] = "OVERDUE" if row["Overdue"] else "On loan"
                result["borrowed"].append(row)
            elif row["BookingState"] and row["BookingState"] > 0:
                row["Status"] = f"Queue #{row['BookingState']}"
                result["reserved"].append(row)
            else:
                row["Status"] = "Returned"
                result["history"].append(row)
        return result

    def get_all_loans(self):
        """All active loans with borrower and book details, including due dates."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 "
                "ORDER BY ub.BorrowTime, ub.BookId"
            )
        except DB_ERRORS:
            return []
        for row in rows:
            row["DueDate"] = due_date_for(row["BorrowTime"])
            row["Status"] = "OVERDUE" if is_overdue(row["BorrowTime"]) else "On loan"
        return rows

    def get_all_reservations(self):
        """All reservation queue entries ordered by book and queue position."""
        try:
            return db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BookingState AS QueuePosition, ub.StudentId, u.Name "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.BookingState > 0 "
                "ORDER BY ub.BookId, ub.BookingState"
            )
        except DB_ERRORS:
            return []

    def get_book_circulation(self, book_id):
        """Return {'book', 'borrowers', 'queue'} for one book, or None if it does not exist."""
        book_id = clean_text(book_id)
        try:
            books = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (book_id,))
            if not books:
                return None
            borrowers = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (book_id,),
            )
            for row in borrowers:
                row["DueDate"] = due_date_for(row["BorrowTime"])
                row["Status"] = "OVERDUE" if is_overdue(row["BorrowTime"]) else "On loan"
            queue = db_manager.execute_query(
                "SELECT ub.BookingState AS QueuePosition, ub.StudentId, u.Name FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (book_id,),
            )
            return {"book": books[0], "borrowers": borrowers, "queue": queue}
        except DB_ERRORS as exc:
            log_error("get_book_circulation", f"{book_id}: {exc}")
            return None

    def get_loan_count(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")[0]["c"]
        except DB_ERRORS:
            return 0

    def get_reservation_count(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0")[0]["c"]
        except DB_ERRORS:
            return 0


borrow_service = BorrowService()
