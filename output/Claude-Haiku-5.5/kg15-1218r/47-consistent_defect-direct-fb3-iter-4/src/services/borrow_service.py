"""Circulation services: borrowing, returning, reservations and circulation records."""
from datetime import date, timedelta

from config.settings import (
    ADMIN_BORROW_LIMIT,
    LOAN_PERIOD_DAYS,
    MAX_RESERVATION_QUEUE,
    REGULAR_BORROW_LIMIT,
    SAME_BOOK_BORROW_LIMIT,
)
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator


class BusinessRuleError(Exception):
    """A business rule was violated; the message is shown to the user."""


def _actor():
    return auth_service.current_student_id() or "guest"


def _today():
    return date.today().isoformat()


def _due_date(borrow_time):
    try:
        return (date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
    except (TypeError, ValueError):
        return None


def _loan_status(borrow_time):
    due = _due_date(borrow_time)
    status = "OVERDUE" if due and due < _today() else "On loan"
    return (due or "-"), status


class BorrowService:
    # ----- helpers ---------------------------------------------------------
    def _normalize_ids(self, student_id, book_id):
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            raise BusinessRuleError(error)
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            raise BusinessRuleError(error)
        return student_id, book_id

    def _fetch_user(self, tx, student_id):
        rows = tx.query("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (student_id,))
        if not rows:
            raise BusinessRuleError(
                "Authentication failed: this student ID is not registered. Please log in or register before borrowing."
            )
        return rows[0]

    def _fetch_book(self, tx, book_id):
        rows = tx.query(
            "SELECT BookName, BookId, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
            (book_id,),
        )
        if not rows:
            raise BusinessRuleError("Book ID not found.")
        return rows[0]

    def _count_active(self, tx, student_id):
        return int(tx.query(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)
        )[0]["c"])

    def _run(self, action):
        try:
            return action()
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "The operation failed due to a database error. No changes were saved."

    def _loan_row(self, row):
        due, status = _loan_status(row["BorrowTime"])
        return {
            "StudentId": row["StudentId"],
            "Name": row["Name"],
            "BookId": row["BookId"],
            "BookName": row["BookName"],
            "BorrowTime": row["BorrowTime"],
            "DueDate": due,
            "Status": status,
        }

    # ----- borrow / return / reserve ----------------------------------------
    def borrow_book(self, student_id, book_id):
        return self._run(lambda: self._borrow(student_id, book_id))

    def _borrow(self, student_id, book_id):
        student_id, book_id = self._normalize_ids(student_id, book_id)
        with db_manager.transaction() as tx:
            user = self._fetch_user(tx, student_id)
            book = self._fetch_book(tx, book_id)
            # Duplicate check runs before the stock check so that a third attempt
            # is reported as a duplicate borrowing rejection.
            same = int(tx.query(
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                (student_id, book_id),
            )[0]["c"])
            if same >= SAME_BOOK_BORROW_LIMIT:
                raise BusinessRuleError(
                    f"Duplicate borrowing blocked: the book has already been borrowed by the current user "
                    f"(already borrowed {same} copies; maximum {SAME_BOOK_BORROW_LIMIT} per user)."
                )
            if book["NumStorage"] <= 0 or book["NumCanBorrow"] <= 0:
                raise BusinessRuleError(
                    f"Insufficient stock: '{book['BookName']}' has no copies available. You may reserve it instead."
                )
            limit = ADMIN_BORROW_LIMIT if int(user["IsAdmin"] or 0) == 1 else REGULAR_BORROW_LIMIT
            if self._count_active(tx, student_id) >= limit:
                raise BusinessRuleError(f"Borrowing limit reached: you may hold at most {limit} books.")
            today = _today()
            tx.update(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 1, 0)",
                (student_id, book_id, today),
            )
            tx.update(
                "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (book_id,),
            )
        log_operation("borrow book", student_id, f"Borrowed {book_id} '{book['BookName']}'")
        return True, (f"Borrow successful: '{book['BookName']}' (ID {book_id}). "
                      f"Borrowed on {today}, due {_due_date(today)}.")

    def return_book(self, student_id, book_id):
        return self._run(lambda: self._return(student_id, book_id))

    def _return(self, student_id, book_id):
        student_id, book_id = self._normalize_ids(student_id, book_id)
        notice = ""
        with db_manager.transaction() as tx:
            self._fetch_user(tx, student_id)
            book = self._fetch_book(tx, book_id)
            loans = tx.query(
                "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                "ORDER BY RecordId LIMIT 1",
                (student_id, book_id),
            )
            if not loans:
                raise BusinessRuleError("No active loan of this book was found for this student ID.")
            today = _today()
            tx.update(
                "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE RecordId = ?",
                (today, loans[0]["RecordId"]),
            )
            tx.update(
                "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (book_id,),
            )
            queue = tx.query(
                "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                "ORDER BY BookingState, RecordId LIMIT 1",
                (book_id,),
            )
            if queue:
                nxt = queue[0]
                tx.update(
                    "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, BookingState = 0, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                    (today, nxt["RecordId"]),
                )
                tx.update(
                    "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND BookingState > 0",
                    (book_id,),
                )
                tx.update(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                notice = f" The copy was assigned to the next reserving student: {nxt['StudentId']}."
                log_operation("reservation fulfilled", nxt["StudentId"], f"Assigned {book_id} from queue")
        log_operation("return book", student_id, f"Returned {book_id} '{book['BookName']}'")
        return True, f"Return successful: '{book['BookName']}' returned on {today}.{notice}"

    def reserve_book(self, student_id, book_id):
        return self._run(lambda: self._reserve(student_id, book_id))

    def _reserve(self, student_id, book_id):
        student_id, book_id = self._normalize_ids(student_id, book_id)
        with db_manager.transaction() as tx:
            self._fetch_user(tx, student_id)
            book = self._fetch_book(tx, book_id)
            if book["NumCanBorrow"] > 0:
                raise BusinessRuleError("Copies are available now. Please borrow the book instead of reserving it.")
            mine = tx.query(
                "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                "AND (BorrowState = 1 OR BookingState > 0)",
                (student_id, book_id),
            )
            if mine:
                queued = [r for r in mine if int(r["BookingState"] or 0) > 0]
                if queued:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue for this book (position {queued[0]['BookingState']})."
                    )
                raise BusinessRuleError("You currently have this book on loan. Return it before reserving again.")
            queued_count = int(tx.query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0", (book_id,)
            )[0]["c"])
            if queued_count >= MAX_RESERVATION_QUEUE:
                raise BusinessRuleError(f"The reservation queue for this book is full (maximum {MAX_RESERVATION_QUEUE}).")
            position = queued_count + 1
            today = _today()
            tx.update(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 0, ?)",
                (student_id, book_id, today, position),
            )
            tx.update(
                "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (book_id,),
            )
        log_operation("reserve book", student_id, f"Reserved {book_id}, queue position {position}")
        return True, f"Reservation successful for '{book['BookName']}'. Your queue number is {position}."

    # ----- queries ---------------------------------------------------------
    def get_user_records(self, student_id):
        """Return {'borrowed': [...], 'reservations': [...], 'history': [...]} or None on error."""
        student_id = (student_id or "").strip()
        ok, _ = validator.validate_student_id(student_id)
        if not ok:
            return None
        try:
            rows = db_manager.execute_query(
                "SELECT ub.RecordId, ub.BookId, COALESCE(b.BookName, '') AS BookName, ub.BorrowTime, "
                "ub.ReturnTime, ub.BorrowState, ub.BookingState "
                "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? ORDER BY ub.RecordId",
                (student_id,),
            )
        except DatabaseError:
            return None
        result = {"borrowed": [], "reservations": [], "history": []}
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                due, status = _loan_status(row["BorrowTime"])
                result["borrowed"].append({
                    "BookId": row["BookId"], "BookName": row["BookName"],
                    "BorrowTime": row["BorrowTime"], "DueDate": due, "Status": status,
                })
            elif int(row["BookingState"] or 0) > 0:
                result["reservations"].append({
                    "BookId": row["BookId"], "BookName": row["BookName"],
                    "QueuePosition": row["BookingState"], "ReservedOn": row["BorrowTime"],
                })
            elif row["ReturnTime"]:
                result["history"].append({
                    "BookId": row["BookId"], "BookName": row["BookName"],
                    "BorrowTime": row["BorrowTime"], "ReturnTime": row["ReturnTime"],
                })
        return result

    def get_book_loans(self, book_id):
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, COALESCE(u.Name, '') AS Name, ub.BookId, COALESCE(b.BookName, '') AS BookName, "
                "ub.BorrowTime FROM user_book ub "
                "LEFT JOIN user u ON u.StudentId = ub.StudentId LEFT JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId",
                ((book_id or "").strip(),),
            )
        except DatabaseError:
            return []
        return [self._loan_row(r) for r in rows]

    def get_book_reservations(self, book_id):
        try:
            rows = db_manager.execute_query(
                "SELECT ub.BookingState AS QueuePosition, ub.StudentId, COALESCE(u.Name, '') AS Name, "
                "ub.BorrowTime AS ReservedOn FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                ((book_id or "").strip(),),
            )
        except DatabaseError:
            return []
        return rows

    def list_active_loans(self):
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, COALESCE(u.Name, '') AS Name, ub.BookId, COALESCE(b.BookName, '') AS BookName, "
                "ub.BorrowTime FROM user_book ub "
                "LEFT JOIN user u ON u.StudentId = ub.StudentId LEFT JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId"
            )
        except DatabaseError:
            return []
        return [self._loan_row(r) for r in rows]


borrow_service = BorrowService()
