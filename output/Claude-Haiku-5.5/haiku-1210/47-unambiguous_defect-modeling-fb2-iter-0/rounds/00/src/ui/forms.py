"""Reusable input forms and result displays shared by the menus."""
from services.book_service import book_service
from services.user_service import user_service
from utils.validators import password_strength, validator
from ui.console import (
    ask_valid,
    confirm,
    print_error,
    print_header,
    print_info,
    print_success,
    print_table,
    prompt,
    read_secret,
)

USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                ("tel", "Contact"), ("CreateTime", "Created")]
BOOK_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
                ("Category", "Category"), ("Publisher", "Publisher"),
                ("PublishTime", "Pub. date"), ("NumStorage", "Stock"),
                ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved")]
RECORD_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                  ("DueDate", "Due"), ("ReturnTime", "Returned"),
                  ("QueuePosition", "Queue #"), ("Status", "Status")]

BOOK_FIELD_SPECS = [
    ("book_name", "Book title (1-30 chars)", validator.validate_book_title, False),
    ("auth", "Author (1-20 chars)", validator.validate_author, False),
    ("category", "Category (1-10 chars)", validator.validate_category, True),
    ("publisher", "Publisher (1-30 chars)", validator.validate_publisher, True),
    ("publish_time", "Publication date YYYY-MM-DD", validator.validate_date, True),
    ("num_storage", "Stock quantity (non-negative integer)", validator.validate_non_negative_int, False),
]

SEARCH_MODES = {
    "1": ("title", "Title (fuzzy match)"),
    "2": ("author", "Author (exact match)"),
    "3": ("category", "Category"),
    "4": ("book_id", "Book ID (exact match)"),
    "5": ("publisher", "Publisher"),
}


def prompt_student_id(label: str = "Student ID"):
    return ask_valid(label, validator.validate_student_id)


def prompt_book_id(label: str = "Book ID"):
    return ask_valid(label, validator.validate_book_id)


def print_user_list(users) -> None:
    rows = []
    for user in users:
        row = user.to_dict()
        row["Role"] = "Administrator" if user.is_admin_user else "Regular"
        rows.append(row)
    print_table(rows, USER_COLUMNS)


def print_book_list(books) -> None:
    print_table([book.to_dict() for book in books], BOOK_COLUMNS)


def print_book_detail(book) -> None:
    print(f"  Book ID        : {book.book_id}")
    print(f"  Title          : {book.book_name}")
    print(f"  Author         : {book.auth}")
    print(f"  Category       : {book.category or '-'}")
    print(f"  Publisher      : {book.publisher or '-'}")
    print(f"  Publish date   : {book.publish_time or '-'}")
    print(f"  Stock          : {book.num_storage}")
    print(f"  Available      : {book.num_can_borrow}")
    print(f"  On loan        : {book.on_loan}")
    print(f"  Reservations   : {book.num_bookinged}")


def print_book_status(status) -> None:
    print_book_detail(status["book"])
    print("\n  Current borrowers:")
    print_table(status["borrowers"], RECORD_COLUMNS)
    print("\n  Reservation queue:")
    print_table(status["queue"], RECORD_COLUMNS)


def register_form() -> None:
    """Collect the four registration items and create the account."""
    print_header("User Registration")
    print_info("Enter 0 at any prompt to cancel.")
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        print_info("Registration cancelled.")
        return
    name = ask_valid("Name", validator.validate_name)
    if name is None:
        print_info("Registration cancelled.")
        return
    password = ask_valid("Password (6-32 chars, no spaces)", validator.validate_password, secret=True)
    if password is None:
        print_info("Registration cancelled.")
        return
    print_info(f"Password strength: {password_strength(password)}")
    repeat = read_secret("Confirm password: ")
    if repeat != password:
        print_error("The passwords do not match. Registration cancelled.")
        return
    tel = ask_valid("Contact (phone or email)", validator.validate_tel, optional=True)
    if tel is None:
        print_info("Registration cancelled.")
        return
    ok, message = user_service.register_user(sid, name, password, tel or None)
    (print_success if ok else print_error)(message)


def _current_value(book, key):
    values = {
        "book_name": book.book_name, "auth": book.auth, "category": book.category,
        "publisher": book.publisher, "publish_time": book.publish_time,
        "num_storage": book.num_storage,
    }
    value = values.get(key)
    return "-" if value in (None, "") else str(value)


def collect_book_fields(current=None):
    """Prompt for book fields. When editing, Enter keeps the current value."""
    values = {}
    for key, label, validate_fn, optional in BOOK_FIELD_SPECS:
        display = label
        is_optional = optional
        if current is not None:
            is_optional = True
            display = f"{label} [current: {_current_value(current, key)}]"
        raw = ask_valid(display, validate_fn, optional=is_optional)
        if raw is None:
            return None
        values[key] = raw
    return values


def add_book_form() -> None:
    print_header("Add New Book")
    print_info("Enter 0 at any prompt to cancel.")
    bid = prompt_book_id()
    if bid is None:
        print_info("Cancelled.")
        return
    if book_service.get_book_by_id(bid) is not None:
        print_error(f"Book ID '{bid}' already exists. Use 'Edit book' to update it.")
        return
    values = collect_book_fields()
    if values is None:
        print_info("Cancelled.")
        return
    ok, message = book_service.add_book(
        values["book_name"], bid, values["auth"], values["category"],
        values["publisher"], values["publish_time"], int(values["num_storage"]))
    (print_success if ok else print_error)(message)


def update_book_form() -> None:
    print_header("Edit Book")
    bid = prompt_book_id("Book ID to edit")
    if bid is None:
        print_info("Cancelled.")
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_error("Book not found.")
        return
    print_book_detail(book)
    values = collect_book_fields(current=book)
    if values is None:
        print_info("Cancelled.")
        return

    def none_if_empty(value):
        return value or None

    stock = values["num_storage"]
    ok, message = book_service.update_book(
        bid,
        book_name=none_if_empty(values["book_name"]),
        auth=none_if_empty(values["auth"]),
        category=none_if_empty(values["category"]),
        publisher=none_if_empty(values["publisher"]),
        publish_time=none_if_empty(values["publish_time"]),
        num_storage=int(stock) if stock else None,
    )
    (print_success if ok else print_error)(message)


def delete_book_form() -> None:
    print_header("Delete Book")
    bid = prompt_book_id("Book ID to delete")
    if bid is None:
        print_info("Cancelled.")
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_error("Book not found.")
        return
    print_book_detail(book)
    if not confirm(f"Delete book '{book.book_name}' ({bid})?"):
        print_info("Deletion cancelled.")
        return
    ok, message = book_service.delete_book(bid)
    (print_success if ok else print_error)(message)


def search_books_interactive() -> None:
    print_header("Search Books")
    for key, (_, label) in SEARCH_MODES.items():
        print(f"  [{key}] {label}")
    print("  [0] Cancel")
    choice = prompt("Select search type: ")
    if choice == "0":
        return
    if choice not in SEARCH_MODES:
        print_error("Invalid search type.")
        return
    by, label = SEARCH_MODES[choice]
    keyword = ask_valid(f"Enter {label} keyword", validator.validate_search_keyword)
    if keyword is None:
        return
    books = book_service.search_books(by, keyword)
    print_info(f"{len(books)} book(s) found.")
    print_book_list(books)
