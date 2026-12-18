"""Reservation queue service for books that are currently out of stock."""
from __future__ import annotations

from datetime import date

from config.settings import MAX_RESERVATIONS_PER_BOOK
from utils.database import db_manager, fetch_one, DB_ERRORS
from utils.logger import log_error, log_operation
from utils.validators import validator, clean_text


class ReservationService:
    def reserve_book(self, student_id, book_id):
        """Join the reservation queue. Message includes the queue number."""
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
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)) is None:
                    return False, "Student ID not found."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book ID not found."
                if int(book["NumCanBorrow"] or 0) > 0:
                    return False, ("Copies are available now. Please borrow the book directly "
                                   "instead of reserving it.")
                if fetch_one(conn, "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                                   "AND BorrowState = 1", (student_id, book_id)):
                    return False, "You already have this book on loan."
                existing = fetch_one(conn, "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                                           "AND BorrowState = 0 AND BookingState > 0", (student_id, book_id))
                if existing is not None:
                    return False, f"You already hold queue number {existing['BookingState']} for this book."
                waiting = int(book["NumBookinged"] or 0)
                if waiting >= MAX_RESERVATIONS_PER_BOOK:
                    return False, "The reservation queue for this book is full. Please try again later."
                position = waiting + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (student_id, book_id, date.today().isoformat(), position),
                )
                conn.execute("UPDATE book SET NumBookinged = NumBookinged + 1 WHERE BookId = ?", (book_id,))
        except DB_ERRORS as exc:
            log_error("reserve", f"{student_id} {book_id}: {exc}")
            return False, "Reservation failed because of a database error. Please try again."
        log_operation("reserve", student_id, f"book {book_id} queue {position}")
        return True, f"Reservation successful. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        try:
            with db_manager.transaction() as conn:
                res = fetch_one(conn, "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? "
                                      "AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                                (student_id, book_id))
                if res is None:
                    return False, "No reservation found for this student and book."
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (res["RecordId"],))
                conn.execute("UPDATE user_book SET BookingState = BookingState - 1 "
                             "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
                             (book_id, res["BookingState"]))
                conn.execute("UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?",
                             (book_id,))
        except DB_ERRORS as exc:
            log_error("cancel_reservation", f"{student_id} {book_id}: {exc}")
            return False, "Cancellation failed because of a database error."
        log_operation("cancel_reservation", student_id, f"book {book_id}")
        return True, "Reservation cancelled. Queue positions were updated."

    def get_reservation_queue(self, book_id) -> list:
        rows = db_manager.execute_query(
            "SELECT ub.BookingState AS BookingState, ub.StudentId AS StudentId, u.Name AS Name "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (clean_text(book_id),),
        )
        return rows


reservation_service = ReservationService()
