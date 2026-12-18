"""Book management (administrator) and book search/status (all users)."""
from cli.console import MenuItem, ask_valid, confirm, print_error, print_info, print_result, print_table, print_title, print_warning, run_menu
from services.auth_service import auth_service
from services.book_service import book_service
from utils.validators import validator


def show_book_details(book):
    print(f"  Book ID      : {book.book_id}")
    print(f"  Title        : {book.book_name}")
    print(f"  Author       : {book.auth}")
    print(f"  Category     : {book.category or '-'}")
    print(f"  Publisher    : {book.publisher or '-'}")
    print(f"  Publication  : {book.publish_time or '-'}")
    print(f"  Total stock  : {book.num_storage}")
    print(f"  Available    : {book.num_can_borrow}")
    print(f"  Reservations : {book.num_booking}")


def add_book_flow():
    if not auth_service.require_admin():
        print_error("Administrator privileges are required.")
        return
    print_title("Add a Book")
    print_info("Type /cancel at any prompt to abort. Publication date is optional (YYYY-MM-DD).")
    fields = [
        ("book_id", "Book ID (letters, digits, hyphens)", validator.validate_book_id, True),
        ("book_name", "Book title (1-30 characters)", validator.validate_book_title, True),
        ("auth", "Author (1-20 characters)", validator.validate_author, True),
        ("category", "Category (optional, max 10)", validator.validate_category, False),
        ("publisher", "Publisher (optional, max 30)", validator.validate_publisher, False),
        ("publish_time", "Publication date YYYY-MM-DD (optional)", validator.validate_optional_date, False),
        ("num_storage", "Stock quantity (non-negative integer)", validator.validate_stock, True),
    ]
    values = {}
    for key, label, check, required in fields:
        value = ask_valid(label, check, required)
        if value is None:
            print_info("Operation cancelled.")
            return
        values[key] = value or None
    ok, message = book_service.add_book(
        book_name=values["book_name"],
        book_id=values["book_id"],
        auth=values["auth"],
        category=values["category"],
        publisher=values["publisher"],
        publish_time=values["publish_time"],
        num_storage=int(values["num_storage"] or 0),
    )
    print_result(ok, message)


def update_book_flow():
    if not auth_service.require_admin():
        print_error("Administrator privileges are required.")
        return
    print_title("Update a Book")
    print_info("Press Enter to keep the current value. Type /cancel to abort.")
    book_id = ask_valid("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error(f"Book {book_id} was not found.")
        return
    show_book_details(book)
    editable = [
        ("book_name", "Title", book.book_name, validator.validate_book_title),
        ("auth", "Author", book.auth, validator.validate_author),
        ("category", "Category", book.category, validator.validate_category),
        ("publisher", "Publisher", book.publisher, validator.validate_publisher),
        ("publish_time", "Publication date", book.publish_time, validator.validate_optional_date),
        ("num_storage", "Stock quantity", book.num_storage, validator.validate_stock),
    ]
    changes = {}
    for key, label, current, check in editable:
        value = ask_valid(f"{label} [{current if current not in (None, '') else '-'}]", check, required=False)
        if value is None:
            print_info("Operation cancelled.")
            return
        if value != "":
            changes[key] = value
    if not changes:
        print_info("No changes were entered.")
        return
    if not confirm("Save these changes?"):
        print_info("Update cancelled.")
        return
    ok, message = book_service.update_book(book_id, **changes)
    print_result(ok, message)


def delete_book_flow():
    if not auth_service.require_admin():
        print_error("Administrator privileges are required.")
        return
    print_title("Delete a Book")
    book_id = ask_valid("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error(f"Book {book_id} was not found.")
        return
    show_book_details(book)
    print_warning("Deleting a book also removes its circulation history and pending reservations.")
    if not confirm(f"Are you sure you want to delete '{book.book_name}'?"):
        print_info("Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    print_result(ok, message)


def search_books_flow():
    print_title("Search Books")
    print_info("Leave a field blank to skip it. Several criteria are combined with AND.")
    criteria = {}
    prompts = [
        ("title", "Title (partial match)"),
        ("author", "Author (exact)"),
        ("category", "Category (exact)"),
        ("book_id", "Book ID (exact)"),
        ("publisher", "Publisher (exact)"),
    ]
    for key, label in prompts:
        raw = input(f"{label}: ").strip()
        if raw:
            ok, err = validator.validate_text(raw, label.split(" (")[0], 30, required=False)
            if not ok:
                print_error(err)
                return
            criteria[key] = raw
    books = book_service.search_books(**criteria)
    rows = [[b.book_id, b.book_name, b.auth, b.category or "-", b.publisher or "-",
             b.publish_time or "-", b.num_storage, b.num_can_borrow, b.num_booking] for b in books]
    print_table(["Book ID", "Title", "Author", "Category", "Publisher", "Published",
                 "Total", "Available", "Reserved"], rows)
    print(f"  {len(books)} book(s) found.")


def book_status_flow():
    print_title("Book Status")
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    status = book_service.get_book_status(book_id)
    if status is None:
        print_error(f"Book {book_id} was not found.")
        return
    show_book_details(status["book"])
    print("\n  Current borrowers:")
    print_table(["Student ID", "Borrowed on"],
                [[r["StudentId"], r["BorrowTime"]] for r in status["loans"]])
    print("\n  Reservation queue:")
    print_table(["Queue #", "Student ID"],
                [[r["BookingState"], r["StudentId"]] for r in status["reservations"]])


def show_book_menu():
    if not auth_service.require_admin():
        print_error("Administrator privileges are required.")
        return
    items = [
        MenuItem("1", "a", "Add a book", add_book_flow),
        MenuItem("2", "u", "Update book information", update_book_flow),
        MenuItem("3", "d", "Delete a book", delete_book_flow),
        MenuItem("4", "s", "Search books", search_books_flow),
        MenuItem("5", "t", "Book status and queue", book_status_flow),
    ]
    run_menu("Book Management", items, back_label="Return to administrator menu")
