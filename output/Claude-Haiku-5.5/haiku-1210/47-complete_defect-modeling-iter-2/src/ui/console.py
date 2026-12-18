"""Console input/output helpers shared by all menus."""
import getpass
from typing import Callable, Optional


class ExitRequested(Exception):
    """Raised to terminate the application from any menu level."""


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        raise ExitRequested()


def ask_password(prompt: str) -> str:
    try:
        return getpass.getpass(prompt)
    except EOFError:
        raise ExitRequested()


def ask_valid(prompt: str, check: Callable, optional: bool = False) -> Optional[str]:
    """Prompt until the input passes `check`. Returns None if the user types 'b' to cancel."""
    while True:
        value = ask(prompt)
        if value.lower() == "b":
            return None
        if value == "" and optional:
            return ""
        ok, error = check(value)
        if ok:
            return value
        print_error(error)


def ask_update(label: str, current, check: Callable, clearable: bool = False) -> Optional[str]:
    """Ask for a new value. Enter keeps the current value (returns None); '-' clears it when allowed."""
    shown = "-" if current in (None, "") else current
    hint = ", '-' to clear" if clearable else ""
    prompt = f"{label} [{shown}] (Enter = keep{hint}): "
    while True:
        value = ask(prompt)
        if value == "":
            return None
        if clearable and value == "-":
            return ""
        ok, error = check(value)
        if ok:
            return value
        print_error(error)


def confirm(question: str) -> bool:
    return ask(f"{question} [y/N]: ").lower() in ("y", "yes")


def print_title(title: str):
    print()
    print("=" * 64)
    print(f" {title}")
    print("=" * 64)


def print_success(message: str):
    print(f"[OK] {message}")


def print_error(message: str):
    print(f"[ERROR] {message}")


def print_info(message: str):
    print(message)


def show_result(ok: bool, message: str):
    if ok:
        print_success(message)
    else:
        print_error(message)


def pause():
    ask("Press Enter to continue...")


def print_table(headers, rows):
    """Print rows as an aligned text table."""
    if not rows:
        print("(no records)")
        return
    text_rows = [["" if cell is None else str(cell) for cell in row] for row in rows]
    widths = [max([len(str(header))] + [len(row[i]) for row in text_rows]) for i, header in enumerate(headers)]
    template = "  ".join(f"{{:<{width}}}" for width in widths)
    print(template.format(*[str(h) for h in headers]))
    print("  ".join("-" * width for width in widths))
    for row in text_rows:
        print(template.format(*row))
