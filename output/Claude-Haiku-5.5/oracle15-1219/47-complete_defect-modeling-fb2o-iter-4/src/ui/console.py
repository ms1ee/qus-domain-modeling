"""Console helpers: prompts, validation loops, tables, menus and permission guards."""
import functools

from services.auth_service import auth_service
from utils.logger import log_error, log_operation

BACK_KEYS = ("0", "b", "back")
HELP_KEYS = ("h", "help", "?")
QUIT_KEYS = ("q", "quit")
CANCEL_TOKEN = "!cancel"


class ExitRequested(Exception):
    """Raised when the user asks to leave the program."""


class OperationCancelled(Exception):
    """Raised when the user cancels the current input flow with !cancel."""


def prompt(message):
    """Read a line of input. Raises ExitRequested on EOF/Ctrl+C, OperationCancelled on !cancel."""
    try:
        value = input(message)
    except EOFError:
        raise ExitRequested()
    except KeyboardInterrupt:
        print()
        raise ExitRequested()
    value = value.strip()
    if value.lower() == CANCEL_TOKEN:
        raise OperationCancelled()
    return value


def ask_value(message, validator_fn, optional=False):
    """Prompt until the value passes validator_fn. Returns None for a blank optional value."""
    while True:
        value = prompt(message)
        if optional and value == "":
            return None
        ok, error = validator_fn(value)
        if ok:
            return value
        print_error(error)


def confirm(message) -> bool:
    answer = prompt(f"{message} (y/n): ").lower()
    return answer in ("y", "yes")


def print_header(title):
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def print_section(title):
    print(f"\n--- {title} ---")


def print_info(message):
    print(f"[INFO] {message}")


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_result(result):
    """Print a (bool, message) result. Returns the boolean."""
    ok, message = result
    if ok:
        print_success(message)
    else:
        print_error(message)
    return ok


def print_table(rows, columns):
    """Print dict rows as a table. columns is a list of (key, label, width)."""
    if not rows:
        print("  (no records)")
        return
    header = " | ".join(label.ljust(width) for _, label, width in columns)
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        cells = []
        for key, _, width in columns:
            value = row.get(key)
            text = "-" if value is None or value == "" else str(value)
            if len(text) > width:
                text = text[: width - 3] + "..." if width > 3 else text[:width]
            cells.append(text.ljust(width))
        print("  " + " | ".join(cells))


def ensure_logged_in() -> bool:
    if auth_service.current_user is None:
        print_error("You must be logged in to do this.")
        return False
    return True


def ensure_admin() -> bool:
    user = auth_service.current_user
    if user is None or not user.is_admin:
        print_error("Access denied: administrator privileges are required.")
        log_operation("permission_denied", user, "administrator operation attempted")
        return False
    return True


def admin_only(func):
    """Decorator that verifies administrator permission before running a menu action."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not ensure_admin():
            return None
        return func(*args, **kwargs)

    return wrapper


class Menu:
    """A command menu. Items are tuples (number, shortcut, label, action)."""

    def __init__(self, title, items, help_callback=None, back_label="Back"):
        self.title = title
        self.items = items
        self.help_callback = help_callback
        self.back_label = back_label

    def show(self):
        print_header(self.title)
        for number, shortcut, label, _ in self.items:
            print(f"  [{number}] {label:<34} (shortcut: {shortcut})")
        print(f"  [0] {self.back_label}")
        print("  Type 'h' for help, 'q' to quit the system, '!cancel' to abort an input.")

    def _find(self, choice):
        for item in self.items:
            if choice == item[0] or choice == item[1]:
                return item
        return None

    def run(self):
        """Run the menu loop until the user goes back (0/b) or an ExitRequested is raised."""
        while True:
            self.show()
            try:
                choice = prompt("Enter option: ").lower()
            except OperationCancelled:
                print_info("Operation cancelled.")
                continue
            if choice in QUIT_KEYS:
                raise ExitRequested()
            if choice in BACK_KEYS:
                return
            if choice in HELP_KEYS:
                if self.help_callback is not None:
                    self.help_callback()
                else:
                    print_info("No help is available for this menu.")
                continue
            item = self._find(choice)
            if item is None:
                print_error("Invalid option. Please try again.")
                continue
            try:
                item[3]()
            except OperationCancelled:
                print_info("Operation cancelled.")
            except ExitRequested:
                raise
            except Exception as exc:
                log_error(f"menu:{self.title}", repr(exc))
                print_error("An unexpected error occurred. The operation was aborted; the system is still running.")
