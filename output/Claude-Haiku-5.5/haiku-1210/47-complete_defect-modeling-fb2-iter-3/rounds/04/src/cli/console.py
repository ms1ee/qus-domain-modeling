"""Console helpers shared by all menus: menu loop, prompts, tables and confirmations."""
from __future__ import annotations

import getpass
from dataclasses import dataclass
from typing import Callable, Optional

from services.auth_service import auth_service
from utils.logger import log_error
from utils.validators import validator


@dataclass
class MenuItem:
    """A menu entry. keys[0] is displayed; any key in keys selects the entry."""
    keys: tuple
    label: str
    action: Callable[[], Optional[bool]]


def print_header(title: str) -> None:
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def read_line(prompt: str) -> str:
    return input(prompt).strip()


def ask_valid(prompt, check, optional=False, allow_cancel=False):
    """Prompt until check(value) passes.

    Returns '' for a skipped optional field, None when cancelled (empty input with allow_cancel).
    """
    while True:
        value = read_line(prompt)
        if value == "":
            if allow_cancel:
                return None
            if optional:
                return ""
        ok, error = check(value)
        if ok:
            return value
        print(f"  [!] {error}")


def ask_password(prompt="Password: ", confirm_prompt=None) -> str:
    while True:
        value = getpass.getpass(prompt)
        ok, error = validator.validate_password(value)
        if not ok:
            print(f"  [!] {error}")
            continue
        if confirm_prompt and getpass.getpass(confirm_prompt) != value:
            print("  [!] Passwords do not match. Please try again.")
            continue
        return value


def confirm(message: str) -> bool:
    answer = read_line(f"{message} Type 'yes' to confirm, anything else to cancel: ").lower()
    return answer in ("y", "yes")


def show_result(result) -> None:
    ok, message = result
    print(f"  [{'OK' if ok else 'FAILED'}] {message}")


def print_table(headers, rows) -> None:
    if not rows:
        print("  (no records)")
        return
    str_rows = [["" if cell is None else str(cell) for cell in row] for row in rows]
    widths = [len(h) for h in headers]
    for row in str_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], min(len(cell), 40))

    def fmt(cells):
        return " | ".join(cell[:40].ljust(widths[i]) for i, cell in enumerate(cells))

    print("  " + fmt(headers))
    print("  " + "-+-".join("-" * w for w in widths))
    for row in str_rows:
        print("  " + fmt(row))


def ensure_login():
    """Return the logged-in user or print a message and return None."""
    user = auth_service.current_user
    if user is None:
        print("  [!] Please log in first.")
    return user


def ensure_admin() -> bool:
    """Check administrator rights before a protected operation."""
    if not auth_service.is_admin():
        print("  [!] Access denied: administrator privileges are required.")
        return False
    return True


def run_menu(title, items, root=False) -> None:
    """Generic menu loop. Root menus exit via a '0' item; sub-menus return on '0' or 'b'."""
    from cli.help_menu import show_help_overview  # local import avoids a circular import

    back_keys = () if root else ("0", "b")
    while True:
        print_header(title)
        for item in items:
            shortcut = f"  (shortcut: {item.keys[1]})" if len(item.keys) > 1 else ""
            print(f"  [{item.keys[0]}] {item.label}{shortcut}")
        print("  [h] Help")
        if not root:
            print("  [0] Back to previous menu")
        choice = read_line("Select an option: ").lower()
        if choice in back_keys:
            return
        if choice == "h":
            show_help_overview()
            continue
        matched = next((item for item in items if choice in item.keys), None)
        if matched is None:
            print("  [!] Invalid option. Please try again.")
            continue
        try:
            result = matched.action()
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("menu", f"{matched.label}: {exc}")
            print("  [!] An unexpected error occurred. The operation was cancelled.")
            continue
        if result is True:
            return
