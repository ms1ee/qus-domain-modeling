"""Book search and book status display shared by several menus."""
from cli.console import ask, pause, print_header, print_table
from models.entities import Book
from services.book_service import book_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("Auth", "Author"),
    ("Category", "Category"),
    ("Publisher", "Publisher"),
    ("PublishTime", "Published"),
    ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"),
    ("NumBookinged", "Reserved"),
]


def book_to_row(book: Book) -> dict:
    return {
        "BookId": book.book_id,
        "BookName": book.book_name,
        "Auth": book.author,
        "Category": book.category or "",
        "Publisher": book.publisher or "",
        "PublishTime": book.publish_time or "",
        "NumStorage": book.num_storage,
        "NumCanBorrow": book.num_can_borrow,
        "NumBookinged": book.num_bookinged,
    }


def search_books_interactive() -> None:
    print_header("BOOK SEARCH (Enter skips a condition; all entered conditions must match)")
    fields = [
        ("title", "Title keyword (fuzzy match)"),
        ("author", "Author (exact match)"),
        ("category", "Category (exact match)"),
        ("book_id", "Book ID (exact match)"),
        ("publisher", "Publisher (exact match)"),
    ]
    criteria = {}
    for key, label in fields:
        value = ask(label, validator.validate_search_term, optional=True)
        if value is None:
            print("Search cancelled.")
            return
        if value:
            criteria[key] = value
    books = book_service.search_books(**criteria)
    print_table([book_to_row(book) for book in books], BOOK_COLUMNS)
    pause()


def show_book_status(book_id: str) -> None:
    status = book_service.get_book_status(book_id)
    if status is None:
        print("Book not found.")
        return
    book = status["book"]
    print_header(f"BOOK STATUS: {book.book_name}")
    print(f"  Book ID      : {book.book_id}")
    print(f"  Author       : {book.author}")
    print(f"  Category     : {book.category or '-'}")
    print(f"  Publisher    : {book.publisher or '-'}")
    print(f"  Published    : {book.publish_time or '-'}")
    print(f"  Stock        : {book.num_storage}")
    print(f"  Available    : {book.num_can_borrow}")
    print(f"  Reservations : {book.num_bookinged}")
    print("\n  Current borrowers:")
    print_table(status["borrowers"], [("StudentId", "Student ID"), ("Name", "Name"),
                                       ("BorrowTime", "Borrowed on")])
    print("\n  Reservation queue:")
    print_table(status["queue"], [("BookingState", "Queue No."), ("StudentId", "Student ID"),
                                   ("Name", "Name")])
    pause()
