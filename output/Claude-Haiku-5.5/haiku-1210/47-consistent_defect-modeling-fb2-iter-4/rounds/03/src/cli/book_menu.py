"""Book management (administrator) and book queries (all users)."""
from cli.console import (
    confirm,
    ask_valid,
    print_header,
    print_menu,
    print_table,
    read_choice,
    run_menu,
    show_result,
)
from services.auth_service import auth_service
from services.book_service import book_service
from utils.validators import validator


def print_book_count_hint():
    print(f"  Books in catalogue: {len(book_service.get_all_books())}")


def print_books(books):
    if not books:
        print("  No books found.")
        return
    print_table(
        ["Book ID", "Title", "Author", "Category", "Publisher", "Published", "Stock", "Available", "Reserved"],
        [
            [
                b.book_id,
                b.book_name,
                b.author,
                b.category or "-",
                b.publisher or "-",
                b.publish_time or "-",
                b.num_storage,
                b.num_can_borrow,
                b.num_booked,
            ]
            for b in books
        ],
    )


def print_book_detail(book):
    print(f"  Book ID   : {book.book_id}")
    print(f"  Title     : {book.book_name}")
    print(f"  Author    : {book.author}")
    print(f"  Category  : {book.category or '-'}")
    print(f"  Publisher : {book.publisher or '-'}")
    print(f"  Published : {book.publish_time or '-'}")
    print(f"  Stock     : {book.num_storage}")
    print(f"  Available : {book.num_can_borrow}")
    print(f"  Reserved  : {book.num_booked}")


def add_book_action():
    title = ask_valid("Book title (1-30 characters)", validator.validate_book_name)
    book_id = ask_valid("Book ID (1-30 characters, letters/digits/hyphen)", validator.validate_book_id)
    author = ask_valid("Author (1-20 characters)", validator.validate_author)
    category = ask_valid("Category (optional, up to 10)", validator.validate_category, required=False)
    publisher = ask_valid("Publisher (optional, up to 30)", validator.validate_publisher, required=False)
    publish = ask_valid("Publication date YYYY-MM-DD (optional)", validator.validate_date, required=False)
    stock = ask_valid("Stock quantity (non-negative integer)", validator.validate_stock)
    ok, msg = book_service.add_book(
        title, book_id, author, category or None, publisher or None, publish or None, stock or 0
    )
    show_result(ok, msg)


def search_books_action():
    print_header("SEARCH BOOKS")
    print("  Enter one or more criteria (blank = skip). Criteria are combined.")
    title = ask_valid("Title keyword (fuzzy)", validator.validate_book_name, required=False)
    author = ask_valid("Author (exact)", validator.validate_author, required=False)
    category = ask_valid("Category (exact)", validator.validate_category, required=False)
    book_id = ask_valid("Book ID (exact)", validator.validate_book_id, required=False)
    publisher = ask_valid("Publisher (exact)", validator.validate_publisher, required=False)
    books = book_service.search_books(
        title=title or None,
        author=author or None,
        category=category or None,
        book_id=book_id or None,
        publisher=publisher or None,
    )
    print(f"  {len(books)} result(s) found.")
    print_books(books)


def update_book_action():
    book_id = ask_valid("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    print_book_detail(book)
    print("  Press Enter to keep the current value.")
    title = ask_valid(f"Title [{book.book_name}]", validator.validate_book_name, required=False)
    author = ask_valid(f"Author [{book.author}]", validator.validate_author, required=False)
    category = ask_valid(f"Category [{book.category or '-'}]", validator.validate_category, required=False)
    publisher = ask_valid(f"Publisher [{book.publisher or '-'}]", validator.validate_publisher, required=False)
    publish = ask_valid(f"Publication date [{book.publish_time or '-'}]", validator.validate_date, required=False)
    stock = ask_valid(f"Stock quantity [{book.num_storage}]", validator.validate_stock, required=False)
    if not any([title, author, category, publisher, publish, stock]):
        print("  No changes entered.")
        return
    ok, msg = book_service.update_book(
        book_id,
        book_name=title or None,
        author=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish or None,
        num_storage=stock or None,
    )
    show_result(ok, msg)


def delete_book_action():
    book_id = ask_valid("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    if not confirm(f"Delete book '{book.book_name}' ({book_id})? This cannot be undone"):
        print("  Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(book_id)
    show_result(ok, msg)


def book_status_action():
    book_id = ask_valid("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        show_result(False, "Book not found.")
        return
    print_header("BOOK STATUS")
    print_book_detail(status["book"])
    print(f"  Total circulations : {status['total_circulations']}")
    print("  Active loans:")
    if status["active_loans"]:
        print_table(
            ["Student ID", "Borrowed on"],
            [[r["student_id"], r["borrow_time"]] for r in status["active_loans"]],
        )
    else:
        print("    (none)")
    print("  Reservation queue:")
    if status["reservations"]:
        print_table(
            ["Queue no.", "Student ID"],
            [[r["queue_no"], r["student_id"]] for r in status["reservations"]],
        )
    else:
        print("    (none)")


def run_book_management():
    """Administrator book management menu."""
    if not auth_service.is_admin():
        print("  Access denied: administrator privileges are required.")
        return
    run_menu(
        "BOOK MANAGEMENT",
        [
            ("1", "Add a new book", add_book_action),
            ("2", "Search books", search_books_action),
            ("3", "Update book information", update_book_action),
            ("4", "Delete book", delete_book_action),
            ("5", "View book status and circulation", book_status_action),
        ],
    )
