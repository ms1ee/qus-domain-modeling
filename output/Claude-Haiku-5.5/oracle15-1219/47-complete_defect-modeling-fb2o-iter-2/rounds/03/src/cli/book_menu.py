"""Book management menus and flows, plus shared book/loan table printers."""

from cli import help_text
from cli.console import (
    Menu,
    MenuItem,
    confirm,
    pause,
    print_error,
    print_info,
    print_result,
    print_section,
    print_table,
    print_title,
    prompt_validated,
)
from cli.forms import collect_book_details
from services.book_service import book_service
from utils.validators import validator


def print_books(books) -> None:
    headers = ["Book ID", "Title", "Author", "Category", "Publisher", "Pub. date", "Stock", "Available", "Reserved"]
    rows = [
        [
            book.book_id,
            book.book_name,
            book.author,
            book.category or "-",
            book.publisher or "-",
            book.publish_time or "-",
            book.num_storage,
            book.num_can_borrow,
            book.num_booked,
        ]
        for book in books
    ]
    print_table(headers, rows)


def print_book_detail(book) -> None:
    print_section("Book details")
    print(f"Title      : {book.book_name}")
    print(f"Book ID    : {book.book_id}")
    print(f"Author     : {book.author}")
    print(f"Category   : {book.category or '-'}")
    print(f"Publisher  : {book.publisher or '-'}")
    print(f"Pub. date  : {book.publish_time or '-'}")
    print(f"Stock      : {book.num_storage}  (available {book.num_can_borrow}, on loan {book.num_on_loan})")
    print(f"Reserved   : {book.num_booked}")


def print_loans(rows, show_student: bool = False) -> None:
    headers = ["Student ID", "Book ID", "Title", "Borrowed", "Due", "Status"] if show_student else [
        "Book ID", "Title", "Borrowed", "Due", "Status",
    ]
    table = []
    for row in rows:
        values = [row.get("BookId"), row.get("BookName"), row.get("BorrowTime"), row.get("DueDate"), row.get("Status")]
        if show_student:
            values.insert(0, row.get("StudentId"))
        table.append(values)
    print_table(headers, table)


def print_queue(rows) -> None:
    headers = ["Queue", "Student ID", "Reserved on"]
    table = [[row.get("BookingState"), row.get("StudentId"), row.get("BorrowTime")] for row in rows]
    print_table(headers, table)


def search_books_flow() -> None:
    print_title("Search Books")
    print_info("Leave a field empty to skip it. Filled fields are combined (AND).")
    fields = {}
    criteria = [
        ("title", "Title keyword (partial match)", 30),
        ("author", "Author (exact)", 20),
        ("category", "Category (exact)", 10),
        ("book_id", "Book ID (exact)", 30),
        ("publisher", "Publisher (exact)", 30),
    ]
    for key, label, max_len in criteria:
        value = prompt_validated(
            label,
            lambda raw, name=label, limit=max_len: validator.validate_text(raw, name, limit, required=False),
            optional=True,
        )
        if value is None:
            print_info("Search cancelled.")
            pause()
            return
        if value:
            fields[key] = value
    books = book_service.search_books(**fields)
    print_section(f"Results ({len(books)})")
    print_books(books)
    pause()


def list_books_flow() -> None:
    print_title("All Books")
    print_books(book_service.get_all_books())
    pause()


def book_status_flow() -> None:
    print_title("Book Status")
    book_id = prompt_validated("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    status = book_service.get_book_status(book_id)
    if status is None:
        print_error("Book not found.")
        pause()
        return
    print_book_detail(status["book"])
    print_section(f"Currently on loan ({len(status['loans'])})")
    print_loans(status["loans"], show_student=True)
    print_section(f"Reservation queue ({len(status['queue'])})")
    print_queue(status["queue"])
    pause()


def add_book_flow() -> None:
    print_title("Add a Book")
    details = collect_book_details()
    if details is None:
        print_info("Operation cancelled.")
        pause()
        return
    ok, message = book_service.add_book(**details)
    print_result(ok, message)
    pause()


def update_book_flow() -> None:
    print_title("Update Book Information")
    book_id = prompt_validated("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        pause()
        return
    print_book_detail(book)
    print_info("Press Enter to keep the current value.")
    fields = [
        ("book_name", "New title", validator.validate_book_name),
        ("author", "New author", validator.validate_author),
        ("category", "New category", validator.validate_category),
        ("publisher", "New publisher", validator.validate_publisher),
        ("publish_time", "New publication date (YYYY-MM-DD)", validator.validate_optional_date),
        ("num_storage", "New stock quantity", validator.validate_stock),
    ]
    changes = {}
    for key, label, validate_fn in fields:
        value = prompt_validated(label, validate_fn, optional=True)
        if value is None:
            print_info("Update cancelled.")
            pause()
            return
        if value != "":
            changes[key] = value
    if not changes:
        print_info("Nothing changed.")
        pause()
        return
    ok, message = book_service.update_book(book_id, **changes)
    print_result(ok, message)
    pause()


def delete_book_flow() -> None:
    print_title("Delete a Book")
    book_id = prompt_validated("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        pause()
        return
    print_book_detail(book)
    if not confirm(f"Are you sure you want to delete '{book.book_name}' ({book.book_id})? This cannot be undone."):
        print_info("Deletion cancelled.")
        pause()
        return
    ok, message = book_service.delete_book(book.book_id)
    print_result(ok, message)
    pause()


def build_book_management_menu() -> Menu:
    items = [
        MenuItem("Add a book", add_book_flow, "a"),
        MenuItem("Update book information", update_book_flow, "e"),
        MenuItem("Delete a book", delete_book_flow, "d"),
        MenuItem("Search books", search_books_flow, "s"),
        MenuItem("Book status and circulation", book_status_flow, "k"),
        MenuItem("List all books", list_books_flow, "l"),
    ]
    return Menu(
        "Book Management",
        items,
        help_func=help_text.show_help_menu,
        back_label="Back to previous menu",
    )
