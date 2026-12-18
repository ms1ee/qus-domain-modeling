"""Regular user menu: borrow, return, reserve, query and personal history."""
from __future__ import annotations

from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from ui.forms import ask_search_criteria, show_book_status, show_books, show_records
from ui.menu import MenuItem, ask, pause, run_menu, show_result
from utils.validators import validator


def _student_id() -> str:
    user = auth_service.current_user
    return user.studentId if user else ""


def _ask_book_id() -> str | None:
    return ask("Book ID", validator.validate_book_id)


def borrow_action() -> None:
    book_id = _ask_book_id()
    if book_id is None:
        return None
    ok, message = borrow_service.borrow_book(_student_id(), book_id)
    show_result(ok, message)
    return None


def return_action() -> None:
    book_id = _ask_book_id()
    if book_id is None:
        return None
    ok, message = borrow_service.return_book(_student_id(), book_id)
    show_result(ok, message)
    return None


def reserve_action() -> None:
    book_id = _ask_book_id()
    if book_id is None:
        return None
    ok, message = borrow_service.reserve_book(_student_id(), book_id)
    show_result(ok, message)
    return None


def search_action() -> None:
    criteria = ask_search_criteria()
    if criteria is None:
        return None
    books = book_service.search_books(**criteria)
    print(f"\n{len(books)} book(s) found.")
    show_books(books)
    pause()
    return None


def book_status_action() -> None:
    book_id = _ask_book_id()
    if book_id is None:
        return None
    status = borrow_service.get_book_status(book_id)
    if status is None:
        show_result(False, "Book ID not found.")
        return None
    show_book_status(status)
    pause()
    return None


def history_action() -> None:
    data = borrow_service.get_user_loans(_student_id())
    if data is None:
        show_result(False, "Unable to load your circulation history. Please try again later.")
        return None
    print("\n-- Currently borrowed --")
    show_records(data["borrowed"])
    print("\n-- Reservations --")
    show_records(data["reserved"])
    print("\n-- Past records (returned) --")
    show_records(data["history"])
    pause()
    return None


def user_menu() -> str | None:
    user = auth_service.current_user
    title = f"USER MENU - {user.name} ({user.studentId})" if user else "USER MENU"
    return run_menu(title, [
        MenuItem("b", "Borrow a book", borrow_action),
        MenuItem("t", "Return a book", return_action),
        MenuItem("v", "Reserve an out-of-stock book", reserve_action),
        MenuItem("s", "Search books", search_action),
        MenuItem("k", "View book status", book_status_action),
        MenuItem("m", "My circulation history", history_action),
        MenuItem("o", "Logout", lambda: "logout"),
    ], back_label="Logout")
