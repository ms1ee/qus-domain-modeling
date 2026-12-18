"""Reusable command-line helpers: input prompts, validation loops, tables and a generic menu."""
import getpass

from services.auth_service import auth_service
from utils.logger import log_error
from utils.validators import validator


def show_shortcut_help():
    print("\nShortcut keys")
    print("  - Type the option number or the letter shown in brackets, e.g. '1' or 'b'.")
    print("  - '0' or the back/exit letter (usually 'q', 'x' on the main menu) returns to the previous menu.")
    print("  - '?' shows this shortcut reference at any menu.")
    print("  - Enter 'cancel' at any text prompt to abort the current operation.")
    print("  - Ctrl+C or Ctrl+D returns to the previous menu.")


def read_input(prompt=""):
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        return None


def read_password(prompt="Password: "):
    try:
        return getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        return None


def prompt_valid(prompt, validator_fn, allow_empty=False):
    """Ask until the input passes validator_fn.

    Returns the stripped text, '' when empty input is allowed, or None when cancelled.
    """
    while True:
        raw = read_input(f"{prompt} (or 'cancel'): ")
        if raw is None:
            return None
        text = raw.strip()
        if text.lower() == "cancel":
            return None
        if allow_empty and text == "":
            return ""
        ok, err = validator_fn(text)
        if ok:
            return text
        print(f"Invalid input: {err}")


def prompt_new_password(prompt_label="New password (6-20 characters)", allow_empty=False):
    """Ask for a password twice. Returns the password, '' if allowed and skipped, or None if cancelled."""
    while True:
        first = read_password(f"{prompt_label}: ")
        if first is None:
            return None
        if allow_empty and first == "":
            return ""
        ok, err = validator.validate_password(first)
        if not ok:
            print(f"Invalid input: {err}")
            continue
        second = read_password("Confirm password: ")
        if second is None:
            return None
        if second != first:
            print("Passwords do not match. Please try again.")
            continue
        return first


def confirm(message):
    raw = read_input(f"{message} [y/N]: ")
    return raw is not None and raw.strip().lower() in ("y", "yes")


def require_permission(permission):
    if auth_service.has_permission(permission):
        return True
    print("Permission denied: your account cannot use this function.")
    return False


def print_banner(title):
    line = "=" * max(40, len(title) + 4)
    print(f"\n{line}\n  {title}\n{line}")


def _format_cell(value):
    if value is None or value == "":
        return "-"
    return str(value)


def _truncate(text, width):
    if len(text) <= width:
        return text
    return text[:max(0, width - 3)] + "..."


def print_table(rows, columns):
    """Print rows as a text table. columns is a list of (key, header) pairs."""
    if not rows:
        print("(no records)")
        return
    headers = [header for _, header in columns]
    body = [[_format_cell(row.get(key)) for key, _ in columns] for row in rows]
    widths = [len(header) for header in headers]
    for line in body:
        for index, cell in enumerate(line):
            widths[index] = min(max(widths[index], len(cell)), 40)
    header_line = " | ".join(header.ljust(widths[i]) for i, header in enumerate(headers))
    print(header_line)
    print("-" * len(header_line))
    for line in body:
        print(" | ".join(_truncate(cell, widths[i]).ljust(widths[i]) for i, cell in enumerate(line)))


class Menu:
    """A numbered, shortcut-enabled menu. options is a list of (label, shortcut, handler)."""

    def __init__(self, title, options, back_label="Back", back_shortcut="q"):
        self.title = title
        self.options = options
        self.back_label = back_label
        self.back_shortcut = back_shortcut

    def _show(self):
        print(f"\n=== {self.title} ===")
        for index, (label, shortcut, _handler) in enumerate(self.options, start=1):
            print(f"  {index}. {label} [{shortcut}]")
        print(f"  0. {self.back_label} [{self.back_shortcut}]")

    def run(self):
        while True:
            self._show()
            raw = read_input("Select an option: ")
            if raw is None:
                return
            key = raw.strip().lower()
            if key == "":
                continue
            if key == "?":
                show_shortcut_help()
                continue
            if key in ("0", self.back_shortcut):
                return
            handler = None
            for index, (_label, shortcut, action) in enumerate(self.options, start=1):
                if key == str(index) or key == shortcut:
                    handler = action
                    break
            if handler is None:
                print("Invalid option. Please try again (or '?' for shortcut keys).")
                continue
            try:
                handler()
            except Exception as exc:  # keep the program running on unexpected errors
                log_error(f"menu:{self.title}", repr(exc))
                print("An unexpected error occurred. The operation was cancelled; the system is still running.")
