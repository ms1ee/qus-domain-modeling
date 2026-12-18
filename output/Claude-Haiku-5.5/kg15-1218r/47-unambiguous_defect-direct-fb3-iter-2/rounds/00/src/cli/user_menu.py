"""Menu for regular users (administrators can also open it as 'regular user functions')."""
from cli.book_menu import book_query_menu
from cli.menu_helpers import Menu, print_banner, print_table, prompt_valid, require_permission
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.query_service import query_service
from utils.validators import validator


def _current_id():
    return auth_service.current_student_id()


def _ask_book_id():
    return prompt_valid("Book ID", validator.validate_book_id)


def _borrow():
    if not require_permission("borrow"):
        return
    book_id = _ask_book_id()
    if book_id is None:
        return
    _ok, msg = borrow_service.borrow_book(_current_id(), book_id)
    print(msg)


def _return():
    if not require_permission("return"):
        return
    book_id = _ask_book_id()
    if book_id is None:
        return
    _ok, msg = borrow_service.return_book(_current_id(), book_id)
    print(msg)


def _reserve():
    if not require_permission("reserve"):
        return
    book_id = _ask_book_id()
    if book_id is None:
        return
    _ok, msg = borrow_service.reserve_book(_current_id(), book_id)
    print(msg)


def _cancel_reservation():
    if not require_permission("reserve"):
        return
    book_id = _ask_book_id()
    if book_id is None:
        return
    _ok, msg = borrow_service.cancel_reservation(_current_id(), book_id)
    print(msg)


def _records():
    if not require_permission("query"):
        return
    data = query_service.get_user_circulation(_current_id())
    print_banner("Current Loans")
    print_table(data["borrowed"], [("BookId", "Book ID"), ("BookName", "Title"),
                                   ("BorrowTime", "Borrowed"), ("DueDate", "Due date"),
                                   ("Status", "Status")])
    print_banner("Reservations")
    print_table(data["reserved"], [("BookId", "Book ID"), ("BookName", "Title"),
                                   ("Queue", "Queue #"), ("Status", "Status")])
    print_banner("Past Records")
    print_table(data["history"], [("BookId", "Book ID"), ("BookName", "Title"),
                                  ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")])


class UserMenu:
    """Regular user menu: borrow, return, reserve, query."""

    def run(self):
        user = auth_service.current_user or {}
        Menu(f"User Menu - {user.get('Name', '')} ({user.get('StudentId', '')})", [
            ("Borrow a book", "b", _borrow),
            ("Return a book", "r", _return),
            ("Reserve a book", "v", _reserve),
            ("Cancel a reservation", "c", _cancel_reservation),
            ("My circulation records", "m", _records),
            ("Search and query books", "s", book_query_menu),
        ]).run()
