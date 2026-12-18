"""Book listing, detail views, status display and the interactive search screen."""
from cli.common import ask, pause, print_rows, print_title
from services.book_service import book_service

BOOK_COLUMNS = [
    ("BookId", "Book ID", 14),
    ("BookName", "Title", 24),
    ("Auth", "Author", 14),
    ("Category", "Category", 10),
    ("Publisher", "Publisher", 16),
    ("PublishTime", "Published", 10),
    ("NumStorage", "Stock", 6),
    ("NumCanBorrow", "Available", 9),
    ("NumBookinged", "Reserved", 8),
]

LOAN_COLUMNS = [
    ("BookId", "Book ID", 14),
    ("BookName", "Title", 24),
    ("BorrowTime", "Borrowed", 11),
    ("DueDate", "Due date", 11),
    ("Overdue", "Overdue", 8),
]

RESERVATION_COLUMNS = [
    ("BookId", "Book ID", 14),
    ("BookName", "Title", 24),
    ("QueueNumber", "Queue #", 8),
]

HISTORY_COLUMNS = [
    ("BookId", "Book ID", 14),
    ("BookName", "Title", 24),
    ("BorrowTime", "Borrowed", 11),
    ("ReturnTime", "Returned", 11),
]

SEARCH_HANDLERS = {
    "1": ("Title (fuzzy)", book_service.search_by_title),
    "2": ("Author (exact)", book_service.search_by_author),
    "3": ("Category", book_service.search_by_category),
    "4": ("Book ID (exact)", book_service.search_by_book_id),
    "5": ("Publisher", book_service.search_by_publisher),
}


def print_books(books: list) -> None:
    print_rows([book.to_row() for book in books], BOOK_COLUMNS)


def print_book_detail(book) -> None:
    print(f"  Book ID      : {book.book_id}")
    print(f"  Title        : {book.book_name}")
    print(f"  Author       : {book.auth}")
    print(f"  Category     : {book.category or '-'}")
    print(f"  Publisher    : {book.publisher or '-'}")
    print(f"  Published    : {book.publish_time or '-'}")
    print(f"  Stock        : {book.num_storage}")
    print(f"  Available    : {book.num_can_borrow}")
    print(f"  Reserved     : {book.num_bookinged}")


def print_book_status(status: dict, show_borrowers: bool = True) -> None:
    print_title("BOOK STATUS")
    print_book_detail(status["book"])
    print("\nCurrent loans:")
    if show_borrowers:
        print_rows(status["borrowers"], [
            ("StudentId", "Student ID", 14),
            ("Name", "Name", 16),
            ("BorrowTime", "Borrowed", 11),
        ])
    else:
        print(f"  {len(status['borrowers'])} copy(ies) currently on loan.")
    print("\nReservation queue:")
    print_rows(status["reservations"], [
        ("QueueNumber", "Queue #", 8),
        ("StudentId", "Student ID", 14),
        ("Name", "Name", 16),
    ] if show_borrowers else [("QueueNumber", "Queue #", 8)])


def search_books_interactive() -> None:
    print_title("BOOK SEARCH")
    for key, (label, _) in SEARCH_HANDLERS.items():
        print(f"  [{key}] {label}")
    print("  [0] Cancel")
    choice = ask("Select search type: ")
    if choice in ("", "0"):
        return
    if choice not in SEARCH_HANDLERS:
        print("[Input error] Invalid search type.")
        return
    label, handler = SEARCH_HANDLERS[choice]
    keyword = ask(f"Enter {label.lower()}: ")
    if not keyword:
        print("[Input error] Search keyword cannot be empty.")
        return
    books = handler(keyword)
    print(f"\nFound {len(books)} book(s).")
    print_books(books)
    pause()
