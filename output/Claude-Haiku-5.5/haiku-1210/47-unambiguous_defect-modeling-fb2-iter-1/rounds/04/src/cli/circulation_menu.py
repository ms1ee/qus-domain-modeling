"""Circulation screens: borrow, return, reserve, records and admin circulation tools."""
from cli.console import ask_text, print_table
from cli.menu import Menu
from services.borrow_service import borrow_service
from utils.validators import validator


def _print_loan_table(loans: list[dict]) -> None:
    print_table(
        ["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Status"],
        [
            [
                loan["student_id"], loan["user_name"], loan["book_id"], loan["book_name"],
                loan["borrow_time"], loan["due_date"], "OVERDUE" if loan["overdue"] else "On time",
            ]
            for loan in loans
        ],
    )


def borrow_flow(student_id: str) -> None:
    book_id = ask_text("Book ID", validator.validate_book_id)
    _, message = borrow_service.borrow_book(student_id, book_id)
    print(f"  {message}")


def return_flow(student_id: str) -> None:
    book_id = ask_text("Book ID", validator.validate_book_id)
    _, message = borrow_service.return_book(student_id, book_id)
    print(f"  {message}")


def reserve_flow(student_id: str) -> None:
    book_id = ask_text("Book ID", validator.validate_book_id)
    _, message = borrow_service.reserve_book(student_id, book_id)
    print(f"  {message}")


def cancel_reservation_flow(student_id: str) -> None:
    book_id = ask_text("Book ID", validator.validate_book_id)
    _, message = borrow_service.cancel_reservation(student_id, book_id)
    print(f"  {message}")


def my_records_flow(student_id: str) -> None:
    records = borrow_service.get_user_circulation(student_id)

    print("\n--- Currently borrowed ---")
    print_table(
        ["Book ID", "Title", "Borrowed", "Due", "Status"],
        [
            [r["book_id"], r["book_name"], r["borrow_time"], r["due_date"],
             "OVERDUE" if r["overdue"] else "On time"]
            for r in records["borrowed"]
        ],
    )

    print("\n--- Reservations ---")
    print_table(
        ["Book ID", "Title", "Queue No.", "Ready to borrow"],
        [
            [r["book_id"], r["book_name"], r["queue_no"], "Yes" if r["ready"] else "No"]
            for r in records["reserved"]
        ],
    )

    print("\n--- History (returned) ---")
    print_table(
        ["Book ID", "Title", "Borrowed", "Returned"],
        [[r["book_id"], r["book_name"], r["borrow_time"], r["return_time"]] for r in records["history"]],
    )


def _lend_for_student() -> None:
    student_id = ask_text("Student ID of the borrower", validator.validate_student_id)
    borrow_flow(student_id)


def _return_for_student() -> None:
    student_id = ask_text("Student ID of the borrower", validator.validate_student_id)
    return_flow(student_id)


def _reserve_for_student() -> None:
    student_id = ask_text("Student ID of the reader", validator.validate_student_id)
    reserve_flow(student_id)


def _active_loans() -> None:
    loans = borrow_service.get_all_active_loans()
    _print_loan_table(loans)
    overdue = sum(1 for loan in loans if loan["overdue"])
    print(f"  Total active loans: {len(loans)}, overdue: {overdue}")


def _student_records() -> None:
    student_id = ask_text("Student ID", validator.validate_student_id)
    my_records_flow(student_id)


def run_circulation_admin_menu() -> None:
    Menu(
        "CIRCULATION MANAGEMENT",
        [
            ("1", "l", "Lend a book to a student", _lend_for_student),
            ("2", "r", "Return a book for a student", _return_for_student),
            ("3", "v", "Reserve a book for a student", _reserve_for_student),
            ("4", "o", "Active loans and overdue list", _active_loans),
            ("5", "s", "View a student's circulation records", _student_records),
        ],
    ).run()
