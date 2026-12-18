"""Console helpers: input reading, validation loops, menus and confirmations."""
import getpass

from utils.database import DatabaseError
from utils.logger import log_error
from utils.validators import validator


class CancelInput(Exception):
    """Raised when the user enters 0 at a prompt to cancel the current operation."""


class SessionInterrupted(Exception):
    """Raised when standard input is closed or interrupted; ends the session."""


def _strip_illegal(text):
    return "".join(ch for ch in text if ch.isprintable()).strip()


def read_line(message):
    try:
        raw = input(message)
    except (EOFError, KeyboardInterrupt):
        print()
        raise SessionInterrupted() from None
    return _strip_illegal(raw)


def read_secret(message):
    """Read a password without echo. Ctrl+C here cancels the current operation."""
    try:
        raw = getpass.getpass(message)
    except EOFError:
        print()
        raise SessionInterrupted() from None
    except KeyboardInterrupt:
        print()
        raise CancelInput() from None
    return "".join(ch for ch in raw if ch.isprintable())


def prompt(message):
    return read_line(f"{message}: ")


def prompt_validated(message, checker, optional=False):
    """Prompt until the checker accepts the input. Enter 0 to cancel."""
    while True:
        value = prompt(message)
        if value == "0":
            raise CancelInput()
        if value == "" and optional:
            return None
        ok, error = checker(value)
        if ok:
            return value
        print(f"  [Invalid] {error} Please try again (enter 0 to cancel).")


def prompt_password(message="Password"):
    while True:
        value = read_secret(f"{message} (input hidden): ")
        ok, error = validator.validate_password(value)
        if ok:
            return value
        print(f"  [Invalid] {error}")


def confirm(question):
    answer = prompt(f"{question} [y/N]").lower()
    return answer in ("y", "yes")


def print_title(title):
    print("\n" + "=" * 60)
    print(f" {title}")
    print("=" * 60)


def print_result(success, message):
    tag = "[SUCCESS]" if success else "[FAILED]"
    print(f"\n{tag} {message}")


def pause():
    read_line("Press Enter to continue...")


def run_action(action):
    """Run a menu action, converting errors into friendly messages so the program keeps running."""
    try:
        action()
    except CancelInput:
        print("Operation cancelled.")
    except SessionInterrupted:
        raise
    except DatabaseError as exc:
        print(f"[ERROR] {exc}")
    except Exception as exc:  # noqa: BLE001 - keep the program alive on unexpected errors
        log_error("ui_action", f"{type(exc).__name__}: {exc}")
        print("[ERROR] An unexpected error occurred. The operation was not completed.")


def run_menu(title, options, back_label="Back"):
    """Show a menu until the user chooses back (0 or q).

    options: list of (key, shortcut, label, action) tuples.
    """
    while True:
        print_title(title)
        for key, shortcut, label, _action in options:
            print(f"  [{key}] {label:<38} shortcut: {shortcut}")
        print(f"  [0] {back_label:<38} shortcut: q")
        choice = prompt("Select an option").lower()
        if choice in ("0", "q"):
            return
        handler = None
        for key, shortcut, _label, action in options:
            if choice in (key, shortcut):
                handler = action
                break
        if handler is None:
            print("Invalid option. Please try again (type h in the main menu for help).")
            continue
        run_action(handler)
