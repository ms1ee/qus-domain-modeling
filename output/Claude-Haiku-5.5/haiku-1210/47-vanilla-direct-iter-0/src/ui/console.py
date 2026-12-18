"""Console helpers: validated input prompts, confirmations and table output."""

import getpass
from typing import Callable, List, Optional, Sequence, Tuple

Check = Optional[Callable[[str], Tuple[bool, str]]]


class CancelOperation(Exception):
    """Raised when the user types 'cancel' while filling in a form."""


def read_line(prompt: str) -> str:
    value = input(prompt).strip()
    if value.lower() == "cancel":
        raise CancelOperation()
    return value


def read_password(prompt: str) -> str:
    return getpass.getpass(prompt)


def ask(label: str, check: Check = None, required: bool = True, secret: bool = False) -> Optional[str]:
    """Prompt until a valid value is entered. Optional fields return None when left blank."""
    hint = "" if required else " (optional, Enter to skip)"
    while True:
        prompt = f"{label}{hint}: "
        value = read_password(prompt) if secret else read_line(prompt)
        if value == "":
            if required:
                print("  This field is required.")
                continue
            return None
        if check is not None:
            ok, error = check(value)
            if not ok:
                print(f"  Invalid input: {error}")
                continue
        return value


def confirm(message: str) -> bool:
    answer = input(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def pause() -> None:
    input("Press Enter to continue...")


def print_header(title: str) -> None:
    print()
    print("-" * 64)
    print(f" {title}")
    print("-" * 64)


def format_cell(value, max_width: int = 40) -> str:
    if value is None:
        text = ""
    elif isinstance(value, bool):
        text = "Yes" if value else "No"
    else:
        text = str(value)
    if len(text) > max_width:
        text = text[: max_width - 3] + "..."
    return text


def print_table(rows: Sequence[dict], columns: List[Tuple[str, str]]) -> None:
    """Print rows as a plain-text table. columns is a list of (key, heading) pairs."""
    if not rows:
        print("  (no records)")
        return
    cells = [[format_cell(row.get(key)) for key, _ in columns] for row in rows]
    widths = []
    for index, (_, heading) in enumerate(columns):
        widths.append(max([len(heading)] + [len(line[index]) for line in cells]))
    header = " | ".join(heading.ljust(widths[i]) for i, (_, heading) in enumerate(columns))
    print(header)
    print("-" * len(header))
    for line in cells:
        print(" | ".join(line[i].ljust(widths[i]) for i in range(len(columns))))
