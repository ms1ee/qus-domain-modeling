"""Console helpers: validated input prompts, confirmations and table output."""
import getpass
from typing import Callable, Sequence

CANCEL_WORDS = ("/cancel", "/back")


class CancelInput(Exception):
    """Raised when the user types /cancel or /back at a prompt."""


class ExitRequested(Exception):
    """Raised when input is closed or the user interrupts the program."""


def ask(prompt: str) -> str:
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt) as exc:
        print()
        raise ExitRequested() from exc


def ask_text(
    prompt: str,
    validator: Callable[[str], tuple[bool, str]] | None = None,
    optional: bool = False,
) -> str:
    """Ask for text until it passes validation. Empty input is returned only if optional."""
    while True:
        raw = ask(f"{prompt}: ").strip()
        if raw.lower() in CANCEL_WORDS:
            raise CancelInput()
        if raw == "":
            if optional:
                return ""
            print("  Error: input cannot be empty.")
            continue
        if validator is not None:
            ok, error = validator(raw)
            if not ok:
                print(f"  Error: {error}")
                continue
        return raw


def ask_password(
    prompt: str,
    validator: Callable[[str], tuple[bool, str]] | None = None,
    optional: bool = False,
) -> str:
    """Ask for a password without echo. Empty input is returned only if optional."""
    while True:
        try:
            raw = getpass.getpass(f"{prompt}: ")
        except (EOFError, KeyboardInterrupt) as exc:
            print()
            raise ExitRequested() from exc
        if raw.strip().lower() in CANCEL_WORDS:
            raise CancelInput()
        if raw == "" and optional:
            return ""
        if validator is not None:
            ok, error = validator(raw)
            if not ok:
                print(f"  Error: {error}")
                continue
        return raw


def confirm(message: str) -> bool:
    """Require the user to type 'yes' to proceed with a critical operation."""
    print(f"  {message}")
    answer = ask("  Type 'yes' to confirm, anything else cancels: ").strip().lower()
    return answer == "yes"


def pause() -> None:
    ask("\nPress Enter to continue...")


def print_table(headers: Sequence[str], rows: Sequence[Sequence]) -> None:
    """Print rows as an ASCII table."""
    n = len(headers)
    str_rows = []
    for row in rows:
        cells = ["" if c is None else str(c) for c in row]
        str_rows.append((cells + [""] * n)[:n])
    widths = [len(h) for h in headers]
    for row in str_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    line = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    print(line)
    print("| " + " | ".join(h.ljust(w) for h, w in zip(headers, widths)) + " |")
    print(line)
    if not str_rows:
        print("| " + "(no records)".ljust(sum(widths) + 3 * (n - 1)) + " |")
    for row in str_rows:
        print("| " + " | ".join(c.ljust(w) for c, w in zip(row, widths)) + " |")
    print(line)
