"""Book management (administrator) and book query functions shared with regular users."""
from services.auth_service import auth_service
from services.book_service import book_service
from ui.console import ask_field, confirm, print_error, print_header, print_info, show_result
from ui.display import print_book_details, print_book_table, print_loans, print_reservations
from ui.menu import Menu
from utils.validators import validator


def _require_admin():
    if not auth_service.has_permission("book_management"):
        print_error("Administrator privileges are required for this function.")
        return False
    return True


def _ask_book_id(label="Book ID"):
    return ask_field(label, validator.validate_book_id)


def add_book_flow():
    if not _require_admin():
        return None
    print_header("Add Book")
    title = ask_field("Book title (1-30 characters)", validator.validate_book_title)
    book_id = _ask_book_id()
    author = ask_field("Author (1-20 characters)", validator.validate_author)
    category = ask_field("Category (up to 10 characters)", validator.validate_category, optional=True)
    publisher = ask_field("Publisher (up to 30 characters)", validator.validate_publisher, optional=True)
    publish_time = ask_field("Publication date (YYYY-MM-DD)", validator.validate_optional_date, optional=True)
    stock = ask_field("Stock quantity", validator.validate_stock)
    ok, message = book_service.add_book(
        title, book_id, author,
        category or None, publisher or None, publish_time or None,
        validator.parse_int(stock),
    )
    show_result(ok, message)
    return None


def update_book_flow():
    if not _require_admin():
        return None
    print_header("Modify Book")
    book_id = _ask_book_id("Book ID to modify")
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return None
    print_book_details(book)
    print_info("Leave a field blank to keep its current value.")
    title = ask_field("New title", validator.validate_book_title, optional=True)
    author = ask_field("New author", validator.validate_author, optional=True)
    category = ask_field("New category", validator.validate_category, optional=True)
    publisher = ask_field("New publisher", validator.validate_publisher, optional=True)
    publish_time = ask_field("New publication date (YYYY-MM-DD)", validator.validate_optional_date, optional=True)
    stock = ask_field("New stock quantity", validator.validate_stock, optional=True)
    ok, message = book_service.update_book(
        book_id,
        book_name=title or None,
        auth=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=validator.parse_int(stock) if stock else None,
    )
    show_result(ok, message)
    return None


def delete_book_flow():
    if not _require_admin():
        return None
    print_header("Delete Book")
    book_id = _ask_book_id("Book ID to delete")
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return None
    print_book_details(book)
    if not confirm(f"Permanently delete '{book.book_name}' and its circulation records?"):
        print_info("Deletion cancelled.")
        return None
    ok, message = book_service.delete_book(book_id)
    show_result(ok, message)
    return None


def search_books_flow():
    print_header("Search Books")
    print("  1. Title (fuzzy, partial match)")
    print("  2. Author (exact match)")
    print("  3. Category (exact)")
    print("  4. Book ID (exact)")
    print("  5. Publisher (exact)")
    print("  6. List all books")
    choice = ask_field("Select search type", lambda v: (v in ("1", "2", "3", "4", "5", "6"), "Enter a number from 1 to 6."))
    criteria = {}
    if choice == "1":
        criteria["title"] = ask_field("Title keyword", validator.validate_book_title)
    elif choice == "2":
        criteria["author"] = ask_field("Author name", validator.validate_author)
    elif choice == "3":
        criteria["category"] = ask_field("Category", validator.validate_category)
    elif choice == "4":
        criteria["book_id"] = _ask_book_id()
    elif choice == "5":
        criteria["publisher"] = ask_field("Publisher", validator.validate_publisher)
    if choice == "6":
        books = book_service.get_all_books()
    else:
        books = book_service.search_books(**criteria)
    print_book_table(books)
    return None


def list_books_flow():
    print_header("All Books")
    print_book_table(book_service.get_all_books())
    return None


def book_status_flow():
    print_header("Book Status")
    book_id = _ask_book_id()
    status = book_service.get_book_status(book_id)
    if status is None:
        print_error("Book not found or status unavailable.")
        return None
    print_book_details(status["book"])
    print_info(f"Total loan records: {status['total_loans']}")
    print_info("Active loans:")
    print_loans(status["active_loans"])
    print_info("Reservation queue:")
    print_reservations(status["reservations"])
    return None


def run_book_menu():
    if not _require_admin():
        return None
    menu = Menu("Book Management", back_label="Back to administrator menu")
    menu.add_item("Add a book", add_book_flow, "a")
    menu.add_item("Modify book information", update_book_flow, "m")
    menu.add_item("Delete a book", delete_book_flow, "x")
    menu.add_item("Search books", search_books_flow, "s")
    menu.add_item("List all books", list_books_flow, "l")
    menu.add_item("Book status and circulation", book_status_flow, "d")
    return menu.run()
