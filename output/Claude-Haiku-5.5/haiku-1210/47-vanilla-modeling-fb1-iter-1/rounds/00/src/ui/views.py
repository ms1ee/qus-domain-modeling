"""Shared display helpers for books and circulation records."""
from dataclasses import asdict

from services.book_service import book_service
from services.query_service import query_service
from ui.console import ask, cancelled, pause, print_table, print_title

BOOK_COLUMNS = [
    ("bookId", "Book ID"), ("bookName", "Title"), ("author", "Author"),
    ("category", "Category"), ("publisher", "Publisher"), ("publishTime", "Published"),
    ("numStorage", "Stock"), ("numCanBorrow", "Available"), ("numBookinged", "Reserved"),
]
LOAN_COLUMNS = [
    ("studentId", "Student ID"), ("bookId", "Book ID"), ("bookName", "Title"),
    ("borrowTime", "Borrowed"), ("dueDate", "Due"), ("overdue", "Overdue"),
]
HISTORY_COLUMNS = [
    ("bookId", "Book ID"), ("bookName", "Title"), ("borrowTime", "Borrowed"),
    ("dueDate", "Due"), ("returnTime", "Returned"),
]
RESERVATION_COLUMNS = [
    ("bookId", "Book ID"), ("bookName", "Title"), ("bookingState", "Queue #"),
]
QUEUE_COLUMNS = [
    ("studentId", "Student ID"), ("bookingState", "Queue #"),
]


def to_dicts(objects):
    return [asdict(obj) for obj in objects]


def show_books(books):
    if not books:
        print("No books found.")
        return
    print_table(to_dicts(books), BOOK_COLUMNS)


def search_books_flow():
    print_title("Book Search")
    print("Leave a field blank to skip it. Filled fields are combined (AND).")
    title = ask("Title keyword (fuzzy match): ")
    author = ask("Author (exact): ")
    category = ask("Category (exact): ")
    book_id = ask("Book ID (exact): ")
    publisher = ask("Publisher (exact): ")
    results = book_service.search_books(title=title, author=author, category=category,
                                        book_id=book_id, publisher=publisher)
    print(f"Found {len(results)} book(s).")
    show_books(results)
    pause()


def book_status_flow():
    print_title("Book Status")
    book_id = ask("Book ID: ")
    if not book_id:
        cancelled()
        return
    status = query_service.get_book_status(book_id)
    if status is None:
        print("Book not found, or the database is unavailable.")
        pause()
        return
    book = status["book"]
    print(f"Book ID   : {book.bookId}")
    print(f"Title     : {book.bookName}")
    print(f"Author    : {book.author}")
    print(f"Category  : {book.category or '-'}")
    print(f"Publisher : {book.publisher or '-'}")
    print(f"Published : {book.publishTime or '-'}")
    print(f"Stock     : {book.numStorage}   Available: {book.numCanBorrow}   Reserved: {book.numBookinged}")
    print("\nCurrent loans:")
    print_table(status["active_loans"], LOAN_COLUMNS)
    print("\nReservation queue:")
    print_table(status["reservations"], QUEUE_COLUMNS)
    print(f"\nReturned records: {status['returned_count']}")
    pause()
