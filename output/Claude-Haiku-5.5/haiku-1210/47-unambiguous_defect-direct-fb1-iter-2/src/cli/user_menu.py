"""Regular user menu: borrow, return, reserve, circulation records and queries."""
from cli.book_menu import book_search_menu, show_book_status
from cli.circulation_menu import show_user_circulation
from cli.console import Menu, MenuItem, ask, error, report, section
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _student_id():
    return auth_service.current_student_id()


def _borrow():
    book_id = ask("Book ID", validator.validate_book_id)
    report(*borrow_service.borrow_book(_student_id(), book_id))


def _return():
    book_id = ask("Book ID to return", validator.validate_book_id)
    report(*borrow_service.return_book(_student_id(), book_id))


def _reserve():
    book_id = ask("Book ID to reserve", validator.validate_book_id)
    report(*borrow_service.reserve_book(_student_id(), book_id))


def _my_records():
    show_user_circulation(_student_id())


def _book_status():
    show_book_status()


def run_user_menu(back_label="Logout"):
    """Show the regular user menu for the logged-in account."""
    if not auth_service.is_logged_in():
        error("Please log in first.")
        return
    name = auth_service.current_user.get("Name", "")
    menu = Menu(
        f"USER MENU - {name} ({_student_id()})",
        [
            MenuItem("1", "b", "Borrow a book", _borrow),
            MenuItem("2", "r", "Return a book", _return),
            MenuItem("3", "v", "Reserve an out-of-stock book", _reserve),
            MenuItem("4", "m", "My circulation records", _my_records),
            MenuItem("5", "s", "Search books", book_search_menu),
            MenuItem("6", "t", "Book status lookup", _book_status),
        ],
        back_label=back_label,
    )
    menu.run()
    section("Session")
