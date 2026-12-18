"""Interactive actions shared by the regular user and administrator menus."""
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from ui.console import (
    print_error,
    print_info,
    print_result,
    print_table,
    print_title,
    prompt_value,
    read_input,
    read_password,
)
from utils.validators import validator

BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher", "Published",
                "Stock", "Available", "Reserved"]
LOAN_HEADERS = ["Record", "Student ID", "Book ID", "Title", "Borrowed", "Due", "Returned", "Status"]

BOOK_PROMPTS = [
    ("book_name", "Book title (1-30 chars)", validator.validate_book_name, False),
    ("book_id", "Book ID (1-30 letters/digits/hyphens)", validator.validate_book_id, False),
    ("author", "Author (1-20 chars)", validator.validate_author, False),
    ("category", "Category (optional, max 10 chars)", validator.validate_category, True),
    ("publisher", "Publisher (optional, max 30 chars)", validator.validate_publisher, True),
    ("publish_time", "Publication date (optional, YYYY-MM-DD)", validator.validate_date, True),
    ("num_storage", "Stock quantity (non-negative integer)", validator.validate_stock, False),
]


def require_admin():
    if auth_service.is_admin():
        return True
    print_error("Administrator privileges are required for this operation.")
    return False


def current_student_id():
    user = auth_service.current_user
    return user.student_id if user is not None else None


def book_row(book):
    return [book.book_id, book.book_name, book.author, book.category or "",
            book.publisher or "", book.publish_time or "", book.num_storage,
            book.num_can_borrow, book.num_bookinged]


def loan_row(loan):
    due = loan.due_date()
    return [loan.record_id, loan.student_id, loan.book_id, loan.book_name or "",
            loan.borrow_time or "", due.isoformat() if due else "",
            loan.return_time or "-", loan.status_text()]


def prompt_password_confirmed():
    while True:
        password = prompt_value("Password (6-40 chars): ", validator.validate_password, secret=True)
        if password is None:
            return None
        repeat = read_password("Confirm password: ")
        if repeat == password:
            return password
        print_error("Passwords do not match. Please try again.")


def prompt_registration():
    """Prompt for the four registration items. Returns a tuple or None if cancelled."""
    student_id = prompt_value("Student ID (1-20 letters/digits): ", validator.validate_student_id)
    if student_id is None:
        return None
    name = prompt_value("Name (1-20 chars, Chinese/English): ", validator.validate_name)
    if name is None:
        return None
    password = prompt_password_confirmed()
    if password is None:
        return None
    tel = prompt_value("Contact (phone/e-mail, optional): ", validator.validate_tel, allow_empty=True)
    if tel is None:
        return None
    return student_id, name, password, (tel or None)


def ask_book_fields(current=None):
    """Prompt for book fields. In update mode (current given) blank input keeps the old value."""
    values = {}
    for key, label, check, optional in BOOK_PROMPTS:
        if current is not None and key == "book_id":
            continue
        hint = ""
        if current is not None:
            existing = getattr(current, key)
            hint = f" [current: {existing if existing not in (None, '') else '-'}]"
        value = prompt_value(f"{label}{hint}: ", check, allow_empty=optional or current is not None)
        if value is None:
            return None
        if value == "":
            if current is None:
                values[key] = None
            continue
        values[key] = int(value) if key == "num_storage" else value
    return values


def do_borrow(student_id):
    book_id = prompt_value("Book ID to borrow (/cancel to abort): ", validator.validate_book_id)
    if book_id is None:
        return
    success, message = borrow_service.borrow_book(student_id, book_id)
    print_result(success, message)


def do_return(student_id):
    book_id = prompt_value("Book ID to return (/cancel to abort): ", validator.validate_book_id)
    if book_id is None:
        return
    success, message = borrow_service.return_book(student_id, book_id)
    print_result(success, message)


def do_reserve(student_id):
    book_id = prompt_value("Book ID to reserve (/cancel to abort): ", validator.validate_book_id)
    if book_id is None:
        return
    success, message = borrow_service.reserve_book(student_id, book_id)
    print_result(success, message)


def show_circulation_records(student_id):
    records = borrow_service.get_user_circulation(student_id)
    print_title(f"CIRCULATION RECORDS - {student_id}")
    print("Currently borrowed:")
    print_table(LOAN_HEADERS, [loan_row(loan) for loan in records["current"]])
    print("\nReservations:")
    print_table(LOAN_HEADERS, [loan_row(loan) for loan in records["reservations"]])
    print("\nPast records (returned):")
    print_table(LOAN_HEADERS, [loan_row(loan) for loan in records["history"]])


def do_search_books():
    print_info("Enter one or more conditions. Leave a field blank to skip it (conditions are AND-ed).")
    fields = (
        ("title", "Title keyword (fuzzy match)", validator.validate_book_name),
        ("author", "Author (exact)", validator.validate_author),
        ("category", "Category (exact)", validator.validate_category),
        ("publisher", "Publisher (exact)", validator.validate_publisher),
        ("book_id", "Book ID (exact)", validator.validate_book_id),
    )
    conditions = {}
    for key, label, check in fields:
        value = prompt_value(f"{label}: ", check, allow_empty=True)
        if value is None:
            return
        if value:
            conditions[key] = value
    if not conditions:
        print_error("Enter at least one search condition.")
        return
    books = book_service.search_books(**conditions)
    print_info(f"{len(books)} book(s) found.")
    print_table(BOOK_HEADERS, [book_row(book) for book in books])


def do_book_status():
    book_id = prompt_value("Book ID: ", validator.validate_book_id)
    if book_id is None:
        return
    status = book_service.get_book_status(book_id)
    if status is None:
        print_error(f"Book ID '{book_id}' does not exist.")
        return
    book = status["book"]
    print_title(f"BOOK STATUS - {book.book_name}")
    print(f"Book ID   : {book.book_id}")
    print(f"Author    : {book.author}")
    print(f"Category  : {book.category or '-'}")
    print(f"Publisher : {book.publisher or '-'}")
    print(f"Published : {book.publish_time or '-'}")
    print(f"Stock     : {book.num_storage}  Available: {book.num_can_borrow}  "
          f"Reserved: {book.num_bookinged}")
    print("\nActive loans and reservations:")
    entries = status["loans"] + status["reservations"]
    print_table(LOAN_HEADERS, [loan_row(loan) for loan in entries])


def confirm_password_prompt():
    return read_input("Press Enter to continue...")
