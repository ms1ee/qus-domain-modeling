"""Console helpers: validated prompts, confirmations, tables and menus."""
import getpass

from utils.logger import log_error

LINE = "=" * 66
SUB_LINE = "-" * 66
CANCEL_WORD = "/cancel"


class ExitProgram(Exception):
    """Raised to leave the application."""


class CancelOperation(Exception):
    """Raised when the user cancels a multi-step operation."""


class MenuItem:
    """One selectable entry of a menu."""

    def __init__(self, key, shortcut, label, action, submenu=False):
        self.key = key
        self.shortcut = shortcut.lower()
        self.label = label
        self.action = action
        self.submenu = submenu


def prompt(message):
    """Read a stripped line of input; EOF ends the program."""
    try:
        return input(message).strip()
    except EOFError as exc:
        raise ExitProgram() from exc


def prompt_secret(label):
    """Read a password without echo (falls back to visible input if unavailable)."""
    try:
        return getpass.getpass(f"{label}: ")
    except EOFError as exc:
        raise ExitProgram() from exc
    except (OSError, RuntimeError):
        try:
            return input(f"{label}: ")
        except EOFError as exc:
            raise ExitProgram() from exc


def prompt_field(label, checker=None, optional=False):
    """Prompt until a valid value is entered. Returns None for skipped optional fields."""
    hint = " (optional, Enter to skip)" if optional else ""
    while True:
        value = prompt(f"{label}{hint} [{CANCEL_WORD} to abort]: ")
        if value.lower() == CANCEL_WORD:
            raise CancelOperation()
        if value == "":
            if optional:
                return None
            print("  [!] This field is required.")
            continue
        if checker is not None:
            ok, error = checker(value)
            if not ok:
                print(f"  [!] {error}")
                continue
        return value


def prompt_update(label, checker=None):
    """Prompt for a replacement value. Returns None when the user keeps the current value."""
    while True:
        value = prompt(f"{label} [Enter to keep current, {CANCEL_WORD} to abort]: ")
        if value.lower() == CANCEL_WORD:
            raise CancelOperation()
        if value == "":
            return None
        if checker is None:
            return value
        ok, error = checker(value)
        if ok:
            return value
        print(f"  [!] {error}")


def confirm(message):
    """Ask a yes/no question; only 'y' or 'yes' confirms."""
    answer = prompt(f"  {message} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause():
    prompt("Press Enter to continue...")


def show_result(ok, message):
    print(("  [OK] " if ok else "  [!] ") + str(message))


def print_header(title):
    print()
    print(LINE)
    print(f" {title}")
    print(LINE)


def print_table(headers, rows):
    """Print rows as an aligned text table."""
    if not rows:
        print("  (no records)")
        return
    text_rows = [["" if cell is None else str(cell) for cell in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in text_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    row_format = "  " + " | ".join(f"{{:<{width}}}" for width in widths)
    print(row_format.format(*[str(header) for header in headers]))
    print("  " + "-+-".join("-" * width for width in widths))
    for row in text_rows:
        print(row_format.format(*row))


def run_menu(title, items, back_label="Back", back_shortcut="b", back_keys=("0", "b", "back")):
    """Display a menu and dispatch selections until the user goes back."""
    while True:
        print_header(title)
        for item in items:
            print(f"  {item.key}. {item.label:<34} [{item.shortcut}]")
        print(f"  0. {back_label:<34} [{back_shortcut}]")
        print(SUB_LINE)
        choice = prompt("Enter option (number or shortcut): ").lower()
        if choice in back_keys:
            return
        selected = None
        for item in items:
            if choice in (item.key, item.shortcut):
                selected = item
                break
        if selected is None:
            print("  [!] Invalid option. Enter a menu number or a shortcut key.")
            continue
        try:
            selected.action()
        except CancelOperation:
            print("  Operation cancelled.")
        except ExitProgram:
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error(f"MENU {selected.label}", repr(exc))
            print("  [!] An unexpected error occurred. The operation was aborted; the system is still running.")
        if not selected.submenu:
            pause()
