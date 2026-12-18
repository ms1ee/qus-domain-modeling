"""Menus for regular users. Administrators can also reach them via the admin menu."""
from config.settings import BORROW_LIMIT, LOAN_DAYS
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.query_service import query_service
from services.user_service import user_service
from ui.console import (ask, ask_password, ask_valid, confirm, print_error, print_info,
                        print_section, print_success)
from ui.displays import print_book_status, print_book_table, print_circulation_table
from ui.menu import MenuItem, run_menu
from utils.validators import validator


def report_result(result):
    ok, message = result
    if ok:
        print_success(message)
    else:
        print_error(message)


def _current_student_id():
    return auth_service.current_user.student_id


def _ask_book_id():
    return ask_valid("Book ID", validator.validate_book_id)


def borrow_flow():
    print_section("Borrow a book")
    print_info(f"Limit: {BORROW_LIMIT} books at once; loan period: {LOAN_DAYS} days.")
    book_id = _ask_book_id()
    report_result(borrow_service.borrow_book(_current_student_id(), book_id))


def return_flow():
    print_section("Return a book")
    book_id = _ask_book_id()
    report_result(borrow_service.return_book(_current_student_id(), book_id))


def reserve_flow():
    print_section("Reserve a book")
    book_id = _ask_book_id()
    report_result(borrow_service.reserve_book(_current_student_id(), book_id))


def cancel_reservation_flow():
    print_section("Cancel a reservation")
    book_id = _ask_book_id()
    report_result(borrow_service.cancel_reservation(_current_student_id(), book_id))


def reservation_menu():
    items = [
        MenuItem(key="1", label="Reserve a book that is out of stock", action=reserve_flow, shortcut="v"),
        MenuItem(key="2", label="Cancel one of my reservations", action=cancel_reservation_flow, shortcut="x"),
    ]
    run_menu("RESERVATIONS", items, back_label="Back to user menu")


def search_books_flow():
    print_section("Book search (leave a field empty to skip it; filters are combined)")
    title = ask_valid("Title keyword (fuzzy)", validator.validate_book_name, allow_empty=True)
    author = ask_valid("Author (exact)", validator.validate_author, allow_empty=True)
    category = ask_valid("Category (exact)", validator.validate_category, allow_empty=True)
    book_id = ask_valid("Book ID (exact)", validator.validate_book_id, allow_empty=True)
    publisher = ask_valid("Publisher (exact)", validator.validate_publisher, allow_empty=True)
    books = book_service.search_books(
        title=title or None, author=author or None, category=category or None,
        book_id=book_id or None, publisher=publisher or None)
    print_info(f"{len(books)} book(s) found.")
    print_book_table(books)


def book_status_flow():
    print_section("Book status")
    book_id = _ask_book_id()
    status = query_service.get_book_status(book_id)
    if status is None:
        print_error("No book found with that ID.")
        return
    print_book_status(status)


def history_flow():
    history = query_service.get_user_history(_current_student_id())
    print_section(f"Currently borrowed ({len(history['borrowed'])}/{BORROW_LIMIT})")
    print_circulation_table(history["borrowed"])
    print_section("Reservations in queue")
    print_circulation_table(history["reserved"])
    print_section("Returned history")
    print_circulation_table(history["returned"])


def query_menu():
    items = [
        MenuItem(key="1", label="Search books", action=search_books_flow, shortcut="s"),
        MenuItem(key="2", label="Book status (details and circulation)", action=book_status_flow, shortcut="k"),
        MenuItem(key="3", label="My circulation history", action=history_flow, shortcut="m"),
    ]
    run_menu("QUERY MENU", items, back_label="Back to user menu")


def user_main_menu():
    user = auth_service.current_user
    items = [
        MenuItem(key="1", label="Borrow a book", action=borrow_flow, shortcut="o"),
        MenuItem(key="2", label="Return a book", action=return_flow, shortcut="t"),
        MenuItem(key="3", label="Reservations (reserve / cancel)", action=reservation_menu, shortcut="v"),
        MenuItem(key="4", label="Query books and my records", action=query_menu, shortcut="q"),
    ]
    run_menu(f"USER MENU - {user.name} ({user.student_id})", items, back_label="Logout / back")


def ask_new_password(prompt="Password"):
    while True:
        first = ask_password(prompt)
        ok, error = validator.validate_password(first)
        if not ok:
            print_error(error)
            continue
        second = ask_password("Confirm password")
        if first != second:
            print_error("Passwords do not match. Please try again.")
            continue
        return first


def register_flow():
    print_section("New account registration")
    student_id = ask_valid("Student ID (letters/digits, max 20)", validator.validate_student_id)
    name = ask_valid("Name", validator.validate_name)
    password = ask_new_password()
    tel = ask_valid("Contact phone or e-mail (optional)", validator.validate_tel, allow_empty=True)
    report_result(user_service.register_user(student_id, name, password, tel or None))


__all__ = ["user_main_menu", "report_result", "register_flow", "ask_new_password",
           "search_books_flow", "book_status_flow", "confirm"]
