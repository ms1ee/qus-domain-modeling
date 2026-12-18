"""Reusable book displays and interactive search/status screens."""
from cli.common import ask, print_table, print_title
from services.book_service import book_service
from services.query_service import query_service
from utils.validators import validator

BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher",
                "Publish date", "Stock", "Available", "Reserved"]

SEARCH_OPTIONS = {
    "1": ("title", "Title (fuzzy match)"),
    "2": ("author", "Author (exact)"),
    "3": ("category", "Category (exact)"),
    "4": ("id", "Book ID (exact)"),
    "5": ("publisher", "Publisher (exact)"),
}


def print_book_list(books):
    rows = [[b.book_id, b.book_name, b.auth, b.category, b.publisher, b.publish_time,
             b.num_storage, b.num_can_borrow, b.num_bookinged] for b in books]
    print_table(BOOK_HEADERS, rows)


def print_book_detail(book):
    fields = [
        ("Title", book.book_name),
        ("Book ID", book.book_id),
        ("Author", book.auth),
        ("Category", book.category),
        ("Publisher", book.publisher),
        ("Publish date", book.publish_time),
        ("Stock quantity", book.num_storage),
        ("Available to borrow", book.num_can_borrow),
        ("Reservations", book.num_bookinged),
    ]
    for label, value in fields:
        shown = "-" if value in (None, "") else value
        print(f"  {label:<20}: {shown}")


def search_books_interactive():
    print_title("BOOK SEARCH")
    for key, (_, label) in SEARCH_OPTIONS.items():
        print(f"  [{key}] {label}")
    choice = ask("Search by (1-5): ",
                 validator=lambda v: (v in SEARCH_OPTIONS, "Enter a number from 1 to 5."))
    keyword = ask("Keyword: ", validator=validator.validate_keyword)
    field = SEARCH_OPTIONS[choice][0]
    books = book_service.search_books(field, keyword)
    print(f"Found {len(books)} book(s).")
    print_book_list(books)


def book_status_interactive():
    print_title("BOOK STATUS")
    bid = ask("Book ID: ", validator=validator.validate_book_id)
    status = query_service.get_book_status(bid)
    if status is None:
        print("Book not found.")
        return
    print_book_detail(status["book"])
    print(f"\n  Total loans on record: {status['total_loans_ever']}")
    print("\nCurrent loans:")
    print_table(["Student ID", "Name", "Borrowed", "Due date", "Status"],
                [[l["StudentId"], l["Name"], l["BorrowTime"], l["due_date"],
                  "OVERDUE" if l["overdue"] else "On loan"] for l in status["active_loans"]])
    print("\nReservation queue:")
    print_table(["Queue no.", "Student ID", "Name"],
                [[r["queue_position"], r["StudentId"], r["Name"]] for r in status["reservations"]])
