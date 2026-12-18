"""Reusable multi-field input forms."""
from cli.common import ask_password, print_title
from utils.validators import validator


def ask_new_password() -> str:
    """Ask for a new password twice and validate its length and match."""
    while True:
        password = ask_password("New password (6-40 characters): ")
        ok, error = validator.validate_password(password)
        if not ok:
            print(f"  [Input error] {error}")
            continue
        confirmation = ask_password("Confirm password: ")
        if confirmation != password:
            print("  [Input error] Passwords do not match. Please try again.")
            continue
        return password


def print_section(title: str) -> None:
    print_title(title)
