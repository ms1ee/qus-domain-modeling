"""Book management (administrator) and book search/status (shared with regular users)."""
from cli.console import (MenuOption, admin_required, ask, ask_confirm, ask_valid, print_error,
                         print_header, print_info, print_result, run_menu)
from services.book_service import book_service
from utils.validators import validator


def print_books(books) -> None:
    if not books:
        print_info("No books found.")
        return
    print(f"{'Book ID':<16}{'Title':<26}{'Author':<14}{'Category':<12}{'Total':>6}{'Avail':>7}{'Resv':>6}")
    print("-" * 87)
    for book in books:
        print(f"{book.book_id[:15]:<16}{book.title[:25]:<26}{book.author[:13]:<14}"
              f"{(book.category or '-')[:11]:<12}{book.stock_quantity:>6}"
              f"{book.available_quantity:>7}{book.reservation_count:>6}")


def print_book_detail(book) -> None:
    print(f"  Title        : {book.title}")
    print(f"  Book ID      : {book.book_id}")
    print(f"  Author       : {book.author}")
    print(f"  Category     : {book.category or '-'}")
    print(f"  Publisher    : {book.publisher or '-'}")
    print(f"  Publish date : {book.publish_time or '-'}")
    print(f"  Total copies : {book.stock_quantity}")
    print(f"  Available    : {book.available_quantity}")
    print(f"  Reservations : {book.reservation_count}")


def search_books_flow() -> None:
    print_header("Search Books")
    print_info("Leave a field empty to skip it. Filled fields are combined (AND).")
    title = ask_valid("Title keyword (fuzzy)", validator.validate_book_name, optional=True)
    if title is None:
        return
    author = ask_valid("Author (exact)", validator.validate_author, optional=True)
    if author is None:
        return
    category = ask_valid("Category (exact)", validator.validate_category, optional=True)
    if category is None:
        return
    book_id = ask_valid("Book ID (exact)", validator.validate_book_id, optional=True)
    if book_id is None:
        return
    publisher = ask_valid("Publisher (exact)", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    if not any([title, author, category, book_id, publisher]):
        print_error("Enter at least one search condition.")
        return
    books = book_service.search_books(title=title, author=author, category=category,
                                      book_id=book_id, publisher=publisher)
    print_books(books)


def book_status_flow() -> None:
    print_header("Book Status")
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    status = book_service.get_book_status(book_id)
    if status is None:
        print_error("Book not found.")
        return
    print_book_detail(status["book"])
    print(f"  Active loans : {status['active_loans']}")
    print(f"  Queue length : {status['reservations']}")
    print(f"  Returned     : {status['returned_records']} past record(s)")


def list_all_books() -> None:
    print_header("All Books")
    print_books(book_service.get_all_books())


@admin_required
def add_book_flow() -> None:
    print_header("Add a Book")
    title = ask_valid("Book title", validator.validate_book_name)
    if title is None:
        return
    book_id = ask_valid("Book ID (ISBN recommended)", validator.validate_book_id)
    if book_id is None:
        return
    author = ask_valid("Author", validator.validate_author)
    if author is None:
        return
    category = ask_valid("Category", validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask_valid("Publisher", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    publish_time = ask_valid("Publication date (YYYY-MM-DD)",
                             lambda v: validator.validate_date(v, required=False), optional=True)
    if publish_time is None:
        return
    stock = ask_valid("Stock quantity", validator.validate_quantity, optional=True)
    if stock is None:
        return
    ok, message = book_service.add_book(title, book_id, author, category, publisher,
                                        publish_time, stock or "0")
    print_result(ok, message)


@admin_required
def update_book_flow() -> None:
    print_header("Update Book Information")
    book_id = ask_valid("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    print_book_detail(book)
    print_info("Press Enter to keep the current value of a field.")
    title = ask_valid(f"New title [{book.title}]", validator.validate_book_name, optional=True)
    if title is None:
        return
    author = ask_valid(f"New author [{book.author}]", validator.validate_author, optional=True)
    if author is None:
        return
    category = ask_valid(f"New category [{book.category or '-'}]", validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask_valid(f"New publisher [{book.publisher or '-'}]", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    publish_time = ask_valid(f"New publication date [{book.publish_time or '-'}]",
                             lambda v: validator.validate_date(v, required=False), optional=True)
    if publish_time is None:
        return
    stock = ask_valid(f"New total copies [{book.stock_quantity}]", validator.validate_quantity, optional=True)
    if stock is None:
        return
    ok, message = book_service.update_book(
        book_id,
        book_name=title or None,
        auth=author or None,
        category=category if category != "" else None,
        publisher=publisher if publisher != "" else None,
        publish_time=publish_time if publish_time != "" else None,
        num_storage=stock or None,
    )
    print_result(ok, message)


@admin_required
def delete_book_flow() -> None:
    print_header("Delete a Book")
    book_id = ask_valid("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    print_book_detail(book)
    if not ask_confirm(f"Permanently delete '{book.title}' ({book.book_id})?"):
        print_info("Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    print_result(ok, message)


def run_book_menu() -> None:
    options = [
        MenuOption("List all books", list_all_books, "l"),
        MenuOption("Add a book", add_book_flow, "a"),
        MenuOption("Update book information", update_book_flow, "u"),
        MenuOption("Delete a book", delete_book_flow, "d"),
        MenuOption("Search books (multi-condition)", search_books_flow, "s"),
        MenuOption("Book status and circulation", book_status_flow, "t"),
    ]
    run_menu("Book Management", options)
