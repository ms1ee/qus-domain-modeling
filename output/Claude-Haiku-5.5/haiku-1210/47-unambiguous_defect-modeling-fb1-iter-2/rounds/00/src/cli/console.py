"""Console input/output helpers shared by all menus."""
import getpass
from typing import Callable, Optional, Sequence, Tuple

CANCEL_TOKEN = "/back"


class ExitRequested(Exception):
    """Raised when the user asks to terminate the program or input ends."""


def read_input(prompt: str = "") -> str:
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested() from None


def read_secret(prompt: str = "") -> str:
    try:
        return getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested() from None
    except Exception:  # no terminal available: fall back to plain input
        return read_input(prompt)


def ask(prompt: str, validate: Optional[Callable[[str], Tuple[bool, str]]] = None,
        optional: bool = False, secret: bool = False) -> Optional[str]:
    """Prompt until the input is valid. Returns None if the user cancels with /back.

    Optional fields return '' when left empty."""
    hint = " (Enter to skip)" if optional else ""
    reader = read_secret if secret else read_input
    while True:
        raw = reader(f"{prompt}{hint} [{CANCEL_TOKEN} to cancel]: ").strip()
        if raw.lower() == CANCEL_TOKEN:
            return None
        if raw == "" and optional:
            return ""
        if validate is not None:
            ok, message = validate(raw)
            if not ok:
                print(f"  Invalid input: {message}")
                continue
        return raw


def confirm(message: str) -> bool:
    answer = read_input(f"{message} Type 'yes' to confirm, anything else to cancel: ").strip().lower()
    return answer == "yes"


def pause() -> None:
    read_input("Press Enter to continue...")


def print_header(title: str) -> None:
    line = "=" * max(40, len(title) + 4)
    print(f"\n{line}\n  {title}\n{line}")


def print_table(rows: Sequence[dict], columns: Sequence[Tuple[str, str]]) -> None:
    """Print rows as a text table. columns is a list of (key, label)."""
    if not rows:
        print("  (no records found)")
        return

    def cell(row: dict, key: str) -> str:
        value = row.get(key)
        text = "" if value is None else str(value)
        return text if len(text) <= 40 else text[:37] + "..."

    widths = []
    for key, label in columns:
        widths.append(max([len(label)] + [len(cell(row, key)) for row in rows]))
    print("  " + "  ".join(label.ljust(width) for (_, label), width in zip(columns, widths)))
    print("  " + "  ".join("-" * width for width in widths))
    for row in rows:
        print("  " + "  ".join(cell(row, key).ljust(width) for (key, _), width in zip(columns, widths)))
    print(f"  Total: {len(rows)}")
