"""Book search, detail and status views shared by user and admin menus."""
from dataclasses import asdict

from cli.console import CANCEL_TOKEN, ask, ask_field, pause, print_error, print_header, print_info, print_table
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("book_id", "Book ID"),
    ("book_name", "Title"),
    ("author", "Author"),
    ("category", "Category"),
    ("publisher", "Publisher"),
    ("publish_time", "Published"),
    ("num_storage", "Stock"),
    ("num_can_borrow", "Available"),
    ("num_booking", "Reserved"),
]

LOAN_COLUMNS = [
    ("StudentId", "Student ID"),
    ("StudentName", "Name"),
    ("BorrowTime", "Borrowed"),
    ("ReturnTime", "Returned"),
]

RESERVATION_COLUMNS = [
    ("BookingState", "Queue #"),
    ("StudentId", "Student ID"),
    ("StudentName", "Name"),
    ("ReservedAt", "Reserved at"),
]


def print_books(books):
    print_table([asdict(book) for book in books], BOOK_COLUMNS)


def print_book_detail(book):
    status = "Available" if book.num_can_borrow > 0 else "Out of stock"
    details = [
        ("Title", book.book_name),
        ("Book ID", book.book_id),
        ("Author", book.author),
        ("Category", book.category),
        ("Publisher", book.publisher),
        ("Publication date", book.publish_time),
        ("Total stock", book.num_storage),
        ("Available copies", book.num_can_borrow),
        ("Reservations", book.num_booking),
        ("Status", status),
    ]
    for label, value in details:
        shown = "-" if value in (None, "") else value
        print(f"  {label:<18}: {shown}")


SEARCH_TYPES = {
    "1": ("Title (fuzzy match)", "search_by_title"),
    "2": ("Author (exact match)", "search_by_author"),
    "3": ("Category", "search_by_category"),
    "4": ("Book ID (exact match)", "search_by_book_id"),
    "5": ("Publisher", "search_by_publisher"),
}


def search_books_interactive():
    print_header("Book Search")
    for key, (label, _) in SEARCH_TYPES.items():
        print(f"  [{key}] {label}")
    choice = ask("Search type (1-5, /back to cancel): ").strip()
    if choice.lower() == CANCEL_TOKEN:
        return
    if choice not in SEARCH_TYPES:
        print_error("Invalid search type.")
        pause()
        return
    keyword = ask_field("Keyword", validator.validate_keyword)
    if keyword is None:
        return
    method = getattr(book_service, SEARCH_TYPES[choice][1])
    books = method(keyword)
    print_info(f"{len(books)} book(s) found.")
    print_books(books)
    pause()


def show_book_status():
    print_header("Book Status and Circulation")
    book_id = ask_field("Book ID (/back to cancel)", validator.validate_book_id)
    if book_id is None:
        return
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print_error("Book not found.")
        pause()
        return
    print_book_detail(status["book"])
    print("\n  Current loans:")
    print_table(status["loans"], LOAN_COLUMNS)
    print("\n  Reservation queue:")
    print_table(status["reservations"], RESERVATION_COLUMNS)
    pause()
