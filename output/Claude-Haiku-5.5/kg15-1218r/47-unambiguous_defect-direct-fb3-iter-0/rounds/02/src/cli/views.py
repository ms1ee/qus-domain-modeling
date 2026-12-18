"""Shared display helpers: book search, book status and circulation history."""
from cli.console import confirm, pause, print_header, print_table, prompt, read_valid
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 24), ("Auth", "Author", 12),
    ("Category", "Category", 10), ("Publisher", "Publisher", 14), ("PublishTime", "Published", 11),
    ("NumStorage", "Stock", 6), ("NumCanBorrow", "Avail", 6), ("NumBookinged", "Queue", 6),
]
HISTORY_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 24), ("BorrowTime", "Borrowed", 11),
    ("DueDate", "Due", 11), ("ReturnTime", "Returned", 11), ("Status", "Status", 20),
]
LOAN_COLUMNS = [
    ("StudentId", "Student ID", 14), ("BookId", "Book ID", 14), ("BookName", "Title", 24),
    ("BorrowTime", "Borrowed", 11), ("DueDate", "Due", 11), ("Status", "Status", 20),
]
SEARCH_FIELDS = {
    "1": ("title", "Title (fuzzy match)"),
    "2": ("author", "Author (exact match)"),
    "3": ("category", "Category (exact match)"),
    "4": ("publisher", "Publisher (exact match)"),
    "5": ("book_id", "Book ID (exact match)"),
}


def print_book_table(books):
    print_table(books, BOOK_COLUMNS)


def search_books_interactive():
    """Multi-condition book search. Conditions are combined with AND."""
    print_header("BOOK SEARCH")
    criteria = {}
    while True:
        print("  Search fields:")
        for key, (_, label) in SEARCH_FIELDS.items():
            print(f"    [{key}] {label}")
        if criteria:
            print(f"  Current conditions: {', '.join(criteria)}")
        choice = prompt("Choose a field to add (press Enter to run the search)")
        if choice == "":
            break
        if choice not in SEARCH_FIELDS:
            print("  Invalid choice.")
            continue
        field, label = SEARCH_FIELDS[choice]
        keyword = read_valid(f"Keyword for {label}", validator.validate_keyword)
        if keyword is not None:
            criteria[field] = keyword
    if not criteria:
        print("  No search conditions were given.")
        pause()
        return
    books = book_service.search_books(**criteria)
    print_book_table(books)
    pause()


def book_status_interactive():
    """Show detailed book information with its circulation status."""
    print_header("BOOK STATUS")
    book_id = read_valid("Book ID", validator.validate_book_id)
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
    print(f"  Total stock  : {book['NumStorage']}")
    print(f"  Available    : {book['NumCanBorrow']}")
    print(f"  Reservations : {book['NumBookinged']}")
    print("  Current loans:")
    if not status["loans"]:
        print("    (none)")
    for loan in status["loans"]:
        print(f"    - student {loan['StudentId']} since {loan['BorrowTime']}")
    print("  Reservation queue:")
    if not status["queue"]:
        print("    (empty)")
    for entry in status["queue"]:
        print(f"    {entry['BookingState']}. student {entry['StudentId']}")
    pause()


def print_history(student_id):
    """Display a user's loans, reservations and past records in separate sections."""
    rows = borrow_service.get_user_history(student_id)
    loans = [row for row in rows if row["BorrowState"] == 1]
    reservations = [row for row in rows if row["BorrowState"] != 1 and row["BookingState"] > 0]
    returned = [row for row in rows if row["BorrowState"] != 1 and row["BookingState"] == 0]
    print("\n  CURRENTLY BORROWED")
    print_table(loans, HISTORY_COLUMNS)
    print("\n  CURRENT RESERVATIONS")
    print_table(reservations, HISTORY_COLUMNS)
    print("\n  PAST RECORDS (returned)")
    print_table(returned, HISTORY_COLUMNS)


def print_loans(loans):
    print_table(loans, LOAN_COLUMNS)


def confirm_action(message):
    return confirm(message)
