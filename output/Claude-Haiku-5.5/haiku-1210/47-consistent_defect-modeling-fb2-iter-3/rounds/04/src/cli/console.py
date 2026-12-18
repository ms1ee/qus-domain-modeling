"""Console helpers: input handling, validation loops, menus and tables."""
import getpass

from utils.logger import log_error

CANCEL_TOKEN = "/cancel"
SHORTCUT_HELP = (
    "Shortcut keys:\n"
    "  b  - back to the previous menu\n"
    "  m  - return to the main menu\n"
    "  q  - quit the program\n"
    "  h  - show this shortcut help\n"
    "  /cancel - cancel the current input or operation (at any data prompt)\n"
    "  Menu items may also be selected by their number or shortcut letter."
)
WIDTH = 72


class NavigationSignal(Exception):
    """Base class for navigation requests that unwind menus."""


class GoBack(NavigationSignal):
    """Return to the previous menu."""


class GoMain(NavigationSignal):
    """Return to the main menu."""


class ExitRequest(NavigationSignal):
    """Exit the program."""


class CancelOperation(Exception):
    """The user typed /cancel at a data prompt."""


# ----- printing ----------------------------------------------------
def print_line(char="-", width=WIDTH):
    print(char * width)


def print_title(title):
    print_line("=")
    print(title.center(WIDTH))
    print_line("=")


def _cell(value):
    text = "" if value is None else str(value)
    return text if len(text) <= 40 else text[:37] + "..."


def print_table(headers, rows):
    """Print rows as an aligned text table."""
    if not rows:
        print("  (no records)")
        return
    texts = [[_cell(c) for c in row] for row in rows]
    widths = [len(h) for h in headers]
    for row in texts:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    header_line = " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    print("  " + header_line)
    print("  " + "-+-".join("-" * w for w in widths))
    for row in texts:
        print("  " + " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))


# ----- input -------------------------------------------------------
def read_raw(prompt):
    """input() that turns end-of-input into a clean exit request."""
    try:
        return input(prompt)
    except EOFError:
        raise ExitRequest()


def ask(prompt, optional=False):
    """Ask for a data value. Empty input is rejected unless optional."""
    while True:
        value = read_raw(prompt).strip()
        if value.lower() == CANCEL_TOKEN:
            raise CancelOperation()
        if value or optional:
            return value
        print("  This field cannot be empty. Enter /cancel to abort.")


def ask_valid(prompt, validate_fn, optional=False):
    """Ask for a value and re-prompt in real time until it passes validate_fn."""
    while True:
        value = ask(prompt, optional=optional)
        if optional and not value:
            return ""
        ok, msg = validate_fn(value)
        if ok:
            return value
        print(f"  Invalid input: {msg}")


def ask_password(prompt):
    try:
        value = getpass.getpass(prompt)
    except EOFError:
        raise ExitRequest()
    if value.strip().lower() == CANCEL_TOKEN:
        raise CancelOperation()
    return value


def ask_yes_no(prompt):
    return ask(prompt + " (y/n): ").lower() in ("y", "yes")


def confirm(message):
    """Require the user to type 'yes' to proceed."""
    print(f"  {message}")
    answer = read_raw("  Type 'yes' to confirm, anything else to cancel: ").strip().lower()
    return answer == "yes"


def pause():
    read_raw("Press Enter to continue...")


def menu_choice(prompt="Select an option: "):
    """Read a menu selection and handle global shortcut keys."""
    while True:
        value = read_raw(prompt).strip().lower()
        if value == "b":
            raise GoBack()
        if value == "m":
            raise GoMain()
        if value == "q":
            raise ExitRequest()
        if value == "h":
            print(SHORTCUT_HELP)
            continue
        return value


# ----- menus -------------------------------------------------------
def run_action(handler, label):
    """Run a menu action; navigation signals propagate, other errors are reported."""
    try:
        handler()
    except NavigationSignal:
        raise
    except CancelOperation:
        print("  Operation cancelled.")
    except Exception as exc:  # the program must not crash on unexpected errors
        log_error(f"menu action '{label}'", repr(exc))
        print("  An unexpected error occurred. The operation was not completed.")
        print("  Details have been recorded in logs/system.log.")


def show_menu(title, items, allow_back=True):
    """Display a menu until the user goes back.

    items: list of (number, shortcut_letter_or_None, label, handler).
    """
    while True:
        print_title(title)
        for number, shortcut, label, _handler in items:
            hint = f"   (shortcut: {shortcut})" if shortcut else ""
            print(f"  [{number}] {label}{hint}")
        print_line()
        back_hint = "b=back  " if allow_back else ""
        print(f"  {back_hint}m=main menu  q=quit  h=shortcut help")
        try:
            choice = menu_choice("Select an option: ")
        except GoBack:
            if allow_back:
                return
            print("  This is the top-level menu.")
            continue
        selected = None
        for item in items:
            if choice == str(item[0]) or (item[1] and choice == item[1]):
                selected = item
                break
        if selected is None:
            print("  Invalid option, please try again.")
            continue
        try:
            run_action(selected[3], selected[2])
        except GoBack:
            return
