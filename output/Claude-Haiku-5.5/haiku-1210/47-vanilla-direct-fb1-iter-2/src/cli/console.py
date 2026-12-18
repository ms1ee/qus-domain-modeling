"""Console helpers shared by all command-line menus."""
import getpass

from utils.logger import log_error

BACK_KEY = "b"
TABLE_CELL_LIMIT = 40


class InputClosedError(Exception):
    """Raised when standard input is closed or the user interrupts the program."""


def prompt(message: str) -> str:
    try:
        return input(message).strip()
    except (EOFError, KeyboardInterrupt) as exc:
        raise InputClosedError() from exc


def pause() -> None:
    prompt("\nPress Enter to continue...")


def print_banner(title: str) -> None:
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def show_result(success: bool, message: str) -> None:
    tag = "SUCCESS" if success else "FAILED"
    print(f"\n[{tag}] {message}")
    pause()


def confirm(message: str) -> bool:
    while True:
        answer = prompt(f"{message} [y/n]: ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no", BACK_KEY):
            return False
        print("Please answer 'y' or 'n'.")


def ask_text(label, validator_func=None, optional=False, secret=False):
    """Ask for input and validate it in real time.

    Returns the value, "" when an optional field is skipped, or None when the
    user types 'b' to cancel.
    """
    hint = " (Enter to skip)" if optional else ""
    while True:
        try:
            if secret:
                raw = getpass.getpass(f"{label}{hint} (or 'b' to cancel): ")
            else:
                raw = prompt(f"{label}{hint} (or 'b' to cancel): ")
        except (EOFError, KeyboardInterrupt) as exc:
            raise InputClosedError() from exc
        if raw.strip().lower() == BACK_KEY:
            return None
        if raw.strip() == "":
            if optional:
                return ""
            print("This field cannot be empty.")
            continue
        if validator_func is not None:
            ok, msg = validator_func(raw)
            if not ok:
                print(f"Invalid input: {msg}")
                continue
        return raw


def _cell(value, limit=TABLE_CELL_LIMIT):
    if value is None or value == "":
        return "-"
    text = str(value)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def print_table(rows, columns):
    """Print rows as a text table. columns is a list of (key, header) tuples."""
    if not rows:
        print("No records found.")
        return
    headers = [title for _, title in columns]
    body = [[_cell(row.get(key)) for key, _ in columns] for row in rows]
    widths = [max([len(headers[i])] + [len(line[i]) for line in body]) for i in range(len(columns))]
    row_format = "  ".join("{:<" + str(width) + "}" for width in widths)
    print(row_format.format(*headers))
    print("  ".join("-" * width for width in widths))
    for line in body:
        print(row_format.format(*line))
    print(f"\nTotal: {len(rows)} record(s)")


def safe_call(func, *args, **kwargs):
    """Run a menu action; unexpected exceptions are logged and reported without crashing."""
    try:
        return func(*args, **kwargs)
    except InputClosedError:
        raise
    except Exception as exc:  # noqa: BLE001 - keep the program running
        log_error("menu_action", f"{type(exc).__name__}: {exc}")
        print("\n[FAILED] An unexpected error occurred and the operation was cancelled. "
              "The system is still running.")
        pause()
        return None


def run_menu(title, options, help_text="", is_active=None, back_label="Back"):
    """Generic multi-option menu.

    options: list of (key, label, handler). Keys are matched case-insensitively.
    Shortcuts: 'h' shows help, 'b' goes back. Returns when the user goes back or
    when is_active() becomes False.
    """
    while True:
        if is_active is not None and not is_active():
            return
        print_banner(title)
        for key, label, _ in options:
            print(f"  [{key}] {label}")
        print(f"  [h] Help    [b] {back_label}")
        choice = prompt("\nSelect an option: ").lower()
        if choice == BACK_KEY:
            return
        if choice == "h":
            print(f"\n{help_text or 'No help is available for this menu.'}")
            pause()
            continue
        matches = [option for option in options if option[0].lower() == choice]
        if not matches:
            print("Invalid option. Please try again.")
            continue
        safe_call(matches[0][2])
