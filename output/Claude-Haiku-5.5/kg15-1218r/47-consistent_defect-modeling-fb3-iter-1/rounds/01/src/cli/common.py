"""Shared console helpers: validated prompts, confirmation, tables and role checks."""
import getpass

from services.auth_service import auth_service

CANCEL_TOKEN = "/back"


class CancelInput(Exception):
    """Raised when the user types the cancel token at any prompt."""


def ask(prompt: str) -> str:
    value = input(prompt).strip()
    if value.lower() == CANCEL_TOKEN:
        raise CancelInput()
    return value


def ask_valid(prompt: str, validate, optional: bool = False) -> str:
    """Prompt until the value passes validate(value) -> (bool, message). Real-time feedback on errors."""
    while True:
        value = ask(prompt)
        if optional and value == "":
            return ""
        ok, error = validate(value)
        if ok:
            return value
        print(f"  [Input error] {error}")


def ask_password(prompt: str) -> str:
    value = getpass.getpass(prompt)
    if value.strip().lower() == CANCEL_TOKEN:
        raise CancelInput()
    return value


def ask_index(prompt: str, count: int):
    """Return a 1-based index chosen by the user, or None when the input is invalid or blank."""
    value = ask(prompt)
    if not value.isdigit() or not 1 <= int(value) <= count:
        print("  [Input error] Please enter a number from the list.")
        return None
    return int(value)


def confirm(message: str) -> bool:
    answer = ask(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause() -> None:
    input("\nPress Enter to continue...")


def print_title(title: str) -> None:
    line = "=" * 64
    print(f"\n{line}\n{title.center(64)}\n{line}")


def print_result(success: bool, message: str) -> None:
    print(("[OK] " if success else "[FAILED] ") + message)


def _fit(value, width: int) -> str:
    text = "" if value is None else str(value)
    if len(text) > width:
        text = text[: width - 2] + ".." if width > 3 else text[:width]
    return text.ljust(width)


def print_rows(rows: list, columns: list) -> None:
    """Print dict rows as a table. columns is a list of (key, header, width) tuples."""
    header = " | ".join(title.ljust(width) for _, title, width in columns)
    print(header)
    print("-" * len(header))
    if not rows:
        print("(no records)")
        return
    for row in rows:
        print(" | ".join(_fit(row.get(key), width) for key, _, width in columns))


def require_role(admin: bool = False) -> bool:
    """Verify that a user is logged in (and an administrator when admin=True)."""
    user = auth_service.current_user
    if user is None:
        print("[DENIED] Please log in first.")
        return False
    if admin and not user.is_admin_user:
        print("[DENIED] Administrator privileges are required for this function.")
        return False
    return True
