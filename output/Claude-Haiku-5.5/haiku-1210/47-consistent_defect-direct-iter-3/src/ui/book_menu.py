"""Book management menus plus the search and status views shared with regular users."""
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from ui.console import ask, choose, confirm, press_enter, print_table, run_action
from ui.data_menu import run_data_menu
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("PublishTime", "Published"), ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]


def _ask_fields(steps):
    """steps: list of (key, label, validator, optional). Returns dict or None if cancelled."""
    result = {}
    for key, label, check, optional in steps:
        value = ask(label, check, optional=optional)
        if value is None:
            return None
        result[key] = value
    return result


def _add_flow():
    fields = _ask_fields([
        ("book_name", "Title", validator.validate_book_name, False),
        ("book_id", "Book ID (ISBN recommended)", validator.validate_book_id, False),
        ("auth", "Author", validator.validate_author, False),
        ("category", "Category (optional)", validator.validate_category, True),
        ("publisher", "Publisher (optional)", validator.validate_publisher, True),
        ("publish_time", "Publication date YYYY-MM-DD (optional)", validator.validate_publish_time, True),
        ("num_storage", "Stock quantity", validator.validate_stock, False),
    ])
    if fields is None:
        return
    ok, msg = book_service.add_book(
        fields["book_name"], fields["book_id"], fields["auth"],
        fields["category"] or None, fields["publisher"] or None,
        fields["publish_time"] or None, int(fields["num_storage"]),
    )
    print(f"  {msg}")


def _update_flow():
    bid = ask("Book ID to update", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  Book not found.")
        return
    print_table([book], BOOK_COLUMNS)
    specs = [
        ("book_name", "Title", "BookName", validator.validate_book_name),
        ("auth", "Author", "Auth", validator.validate_author),
        ("category", "Category", "Category", validator.validate_category),
        ("publisher", "Publisher", "Publisher", validator.validate_publisher),
        ("publish_time", "Publication date", "PublishTime", validator.validate_publish_time),
        ("num_storage", "Stock quantity", "NumStorage", validator.validate_stock),
    ]
    changes = {}
    for key, label, column, check in specs:
        current = book.get(column)
        shown = "-" if current in (None, "") else current
        while True:
            raw = input(f"{label} [current: {shown}] (blank = keep, '-' = clear): ").strip()
            if raw == "":
                break
            if raw == "-":
                changes[key] = ""
                break
            ok, msg = check(raw)
            if ok:
                changes[key] = raw
                break
            print(f"  Invalid input: {msg}")
    ok, msg = book_service.update_book(bid, **changes)
    print(f"  {msg}")


def _delete_flow():
    bid = ask("Book ID to delete", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  Book not found.")
        return
    print_table([book], BOOK_COLUMNS)
    if not confirm(f"Delete book '{book['BookName']}' ({bid})?"):
        print("  Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(bid)
    print(f"  {msg}")


def run_book_search():
    """Multi-condition search. Leave a field blank to skip it; conditions are combined with AND."""
    print("  Leave a field blank to skip it. Title is a fuzzy match; other fields are exact matches.")
    title = input("Title keyword: ").strip()
    author = input("Author: ").strip()
    category = input("Category: ").strip()
    book_id = input("Book ID: ").strip()
    publisher = input("Publisher: ").strip()
    results = book_service.search_books(title or None, author or None, category or None,
                                        book_id or None, publisher or None)
    print_table(results, BOOK_COLUMNS)
    print(f"  {len(results)} book(s) found.")
    press_enter()


def run_book_status():
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return
    info = borrow_service.get_book_circulation(bid)
    if info is None:
        print("  Book not found or the information could not be loaded.")
        return
    book = info["book"]
    print(f"\n  Title      : {book['BookName']}")
    print(f"  Book ID    : {book['BookId']}")
    print(f"  Author     : {book['Auth']}")
    print(f"  Category   : {book['Category'] or '-'}")
    print(f"  Publisher  : {book['Publisher'] or '-'}")
    print(f"  Published  : {book['PublishTime'] or '-'}")
    print(f"  Stock      : {book['NumStorage']}   Available: {book['NumCanBorrow']}   "
          f"Reserved: {book['NumBookinged']}")
    print("\n  Current borrowers:")
    print_table(info["borrowers"], [("StudentId", "Student ID"), ("Name", "Name"),
                                    ("BorrowTime", "Borrowed"), ("DueDate", "Due date")])
    print("\n  Reservation queue:")
    print_table(info["reservations"], [("BookingState", "Queue no."), ("StudentId", "Student ID"),
                                       ("Name", "Name")])
    print(f"\n  Returned records: {info['history_count']}")
    press_enter()


def run_book_management():
    while True:
        choice = choose("BOOK MANAGEMENT", [
            ("1", "a", "Add book"),
            ("2", "u", "Update book"),
            ("3", "d", "Delete book"),
            ("4", "s", "Search books"),
            ("5", "l", "List all books"),
            ("6", "t", "Book status / circulation details"),
            ("7", "i", "Batch import / export"),
            ("0", "b", "Back to previous menu"),
        ])
        if choice == "0":
            return
        if not auth_service.is_admin():
            print("  Permission denied: administrator rights required.")
            return
        if choice == "1":
            run_action(_add_flow)
        elif choice == "2":
            run_action(_update_flow)
        elif choice == "3":
            run_action(_delete_flow)
        elif choice == "4":
            run_action(run_book_search)
        elif choice == "5":
            print_table(book_service.get_all_books(), BOOK_COLUMNS)
            press_enter()
        elif choice == "6":
            run_action(run_book_status)
        elif choice == "7":
            run_action(run_data_menu)
