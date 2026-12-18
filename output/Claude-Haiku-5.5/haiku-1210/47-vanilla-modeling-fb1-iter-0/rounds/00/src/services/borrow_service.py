"""Circulation service: borrowing, returning, reservations and loan records."""
from datetime import date, datetime, timedelta
from typing import List, Optional

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR
from models.circulation import Circulation, parse_date
from services.auth_service import auth_service
from services.book_service import renumber_queue, sync_inventory
from utils.database import DatabaseError, db_manager, fetch_count, fetch_one
from utils.logger import log_operation
from utils.validators import validator

CIRC_SQL = (
    "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState, "
    "ub.CreateTime, ub.UpdateTime, b.BookName, u.Name AS StudentName "
    "FROM user_book ub JOIN book b ON b.BookId = ub.BookId JOIN user u ON u.StudentId = ub.StudentId"
)


class BorrowService:
    def _check_access(self, student_id):
        user = auth_service.current_user
        if user is None:
            return False, "Authentication required: please log in before using circulation functions."
        if user.student_id != student_id and not user.admin:
            return False, "You can only operate on your own account."
        return True, ""

    @staticmethod
    def _validate_ids(student_id, book_id):
        ok, err = validator.validate_student_id(student_id)
        if not ok:
            return False, err
        return validator.validate_book_id(book_id)

    def borrow_book(self, student_id, book_id):
        ok, msg = self._check_access(student_id)
        if not ok:
            return False, msg
        ok, msg = self._validate_ids(student_id, book_id)
        if not ok:
            return False, msg
        book_id = book_id.strip()
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if user is None:
                    return False, "User account not found."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book not found."
                title = book["BookName"]
                if int(book["NumCanBorrow"] or 0) <= 0:
                    return False, f"'{title}' is out of stock. Use the reserve function to join the queue."
                existing = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id))
                if existing and existing["BorrowState"] == 1:
                    return False, f"You have already borrowed '{title}'."
                borrowed = fetch_count(conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,))
                limit = MAX_BORROW_ADMIN if user["IsAdmin"] else MAX_BORROW_REGULAR
                if borrowed >= limit:
                    return False, f"Borrowing limit reached: you may hold at most {limit} books at a time."
                if existing and existing["BookingState"] > 0:
                    ahead = fetch_count(
                        conn,
                        "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0 AND BookingState < ?",
                        (book_id, existing["BookingState"]),
                    )
                else:
                    ahead = fetch_count(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0", (book_id,))
                if int(book["NumCanBorrow"]) <= ahead:
                    return False, "All available copies are reserved for users ahead of you in the queue."
                today = date.today().isoformat()
                if existing:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, BookingState = 0, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, student_id, book_id),
                    )
                    if existing["BookingState"] > 0:
                        renumber_queue(conn, book_id)
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (student_id, book_id, today),
                    )
                sync_inventory(conn, book_id)
        except DatabaseError as exc:
            return False, str(exc)
        due = (date.today() + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        log_operation("BORROW", student_id, f"borrowed book {book_id}")
        return True, f"Borrowed '{title}' successfully. Due date: {due}."

    def return_book(self, student_id, book_id):
        ok, msg = self._check_access(student_id)
        if not ok:
            return False, msg
        ok, msg = self._validate_ids(student_id, book_id)
        if not ok:
            return False, msg
        book_id = book_id.strip()
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(
                    conn,
                    "SELECT ub.*, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                    "WHERE ub.StudentId = ? AND ub.BookId = ?",
                    (student_id, book_id),
                )
                if row is None or row["BorrowState"] != 1:
                    return False, "You have not borrowed this book."
                now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, BookingState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (now, student_id, book_id),
                )
                sync_inventory(conn, book_id)
                next_user = fetch_one(
                    conn,
                    "SELECT ub.StudentId, u.Name FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                    "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState LIMIT 1",
                    (book_id,),
                )
        except DatabaseError as exc:
            return False, str(exc)
        title = row["BookName"]
        messages = [f"Returned '{title}' successfully."]
        borrow_date = parse_date(row["BorrowTime"])
        if borrow_date and (date.today() - borrow_date).days > LOAN_PERIOD_DAYS:
            messages.append("Note: this book was returned after its due date.")
        if next_user:
            messages.append(
                f"Notification: {next_user['Name']} ({next_user['StudentId']}) "
                "is first in the reservation queue for this book."
            )
        log_operation("RETURN", student_id, f"returned book {book_id}")
        return True, " ".join(messages)

    def reserve_book(self, student_id, book_id):
        ok, msg = self._check_access(student_id)
        if not ok:
            return False, msg
        ok, msg = self._validate_ids(student_id, book_id)
        if not ok:
            return False, msg
        book_id = book_id.strip()
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)) is None:
                    return False, "User account not found."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book not found."
                title = book["BookName"]
                if int(book["NumStorage"] or 0) <= 0:
                    return False, f"'{title}' has no copies in stock, so it cannot be reserved."
                if int(book["NumCanBorrow"] or 0) > 0:
                    return False, f"'{title}' has copies available. Please borrow it directly."
                existing = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id))
                if existing and existing["BorrowState"] == 1:
                    return False, f"You are already borrowing '{title}'."
                if existing and existing["BookingState"] > 0:
                    return False, f"You are already in the reservation queue (position {existing['BookingState']})."
                queued = fetch_count(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0", (book_id,))
                if queued >= int(book["NumStorage"]):
                    return False, "The reservation queue for this book is full."
                position = queued + 1
                today = date.today().isoformat()
                if existing:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 0, BookingState = ?, BorrowTime = ?, ReturnTime = NULL, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (position, today, student_id, book_id),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (student_id, book_id, today, position),
                    )
                sync_inventory(conn, book_id)
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("RESERVE", student_id, f"reserved book {book_id} at queue {position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        ok, msg = self._check_access(student_id)
        if not ok:
            return False, msg
        ok, msg = self._validate_ids(student_id, book_id)
        if not ok:
            return False, msg
        book_id = book_id.strip()
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id))
                if row is None or row["BookingState"] <= 0:
                    return False, "You have no active reservation for this book."
                if row["ReturnTime"] is None:
                    conn.execute("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id))
                else:
                    conn.execute(
                        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (student_id, book_id),
                    )
                renumber_queue(conn, book_id)
                sync_inventory(conn, book_id)
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("CANCEL_RESERVATION", student_id, f"cancelled reservation for {book_id}")
        return True, "Your reservation has been cancelled."

    def get_user_records(self, student_id) -> Optional[dict]:
        """Return {'borrowed', 'reserved', 'history'} lists of Circulation, or None on error."""
        ok, _ = validator.validate_student_id(student_id)
        if not ok:
            return None
        try:
            rows = db_manager.execute_query(
                CIRC_SQL + " WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, b.BookName",
                (student_id,),
            )
        except DatabaseError:
            return None
        records = [Circulation.from_row(r) for r in rows]
        return {
            "borrowed": [r for r in records if r.is_borrowed],
            "reserved": [r for r in records if r.is_reserved and not r.is_borrowed],
            "history": [r for r in records if not r.is_borrowed and not r.is_reserved],
        }

    def get_active_loans(self) -> List[Circulation]:
        try:
            rows = db_manager.execute_query(CIRC_SQL + " WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        except DatabaseError:
            return []
        return [Circulation.from_row(r) for r in rows]

    def get_overdue_loans(self) -> List[Circulation]:
        return [loan for loan in self.get_active_loans() if loan.is_overdue]

    def get_reservation_queue(self, book_id) -> List[Circulation]:
        ok, _ = validator.validate_book_id(book_id)
        if not ok:
            return []
        try:
            rows = db_manager.execute_query(
                CIRC_SQL + " WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (book_id.strip(),),
            )
        except DatabaseError:
            return []
        return [Circulation.from_row(r) for r in rows]


borrow_service = BorrowService()
