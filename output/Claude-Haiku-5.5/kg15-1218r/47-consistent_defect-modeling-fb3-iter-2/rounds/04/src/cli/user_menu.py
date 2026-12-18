"""Regular-user menu and circulation flows (administrators reuse the flows for other students)."""

from cli.console import BACK_RESULT, Menu, MenuItem, ask_valid, print_section
from cli.views import (
    cancelled,
    print_book_details,
    print_books,
    print_records,
    report,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator


def borrow_flow(student_id: str | None = None) -> None:
    print_section("Borrow a book")
    sid = student_id or ask_valid("Student ID of the borrower", validator.validate_student_id)
    if not sid:
        return cancelled()
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return cancelled()
    ok, message = borrow_service.borrow_book(sid, book_id)
    report(ok, message)


def return_flow(student_id: str | None = None) -> None:
    print_section("Return a book")
    sid = student_id or ask_valid("Student ID of the borrower", validator.validate_student_id)
    if not sid:
        return cancelled()
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return cancelled()
    ok, message = borrow_service.return_book(sid, book_id)
    report(ok, message)


def reserve_flow(student_id: str | None = None) -> None:
    print_section("Reserve an out-of-stock book")
    sid = student_id or ask_valid("Student ID of the reader", validator.validate_student_id)
    if not sid:
        return cancelled()
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return cancelled()
    ok, message = borrow_service.reserve_book(sid, book_id)
    report(ok, message)


def history_flow(student_id: str | None = None) -> None:
    print_section("Circulation history")
    sid = student_id or ask_valid("Student ID", validator.validate_student_id)
    if not sid:
        return cancelled()
    history = borrow_service.get_user_history(sid)
    print_records("Currently borrowed", history["current_loans"])
    print_records("Reservations", history["reservations"])
    print_records("Past records", history["past_records"])


def _search(label: str, fetch) -> None:
    value = ask_valid(label, validator.validate_keyword)
    if value is None:
        return cancelled()
    books = fetch(value)
    print_section(f"Results for '{value}': {len(books)} book(s)")
    print_books(books)


def _search_by_id() -> None:
    book_id = ask_valid("Book ID (exact match)", validator.validate_book_id)
    if book_id is None:
        return cancelled()
    books = book_service.search_by_book_id(book_id)
    print_section(f"Results for ID '{book_id}': {len(books)} book(s)")
    print_books(books)


def search_books_flow() -> None:
    menu = Menu("SEARCH BOOKS", [
        MenuItem("1", "t", "Fuzzy search by title", lambda: _search("Title keyword", book_service.search_by_title)),
        MenuItem("2", "a", "Exact search by author", lambda: _search("Author name", book_service.search_by_author)),
        MenuItem("3", "c", "Filter by category", lambda: _search("Category", book_service.search_by_category)),
        MenuItem("4", "i", "Exact search by book ID", _search_by_id),
        MenuItem("5", "p", "Search by publisher", lambda: _search("Publisher name", book_service.search_by_publisher)),
    ], back_label="Back")
    menu.run()


def book_status_flow() -> None:
    print_section("Book status")
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return cancelled()
    status = borrow_service.get_book_status(book_id)
    if status is None:
        report(False, f"Book ID '{book_id}' does not exist.")
        return None
    print_book_details(status["book"])
    print_records("Current loans", status["loans"])
    print_records("Reservation queue", status["reservations"])


def run_user_menu(as_submenu: bool = False) -> None:
    """Regular-user menu. Administrators open it as a submenu with as_submenu=True."""
    user = auth_service.current_user
    if user is None:
        print("  Please log in first.")
        return
    sid = user.studentId
    menu = Menu(
        f"USER MENU - {user.name} ({sid})",
        [
            MenuItem("1", "b", "Borrow a book", lambda: borrow_flow(sid)),
            MenuItem("2", "r", "Return a book", lambda: return_flow(sid)),
            MenuItem("3", "v", "Reserve an out-of-stock book", lambda: reserve_flow(sid)),
            MenuItem("4", "m", "My circulation history", lambda: history_flow(sid)),
            MenuItem("5", "s", "Search books", search_books_flow),
            MenuItem("6", "d", "Book details and circulation status", book_status_flow),
        ],
        back_label="Back to previous menu" if as_submenu else "Logout",
    )
    menu.run()


__all__ = [
    "BACK_RESULT",
    "borrow_flow",
    "return_flow",
    "reserve_flow",
    "history_flow",
    "search_books_flow",
    "book_status_flow",
    "run_user_menu",
]
