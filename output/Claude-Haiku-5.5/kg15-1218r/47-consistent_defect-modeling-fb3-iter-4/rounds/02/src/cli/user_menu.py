"""Regular user menu: borrow, return, reserve and query (also available to administrators)."""
from cli.book_menu import book_status_flow, search_books_flow
from cli.console import (MenuOption, ask_valid, login_required, print_error, print_header,
                         print_info, print_result, run_menu)
from models.loan import Loan
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _ask_student_id() -> str | None:
    current = auth_service.current_user
    default = current.student_id if current else None
    return ask_valid("Student ID", validator.validate_student_id, default=default)


def _print_loans(title: str, loans: list[Loan], with_due: bool = False) -> None:
    print(f"\n--- {title} ({len(loans)}) ---")
    if not loans:
        print("  (none)")
        return
    for loan in loans:
        name = loan.book_title or loan.book_id
        if with_due:
            due = loan.due_date()
            overdue = " [OVERDUE]" if loan.is_overdue() else ""
            print(f"  {name} ({loan.book_id}) borrowed {loan.borrow_time}, due {due}{overdue}")
        elif loan.is_reservation:
            print(f"  {name} ({loan.book_id}) queue position {loan.reservation_queue}, since {loan.borrow_time}")
        else:
            print(f"  {name} ({loan.book_id}) borrowed {loan.borrow_time}, returned {loan.return_time or '-'}")


@login_required
def borrow_action() -> None:
    print_header("Borrow a Book")
    student_id = _ask_student_id()
    if student_id is None:
        return
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.borrow_book(student_id, book_id)
    print_result(ok, message)


@login_required
def return_action() -> None:
    print_header("Return a Book")
    student_id = _ask_student_id()
    if student_id is None:
        return
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.return_book(student_id, book_id)
    print_result(ok, message)


@login_required
def reserve_action() -> None:
    print_header("Reserve a Book")
    student_id = _ask_student_id()
    if student_id is None:
        return
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.reserve_book(student_id, book_id)
    print_result(ok, message)


@login_required
def history_action() -> None:
    print_header("Circulation History")
    student_id = _ask_student_id()
    if student_id is None:
        return
    records = borrow_service.get_user_circulation(student_id)
    _print_loans("Currently borrowed", records["borrowed"], with_due=True)
    _print_loans("Reservations", records["reservations"])
    _print_loans("Past records (returned)", records["history"])


@login_required
def search_action() -> None:
    search_books_flow()


@login_required
def status_action() -> None:
    book_status_flow()


def run_user_menu() -> None:
    options = [
        MenuOption("Borrow a book", borrow_action, "o"),
        MenuOption("Return a book", return_action, "e"),
        MenuOption("Reserve a book", reserve_action, "v"),
        MenuOption("My circulation history", history_action, "y"),
        MenuOption("Search books", search_action, "s"),
        MenuOption("Book status query", status_action, "u"),
    ]
    if auth_service.current_user is None:
        print_error("Please log in first.")
        return
    print_info(f"Logged in as {auth_service.current_user.name} ({auth_service.current_user.role}).")
    run_menu("Regular User Menu", options)
