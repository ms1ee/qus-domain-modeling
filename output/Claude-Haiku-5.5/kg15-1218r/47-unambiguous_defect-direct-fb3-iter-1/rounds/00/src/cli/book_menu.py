"""Administrator book management: add, update, delete, search and list."""

from cli.actions import book_status_flow, print_book_table, search_flow
from cli.console import ask, confirm, pause, print_banner
from cli.menu import MenuItem, MenuScreen
from services.book_service import book_service
from utils.validators import validator


def _optional_update(value):
    """Translate prompt input for an optional field: '' keeps, '-' clears."""
    if value == "":
        return None
    if value == "-":
        return ""
    return value


def add_book_flow():
    print_banner("Add Book")
    book_id = ask("Book ID (letters, digits, hyphens; max 30)", validator.validate_book_id)
    if book_id is None:
        return
    if book_service.get_book_by_id(book_id):
        print("  A book with this ID already exists. Use 'Update book' to change it.")
        pause()
        return
    title = ask("Title (max 30 characters)", validator.validate_book_title)
    if title is None:
        return
    author = ask("Author (max 20 characters)", validator.validate_author)
    if author is None:
        return
    category = ask("Category (optional, max 10)", validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask("Publisher (optional, max 30)", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_optional_date, optional=True)
    if publish_time is None:
        return
    stock = ask("Stock quantity", validator.validate_stock)
    if stock is None:
        return
    ok, msg = book_service.add_book(
        title, book_id, author, category or None, publisher or None,
        publish_time or None, int(stock),
    )
    print(f"  [{'SUCCESS' if ok else 'FAILED'}] {msg}")
    pause()


def update_book_flow():
    print_banner("Update Book")
    book_id = ask("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        pause()
        return
    print("  Press Enter to keep the current value. Type '-' to clear an optional field.")
    title = ask(f"Title [{book['BookName']}]", validator.validate_book_title, optional=True)
    if title is None:
        return
    author = ask(f"Author [{book['Auth']}]", validator.validate_author, optional=True)
    if author is None:
        return
    category = ask(f"Category [{book['Category'] or '-'}]", validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask(f"Publisher [{book['Publisher'] or '-'}]", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    publish_time = ask(
        f"Publication date [{book['PublishTime'] or '-'}]", validator.validate_optional_date, optional=True
    )
    if publish_time is None:
        return
    stock = ask(f"Stock quantity [{book['NumStorage']}]", validator.validate_stock, optional=True)
    if stock is None:
        return
    ok, msg = book_service.update_book(
        book_id,
        book_name=title or None,
        auth=author or None,
        category=_optional_update(category),
        publisher=_optional_update(publisher),
        publish_time=_optional_update(publish_time),
        num_storage=int(stock) if stock else None,
    )
    print(f"  [{'SUCCESS' if ok else 'FAILED'}] {msg}")
    pause()


def delete_book_flow():
    print_banner("Delete Book")
    book_id = ask("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        pause()
        return
    print(f"  Title: {book['BookName']}  Stock: {book['NumStorage']}  Reserved: {book['NumBookinged']}")
    if not confirm(f"Are you sure you want to permanently delete book {book_id}?"):
        print("  Deletion cancelled.")
        pause()
        return
    ok, msg = book_service.delete_book(book_id)
    print(f"  [{'SUCCESS' if ok else 'FAILED'}] {msg}")
    pause()


def list_books_flow():
    print_banner("All Books")
    print_book_table(book_service.get_all_books())
    pause()


class BookMenu(MenuScreen):
    """Book management menu."""

    title = "Book Management"

    def build_items(self):
        return [
            MenuItem("1", "a", "Add book", add_book_flow),
            MenuItem("2", "u", "Update book", update_book_flow),
            MenuItem("3", "d", "Delete book", delete_book_flow),
            MenuItem("4", "s", "Search books", search_flow),
            MenuItem("5", "l", "List all books", list_books_flow),
            MenuItem("6", "t", "Book status details", book_status_flow),
        ]
