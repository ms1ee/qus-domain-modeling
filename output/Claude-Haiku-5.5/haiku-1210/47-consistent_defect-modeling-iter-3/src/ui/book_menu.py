"""Book management menus (administrator) and book search/status (shared)."""
from services.book_service import book_service
from services.borrow_service import borrow_service
from ui.console import MenuItem, ask_field, confirm, print_result, run_menu
from ui.formatters import print_book_detail, print_book_table, print_records
from utils.validators import validator


def run_book_management():
    run_menu("BOOK MANAGEMENT", [
        MenuItem("1", "a", "Add a new book", add_book_flow),
        MenuItem("2", "u", "Update book information", update_book_flow),
        MenuItem("3", "x", "Delete book", delete_book_flow),
        MenuItem("4", "s", "Search books", run_search_menu),
        MenuItem("5", "l", "List all books", list_all_books),
        MenuItem("6", "v", "View book status and circulation", show_book_status),
    ])


def add_book_flow():
    name = ask_field("Book title (1-30 characters)", validator.validate_book_name)
    bid = ask_field("Book ID (ISBN recommended)", validator.validate_book_id)
    author = ask_field("Author (1-20 characters)", validator.validate_author)
    category = ask_field("Category (1-10 characters)", validator.validate_category, optional=True)
    publisher = ask_field("Publisher (1-30 characters)", validator.validate_publisher, optional=True)
    pub_time = ask_field("Publication date YYYY-MM-DD", validator.validate_date, optional=True)
    stock = ask_field("Stock quantity (non-negative integer)", validator.validate_stock)
    ok, msg = book_service.add_book(name, bid, author, category, publisher, pub_time, int(stock))
    print_result(ok, msg)


def update_book_flow():
    bid = ask_field("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_result(False, f"No book found with ID '{bid}'.")
        return
    print_book_detail(book)
    print("  Press Enter to keep the current value of a field.")
    name = ask_field("New title", validator.validate_book_name, optional=True)
    author = ask_field("New author", validator.validate_author, optional=True)
    category = ask_field("New category", validator.validate_category, optional=True)
    publisher = ask_field("New publisher", validator.validate_publisher, optional=True)
    pub_time = ask_field("New publication date YYYY-MM-DD", validator.validate_date, optional=True)
    stock = ask_field("New stock quantity", validator.validate_stock, optional=True)
    if all(v is None for v in (name, author, category, publisher, pub_time, stock)):
        print("  No changes were entered.")
        return
    ok, msg = book_service.update_book(
        bid,
        book_name=name,
        auth=author,
        category=category,
        publisher=publisher,
        publish_time=pub_time,
        num_storage=int(stock) if stock is not None else None,
    )
    print_result(ok, msg)


def delete_book_flow():
    bid = ask_field("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_result(False, f"No book found with ID '{bid}'.")
        return
    if not confirm(f"Delete '{book.book_name}' (ID: {bid})? This cannot be undone."):
        print("  Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(bid)
    print_result(ok, msg)


def run_search_menu():
    run_menu("SEARCH BOOKS", [
        MenuItem("1", "t", "Search by title (partial match)", _search_title),
        MenuItem("2", "o", "Search by author (exact match)", _search_author),
        MenuItem("3", "c", "Filter by category", _search_category),
        MenuItem("4", "i", "Search by book ID (exact)", _search_id),
        MenuItem("5", "p", "Search by publisher", _search_publisher),
    ])


def _search_title():
    keyword = ask_field("Title keyword", validator.validate_book_name)
    print_book_table(book_service.search_by_title(keyword))


def _search_author():
    author = ask_field("Author name", validator.validate_author)
    print_book_table(book_service.search_by_author(author))


def _search_category():
    category = ask_field("Category", validator.validate_category)
    print_book_table(book_service.search_by_category(category))


def _search_id():
    bid = ask_field("Book ID", validator.validate_book_id)
    print_book_table(book_service.search_by_id(bid))


def _search_publisher():
    publisher = ask_field("Publisher", validator.validate_publisher)
    print_book_table(book_service.search_by_publisher(publisher))


def list_all_books():
    print_book_table(book_service.get_all_books())


def show_book_status():
    bid = ask_field("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_result(False, f"No book found with ID '{bid}'.")
        return
    print_book_detail(book)
    print_records("Current loans", borrow_service.get_book_loans(bid), show_student=True)
    print_records("Reservation queue", borrow_service.get_book_reservations(bid), show_student=True)
