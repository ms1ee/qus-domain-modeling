"""Book management, search and book status screens."""
from cli.menu import (
    Menu,
    MenuItem,
    ask_text,
    collect_fields,
    confirm,
    pause,
    print_error,
    print_header,
    print_info,
    print_success,
    read_input,
    require_admin,
)
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _fit(text, width):
    text = "" if text is None else str(text)
    return text if len(text) <= width else text[: width - 2] + ".."


def print_books_table(books):
    if not books:
        print_info("No matching books found.")
        return
    print(f"{'Book ID':<16}{'Title':<26}{'Author':<14}{'Category':<11}{'Stock':>6}{'Avail':>7}{'Resv':>6}")
    print("-" * 86)
    for b in books:
        print(f"{_fit(b.book_id, 15):<16}{_fit(b.book_name, 24):<26}{_fit(b.author, 12):<14}"
              f"{_fit(b.category or '-', 9):<11}{b.num_storage:>6}{b.num_can_borrow:>7}{b.num_booking:>6}")
    print(f"Total: {len(books)} book(s)")


def _print_book_detail(book):
    print(f"  Book ID     : {book.book_id}")
    print(f"  Title       : {book.book_name}")
    print(f"  Author      : {book.author}")
    print(f"  Category    : {book.category or '-'}")
    print(f"  Publisher   : {book.publisher or '-'}")
    print(f"  Published   : {book.publish_time or '-'}")
    print(f"  Stock       : {book.num_storage}")
    print(f"  Available   : {book.num_can_borrow}")
    print(f"  Reservations: {book.num_booking}")


def add_book_flow():
    if not require_admin():
        return None
    print_header("ADD NEW BOOK")
    print_info("Type 'cancel' at any prompt to abort.")
    book_id = ask_text("Book ID (ISBN recommended, 1-30 chars)", validator.validate_book_id)
    if book_id is None:
        return None
    if book_service.get_book_by_id(book_id) is not None:
        print_error(f"Book ID '{book_id}' already exists.")
        return None
    fields = collect_fields([
        ("book_name", "Book title (1-30 chars)", validator.validate_book_name, False),
        ("auth", "Author (1-20 chars)", validator.validate_author, False),
        ("category", "Category (optional, max 10 chars)", validator.validate_category, True),
        ("publisher", "Publisher (optional, max 30 chars)", validator.validate_publisher, True),
        ("publish_time", "Publication date (YYYY-MM-DD, optional)", validator.validate_publish_time, True),
        ("num_storage", "Stock quantity (non-negative integer)", validator.validate_stock, False),
    ])
    if fields is None:
        return None
    ok, msg = book_service.add_book(
        fields["book_name"], book_id, fields["auth"],
        fields["category"] or None, fields["publisher"] or None,
        fields["publish_time"] or None, int(fields["num_storage"]),
    )
    if ok:
        print_success(msg)
    else:
        print_error(msg)
    return None


def update_book_flow():
    if not require_admin():
        return None
    book_id = ask_text("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return None
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return None
    print_header("CURRENT BOOK INFORMATION")
    _print_book_detail(book)
    print_info("Leave a field blank to keep its current value.")
    fields = collect_fields([
        ("book_name", "New title", validator.validate_book_name, True),
        ("auth", "New author", validator.validate_author, True),
        ("category", "New category", validator.validate_category, True),
        ("publisher", "New publisher", validator.validate_publisher, True),
        ("publish_time", "New publication date (YYYY-MM-DD)", validator.validate_publish_time, True),
        ("num_storage", "New stock quantity", validator.validate_stock, True),
    ])
    if fields is None:
        return None
    changes = {k: v for k, v in fields.items() if v}
    if not changes:
        print_info("No changes were made.")
        return None
    if "num_storage" in changes:
        changes["num_storage"] = int(changes["num_storage"])
    ok, msg = book_service.update_book(book_id, **changes)
    if ok:
        print_success(msg)
    else:
        print_error(msg)
    return None


def delete_book_flow():
    if not require_admin():
        return None
    book_id = ask_text("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return None
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return None
    _print_book_detail(book)
    if not confirm(f"Permanently delete '{book.book_name}' ({book_id})?"):
        print_info("Deletion cancelled.")
        return None
    ok, msg = book_service.delete_book(book_id)
    if ok:
        print_success(msg)
    else:
        print_error(msg)
    return None


def search_books_flow():
    print_header("SEARCH BOOKS")
    print("  [1] Title (partial match)")
    print("  [2] Author (exact match)")
    print("  [3] Category (filter)")
    print("  [4] Book ID (exact match)")
    print("  [5] Publisher (exact match)")
    choice = read_input("Choose search type: ").strip()
    criteria = {"1": "title", "2": "author", "3": "category", "4": "book_id", "5": "publisher"}
    if choice not in criteria:
        print_error("Invalid search type.")
        return None
    keyword = ask_text("Keyword", None)
    if keyword is None:
        return None
    if len(keyword) > 100:
        print_error("Keyword is too long (max 100 characters).")
        return None
    books = book_service.search_books(criteria[choice], keyword)
    print_books_table(books)
    pause()
    return None


def list_all_books_flow():
    books = book_service.get_all_books()
    print_header("ALL BOOKS")
    print_books_table(books)
    pause()
    return None


def book_status_flow():
    print_header("BOOK STATUS")
    book_id = ask_text("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print_error("Book not found.")
        return None
    _print_book_detail(status["book"])
    print("\n  Current borrowers:")
    if not status["borrowing"]:
        print("    (none)")
    for loan in status["borrowing"]:
        state = "OVERDUE" if loan.is_overdue else "on time"
        print(f"    {loan.student_id:<14} {_fit(loan.borrower_name, 16):<16} "
              f"borrowed {loan.borrow_time} due {loan.due_date} [{state}]")
    print("\n  Reservation queue:")
    if not status["reservations"]:
        print("    (empty)")
    for res in status["reservations"]:
        print(f"    #{res.queue_number}  {res.student_id:<14} {_fit(res.borrower_name, 16)}")
    pause()
    return None


def run_book_menu():
    if not require_admin():
        return None
    menu = Menu("BOOK MANAGEMENT", [
        MenuItem("1", "a", "Add a new book", add_book_flow),
        MenuItem("2", "u", "Update book information", update_book_flow),
        MenuItem("3", "d", "Delete a book (with confirmation)", delete_book_flow),
        MenuItem("4", "s", "Search books", search_books_flow),
        MenuItem("5", "l", "List all books", list_all_books_flow),
        MenuItem("6", "t", "Book status and circulation", book_status_flow),
    ])
    menu.run()
    return None
