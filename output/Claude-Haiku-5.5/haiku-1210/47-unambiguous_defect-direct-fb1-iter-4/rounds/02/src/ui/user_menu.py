"""Regular user menu: borrow, return, reserve, search, history and book status."""

from services.auth_service import auth_service
from services.borrow_service import borrow_service
from ui.book_menu import book_status_flow, search_books_flow
from ui.console import (BACK, Menu, MenuItem, ask_validated, pause, print_heading,
                        print_table)
from utils.validators import validator


def _operator() -> str:
    return auth_service.current_user["StudentId"]


def _borrow():
    book_id = ask_validated("Book ID to borrow", validator.validate_book_id)
    _success, message = borrow_service.borrow_book(_operator(), book_id)
    print(f"  {message}")
    pause()


def _return():
    loans = borrow_service.get_user_loans(_operator())["current"]
    if not loans:
        print("  You have no books on loan.")
        pause()
        return
    print_table(loans, ["BookId", "BookName", "BorrowTime", "DueDate", "Overdue"],
                ["Book ID", "Title", "Borrowed", "Due", "Overdue"])
    book_id = ask_validated("Book ID to return", validator.validate_book_id)
    _success, message = borrow_service.return_book(_operator(), book_id)
    print(f"  {message}")
    pause()


def _reserve():
    book_id = ask_validated("Book ID to reserve", validator.validate_book_id)
    _success, message = borrow_service.reserve_book(_operator(), book_id)
    print(f"  {message}")
    pause()


def _history():
    data = borrow_service.get_user_loans(_operator())
    print_heading("CURRENTLY BORROWED")
    print_table(data["current"], ["BookId", "BookName", "BorrowTime", "DueDate", "Overdue"],
                ["Book ID", "Title", "Borrowed", "Due", "Overdue"])
    print_heading("RESERVATIONS")
    print_table(data["reservations"], ["BookId", "BookName", "QueuePosition"],
                ["Book ID", "Title", "Queue No."])
    print_heading("PAST RECORDS (RETURNED)")
    print_table(data["history"], ["BookId", "BookName", "BorrowTime", "ReturnTime"],
                ["Book ID", "Title", "Borrowed", "Returned"])
    pause()


def run_user_menu(back_label="Logout"):
    """Show the regular user menu. Returns BACK or EXIT."""
    user = auth_service.current_user
    menu = Menu(f"USER MENU - {user['Name']} ({user['StudentId']})", [
        MenuItem("Borrow a book", _borrow, "o"),
        MenuItem("Return a book", _return, "e"),
        MenuItem("Reserve a book", _reserve, "v"),
        MenuItem("Search books", search_books_flow, "s"),
        MenuItem("My borrowing history", _history, "m"),
        MenuItem("Book status query", book_status_flow, "t"),
    ], back_label=back_label)
    return menu.run()
