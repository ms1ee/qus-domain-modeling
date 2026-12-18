"""Book management menu (administrator) and book query helpers (all users)."""

from services.book_service import book_service
from ui.console import pause, print_header, print_table, prompt_confirm, prompt_int, prompt_text, read_input
from ui.menu import MenuItem, run_menu
from utils.validators import validator


def print_books(books):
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
            book.num_bookinged,
        ]
        for book in books
    ]
    print_table(
        ["Book ID", "Title", "Author", "Category", "Publisher", "Published", "Stock", "Available", "Reserved"],
        rows,
    )


def print_book_details(book):
    print(f"  Book ID      : {book.book_id}")
    print(f"  Title        : {book.book_name}")
    print(f"  Author       : {book.author}")
    print(f"  Category     : {book.category or '-'}")
    print(f"  Publisher    : {book.publisher or '-'}")
    print(f"  Published    : {book.publish_time or '-'}")
    print(f"  Stock        : {book.num_storage}")
    print(f"  Available    : {book.num_can_borrow}")
    print(f"  Reservations : {book.num_bookinged}")


def run_book_menu():
    items = [
        MenuItem("Add a book", _add_book, "a", admin_only=True),
        MenuItem("Modify book information", _modify_book, "m", admin_only=True),
        MenuItem("Delete a book", _delete_book, "d", admin_only=True),
        MenuItem("Search books", search_books_interactive, "s"),
        MenuItem("Book status and circulation", show_book_status, "t"),
        MenuItem("List all books", _list_books, "l"),
    ]
    run_menu("BOOK MANAGEMENT", items, back_label="Back to previous menu")


def _add_book():
    print_header("ADD A BOOK")
    book_name = prompt_text("Book title", validate=validator.validate_book_name, max_length=30)
    book_id = prompt_text("Book ID (ISBN recommended)", validate=validator.validate_book_id)
    author = prompt_text("Author", validate=validator.validate_author, max_length=20)
    category = prompt_text("Category (optional)", validate=validator.validate_category,
                           allow_empty=True, max_length=10)
    publisher = prompt_text("Publisher (optional)", validate=validator.validate_publisher,
                            allow_empty=True, max_length=30)
    publish_time = prompt_text("Publication date YYYY-MM-DD (optional)",
                               validate=validator.validate_date, allow_empty=True)
    stock = prompt_int("Stock quantity", minimum=0, maximum=1000000)
    ok, message = book_service.add_book(
        book_name,
        book_id,
        author,
        category or None,
        publisher or None,
        publish_time or None,
        stock,
    )
    print(message)


def _modify_book():
    book_id = prompt_text("Book ID to modify", validate=validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    while True:
        print_header(f"MODIFY BOOK {book.book_id}")
        print_book_details(book)
        print("\n  1. Title")
        print("  2. Author")
        print("  3. Category (empty to clear)")
        print("  4. Publisher (empty to clear)")
        print("  5. Publication date (empty to clear)")
        print("  6. Stock quantity")
        print("  0. Finish")
        choice = read_input("Select the field to change: ")
        if choice in ("0", ""):
            return
        if choice == "1":
            value = prompt_text("New title", validate=validator.validate_book_name, max_length=30)
            ok, message = book_service.update_book(book.book_id, book_name=value)
        elif choice == "2":
            value = prompt_text("New author", validate=validator.validate_author, max_length=20)
            ok, message = book_service.update_book(book.book_id, auth=value)
        elif choice == "3":
            value = prompt_text("New category", validate=validator.validate_category,
                                allow_empty=True, max_length=10)
            ok, message = book_service.update_book(book.book_id, category=value)
        elif choice == "4":
            value = prompt_text("New publisher", validate=validator.validate_publisher,
                                allow_empty=True, max_length=30)
            ok, message = book_service.update_book(book.book_id, publisher=value)
        elif choice == "5":
            value = prompt_text("New publication date YYYY-MM-DD", validate=validator.validate_date,
                                allow_empty=True)
            ok, message = book_service.update_book(book.book_id, publish_time=value)
        elif choice == "6":
            value = prompt_int("New stock quantity", minimum=0, maximum=1000000)
            ok, message = book_service.update_book(book.book_id, num_storage=value)
        else:
            print("Invalid option. Please try again.")
            continue
        print(message)
        book = book_service.get_book_by_id(book.book_id) or book


def _delete_book():
    book_id = prompt_text("Book ID to delete", validate=validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    print_book_details(book)
    if not prompt_confirm(f"Are you sure you want to delete '{book.book_name}'? This cannot be undone"):
        print("Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book.book_id)
    print(message)


def _list_books():
    books = book_service.get_all_books()
    print_header(f"ALL BOOKS ({len(books)})")
    print_books(books)
    pause()


def search_books_interactive():
    """Multi-condition search: fill in any criteria (combined with AND)."""
    print_header("BOOK SEARCH")
    print("Enter one or more criteria; leave a field empty to skip it.")
    print("Title is a fuzzy match; the other criteria must match exactly.")
    title = prompt_text("Title keyword", allow_empty=True, max_length=30)
    author = prompt_text("Author (exact)", allow_empty=True, max_length=20)
    category = prompt_text("Category (exact)", allow_empty=True, max_length=10)
    book_id = prompt_text("Book ID (exact)", allow_empty=True, max_length=30)
    publisher = prompt_text("Publisher (exact)", allow_empty=True, max_length=30)
    if not any([title, author, category, book_id, publisher]):
        print("Error: please enter at least one search criterion.")
        return
    books = book_service.search_books(
        title=title or None,
        author=author or None,
        category=category or None,
        book_id=book_id or None,
        publisher=publisher or None,
    )
    print(f"{len(books)} book(s) found.")
    print_books(books)
    pause()


def show_book_status():
    book_id = prompt_text("Book ID", validate=validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        print("Book not found.")
        return
    print_header("BOOK STATUS")
    print_book_details(status["book"])
    print(f"  Active loans : {len(status['borrowers'])}")
    print("  Borrowed by  : " + (", ".join(status["borrowers"]) if status["borrowers"] else "-"))
    reservations = status["reservations"]
    print("  Queue        : " + (
        ", ".join(f"#{position} {student}" for student, position in reservations) if reservations else "-"
    ))
    pause()
