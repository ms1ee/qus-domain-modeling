"""Regular user menu: borrow, return, reserve, records, search and book status."""
from services.auth_service import auth_service
from ui.actions import (
    current_student_id,
    do_book_status,
    do_borrow,
    do_reserve,
    do_return,
    do_search_books,
    show_circulation_records,
)
from ui.console import print_error
from ui.menu import Menu, MenuItem


def run_user_menu():
    """Show the regular user menu for the logged-in user."""
    user = auth_service.current_user
    if user is None:
        print_error("Please log in first.")
        return
    menu = Menu(
        f"USER MENU - {user.name} ({user.student_id})",
        [
            MenuItem("1", "Borrow a book", lambda: do_borrow(current_student_id()), "b"),
            MenuItem("2", "Return a book", lambda: do_return(current_student_id()), "r"),
            MenuItem("3", "Reserve an out-of-stock book", lambda: do_reserve(current_student_id()), "v"),
            MenuItem("4", "My circulation records", lambda: show_circulation_records(current_student_id()), "m"),
            MenuItem("5", "Search books", do_search_books, "s"),
            MenuItem("6", "Book status details", do_book_status, "t"),
        ],
        back_label="Logout",
        back_keys=("0",),
    )
    menu.run()
