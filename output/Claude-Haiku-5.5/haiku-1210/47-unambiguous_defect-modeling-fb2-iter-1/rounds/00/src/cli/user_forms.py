"""Interactive forms for account registration and password entry."""
from cli.console import ask_password, ask_text
from services.user_service import user_service
from utils.validators import validator


def prompt_new_password() -> str:
    while True:
        password = ask_password("Password (6-32 chars, no spaces)", validator.validate_password)
        repeat = ask_password("Confirm password")
        if password == repeat:
            return password
        print("  Error: passwords do not match. Please try again.")


def register_user_interactively() -> None:
    print("\n--- Register a new account (type /cancel to abort) ---")
    student_id = ask_text("Student ID (4-10 letters/digits)", validator.validate_student_id)
    name = ask_text("Name (1-20 characters)", validator.validate_name)
    password = prompt_new_password()
    tel = ask_text("Contact phone/email (optional)", validator.validate_tel, optional=True)
    _, message = user_service.register_user(student_id, name, password, tel or None)[0], None
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    print(f"  {message}")
