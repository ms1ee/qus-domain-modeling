"""Reusable multi-field input forms."""
from ui.console import ask, ask_password
from utils.validators import validator


def not_empty(value):
    return validator.validate_required(value)


def ask_new_user_details():
    """Collect registration details. Returns a dict or None if cancelled."""
    student_id = ask("Student ID (4-10 letters/digits)", validator.validate_student_id)
    if student_id is None:
        return None
    name = ask("Name (1-20 characters)", validator.validate_name)
    if name is None:
        return None
    password = ask_password("Password (6-20 characters)", validator.validate_password)
    if password is None:
        return None
    confirm_password = ask_password("Confirm password")
    if confirm_password is None:
        return None
    if confirm_password != password:
        print("  Passwords do not match. Please try again.")
        return None
    tel = ask("Contact phone or email (optional)", validator.validate_tel, optional=True)
    if tel is None:
        return None
    return {"student_id": student_id, "name": name, "password": password, "tel": tel or None}


def ask_book_details():
    """Collect all book fields for adding a book. Returns a dict or None if cancelled."""
    title = ask("Book title (1-30 characters)", validator.validate_book_name)
    if title is None:
        return None
    book_id = ask("Book ID (letters, digits, hyphens; ISBN recommended)", validator.validate_book_id)
    if book_id is None:
        return None
    author = ask("Author (1-20 characters)", validator.validate_author)
    if author is None:
        return None
    category = ask("Category (optional, max 10 characters)", validator.validate_category, optional=True)
    publisher = ask("Publisher (optional, max 30 characters)", validator.validate_publisher, optional=True)
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_date, optional=True)
    stock = ask("Stock quantity (non-negative integer, optional, default 0)",
                validator.validate_non_negative_int, optional=True)
    if any(value is None for value in (category, publisher, publish_time, stock)):
        return None
    return {
        "book_name": title,
        "book_id": book_id,
        "auth": author,
        "category": category or None,
        "publisher": publisher or None,
        "publish_time": publish_time or None,
        "num_storage": stock or "0",
    }
