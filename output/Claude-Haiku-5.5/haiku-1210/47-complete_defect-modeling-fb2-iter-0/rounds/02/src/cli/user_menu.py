"""Regular user menu: borrow, return, reserve, query and personal records."""

from cli.book_menu import run_book_search, show_book_status
from cli.console import (
    Menu,
    MenuItem,
    pause,
    print_history,
    print_loans,
    print_reservations,
    print_result,
    print_title,
    prompt_password,
    prompt_text,
)
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator


def _student_id() -> str:
    return auth_service.current_user.student_id


def _ask_book_id() -> str:
    return prompt_text("Book ID", validator_fn=validator.validate_book_id, max_length=30)


def _borrow() -> None:
    book_id = _ask_book_id()
    ok, message = borrow_service.borrow_book(_student_id(), book_id)
    print_result(ok, message)


def _return() -> None:
    book_id = _ask_book_id()
    ok, message = borrow_service.return_book(_student_id(), book_id)
    print_result(ok, message)


def _reserve() -> None:
    book_id = _ask_book_id()
    ok, message = borrow_service.reserve_book(_student_id(), book_id)
    print_result(ok, message)


def _cancel_reservation() -> None:
    book_id = _ask_book_id()
    ok, message = borrow_service.cancel_reservation(_student_id(), book_id)
    print_result(ok, message)


def _my_records() -> None:
    sid = _student_id()
    print_title("My Circulation Records")
    print("  Currently borrowed:")
    print_loans(borrow_service.get_active_loans(sid))
    print("  Reservations (waiting queue):")
    print_reservations(borrow_service.get_active_reservations(sid))
    print("  Past records (returned):")
    print_history(borrow_service.get_history(sid))
    pause()


def _change_password() -> None:
    password = prompt_password("New password")
    confirm = prompt_password("Confirm new password")
    if password != confirm:
        print_result(False, "Passwords do not match.")
        return
    ok, message = user_service.update_user(_student_id(), password=password)
    print_result(ok, message)


def run_user_menu(back_label: str = "Logout and return to main menu") -> None:
    user = auth_service.current_user
    if user is None:
        print("  Please log in first.")
        return
    menu = Menu(
        f"Regular User Menu - {user.name} ({user.student_id})",
        [
            MenuItem("b", "Borrow a book", _borrow),
            MenuItem("r", "Return a book", _return),
            MenuItem("v", "Reserve a book (when out of stock)", _reserve),
            MenuItem("c", "Cancel a reservation", _cancel_reservation),
            MenuItem("s", "Search books", run_book_search),
            MenuItem("m", "My circulation records", _my_records),
            MenuItem("t", "Book status query", show_book_status),
            MenuItem("p", "Change my password", _change_password),
        ],
        allow_back=True,
        back_label=back_label,
    )
    menu.run()
