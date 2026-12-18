"""Regular user menu: borrow, return, reserve, queries and profile."""
from cli.book_flows import book_status_flow, search_books_flow
from cli.console import (Menu, Option, ask_new_password, ask_valid, confirm, pause,
                         print_table, prompt_password, show_result)
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator


def _student_id():
    return auth_service.current_user.student_id


def borrow_flow():
    bid = ask_valid("Book ID to borrow: ", validator.validate_book_id)
    ok, msg = borrow_service.borrow_book(_student_id(), bid)
    show_result(ok, msg)
    pause()


def return_flow():
    bid = ask_valid("Book ID to return: ", validator.validate_book_id)
    ok, msg = borrow_service.return_book(_student_id(), bid)
    show_result(ok, msg)
    pause()


def reserve_flow():
    bid = ask_valid("Book ID to reserve: ", validator.validate_book_id)
    ok, msg = borrow_service.reserve_book(_student_id(), bid)
    show_result(ok, msg)
    pause()


def cancel_reservation_flow():
    bid = ask_valid("Book ID of the reservation to cancel: ", validator.validate_book_id)
    if not confirm("Cancel this reservation?"):
        show_result(False, "Cancellation aborted.")
        pause()
        return
    ok, msg = borrow_service.cancel_reservation(_student_id(), bid)
    show_result(ok, msg)
    pause()


def _show_section(title, headers, rows):
    print(f"\n[{title}]")
    print_table(headers, rows)


def history_flow():
    records = borrow_service.get_user_records(_student_id())
    _show_section(
        "Currently borrowed",
        ["Book ID", "Title", "Borrowed on", "Due date", "Status"],
        [[i["book_id"], i["book_name"], i["borrow_time"], i["due_date"],
          "OVERDUE" if i["overdue"] else "On loan"] for i in records["borrowed"]],
    )
    _show_section(
        "Reservations",
        ["Book ID", "Title", "Queue #", "Status"],
        [[i["book_id"], i["book_name"], i["queue_position"],
          "READY to borrow" if i["ready"] else "Waiting"] for i in records["reserved"]],
    )
    _show_section(
        "Past records",
        ["Book ID", "Title", "Borrowed on", "Returned on"],
        [[i["book_id"], i["book_name"], i["borrow_time"], i["return_time"]]
         for i in records["history"]],
    )
    pause()


def profile_flow():
    user = user_service.get_user_by_id(_student_id())
    if user is None:
        show_result(False, "Your account could not be found.")
        pause()
        return
    print(f"\nStudent ID : {user.student_id}")
    print(f"Name       : {user.name}")
    print(f"Role       : {user.role_name}")
    print(f"Contact    : {user.tel or '-'}")
    print(f"Registered : {user.create_time or '-'}")
    if not confirm("Update your profile?"):
        pause()
        return
    name = ask_valid("New name (Enter to keep): ", validator.validate_name, optional=True)
    tel = ask_valid("New contact (Enter to keep): ", validator.validate_tel, optional=True)
    new_password = None
    if confirm("Change your password?"):
        new_password = ask_new_password()
    ok, msg = user_service.update_user(user.student_id, name=name or None,
                                       password=new_password, tel=tel or None)
    show_result(ok, msg)
    pause()


def build_user_menu():
    name = auth_service.current_user.name if auth_service.current_user else ""
    return Menu(f"REGULAR USER MENU - {name}", [
        Option("Borrow a book", borrow_flow, "o"),
        Option("Return a book", return_flow, "r"),
        Option("Reserve a book (queue)", reserve_flow, "v"),
        Option("Cancel a reservation", cancel_reservation_flow, "c"),
        Option("Search books", search_books_flow, "s"),
        Option("Book status", book_status_flow, "t"),
        Option("My circulation history", history_flow, "e"),
        Option("My profile", profile_flow, "p"),
    ])


def run_user_menu():
    build_user_menu().run()
