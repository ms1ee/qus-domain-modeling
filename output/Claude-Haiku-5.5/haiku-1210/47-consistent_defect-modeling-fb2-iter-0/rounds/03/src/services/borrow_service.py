"""Circulation service: borrowing, returning, reserving and loan queries."""
import datetime

from config.settings import BUSINESS_RULES
from services.book_service import adjust_inventory, book_service
from services.errors import BusinessError
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def _today():
    return datetime.date.today().isoformat()


def calculate_due_date(borrow_time):
    """Return the due date (ISO string) for a loan starting on borrow_time."""
    start = datetime.date.fromisoformat(str(borrow_time))
    return (start + datetime.timedelta(days=BUSINESS_RULES["loan_period_days"])).isoformat()


def _decorate_loan(item):
    due = calculate_due_date(item["BorrowTime"])
    item["due_date"] = due
    item["status"] = "Overdue" if _today() > due else "Borrowed"
    return item


class BorrowService:
    """Implements borrowing, returning and reservation business rules."""

    @staticmethod
    def _prepare(student_id, book_id):
        valid, message = validator.validate_student_id(student_id)
        if not valid:
            return None, None, message
        valid, message = validator.validate_book_id(book_id)
        if not valid:
            return None, None, message
        return student_id.strip(), book_id.strip(), ""

    @staticmethod
    def _renumber_queue(conn, book_id):
        rows = conn.execute(
            "SELECT LoanId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
            "AND BookingState > 0 ORDER BY BookingState, LoanId",
            (book_id,),
        ).fetchall()
        for position, row in enumerate(rows, start=1):
            conn.execute("UPDATE user_book SET BookingState = ? WHERE LoanId = ?",
                         (position, row["LoanId"]))

    def _allocate_to_next_reservation(self, conn, book_id):
        """Convert the head of the reservation queue into a loan using the returned copy."""
        head = conn.execute(
            "SELECT LoanId, StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
            "AND BookingState > 0 ORDER BY BookingState, LoanId LIMIT 1",
            (book_id,),
        ).fetchone()
        if head is None:
            return ""
        today = _today()
        conn.execute(
            "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
            "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE LoanId = ?",
            (today, head["LoanId"]),
        )
        adjust_inventory(conn, book_id, stock_delta=-1, available_delta=-1, booking_delta=-1)
        self._renumber_queue(conn, book_id)
        due = calculate_due_date(today)
        log_operation("reservation_fulfilled", head["StudentId"], f"book_id={book_id} allocated")
        return f"The returned copy was allocated to reserved student {head['StudentId']} (due {due})."

    def borrow_book(self, student_id, book_id):
        sid, bid, error = self._prepare(student_id, book_id)
        if error:
            return False, error
        user = user_service.get_user_by_id(sid)
        if user is None:
            return False, (
                f"Authentication required: student ID '{sid}' is not registered. "
                "Please register and log in before borrowing."
            )
        book = book_service.get_book_by_id(bid)
        if book is None:
            return False, f"Book with ID '{bid}' was not found."

        limit = (BUSINESS_RULES["max_borrow_admin"] if user.is_administrator
                 else BUSINESS_RULES["max_borrow_regular"])
        max_copies = BUSINESS_RULES["max_copies_per_user"]
        borrow_date = _today()
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT NumCanBorrow FROM book WHERE BookId = ?",
                                   (bid,)).fetchone()
                if row is None:
                    raise BusinessError("Book not found.")
                copies = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1", (sid, bid)).fetchone()["c"]
                out_of_stock = row["NumCanBorrow"] <= 0
                if copies >= max_copies or (copies > 0 and out_of_stock):
                    raise BusinessError(
                        f"Book already borrowed by the current user: you have already borrowed "
                        f"'{book.book_name}' ({copies} copies; the maximum is {max_copies} "
                        "copies per user)."
                    )
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,)).fetchone()["c"]
                if active >= limit:
                    raise BusinessError(f"Borrowing limit reached: you may hold at most {limit} books.")
                if out_of_stock:
                    raise BusinessError(
                        f"Insufficient stock: '{book.book_name}' is out of stock. "
                        "You can reserve it instead."
                    )
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                    "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, borrow_date),
                )
                stock, _, _ = adjust_inventory(conn, bid, stock_delta=-1, available_delta=-1)
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("borrow_book", str(exc))
            return False, "Borrowing failed due to a database error. Please try again."

        due = calculate_due_date(borrow_date)
        log_operation("book_borrow", sid, f"book_id={bid} due={due}")
        return True, (
            f"Borrowing successful! '{book.book_name}' (ID: {bid}) borrowed by {sid}. "
            f"Borrow date: {borrow_date}, due date: {due}. Remaining stock: {stock}."
        )

    def return_book(self, student_id, book_id):
        sid, bid, error = self._prepare(student_id, book_id)
        if error:
            return False, error
        book = book_service.get_book_by_id(bid)
        if book is None:
            return False, f"Book with ID '{bid}' was not found."
        today = _today()
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT LoanId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY BorrowTime, LoanId LIMIT 1",
                    (sid, bid)).fetchone()
                if loan is None:
                    raise BusinessError("No active loan of this book was found for the student ID entered.")
                borrow_time = loan["BorrowTime"]
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE LoanId = ?",
                    (today, loan["LoanId"]),
                )
                _, available, _ = adjust_inventory(conn, bid, stock_delta=1, available_delta=1)
                reservation_note = self._allocate_to_next_reservation(conn, bid)
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("return_book", str(exc))
            return False, "Return failed due to a database error. Please try again."

        message = (f"Return successful! '{book.book_name}' (ID: {bid}) returned on {today}. "
                   f"Available copies now: {available}.")
        if calculate_due_date(borrow_time) < today:
            message += " Note: this book was returned after its due date."
        if reservation_note:
            message += " " + reservation_note
        log_operation("book_return", sid, f"book_id={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid, bid, error = self._prepare(student_id, book_id)
        if error:
            return False, error
        if user_service.get_user_by_id(sid) is None:
            return False, (
                f"Authentication required: student ID '{sid}' is not registered. "
                "Please register and log in before reserving."
            )
        book = book_service.get_book_by_id(bid)
        if book is None:
            return False, f"Book with ID '{bid}' was not found."
        queue_limit = BUSINESS_RULES["reservation_queue_limit"]
        today = _today()
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    raise BusinessError("Book not found.")
                if row["NumCanBorrow"] > 0:
                    raise BusinessError(
                        "This book is currently available. Please borrow it directly instead of reserving."
                    )
                existing = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0", (sid, bid)).fetchone()["c"]
                if existing:
                    raise BusinessError("You already have a reservation for this book.")
                if row["NumBookinged"] >= queue_limit:
                    raise BusinessError(f"The reservation queue for this book is full ({queue_limit}).")
                position = row["NumBookinged"] + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                    "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, position),
                )
                adjust_inventory(conn, bid, booking_delta=1)
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("reserve_book", str(exc))
            return False, "Reservation failed due to a database error. Please try again."
        log_operation("book_reserve", sid, f"book_id={bid} queue={position}")
        return True, (f"Reservation successful! You are number {position} in the queue "
                      f"for '{book.book_name}' (ID: {bid}).")

    def cancel_reservation(self, student_id, book_id):
        sid, bid, error = self._prepare(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT LoanId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0 LIMIT 1", (sid, bid)).fetchone()
                if row is None:
                    raise BusinessError("You have no reservation for this book.")
                conn.execute("DELETE FROM user_book WHERE LoanId = ?", (row["LoanId"],))
                adjust_inventory(conn, bid, booking_delta=-1)
                self._renumber_queue(conn, bid)
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("cancel_reservation", str(exc))
            return False, "Cancellation failed due to a database error."
        log_operation("reservation_cancel", sid, f"book_id={bid}")
        return True, "Your reservation has been cancelled."

    def get_user_history(self, student_id):
        """Return {'current': [...], 'reservations': [...], 'past': [...]} for a student."""
        empty = {"current": [], "reservations": [], "past": []}
        sid = (student_id or "").strip()
        if not sid:
            return empty
        try:
            rows = db_manager.execute_query(
                "SELECT ub.LoanId, ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime, "
                "ub.ReturnTime, ub.BorrowState, ub.BookingState FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
                "ORDER BY ub.BorrowTime DESC, ub.LoanId DESC", (sid,))
        except DatabaseError as exc:
            log_error("get_user_history", str(exc))
            return empty
        result = empty
        for row in rows:
            item = dict(row)
            if int(row["BorrowState"] or 0) == 1:
                result["current"].append(_decorate_loan(item))
            elif row["ReturnTime"] is None and int(row["BookingState"] or 0) > 0:
                item["status"] = f"Reserved (queue {row['BookingState']})"
                result["reservations"].append(item)
            elif row["ReturnTime"] is not None:
                item["status"] = "Returned"
                result["past"].append(item)
        return result

    def get_active_loans(self):
        try:
            rows = db_manager.execute_query(
                "SELECT ub.LoanId, ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 "
                "ORDER BY ub.BorrowTime, ub.LoanId")
        except DatabaseError as exc:
            log_error("get_active_loans", str(exc))
            return []
        return [_decorate_loan(dict(row)) for row in rows]

    def get_overdue_loans(self):
        return [loan for loan in self.get_active_loans() if loan["status"] == "Overdue"]

    def get_book_status(self, book_id):
        """Return book details with its active loans, reservations and total borrowings."""
        bid = (book_id or "").strip()
        book = book_service.get_book_by_id(bid)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT ub.LoanId, ub.StudentId, u.Name, ub.BookId, ub.BorrowTime "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (bid,))
            reservations = db_manager.execute_query(
                "SELECT ub.LoanId, ub.StudentId, u.Name, ub.BookId, ub.BorrowTime, "
                "ub.BookingState FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 "
                "ORDER BY ub.BookingState", (bid,))
            total = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? "
                "AND (BorrowState = 1 OR ReturnTime IS NOT NULL)", (bid,))[0]["c"]
        except DatabaseError as exc:
            log_error("get_book_status", str(exc))
            return None
        return {
            "book": book,
            "active_loans": [_decorate_loan(dict(row)) for row in loans],
            "reservations": [{**dict(row), "status": f"Reserved (queue {row['BookingState']})"}
                             for row in reservations],
            "total_borrowings": total,
        }


borrow_service = BorrowService()
