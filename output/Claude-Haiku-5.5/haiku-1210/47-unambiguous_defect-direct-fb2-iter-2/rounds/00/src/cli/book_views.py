"""Book display and search screens shared by user and administrator menus."""
from services.book_service import book_service
from services.borrow_service import borrow_service
from cli.console import MenuItem, ask, print_result, print_table, print_title, run_menu

BOOK_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("Auth", "Author"),
    ("Category", "Category"),
    ("Publisher", "Publisher"),
    ("PublishTime", "Pub. date"),
    ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"),
    ("NumBookinged", "Reserved"),
]
LOAN_COLUMNS = [
    ("StudentId", "Student ID"),
    ("Name", "Name"),
    ("BorrowTime", "Borrow date"),
    ("DueDate", "Due date"),
    ("Status", "Status"),
]
QUEUE_COLUMNS = [
    ("BookingState", "Queue no."),
    ("StudentId", "Student ID"),
    ("Name", "Name"),
]


def print_books(rows):
    print_table(rows, BOOK_COLUMNS)


def _search(label, fetch):
    keyword = ask(label)
    if not keyword:
        print_result(False, "The search keyword cannot be empty.")
        return
    rows = fetch(keyword)
    print(f"  Found {len(rows)} book(s).")
    print_books(rows)


def _list_all():
    print_books(book_service.get_all_books())


def search_books_menu():
    items = [
        MenuItem("1", "Fuzzy search by title (partial match)",
                 lambda: _search("Title keyword", book_service.search_by_title), "t"),
        MenuItem("2", "Exact search by author",
                 lambda: _search("Author name (exact)", book_service.search_by_author), "a"),
        MenuItem("3", "Filter by category",
                 lambda: _search("Category (exact)", book_service.search_by_category), "c"),
        MenuItem("4", "Exact search by book ID",
                 lambda: _search("Book ID", book_service.search_by_book_id), "i"),
        MenuItem("5", "Search by publisher",
                 lambda: _search("Publisher (exact)", book_service.search_by_publisher), "p"),
        MenuItem("6", "List all books", _list_all, "l"),
    ]
    run_menu("Search Books", items, back_label="Back")


def book_status_flow():
    book_id = ask("Book ID")
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print_result(False, f"Book '{book_id}' was not found.")
        return
    book = status["book"]
    print_title(f"Book status: {book['BookName']}")
    print(f"  Book ID    : {book['BookId']}")
    print(f"  Author     : {book['Auth']}")
    print(f"  Category   : {book['Category'] or '-'}")
    print(f"  Publisher  : {book['Publisher'] or '-'}")
    print(f"  Pub. date  : {book['PublishTime'] or '-'}")
    print(f"  Stock      : {book['NumStorage']} total, {book['NumCanBorrow']} available")
    print(f"  Reserved   : {book['NumBookinged']}")
    print("\n  Current loans:")
    print_table(status["loans"], LOAN_COLUMNS)
    print("\n  Reservation queue:")
    print_table(status["queue"], QUEUE_COLUMNS)
