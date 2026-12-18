"""Console input/output helpers shared by all menus."""
import getpass


class CancelOperation(Exception):
    """The user typed 'cancel' at a prompt; abort the current action."""


class ExitProgram(Exception):
    """Terminate the whole application (end of input or Ctrl+C)."""


class PermissionDenied(Exception):
    """The current user lacks the rights required for an operation."""


WIDTH = 70


def print_title(title):
    print()
    print("=" * WIDTH)
    print(title.center(WIDTH))
    print("=" * WIDTH)


def print_section(title):
    print(f"\n--- {title} ---")


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_info(message):
    print(f"[INFO] {message}")


def read_input(prompt):
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()


def ask(prompt, allow_empty=False):
    """Read a line. Typing 'cancel' raises CancelOperation."""
    while True:
        value = read_input(f"{prompt}: ").strip()
        if value.lower() == "cancel":
            raise CancelOperation()
        if value or allow_empty:
            return value
        print_error("This field cannot be empty. (type 'cancel' to abort)")


def ask_valid(prompt, check, allow_empty=False):
    """Read a line and repeat until check(value) returns (True, '')."""
    while True:
        value = ask(prompt, allow_empty=allow_empty)
        if not value:
            return ""
        ok, error = check(value)
        if ok:
            return value
        print_error(error)


def ask_password(prompt="Password"):
    try:
        return getpass.getpass(f"{prompt}: ")
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()
    except Exception:
        return read_input(f"{prompt}: ")


def confirm(message):
    return read_input(f"{message} [y/N]: ").strip().lower() in ("y", "yes")


def pause():
    read_input("Press Enter to continue...")


def print_table(headers, rows):
    if not rows:
        print_info("No records found.")
        return
    text_rows = [["" if value is None else str(value) for value in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in text_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    print(" | ".join(str(h).ljust(widths[i]) for i, h in enumerate(headers)))
    print("-+-".join("-" * w for w in widths))
    for row in text_rows:
        print(" | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))
