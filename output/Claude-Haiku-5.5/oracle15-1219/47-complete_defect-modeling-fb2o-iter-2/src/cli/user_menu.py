"""Regular user menu: borrow, return, reserve and query functions."""

from cli import help_text
from cli.book_menu import book_status_flow, print_loans, search_books_flow
from cli.console import Menu, MenuItem, pause, print_info, print_result, print_section, print_table, print_title, prompt_validated
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _current_student_id() -> str:
    user = auth_service.current_user
    return user.student_id if user else ""


def borrow_flow() -> None:
    print_title("Borrow a Book")
    book_id = prompt_validated("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.borrow_book(_current_student_id(), book_id)
    print_result(ok, message)
    pause()


def return_flow() -> None:
    print_title("Return a Book")
    book_id = prompt_validated("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.return_book(_current_student_id(), book_id)
    print_result(ok, message)
    pause()


def reserve_flow() -> None:
    print_title("Reserve a Book")
    print_info("Reservations are only accepted when all copies of the book are out on loan.")
    book_id = prompt_validated("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.reserve_book(_current_student_id(), book_id)
    print_result(ok, message)
    pause()


def cancel_reservation_flow() -> None:
    print_title("Cancel a Reservation")
    student_id = _current_student_id()
    reservations = borrow_service.get_reservations(student_id)
    if not reservations:
        print_info("You have no active reservations.")
        pause()
        return
    print_table(
        ["Book ID", "Title", "Queue", "Reserved on"],
        [[r["BookId"], r["BookName"], r["BookingState"], r["BorrowTime"]] for r in reservations],
    )
    book_id = prompt_validated("Book ID to cancel", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.cancel_reservation(student_id, book_id)
    print_result(ok, message)
    pause()


def my_records_flow() -> None:
    print_title("My Circulation Records")
    student_id = _current_student_id()
    loans = borrow_service.get_active_loans(student_id)
    print_section(f"Currently borrowed ({len(loans)})")
    print_loans(loans)
    reservations = borrow_service.get_reservations(student_id)
    print_section(f"Reservations ({len(reservations)})")
    print_table(
        ["Book ID", "Title", "Queue", "Reserved on"],
        [[r["BookId"], r["BookName"], r["BookingState"], r["BorrowTime"]] for r in reservations],
    )
    history = borrow_service.get_loan_history(student_id)
    print_section(f"Past records ({len(history)})")
    print_table(
        ["Book ID", "Title", "Borrowed", "Returned"],
        [[h["BookId"], h["BookName"], h["BorrowTime"], h["ReturnTime"] or "-"] for h in history],
    )
    pause()


def build_user_menu(back_label: str = "Log out and return to main menu") -> Menu:
    user = auth_service.current_user
    name = user.name if user else "User"
    items = [
        MenuItem("Borrow a book", borrow_flow, "o"),
        MenuItem("Return a book", return_flow, "t"),
        MenuItem("Reserve a book", reserve_flow, "v"),
        MenuItem("Cancel a reservation", cancel_reservation_flow, "x"),
        MenuItem("Search books", search_books_flow, "s"),
        MenuItem("Book status", book_status_flow, "k"),
        MenuItem("My circulation records", my_records_flow, "m"),
        MenuItem("Log out", lambda: "logout", "l"),
    ]
    return Menu(
        f"User Menu - {name}",
        items,
        help_func=help_text.show_help_menu,
        back_label=back_label,
    )
