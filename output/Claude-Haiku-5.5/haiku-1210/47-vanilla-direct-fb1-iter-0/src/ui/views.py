"""Shared views: book search, book status and circulation history output."""

from services.book_service import book_service
from ui.console import ask, print_table, print_title, show_result
from utils.validators import validator

SEARCH_CRITERIA = {
    "1": ("title", "Title (fuzzy match)"),
    "2": ("author", "Author (exact match)"),
    "3": ("category", "Category (filter)"),
    "4": ("book_id", "Book ID (exact match)"),
    "5": ("publisher", "Publisher (exact match)"),
}

BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher",
                "Pub. Date", "Stock", "Available", "Reserved"]


def print_book_table(books):
    rows = [
        (b["BookId"], b["BookName"], b["Auth"], b["Category"], b["Publisher"],
         b["PublishTime"], b["NumStorage"], b["NumCanBorrow"], b["NumBookinged"])
        for b in books
    ]
    print_table(BOOK_HEADERS, rows)


def search_books_flow():
    print_title("Book Search")
    for key, (_criterion, label) in SEARCH_CRITERIA.items():
        print(f"  [{key}] {label}")
    choice = ask(
        "Select a search criterion (1-5)",
        lambda v: (v in SEARCH_CRITERIA, "Please enter a number from 1 to 5."),
    )
    criterion = SEARCH_CRITERIA[choice][0]
    keyword = ask("Enter keyword")
    results = book_service.search_books(criterion, keyword)
    print_title(f"Search results: {len(results)} book(s)")
    print_book_table(results)


def book_status_flow(is_admin=False):
    book_id = ask("Enter book ID", validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        show_result(False, f"Book ID '{book_id}' was not found.")
        return
    book = status["book"]
    print_title(f"Book Status: {book['BookName']}")
    print(f"  Book ID     : {book['BookId']}")
    print(f"  Author      : {book['Auth']}")
    print(f"  Category    : {book['Category'] or '-'}")
    print(f"  Publisher   : {book['Publisher'] or '-'}")
    print(f"  Pub. date   : {book['PublishTime'] or '-'}")
    print(f"  Total copies: {book['NumStorage']}")
    print(f"  Available   : {book['NumCanBorrow']}")
    print(f"  On loan     : {status['on_loan']}")
    print(f"  Reservations: {book['NumBookinged']}")
    if is_admin:
        print_title("Current loans")
        print_table(["Student ID", "Name", "Borrowed On"],
                    [(l["StudentId"], l["Name"], l["BorrowTime"]) for l in status["loans"]])
        print_title("Reservation queue")
        print_table(["Queue No.", "Student ID", "Name"],
                    [(q["BookingState"], q["StudentId"], q["Name"]) for q in status["queue"]])
    else:
        print(f"  Readers currently holding a copy: {len(status['loans'])}")
        print(f"  Readers waiting in the queue    : {len(status['queue'])}")


def print_history(history):
    if history is None:
        show_result(False, "Unable to load circulation records right now.")
        return
    print_title(f"Currently borrowed ({len(history['borrowed'])})")
    print_table(
        ["Book ID", "Title", "Borrowed On", "Due Date", "Status"],
        [(h["BookId"], h["BookName"], h["BorrowTime"], h["due_date"],
          "OVERDUE" if h["overdue"] else "On time") for h in history["borrowed"]],
    )
    print_title(f"Reservations ({len(history['reserved'])})")
    print_table(
        ["Book ID", "Title", "Queue No.", "Reserved On"],
        [(h["BookId"], h["BookName"], h["BookingState"], h["BorrowTime"])
         for h in history["reserved"]],
    )
    print_title(f"Returned ({len(history['returned'])})")
    print_table(
        ["Book ID", "Title", "Borrowed On", "Returned On"],
        [(h["BookId"], h["BookName"], h["BorrowTime"], h["ReturnTime"])
         for h in history["returned"]],
    )
