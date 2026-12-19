"""Reusable multi-field input forms for users and books."""

from cli.console import print_error, prompt_password, prompt_validated
from utils.validators import validator


def prompt_new_password():
    """Ask for a password twice. Returns the password or None if cancelled."""
    while True:
        password = prompt_password("Password")
        if password is None:
            return None
        ok, message = validator.validate_password(password)
        if not ok:
            print_error(message)
            continue
        if message:
            print(f"[INFO] {message}")
        confirmation = prompt_password("Confirm password")
        if confirmation is None:
            return None
        if confirmation != password:
            print_error("Passwords do not match. Please try again.")
            continue
        return password


def collect_user_details():
    """Collect registration details. Returns a dict or None if cancelled."""
    student_id = prompt_validated("Student ID", validator.validate_student_id)
    if student_id is None:
        return None
    name = prompt_validated("Name", validator.validate_name)
    if name is None:
        return None
    password = prompt_new_password()
    if password is None:
        return None
    tel = prompt_validated("Contact (phone or email)", validator.validate_tel, optional=True)
    if tel is None:
        return None
    return {
        "student_id": student_id,
        "name": name,
        "password": password,
        "tel": tel or None,
    }


def collect_book_details():
    """Collect the seven book fields. Returns kwargs for BookService.add_book or None if cancelled."""
    book_name = prompt_validated("Book title", validator.validate_book_name)
    if book_name is None:
        return None
    book_id = prompt_validated("Book ID (ISBN recommended)", validator.validate_book_id)
    if book_id is None:
        return None
    author = prompt_validated("Author", validator.validate_author)
    if author is None:
        return None
    category = prompt_validated("Category", validator.validate_category, optional=True)
    if category is None:
        return None
    publisher = prompt_validated("Publisher", validator.validate_publisher, optional=True)
    if publisher is None:
        return None
    publish_time = prompt_validated("Publication date (YYYY-MM-DD)", validator.validate_optional_date, optional=True)
    if publish_time is None:
        return None
    stock = prompt_validated("Stock quantity", validator.validate_stock)
    if stock is None:
        return None
    return {
        "book_name": book_name,
        "book_id": book_id,
        "auth": author,
        "category": category or None,
        "publisher": publisher or None,
        "publish_time": publish_time or None,
        "num_storage": int(stock),
    }
