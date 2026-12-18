"""Console helpers: prompts, menus, navigation and messages."""
import functools
import getpass

LINE = "=" * 64
MENU_FOOTER = "Commands: number or shortcut key | h = help | b = back | q = quit system"


class BackRequested(Exception):
    """The user asked to return to the previous menu."""


class QuitRequested(Exception):
    """The user asked to quit the program (or input was closed)."""


def print_header(title):
    print(f"\n{LINE}\n{title.center(64)}\n{LINE}")


def print_success(message):
    print(f"[SUCCESS] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_info(message):
    print(f"[INFO] {message}")


def _read_line(prompt):
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        raise QuitRequested()


def ask(prompt, check=None, secret=False, optional=False):
    """Read a validated value. Typing /back raises BackRequested.

    check: callable(value) -> (bool valid, str error)
    optional: an empty answer is accepted and returned as ""
    """
    while True:
        if secret:
            try:
                value = getpass.getpass(f"{prompt}: ")
            except (EOFError, KeyboardInterrupt):
                raise QuitRequested()
        else:
            value = _read_line(f"{prompt}: ").strip()
            if value.lower() == "/back":
                raise BackRequested()
        if value == "" and optional:
            return ""
        if check is None:
            return value
        ok, message = check(value)
        if ok:
            return value
        print_error(message)


def confirm(question):
    """Ask for an explicit 'yes' before a critical operation."""
    answer = _read_line(f"{question} Type 'yes' to confirm, anything else to cancel: ")
    return answer.strip().lower() == "yes"


def pause():
    _read_line("\nPress Enter to continue...")


def show_menu(title, options):
    print_header(title)
    for key, shortcut, label in options:
        print(f"  [{key}] {label:<46} (shortcut: {shortcut})")
    print(f"\n{MENU_FOOTER}")


def read_choice(title, options, help_text):
    """Show a menu and return the selected key.

    options: list of (key, shortcut_letter, label)
    h shows help, b raises BackRequested, q raises QuitRequested.
    """
    show_menu(title, options)
    while True:
        command = _read_line("Select: ").strip().lower()
        if command == "h":
            print(help_text)
            continue
        if command == "b":
            raise BackRequested()
        if command == "q":
            raise QuitRequested()
        for key, shortcut, _ in options:
            if command == key or command == shortcut.lower():
                return key
        print_error("Unknown option. Enter a menu number, a shortcut key, h, b or q.")


def back_safe(func):
    """Decorator: a BackRequested raised inside the function cancels it quietly."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except BackRequested:
            print_info("Cancelled. Returning to the previous menu.")
            return None
    return wrapper


def run_section(action, allowed=True):
    """Run a sub-menu. Permission is checked first; 'b' returns to the parent menu."""
    if not allowed:
        print_error("You do not have permission to use this function.")
        return
    try:
        action()
    except BackRequested:
        pass
