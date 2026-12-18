"""Book management screens (administrator) and shared book display helpers."""
from cli.console import ask_text, confirm, print_table
from cli.menu import Menu
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator


def print_books(books) -> None:
    print_table(
        ["Title", "Book ID", "Author", "Category", "Publisher", "Published", "Stock", "Available", "Reserved"],
        [
            [b.book_name, b.book_id, b.auth, b.category or "-", b.publisher or "-",
             b.publish_time or "-", b.num_storage, b.num_can_borrow, b.num_booked]
            for b in books
        ],
    )


def print_book_details(book) -> None:
    print(f"\n  Title        : {book.book_name}")
    print(f"  Book ID      : {book.book_id}")
    print(f"  Author       : {book.auth}")
    print(f"  Category     : {book.category or '-'}")
    print(f"  Publisher    : {book.publisher or '-'}")
    print(f"  Publication  : {book.publish_time or '-'}")
    print(f"  Stock        : {book.num_storage}")
    print(f"  Available    : {book.num_can_borrow}")
    print(f"  Reservations : {book.num_booked}")


def add_book_flow() -> None:
    print("\n--- Add a new book (type /cancel to abort) ---")
    book_id = ask_text("Book ID / ISBN (1-30 chars)", validator.validate_book_id)
    if book_service.get_book_by_id(book_id) is not None:
        print(f"  Error: book ID '{book_id}' already exists.")
        return
    title = ask_text("Book title (1-30 chars)", validator.validate_book_name)
    author = ask_text("Author (1-20 chars)", validator.validate_author)
    category = ask_text("Category (optional, 1-10 chars)", validator.validate_category, optional=True)
    publisher = ask_text("Publisher (optional, 1-30 chars)", validator.validate_publisher, optional=True)
    publish_time = ask_text("Publication date YYYY-MM-DD (optional)", validator.validate_optional_date, optional=True)
    stock = ask_text("Stock quantity (non-negative integer)", validator.validate_stock)
    _, message = book_service.add_book(
        title, book_id, author, category or None, publisher or None, publish_time or None, int(stock)
    )
    print(f"  {message}")


def list_books_flow() -> None:
    print_books(book_service.get_all_books())


def search_books_flow() -> None:
    print("  Leave a field empty to skip it. At least one condition is required.")
    title = ask_text("Title keyword (fuzzy)", optional=True)
    author = ask_text("Author (exact)", optional=True)
    category = ask_text("Category (exact)", optional=True)
    publisher = ask_text("Publisher (exact)", optional=True)
    book_id = ask_text("Book ID (exact)", optional=True)
    if not any([title, author, category, publisher, book_id]):
        print("  Please enter at least one search condition.")
        return
    books = book_service.search_books(
        title=title, author=author, category=category, book_id=book_id, publisher=publisher
    )
    print(f"  Found {len(books)} book(s).")
    print_books(books)


def book_status_flow() -> None:
    book_id = ask_text("Book ID", validator.validate_book_id)
    info = borrow_service.get_book_circulation(book_id)
    if info["book"] is None:
        print(f"  No book found with ID {book_id}.")
        return
    print_book_details(info["book"])
    print("\n  Current loans:")
    print_table(
        ["Student ID", "Name", "Borrowed", "Due", "Status"],
        [[l["student_id"], l["user_name"], l["borrow_time"], l["due_date"],
          "OVERDUE" if l["overdue"] else "On time"] for l in info["loans"]],
    )
    print("\n  Reservation queue:")
    print_table(
        ["Position", "Student ID", "Name"],
        [[q["position"], q["student_id"], q["user_name"]] for q in info["queue"]],
    )


def update_book_flow() -> None:
    print("\n--- Update book information (press Enter to keep the current value) ---")
    book_id = ask_text("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print(f"  No book found with ID {book_id}.")
        return
    print_book_details(book)
    title = ask_text("New title", validator.validate_book_name, optional=True)
    author = ask_text("New author", validator.validate_author, optional=True)
    category = ask_text("New category", validator.validate_category, optional=True)
    publisher = ask_text("New publisher", validator.validate_publisher, optional=True)
    publish_time = ask_text("New publication date YYYY-MM-DD", validator.validate_optional_date, optional=True)
    stock = ask_text("New stock quantity", validator.validate_stock, optional=True)
    _, message = book_service.update_book(
        book_id,
        book_name=title or None,
        auth=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=stock or None,
    )
    print(f"  {message}")


def delete_book_flow() -> None:
    book_id = ask_text("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print(f"  No book found with ID {book_id}.")
        return
    print_book_details(book)
    if not confirm(f"Delete '{book.book_name}' ({book.book_id})? This cannot be undone."):
        print("  Deletion cancelled.")
        return
    _, message = book_service.delete_book(book_id)
    print(f"  {message}")


def run_book_menu() -> None:
    Menu(
        "BOOK MANAGEMENT",
        [
            ("1", "a", "Add a new book", add_book_flow),
            ("2", "l", "List all books", list_books_flow),
            ("3", "s", "Search books", search_books_flow),
            ("4", "v", "View book status and circulation", book_status_flow),
            ("5", "u", "Update book information", update_book_flow),
            ("6", "d", "Delete a book", delete_book_flow),
        ],
    ).run()
