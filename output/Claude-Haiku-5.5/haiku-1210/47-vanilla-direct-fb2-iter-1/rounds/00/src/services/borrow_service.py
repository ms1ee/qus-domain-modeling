"""Circulation service: borrowing, returning, reservation queue and loan records.

Inventory model: NumStorage and NumCanBorrow both represent copies currently
available for loan (they decrease on borrow and increase on return). NumBookinged
is the number of users waiting in the reservation queue. A returned copy is
assigned to the head of the queue first, so waiting users are served in order.
"""
import datetime as dt

from config.settings import BORROW_LIMIT_ADMIN, BORROW_LIMIT_USER, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.book_service import book_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MSG = "A database error occurred. Please try again later."


def _today():
    return dt.date.today()


def _parse_date(text):
    return dt.datetime.strptime(str(text)[:10], "%Y-%m-%d").date()


def due_date_for(borrow_time):
    return _parse_date(borrow_time) + dt.timedelta(days=LOAN_PERIOD_DAYS)


def _annotate_loans(rows):
    today = _today()
    result = []
    for row in rows:
        item = dict(row)
        due = due_date_for(row["BorrowTime"])
        item["DueDate"] = due.isoformat()
        item["Overdue"] = today > due
        result.append(item)
    return result


class BorrowService:
    """Business rules for borrowing, returning and reserving books."""

    # ----- identity and input checks -------------------------------------------------
    def _check_identity(self, student_id):
        current = auth_service.current_user
        if current is None:
            return False, "Authentication required. Please log in first."
        if current["StudentId"] != student_id and not current["IsAdmin"]:
            return False, "You can only manage your own circulation records."
        return True, ""

    def _precheck(self, student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        return self._check_identity(student_id)

    def _run_in_transaction(self, action, student_id, book_id):
        ok, msg = self._precheck(student_id, book_id)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                return action(conn, student_id, book_id)
        except DatabaseError as exc:
            log_error("CIRCULATION", str(exc))
            return False, DB_ERROR_MSG

    # ----- helpers used inside transactions ------------------------------------------
    @staticmethod
    def _existing(conn, sid, bid):
        rows = db_manager.fetch_with(
            conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
        return rows[0] if rows else None

    @staticmethod
    def _count_active(conn, sid):
        rows = db_manager.fetch_with(
            conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,))
        return rows[0]["c"]

    @staticmethod
    def _book(conn, bid):
        rows = db_manager.fetch_with(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    # ----- borrow --------------------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        return self._run_in_transaction(self._do_borrow, student_id, book_id)

    def _do_borrow(self, conn, sid, bid):
        users = db_manager.fetch_with(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
        if not users:
            return False, "The student ID is not registered."
        book = self._book(conn, bid)
        if book is None:
            return False, f"No book found with ID '{bid}'."
        title = book["BookName"]

        existing = self._existing(conn, sid, bid)
        if existing is not None and existing["BorrowState"] == 1:
            return False, f"You have already borrowed '{title}'. Duplicate borrowing is not allowed."
        if existing is not None and (existing["BookingState"] or 0) > 0:
            return False, (f"You are already in the reservation queue for '{title}' "
                           f"(queue position {existing['BookingState']}).")

        if book["NumStorage"] <= 0 or book["NumCanBorrow"] <= 0:
            return False, f"'{title}' is out of stock. Use 'Reserve a book' to join the waiting queue."
        if book["NumCanBorrow"] - book["NumBookinged"] <= 0:
            return False, "All available copies are reserved for queued users. Please reserve the book instead."

        limit = BORROW_LIMIT_ADMIN if users[0]["IsAdmin"] else BORROW_LIMIT_USER
        if self._count_active(conn, sid) >= limit:
            return False, f"Borrowing limit reached: at most {limit} books can be borrowed at a time."

        today = _today()
        if existing is not None:
            conn.execute(
                "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, BookingState = 0, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (today.isoformat(), sid, bid),
            )
        else:
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 1, 0)",
                (sid, bid, today.isoformat()),
            )
        conn.execute(
            "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        due = today + dt.timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("BORROW", sid, f"borrowed book {bid} ('{title}'), due {due}")
        return True, f"Borrowed '{title}' successfully. Borrow date: {today}, due date: {due}."

    # ----- return --------------------------------------------------------------------
    def return_book(self, student_id, book_id):
        return self._run_in_transaction(self._do_return, student_id, book_id)

    def _do_return(self, conn, sid, bid):
        loans = db_manager.fetch_with(
            conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (sid, bid))
        if not loans:
            return False, "No active loan of this book was found for this student ID."
        book = self._book(conn, bid)
        if book is None:
            return False, "Book record not found."
        title = book["BookName"]
        today = _today()
        overdue = today > due_date_for(loans[0]["BorrowTime"])

        conn.execute(
            "UPDATE user_book SET ReturnTime = ?, BorrowState = 0, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE StudentId = ? AND BookId = ?",
            (today.isoformat(), sid, bid),
        )

        notice = ""
        queue = db_manager.fetch_with(
            conn,
            "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState LIMIT 1",
            (bid,),
        )
        if queue and (book["NumBookinged"] or 0) > 0:
            next_sid = queue[0]["StudentId"]
            conn.execute(
                "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, ReturnTime = NULL, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (today.isoformat(), next_sid, bid),
            )
            conn.execute(
                "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ? AND BookingState > 1",
                (bid,),
            )
            conn.execute(
                "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )
            log_operation("NOTIFY", next_sid, f"reserved book {bid} ('{title}') is now yours; please collect it")
            notice = f" The copy was assigned to the next user in the queue ({next_sid}), who has been notified."
        else:
            conn.execute(
                "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )

        log_operation("RETURN", sid, f"returned book {bid} ('{title}')")
        late = " (returned overdue)" if overdue else ""
        return True, f"Returned '{title}' successfully on {today}.{late}{notice}"

    # ----- reservation ---------------------------------------------------------------
    def reserve_book(self, student_id, book_id):
        return self._run_in_transaction(self._do_reserve, student_id, book_id)

    def _do_reserve(self, conn, sid, bid):
        users = db_manager.fetch_with(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
        if not users:
            return False, "The student ID is not registered."
        book = self._book(conn, bid)
        if book is None:
            return False, f"No book found with ID '{bid}'."
        title = book["BookName"]

        existing = self._existing(conn, sid, bid)
        if existing is not None and existing["BorrowState"] == 1:
            return False, f"You are currently borrowing '{title}'."
        if existing is not None and (existing["BookingState"] or 0) > 0:
            return False, f"You are already in the reservation queue for '{title}' (position {existing['BookingState']})."

        if book["NumCanBorrow"] - book["NumBookinged"] > 0:
            return False, f"'{title}' is currently available. Please borrow it directly."

        loans = db_manager.fetch_with(
            conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,))
        total_copies = book["NumStorage"] + loans[0]["c"]
        if (book["NumBookinged"] or 0) >= total_copies:
            return False, "The reservation queue for this book is full."

        queue_number = (book["NumBookinged"] or 0) + 1
        if existing is not None:
            conn.execute(
                "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (queue_number, sid, bid),
            )
        else:
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 0, ?)",
                (sid, bid, _today().isoformat(), queue_number),
            )
        conn.execute(
            "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        log_operation("RESERVE", sid, f"reserved book {bid} ('{title}'), queue number {queue_number}")
        return True, (f"Reservation successful for '{title}'. Your queue number is {queue_number}. "
                      f"You will be notified when a copy is returned.")

    # ----- queries -------------------------------------------------------------------
    def get_user_records(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'history': [...]} for one user."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState, "
            "b.BookName, b.Auth FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, b.BookName",
            (student_id,),
        )
        result = {"borrowed": [], "reserved": [], "history": []}
        today = _today()
        for row in rows:
            if row["BorrowState"] == 1:
                due = due_date_for(row["BorrowTime"])
                item = dict(row)
                item["DueDate"] = due.isoformat()
                item["Overdue"] = today > due
                result["borrowed"].append(item)
            elif (row["BookingState"] or 0) > 0:
                result["reserved"].append(dict(row))
            elif row["ReturnTime"]:
                result["history"].append(dict(row))
        return result

    def get_book_status(self, book_id):
        """Return book details plus current loans and reservation queue, or None if not found."""
        book = book_service.get_book_by_id(book_id)
        if book is None:
            return None
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (book["BookId"],),
        )
        reservations = db_manager.execute_query(
            "SELECT ub.BookingState AS QueueNumber, ub.StudentId, u.Name FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId WHERE ub.BookId = ? AND ub.BookingState > 0 "
            "ORDER BY ub.BookingState",
            (book["BookId"],),
        )
        return {
            "book": book,
            "loans": _annotate_loans(loans),
            "reservations": reservations,
            "available": book["NumCanBorrow"],
            "on_loan": len(loans),
        }

    def get_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId"
        )
        return _annotate_loans(rows)

    def get_overdue_loans(self):
        return [loan for loan in self.get_active_loans() if loan["Overdue"]]

    def get_reservation_queue(self):
        return db_manager.execute_query(
            "SELECT ub.BookingState AS QueueNumber, ub.StudentId, u.Name, ub.BookId, b.BookName "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        )


borrow_service = BorrowService()
