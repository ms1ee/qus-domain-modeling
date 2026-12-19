"""Console helpers: prompts, validated input, tables, confirmations and the Menu class."""
import getpass

from utils.logger import log_error

CANCEL_WORD = "/cancel"
EXIT = "__exit__"


class CancelInput(Exception):
    """Raised when the user aborts a prompt with /cancel."""


def read_line(prompt):
    """Read one line from stdin. EOFError is propagated to the application entry point."""
    return input(prompt)


def print_header(title):
    print("\n" + "=" * 64)
    print(f" {title}")
    print("=" * 64)


def print_result(ok, message):
    print(("[SUCCESS] " if ok else "[ERROR] ") + message)


def ask(label, validator_fn=None, allow_empty=False):
    """Prompt until a valid value is entered. Raises CancelInput on /cancel."""
    while True:
        raw = read_line(f"{label} ({CANCEL_WORD} to abort): ").strip()
        if raw.lower() == CANCEL_WORD:
            raise CancelInput()
        if raw == "":
            if allow_empty:
                return ""
            print("[ERROR] Input cannot be empty.")
            continue
        if validator_fn is not None:
            ok, msg = validator_fn(raw)
            if not ok:
                print(f"[ERROR] {msg}")
                continue
        return raw


def ask_password(label, validator_fn=None, allow_empty=False):
    """Prompt for a password without echo. Raises CancelInput on /cancel."""
    while True:
        raw = getpass.getpass(f"{label} ({CANCEL_WORD} to abort): ")
        if raw == CANCEL_WORD:
            raise CancelInput()
        if raw == "":
            if allow_empty:
                return ""
            print("[ERROR] Password cannot be empty.")
            continue
        if validator_fn is not None:
            ok, msg = validator_fn(raw)
            if not ok:
                print(f"[ERROR] {msg}")
                continue
        return raw


def confirm_action(message):
    """Require the user to type 'yes' before a critical action."""
    print(f"[WARNING] {message}")
    answer = read_line("Type 'yes' to confirm, anything else to cancel: ").strip().lower()
    return answer == "yes"


def pause():
    read_line("Press Enter to continue...")


def print_rows(rows, columns):
    """Print a list of dict rows as a simple aligned table."""
    if not rows:
        print("No records found.")
        return

    def fmt(value):
        s = "" if value is None else str(value)
        return s if len(s) <= 40 else s[:37] + "..."

    widths = [max([len(c)] + [len(fmt(r.get(c))) for r in rows]) for c in columns]
    header = " | ".join(c.ljust(w) for c, w in zip(columns, widths))
    print(header)
    print("-" * len(header))
    for row in rows:
        print(" | ".join(fmt(row.get(c)).ljust(w) for c, w in zip(columns, widths)))
    print(f"Total: {len(rows)}")


class Menu:
    """A command menu. Items are (shortcut, label, handler). Handlers may return EXIT."""

    def __init__(self, title, items, help_callback=None):
        self.title = title
        self.items = items
        self.help_callback = help_callback

    def _show(self):
        print_header(self.title)
        for index, (shortcut, label, _handler) in enumerate(self.items, start=1):
            print(f"  {index:>2}. {label:<42} [{shortcut}]")
        print("   0. Back to previous menu        [0]")
        print("   h. Help                         [h]")

    def _find(self, choice):
        for index, (shortcut, _label, handler) in enumerate(self.items, start=1):
            if choice == str(index) or choice == shortcut:
                return handler
        return None

    def run(self):
        """Run the menu loop. Returns None when going back, or EXIT to terminate the program."""
        while True:
            self._show()
            choice = read_line("Select an option: ").strip().lower()
            if choice in ("0", "back"):
                return None
            if choice in ("h", "help", "?"):
                if self.help_callback is not None:
                    self.help_callback()
                continue
            handler = self._find(choice)
            if handler is None:
                print("[ERROR] Invalid option. Enter a number, a shortcut key, 'h' for help or '0' to go back.")
                continue
            try:
                result = handler()
            except CancelInput:
                print("Operation cancelled.")
                continue
            except EOFError:
                raise
            except Exception as exc:
                log_error("menu", f"{type(exc).__name__}: {exc}")
                print("[ERROR] An unexpected error occurred. The system is still running; please try again.")
                continue
            if result == EXIT:
                return EXIT
