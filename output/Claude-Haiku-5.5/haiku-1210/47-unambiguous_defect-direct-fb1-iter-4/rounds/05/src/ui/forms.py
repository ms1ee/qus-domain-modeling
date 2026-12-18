"""Reusable input forms: user details, book details and search criteria."""

from services.book_service import book_service
from ui.console import ask, ask_secret, ask_validated, print_heading
from utils.validators import validator


def ask_new_password() -> str:
    """Ask for a new password twice, validating length and content."""
    while True:
        password = ask_secret("Password (6-32 characters, no spaces)")
        valid, message = validator.validate_password(password)
        if not valid:
            print(f"  Invalid input: {message}")
            continue
        confirmation = ask_secret("Confirm password")
        if confirmation != password:
            print("  Passwords do not match. Please try again.")
            continue
        return password


def collect_user_details() -> dict:
    """Collect the four basic registration items."""
    print_heading("NEW USER REGISTRATION")
    student_id = ask_validated("Student ID (4-20 letters or digits)", validator.validate_student_id)
    name = ask_validated("Name (1-20 characters)", validator.validate_name)
    password = ask_new_password()
    tel = ask_validated("Contact phone or e-mail (optional, Enter to skip)",
                        validator.validate_tel, allow_empty=True)
    return {"student_id": student_id, "name": name, "password": password, "tel": tel or None}


def _optional_date(value):
    return validator.validate_optional_date(value)


def collect_book_details() -> dict:
    """Collect all seven book information items for a new book."""
    print_heading("ADD NEW BOOK")
    book_name = ask_validated("Book title (1-30 characters)", validator.validate_book_name)
    while True:
        book_id = ask_validated("Book ID (ISBN recommended)", validator.validate_book_id)
        if book_service.get_book_by_id(book_id) is not None:
            print(f"  Invalid input: Book ID '{book_id}' already exists. Enter a different ID.")
            continue
        break
    author = ask_validated("Author (1-20 characters)", validator.validate_author)
    category = ask_validated("Category (optional, max 10 characters)",
                             validator.validate_category, allow_empty=True)
    publisher = ask_validated("Publisher (optional, max 30 characters)",
                              validator.validate_publisher, allow_empty=True)
    publish_time = ask_validated("Publication date YYYY-MM-DD (optional)",
                                 _optional_date, allow_empty=True)
    stock = ask_validated("Stock quantity (non-negative integer)",
                          lambda v: validator.validate_non_negative_int(v, "Stock quantity"))
    return {
        "book_name": book_name,
        "book_id": book_id,
        "auth": author,
        "category": category or None,
        "publisher": publisher or None,
        "publish_time": publish_time or None,
        "num_storage": validator.to_int(stock),
    }


def collect_search_criteria() -> dict:
    """Collect optional multi-condition search criteria (blank fields are ignored)."""
    print("  Leave a field blank to ignore it. Filled fields are combined with AND.")
    return {
        "title": ask("Title keyword (fuzzy match)", allow_empty=True),
        "author": ask("Author (exact match)", allow_empty=True),
        "category": ask("Category (exact match)", allow_empty=True),
        "publisher": ask("Publisher (exact match)", allow_empty=True),
        "book_id": ask("Book ID (exact match)", allow_empty=True),
    }
