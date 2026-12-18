"""Book management menu (administrator) and shared book search/status screens."""

from cli.console import (
    Menu,
    MenuItem,
    confirm_action,
    print_book_detail,
    print_books,
    print_result,
    print_title,
    prompt_text,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _require_admin() -> bool:
    if auth_service.require_admin():
        return True
    print("  Access denied: administrator privileges are required.")
    return False


def _add_book() -> None:
    if not _require_admin():
        return
    print_title("Add Book")
    name = prompt_text("Title (1-30 characters)", validator_fn=validator.validate_book_name, max_length=30)
    book_id = prompt_text("Book ID (ISBN recommended, max 30)", validator_fn=validator.validate_book_id, max_length=30)
    author = prompt_text("Author (1-20 characters)", validator_fn=validator.validate_author, max_length=20)
    category = prompt_text("Category (optional, max 10)", required=False,
                           validator_fn=validator.validate_category, max_length=10)
    publisher = prompt_text("Publisher (optional, max 30)", required=False,
                            validator_fn=validator.validate_publisher, max_length=30)
    publish_time = prompt_text("Publication date (YYYY-MM-DD, optional)", required=False,
                               validator_fn=validator.validate_optional_date, max_length=10)
    stock = prompt_text("Stock quantity (non-negative integer)",
                        validator_fn=validator.validate_non_negative_int, max_length=10)
    ok, message = book_service.add_book(
        name, book_id, author, category or None, publisher or None, publish_time or None, int(stock)
    )
    print_result(ok, message)


def _update_book() -> None:
    if not _require_admin():
        return
    print_title("Update Book Information")
    book_id = prompt_text("Book ID to update", validator_fn=validator.validate_book_id, max_length=30)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, "Book not found.")
        return
    print_books([book])
    print("  Leave a field blank to keep its current value.")
    changes = {}
    title = prompt_text("New title", required=False, validator_fn=validator.validate_book_name, max_length=30)
    if title:
        changes["book_name"] = title
    author = prompt_text("New author", required=False, validator_fn=validator.validate_author, max_length=20)
    if author:
        changes["author"] = author
    category = prompt_text("New category", required=False, validator_fn=validator.validate_category, max_length=10)
    if category:
        changes["category"] = category
    publisher = prompt_text("New publisher", required=False, validator_fn=validator.validate_publisher, max_length=30)
    if publisher:
        changes["publisher"] = publisher
    publish_time = prompt_text("New publication date (YYYY-MM-DD)", required=False,
                               validator_fn=validator.validate_optional_date, max_length=10)
    if publish_time:
        changes["publish_time"] = publish_time
    stock = prompt_text("New stock quantity", required=False,
                        validator_fn=validator.validate_non_negative_int, max_length=10)
    if stock:
        changes["num_storage"] = int(stock)
    if not changes:
        print("  No changes were entered.")
        return
    ok, message = book_service.update_book(book_id, **changes)
    print_result(ok, message)


def _delete_book() -> None:
    if not _require_admin():
        return
    print_title("Delete Book")
    book_id = prompt_text("Book ID to delete", validator_fn=validator.validate_book_id, max_length=30)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, "Book not found.")
        return
    print_books([book])
    if not confirm_action(f"WARNING: Deleting '{book.book_name}' ({book.book_id}) also removes its circulation history."):
        print("  Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    print_result(ok, message)


def _list_books() -> None:
    print_title("All Books")
    print_books(book_service.get_all_books())


SEARCH_FIELDS = {
    "title": "Title keyword (fuzzy match)",
    "author": "Author name (exact match)",
    "category": "Category (exact match)",
    "book_id": "Book ID (exact match)",
    "publisher": "Publisher (exact match)",
}


def _search_by(field: str) -> None:
    keyword = prompt_text(f"Enter {SEARCH_FIELDS[field]}", max_length=100)
    print_books(book_service.search_books(field, keyword))


def run_book_search() -> None:
    Menu(
        "Search Books",
        [
            MenuItem("t", "By title (fuzzy)", lambda: _search_by("title")),
            MenuItem("a", "By author (exact)", lambda: _search_by("author")),
            MenuItem("c", "By category", lambda: _search_by("category")),
            MenuItem("i", "By book ID (exact)", lambda: _search_by("book_id")),
            MenuItem("p", "By publisher", lambda: _search_by("publisher")),
        ],
        back_label="Back to previous menu",
    ).run()


def show_book_status() -> None:
    print_title("Book Status Query")
    book_id = prompt_text("Book ID", validator_fn=validator.validate_book_id, max_length=30)
    detail = borrow_service.get_book_circulation_status(book_id)
    print_book_detail(detail)


def run_book_management() -> None:
    if not _require_admin():
        return
    Menu(
        "Book Management",
        [
            MenuItem("a", "Add a book", _add_book),
            MenuItem("u", "Update book information", _update_book),
            MenuItem("d", "Delete a book", _delete_book),
            MenuItem("s", "Search books", run_book_search),
            MenuItem("l", "List all books", _list_books),
            MenuItem("t", "Book status query", show_book_status),
        ],
        back_label="Back to administrator menu",
    ).run()
