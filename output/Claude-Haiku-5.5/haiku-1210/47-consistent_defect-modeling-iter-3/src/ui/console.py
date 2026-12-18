"""Console helpers shared by all menus: navigation, prompts, validation and confirmation."""
import getpass

from utils.logger import log_error
from utils.validators import validator

SHORTCUT_HELP = (
    "Shortcut keys:\n"
    "  0 or b  - go back to the previous menu\n"
    "  m       - return to the main menu (ends the current session)\n"
    "  h       - show this shortcut list\n"
    "  !       - cancel the current input and go back\n"
    "  letters in brackets, e.g. (u), select the matching menu item directly"
)


class NavigationSignal(Exception):
    """Base class for navigation requests."""


class NavigateBack(NavigationSignal):
    """Return to the previous menu or cancel the current input."""


class NavigateMain(NavigationSignal):
    """Return to the main menu."""


class MenuItem:
    def __init__(self, key, shortcut, label, action):
        self.key = key
        self.shortcut = shortcut
        self.label = label
        self.action = action


def print_title(title):
    line = "=" * 64
    print(f"\n{line}\n{title.center(64)}\n{line}")


def print_result(ok, message):
    prefix = "[SUCCESS]" if ok else "[FAILED]"
    print(f"  {prefix} {message}")


def read_choice(prompt="Select an option: ") -> str:
    while True:
        raw = input(prompt).strip().lower()
        if raw == "h":
            print(SHORTCUT_HELP)
            continue
        return raw


def run_action(action):
    """Run a menu action. Cancels and navigation are handled; unexpected errors are logged."""
    try:
        action()
    except NavigateBack:
        return
    except NavigationSignal:
        raise
    except (EOFError, KeyboardInterrupt):
        raise
    except Exception as exc:
        log_error("menu action", f"{type(exc).__name__}: {exc}")
        print(f"  [ERROR] An unexpected problem occurred ({type(exc).__name__}). "
              "It has been logged; you can continue.")


def run_menu(title, items, back_label="Back to previous menu"):
    while True:
        print_title(title)
        for item in items:
            hint = f" ({item.shortcut})" if item.shortcut else ""
            print(f"  [{item.key}] {item.label}{hint}")
        print(f"  [0] {back_label}")
        print("  [m] Main menu    [h] Shortcut keys")
        choice = read_choice()
        if choice in ("0", "b"):
            return
        if choice == "m":
            raise NavigateMain()
        selected = next(
            (item for item in items if choice == item.key or (item.shortcut and choice == item.shortcut)),
            None,
        )
        if selected is None:
            print("  Invalid option. Please try again.")
            continue
        run_action(selected.action)


def read_field(label) -> str:
    raw = input(f"  {label}: ").strip()
    if raw == "!":
        raise NavigateBack()
    return raw


def ask_field(label, validate, optional=False):
    """Prompt until the value passes the validator. Returns None for an empty optional field."""
    hint = " (optional, Enter to skip)" if optional else ""
    while True:
        raw = read_field(f"{label}{hint}")
        if optional and raw == "":
            return None
        ok, err = validate(raw)
        if ok:
            return raw
        print(f"  Invalid input: {err}")


def ask_password(label="Password", confirm=False) -> str:
    while True:
        raw = getpass.getpass(f"  {label} (6-40 characters, '!' to cancel): ")
        if raw == "!":
            raise NavigateBack()
        ok, err = validator.validate_password(raw)
        if not ok:
            print(f"  Invalid input: {err}")
            continue
        if confirm:
            again = getpass.getpass("  Confirm password: ")
            if again != raw:
                print("  Passwords do not match. Please try again.")
                continue
        return raw


def read_secret(label) -> str:
    raw = getpass.getpass(f"  {label} ('!' to cancel): ")
    if raw == "!":
        raise NavigateBack()
    return raw


def confirm(message) -> bool:
    raw = input(f"  {message} [y/N]: ").strip().lower()
    return raw in ("y", "yes")


def pause():
    input("  Press Enter to continue...")
