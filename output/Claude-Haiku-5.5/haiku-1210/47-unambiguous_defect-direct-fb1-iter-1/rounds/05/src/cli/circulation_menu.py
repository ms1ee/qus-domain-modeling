"""Circulation management for administrators."""
from cli.console import Menu, MenuItem, ask, pause, print_header, print_table, report_result
from cli.help_menu import show_help_menu
from services.borrow_service import borrow_service
from utils.validators import validator


def list_loans_action():
    print_header("Active Loans")
    rows = borrow_service.get_all_loans()
    print(f"Active loans: {len(rows)}")
    print_table(rows, [("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
                       ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due date"),
                       ("Status", "Status")])
    pause()


def list_reservations_action():
    print_header("Reservation Queues")
    rows = borrow_service.get_all_reservations()
    print(f"Queued reservations: {len(rows)}")
    print_table(rows, [("BookId", "Book ID"), ("BookName", "Title"), ("QueuePosition", "Queue #"),
                       ("StudentId", "Student ID"), ("Name", "Name")])
    pause()


def borrow_for_user_action():
    print_header("Borrow on Behalf of a User")
    student_id = ask("Student ID", validator.validate_student_id)
    book_id = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(student_id, book_id)
    report_result(ok, message)
    pause()


def return_for_user_action():
    print_header("Return on Behalf of a User")
    student_id = ask("Student ID", validator.validate_student_id)
    book_id = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(student_id, book_id)
    report_result(ok, message)
    pause()


def run_circulation_management():
    menu = Menu(
        "CIRCULATION MANAGEMENT",
        [
            MenuItem("1", "l", "View active loans", list_loans_action),
            MenuItem("2", "q", "View reservation queues", list_reservations_action),
            MenuItem("3", "w", "Borrow a book for a user", borrow_for_user_action),
            MenuItem("4", "t", "Return a book for a user", return_for_user_action),
        ],
        back_label="Back to administrator menu",
        back_shortcut="b",
        help_callback=show_help_menu,
    )
    menu.run()
