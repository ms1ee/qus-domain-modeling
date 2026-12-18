"""Reusable input forms that collect and validate multiple fields."""
from ui.console import CANCEL_COMMAND, ask_valid, print_error, prompt_password
from utils.validators import validator


def _collect(specs):
    """specs: list of (key, label, validator_fn, optional). Returns dict or None if cancelled."""
    result = {}
    for key, label, validate_fn, optional in specs:
        value = ask_valid(label, validate_fn, allow_empty=optional)
        if value is None:
            return None
        result[key] = value
    return result


def collect_registration():
    """Collect registration data. Returns dict with student_id, name, password, tel (or None)."""
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    name = ask_valid("Name", validator.validate_name)
    if name is None:
        return None
    while True:
        password = prompt_password(f"Password (or {CANCEL_COMMAND} to cancel): ")
        if password == CANCEL_COMMAND:
            return None
        ok, error = validator.validate_password(password)
        if not ok:
            print_error(error)
            continue
        confirmation = prompt_password("Confirm password: ")
        if confirmation != password:
            print_error("Passwords do not match. Please try again.")
            continue
        break
    tel = ask_valid("Contact phone or email (optional)", validator.validate_tel, allow_empty=True)
    if tel is None:
        return None
    return {"student_id": sid, "name": name, "password": password, "tel": tel or None}


def collect_book():
    """Collect the seven book data items. Returns dict matching BookService.add_book parameters."""
    specs = [
        ("book_name", "Book title", validator.validate_book_title, False),
        ("book_id", "Book ID (ISBN recommended)", validator.validate_book_id, False),
        ("auth", "Author", validator.validate_author, False),
        ("category", "Category (optional)", validator.validate_category, True),
        ("publisher", "Publisher (optional)", validator.validate_publisher, True),
        ("publish_time", "Publication date YYYY-MM-DD (optional)", validator.validate_date, True),
        ("num_storage", "Stock quantity", validator.validate_stock, False),
    ]
    data = _collect(specs)
    if data is None:
        return None
    data["category"] = data["category"] or None
    data["publisher"] = data["publisher"] or None
    data["publish_time"] = data["publish_time"] or None
    data["num_storage"] = int(data["num_storage"])
    return data


def collect_search_conditions():
    """Collect optional multi-condition search criteria. Returns dict (may be empty) or None if cancelled."""
    specs = [
        ("title", "Title keyword (fuzzy match)", validator.validate_search_text),
        ("author", "Author (exact match)", validator.validate_search_text),
        ("category", "Category (exact match)", validator.validate_search_text),
        ("book_id", "Book ID (exact match)", validator.validate_search_text),
        ("publisher", "Publisher (exact match)", validator.validate_search_text),
    ]
    conditions = {}
    for key, label, validate_fn in specs:
        value = ask_valid(f"{label} [empty to skip]", validate_fn, allow_empty=True)
        if value is None:
            return None
        if value:
            conditions[key] = value
    return conditions
