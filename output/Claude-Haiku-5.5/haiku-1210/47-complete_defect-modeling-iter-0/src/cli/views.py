"""Shared display helpers and flows used by the user and administrator menus."""
from cli.console import ask_valid, print_header, print_table
from services.book_service import book_service
from services.borrow_service import calculate_due_date, is_overdue, borrow_service
from utils.validators import validator

BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher", "Publish Date", "Stock", "Available", "Reserved"]


def print_books(books):
    rows = [
        [b.book_id, b.book_name, b.author, b.category or "-", b.publisher or "-",
         b.publish_time or "-", b.num_storage, b.num_can_borrow, b.num_booked]
        for b in books
    ]
    print_table(BOOK_HEADERS, rows)


def print_book_detail(book):
    print(f"  Book ID      : {book.book_id}")
    print(f"  Title        : {book.book_name}")
    print(f"  Author       : {book.author}")
    print(f"  Category     : {book.category or '-'}")
    print(f"  Publisher    : {book.publisher or '-'}")
    print(f"  Publish date : {book.publish_time or '-'}")
    print(f"  Stock        : {book.num_storage}")
    print(f"  Available    : {book.num_can_borrow}")
    print(f"  Reservations : {book.num_booked}")


def _due_text(borrow_time):
    try:
        return calculate_due_date(borrow_time).isoformat()
    except ValueError:
        return "-"


def print_loans(records):
    rows = []
    for record in records:
        status = "OVERDUE" if is_overdue(record) else "On loan"
        rows.append([record.book_id, record.book_name or "-", record.student_id,
                     record.borrow_time, _due_text(record.borrow_time), status])
    print_table(["Book ID", "Title", "Student ID", "Borrow Date", "Due Date", "Status"], rows)


def print_reservations(records):
    rows = [[r.booking_state, r.book_id, r.book_name or "-", r.student_id, r.borrow_time] for r in records]
    print_table(["Queue No.", "Book ID", "Title", "Student ID", "Reserved On"], rows)


def print_history(records):
    rows = [[r.book_id, r.book_name or "-", r.borrow_time, r.return_time or "-"] for r in records]
    print_table(["Book ID", "Title", "Borrowed On", "Returned On"], rows)


def _optional_search(prompt):
    return ask_valid(prompt, validator.validate_search_text, optional=True)


def book_search_flow():
    """Multi-condition book search. Blank fields are ignored."""
    print_header("Book Search (leave a field blank to skip it)")
    title = _optional_search("Title keyword (fuzzy match): ")
    author = _optional_search("Author (exact match): ")
    category = _optional_search("Category (exact match): ")
    publisher = _optional_search("Publisher (exact match): ")
    book_id = _optional_search("Book ID (exact match): ")
    books = book_service.search_books(
        title=title, author=author, category=category, book_id=book_id, publisher=publisher
    )
    print_books(books)
    print(f"  {len(books)} book(s) found.")


def book_status_flow():
    print_header("Book Status")
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    status = borrow_service.get_book_circulation_status(book_id)
    if status is None:
        print("  Book not found.")
        return
    print_book_detail(status["book"])
    print("\n  Active loans:")
    print_loans(status["active_loans"])
    print("\n  Reservation queue:")
    print_reservations(status["queue"])
