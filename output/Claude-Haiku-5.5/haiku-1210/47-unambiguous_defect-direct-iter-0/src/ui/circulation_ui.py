"""Circulation and query screens shared by regular users and administrators.

Functions that receive student_id=None prompt for it (administrator use);
regular users always pass their own student ID.
"""
from services.borrow_service import borrow_service
from services.book_service import book_service
from services.user_service import user_service
from utils.validators import validator
from ui.console import (
    ask, ask_required, ask_validated, pause, print_error, print_header,
    print_info, print_result, print_table,
)

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
    ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Publish date"),
    ("NumStorage", "Stock"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]

RECORD_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrow/Reserve date"),
    ("DueDate", "Due date"), ("ReturnTime", "Return date"), ("Status", "Status"),
]


def _prompt_student_id(student_id):
    if student_id:
        return student_id
    return ask_required("Student ID: ", validator.validate_student_id)


def _prompt_book_id():
    return ask_required("Book ID: ", validator.validate_book_id)


def borrow_flow(student_id=None):
    print_header("BORROW A BOOK")
    sid = _prompt_student_id(student_id)
    bid = _prompt_book_id()
    ok, message = borrow_service.borrow_book(sid, bid)
    print_result(ok, message)
    pause()


def return_flow(student_id=None):
    print_header("RETURN A BOOK")
    sid = _prompt_student_id(student_id)
    bid = _prompt_book_id()
    ok, message = borrow_service.return_book(sid, bid)
    print_result(ok, message)
    pause()


def reserve_flow(student_id=None):
    print_header("RESERVE A BOOK")
    sid = _prompt_student_id(student_id)
    bid = _prompt_book_id()
    ok, message = borrow_service.reserve_book(sid, bid)
    print_result(ok, message)
    pause()


def cancel_reservation_flow(student_id=None):
    print_header("CANCEL A RESERVATION")
    sid = _prompt_student_id(student_id)
    bid = _prompt_book_id()
    ok, message = borrow_service.cancel_reservation(sid, bid)
    print_result(ok, message)
    pause()


def records_flow(student_id=None):
    print_header("CIRCULATION RECORDS")
    sid = _prompt_student_id(student_id)
    if user_service.get_user_by_id(sid) is None:
        print_error("Student ID not found.")
        pause()
        return
    records = borrow_service.get_user_records(sid)
    print(f"\nRecords for student {sid}")
    print("\n[Currently borrowed]")
    print_table(records["borrowed"], RECORD_COLUMNS)
    print("\n[Reservations]")
    print_table(records["reserved"], RECORD_COLUMNS)
    print("\n[Past records]")
    print_table(records["history"], RECORD_COLUMNS)
    pause()


_SEARCH_FIELDS = {
    "1": ("title", "Title keyword (fuzzy): "),
    "2": ("author", "Author name (exact): "),
    "3": ("category", "Category (exact): "),
    "4": ("book_id", "Book ID (exact): "),
    "5": ("publisher", "Publisher (exact): "),
}


def search_flow():
    print_header("SEARCH BOOKS")
    print("Criteria: [1] title (fuzzy)  [2] author (exact)  [3] category (exact)")
    print("          [4] book ID (exact)  [5] publisher (exact)")
    selection = ask("Select criteria numbers separated by commas (e.g. 1,3): ")
    chosen = {item.strip() for item in selection.split(",") if item.strip()}
    if not chosen or any(item not in _SEARCH_FIELDS for item in chosen):
        print_error("Invalid selection. Use numbers 1-5 separated by commas.")
        pause()
        return
    kwargs = {}
    for key in sorted(chosen):
        field, prompt = _SEARCH_FIELDS[key]
        kwargs[field] = ask_required(prompt)
    rows = book_service.search_books(**kwargs)
    print(f"\n{len(rows)} book(s) found.")
    print_table(rows, BOOK_COLUMNS)
    pause()


def status_flow():
    print_header("BOOK STATUS")
    bid = _prompt_book_id()
    info = book_service.get_book_status(bid)
    if info is None:
        print_error("Book not found.")
        pause()
        return
    book = info["book"]
    print(f"Title          : {book['BookName']}")
    print(f"Book ID        : {book['BookId']}")
    print(f"Author         : {book['Auth']}")
    print(f"Category       : {book['Category'] or '-'}")
    print(f"Publisher      : {book['Publisher'] or '-'}")
    print(f"Publish date   : {book['PublishTime'] or '-'}")
    print(f"Total stock    : {book['NumStorage']}")
    print(f"Available      : {book['NumCanBorrow']}")
    print(f"Reservations   : {book['NumBookinged']}")
    print("\n[Current borrowers]")
    print_table(info["borrowers"], [("StudentId", "Student ID"), ("Name", "Name"),
                                    ("BorrowTime", "Borrow date"), ("DueDate", "Due date"),
                                    ("Status", "Status")])
    print("\n[Reservation queue]")
    print_table(info["queue"], [("QueueNo", "Queue No."), ("StudentId", "Student ID"), ("Name", "Name")])
    if not info["borrowers"] and not info["queue"]:
        print_info("No active loans or reservations for this book.")
    pause()
