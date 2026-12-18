"""Interactive flows shared by the regular user and administrator menus."""

from cli.console import ask, ask_password, pause, print_banner, print_table
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator

SEARCH_OPTIONS = [
    ("1", "Title (fuzzy match)", "title"),
    ("2", "Author (exact match)", "author"),
    ("3", "Category (exact match)", "category"),
    ("4", "Book ID (exact match)", "id"),
    ("5", "Publisher (exact match)", "publisher"),
]


def show_result(ok, message):
    print(f"  [{'SUCCESS' if ok else 'FAILED'}] {message}")
    pause()


def print_book_table(books):
    print_table(
        ["Book ID", "Title", "Author", "Category", "Publisher", "Published", "Stock", "Available", "Reserved"],
        [
            [
                b["BookId"], b["BookName"], b["Auth"], b["Category"], b["Publisher"],
                b["PublishTime"], b["NumStorage"], b["NumCanBorrow"], b["NumBookinged"],
            ]
            for b in books
        ],
    )


def register_flow():
    print_banner("User Registration")
    sid = ask("Student ID (4-20 letters/digits)", validator.validate_student_id)
    if sid is None:
        return
    name = ask("Name (1-20 characters)", validator.validate_name)
    if name is None:
        return
    password = ask_password("Password (6-20 characters, no spaces)", validator.validate_password)
    if password is None:
        return
    confirmation = ask_password("Confirm password")
    if confirmation is None:
        return
    if confirmation != password:
        show_result(False, "Passwords do not match.")
        return
    tel = ask("Contact phone or email (optional)", validator.validate_contact, optional=True)
    if tel is None:
        return
    ok, msg = user_service.register_user(sid, name, password, tel or None)
    show_result(ok, msg)


def _book_action(student_id, title, operation):
    print_banner(title)
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, msg = operation(student_id, book_id)
    show_result(ok, msg)


def borrow_flow(student_id):
    _book_action(student_id, "Borrow a Book", borrow_service.borrow_book)


def return_flow(student_id):
    _book_action(student_id, "Return a Book", borrow_service.return_book)


def reserve_flow(student_id):
    _book_action(student_id, "Reserve a Book", borrow_service.reserve_book)


def history_flow(student_id):
    data = borrow_service.get_user_circulation(student_id)
    print_banner(f"Circulation Record - {student_id}")
    print("Currently borrowed:")
    print_table(
        ["Book ID", "Title", "Borrowed", "Due date", "Status"],
        [
            [r["BookId"], r["BookName"], r["BorrowTime"], r["DueDate"],
             "OVERDUE" if r["Overdue"] else "On loan"]
            for r in data["current"]
        ],
    )
    print("\nReservations:")
    print_table(
        ["Book ID", "Title", "Queue No."],
        [[r["BookId"], r["BookName"], r["BookingState"]] for r in data["reservations"]],
    )
    print("\nReturned history:")
    print_table(
        ["Book ID", "Title", "Borrowed", "Returned"],
        [[r["BookId"], r["BookName"], r["BorrowTime"], r["ReturnTime"]] for r in data["history"]],
    )
    pause()


def search_flow():
    print_banner("Search Books")
    for key, label, _ in SEARCH_OPTIONS:
        print(f"  [{key}] {label}")
    keys = [key for key, _, _ in SEARCH_OPTIONS]
    choice = ask("Search by (1-5)", lambda v: (v in keys, "Enter a number from 1 to 5."))
    if choice is None:
        return
    mode = {key: m for key, _, m in SEARCH_OPTIONS}[choice]
    keyword = ask("Keyword", validator.validate_search_keyword)
    if keyword is None:
        return
    books = book_service.search_books(mode, keyword)
    print(f"  Found {len(books)} book(s).")
    print_book_table(books)
    pause()


def book_status_flow():
    print_banner("Book Status")
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    status = book_service.get_book_status(book_id)
    if status is None:
        print("  Book not found.")
        pause()
        return
    book = status["book"]
    print(f"  Title        : {book['BookName']}")
    print(f"  Book ID      : {book['BookId']}")
    print(f"  Author       : {book['Auth']}")
    print(f"  Category     : {book['Category'] or '-'}")
    print(f"  Publisher    : {book['Publisher'] or '-'}")
    print(f"  Published    : {book['PublishTime'] or '-'}")
    print(f"  Stock        : {book['NumStorage']}")
    print(f"  Available    : {book['NumCanBorrow']}")
    print(f"  Reserved     : {book['NumBookinged']}")
    print(f"  Status       : {status['availability']}")
    print("\nActive loans:")
    print_table(
        ["Student ID", "Name", "Borrowed", "Due date"],
        [
            [r["StudentId"], r["Name"], r["BorrowTime"],
             (borrow_service.calculate_due_date(r["BorrowTime"]) or "-")]
            for r in status["active_loans"] if int(r["BorrowState"] or 0) == 1
        ],
    )
    print("\nReservation queue:")
    print_table(
        ["Queue No.", "Student ID", "Name"],
        [[r["BookingState"], r["StudentId"], r["Name"]] for r in status["reservation_queue"]],
    )
    pause()
