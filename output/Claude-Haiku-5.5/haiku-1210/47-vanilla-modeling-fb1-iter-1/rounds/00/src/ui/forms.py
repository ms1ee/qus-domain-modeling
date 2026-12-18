"""Reusable input prompts with real-time validation."""
import getpass

from ui.console import ExitRequested, ask_valid
from utils.validators import validator


def read_secret(prompt):
    try:
        return getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt):
        raise ExitRequested()


def prompt_student_id():
    return ask_valid("Student ID (1-20 letters/digits, 'cancel' to abort): ",
                     validator.validate_student_id)


def prompt_name():
    return ask_valid("Name: ", validator.validate_name)


def prompt_password(confirm=True):
    while True:
        password = read_secret("Password (6-32 characters): ")
        ok, error = validator.validate_password(password)
        if not ok:
            print(f"Error: {error}")
            continue
        if confirm:
            again = read_secret("Confirm password: ")
            if again != password:
                print("Error: passwords do not match.")
                continue
        return password


def prompt_tel():
    return ask_valid("Contact (phone/e-mail, optional, Enter to skip): ", validator.validate_tel)


def prompt_book_id():
    return ask_valid("Book ID (or 'cancel'): ", validator.validate_book_id)


def prompt_book_name():
    return ask_valid("Book title: ", validator.validate_book_name)


def prompt_author():
    return ask_valid("Author: ", validator.validate_author)


def prompt_category():
    return ask_valid("Category (optional): ", validator.validate_category)


def prompt_publisher():
    return ask_valid("Publisher (optional): ", validator.validate_publisher)


def prompt_publish_time():
    return ask_valid("Publication date YYYY-MM-DD (optional): ", validator.validate_publish_time)


def prompt_stock():
    return ask_valid("Stock quantity (non-negative integer): ", validator.validate_non_negative_int)


def collect_registration():
    """Collect registration fields. Returns (student_id, name, password, tel) or None."""
    student_id = prompt_student_id()
    if student_id is None:
        return None
    name = prompt_name()
    if name is None:
        return None
    password = prompt_password()
    tel = prompt_tel()
    if tel is None:
        return None
    return student_id, name, password, tel
