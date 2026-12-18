"""Regular user menu: borrow, return, reserve and query."""
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.query_service import query_service
from ui.console import cancelled, pause, print_table, print_title, run_menu
from ui.forms import prompt_book_id
from ui.views import (HISTORY_COLUMNS, RESERVATION_COLUMNS, book_status_flow,
                      search_books_flow)
from ui.console import ask


def _current_user():
    user = auth_service.current_user
    if user is None:
        print("Access denied: please log in first.")
        pause()
    return user


def borrow_flow():
    user = _current_user()
    if user is None:
        return
    book_id = prompt_book_id()
    if book_id is None:
        cancelled()
        return
    ok, message = borrow_service.borrow_book(user.studentId, book_id)
    print(message)
    pause()


def return_flow():
    user = _current_user()
    if user is None:
        return
    book_id = prompt_book_id()
    if book_id is None:
        cancelled()
        return
    ok, message = borrow_service.return_book(user.studentId, book_id)
    print(message)
    pause()


def reserve_flow():
    user = _current_user()
    if user is None:
        return
    book_id = prompt_book_id()
    if book_id is None:
        cancelled()
        return
    ok, message = borrow_service.reserve_book(user.studentId, book_id)
    print(message)
    pause()


def cancel_reservation_flow():
    user = _current_user()
    if user is None:
        return
    book_id = prompt_book_id()
    if book_id is None:
        cancelled()
        return
    ok, message = borrow_service.cancel_reservation(user.studentId, book_id)
    print(message)
    pause()


def my_history_flow():
    user = _current_user()
    if user is None:
        return
    history = query_service.get_user_history(user.studentId)
    print_title("My Circulation History")
    if history is None:
        print("Unable to load history: database unavailable.")
        pause()
        return
    print("\n[Currently borrowed]")
    print_table(history["current"], HISTORY_COLUMNS)
    print("\n[Reservations]")
    print_table(history["reservations"], RESERVATION_COLUMNS)
    print("\n[Past records]")
    print_table(history["past"], HISTORY_COLUMNS)
    pause()


def user_menu():
    user = auth_service.current_user
    title = f"User Menu - {user.name} ({user.studentId})" if user else "User Menu"
    run_menu(
        title,
        [
            ("b", "Borrow a book", borrow_flow),
            ("t", "Return a book", return_flow),
            ("v", "Reserve a book", reserve_flow),
            ("n", "Cancel a reservation", cancel_reservation_flow),
            ("m", "My circulation history", my_history_flow),
            ("s", "Search books", search_books_flow),
            ("i", "Book status", book_status_flow),
        ],
        back_label="Logout",
    )
