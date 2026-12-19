"""Shared account flows: hidden password entry and user registration."""
import getpass

from services.user_service import user_service
from ui.console import (
    CANCEL_TOKEN,
    ExitRequested,
    OperationCancelled,
    ask_value,
    print_error,
    print_info,
    print_result,
)
from utils.validators import validator


def read_password(message="Password: "):
    """Read a password without echo. Raises ExitRequested/OperationCancelled as appropriate."""
    try:
        value = getpass.getpass(message)
    except EOFError:
        raise ExitRequested()
    except KeyboardInterrupt:
        print()
        raise ExitRequested()
    if value.strip().lower() == CANCEL_TOKEN:
        raise OperationCancelled()
    return value


def register_user_flow():
    """Interactively register a regular user with real-time validation. Returns True on success."""
    print_info("Register a new account (type !cancel at any prompt to abort).")
    student_id = ask_value("Student ID (letters and digits, max 20): ", validator.validate_student_id)
    name = ask_value("Name (1-20 characters): ", validator.validate_name)
    while True:
        password = read_password("Password: ")
        ok, message = validator.validate_password(password)
        if not ok:
            print_error(message)
            continue
        confirmation = read_password("Confirm password: ")
        if password != confirmation:
            print_error("Passwords do not match. Please try again.")
            continue
        break
    tel = ask_value("Contact (phone or email, optional, Enter to skip): ", validator.validate_tel, optional=True)
    return print_result(user_service.register_user(student_id, name, password, tel))
