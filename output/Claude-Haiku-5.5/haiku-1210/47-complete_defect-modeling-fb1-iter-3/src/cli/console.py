"""Shared console utilities: prompts, validated input, tables, confirmations, help and menu loop."""
import getpass

from utils.logger import log_error
from utils.validators import validator

CANCEL_TOKEN = ":back"
HELP_KEY = "h"
BACK_KEYS = ("0", "b")


class CancelAction(Exception):
    """Raised when the user types :back to abandon the current action."""


class ExitProgram(Exception):
    """Raised to end the program gracefully."""


class MenuItem:
    """A menu entry with a numeric index, a letter shortcut, a label and an action."""

    def __init__(self, shortcut, label, action):
        self.shortcut = shortcut.lower()
        self.label = label
        self.action = action


def read_input(prompt_text):
    """Read a line; typing ':back' raises CancelAction; end-of-input exits the program."""
    try:
        raw = input(prompt_text)
    except EOFError:
        raise ExitProgram() from None
    except KeyboardInterrupt:
        print()
        raise ExitProgram() from None
    text = raw.strip()
    if text.lower() == CANCEL_TOKEN:
        raise CancelAction()
    return text


def read_password(label):
    try:
        return getpass.getpass(f"{label}: ")
    except (EOFError, KeyboardInterrupt):
        raise ExitProgram() from None


def pause():
    try:
        input("\nPress Enter to continue...")
    except (EOFError, KeyboardInterrupt):
        raise ExitProgram() from None


def print_header(title):
    line = "=" * 60
    print(f"\n{line}\n {title}\n{line}")


def prompt_validated(label, check, optional=False):
    """Prompt until ``check(text)`` returns valid. Blank returns None when optional."""
    hint = " (optional, blank to skip)" if optional else ""
    while True:
        text = read_input(f"{label}{hint}: ")
        if not text and optional:
            return None
        ok, msg = check(text)
        if ok:
            return text
        print(f"  Invalid input: {msg}")


def prompt_int(label, minimum=0, maximum=None):
    while True:
        text = read_input(f"{label}: ")
        number = validator.parse_non_negative_int(text)
        if number is not None and number >= minimum and (maximum is None or number <= maximum):
            return number
        bound = f"{minimum}" if maximum is None else f"{minimum}-{maximum}"
        print(f"  Invalid input: please enter a whole number between {bound}.")


def confirm(question):
    answer = read_input(f"{question} [y/N]: ").lower()
    return answer in ("y", "yes")


def _cell(value):
    return "" if value is None else str(value)


def _fit(text, width):
    if len(text) <= width:
        return text
    if width <= 3:
        return text[:width]
    return text[: width - 2] + ".."


def print_table(rows, columns):
    """Print dict rows. ``columns`` is a list of (key, label, max_width) tuples."""
    if not rows:
        print("  (no records)")
        return
    widths = []
    for key, label, max_width in columns:
        longest = max([len(label)] + [len(_cell(row.get(key))) for row in rows])
        widths.append(min(longest, max_width))
    header = "  ".join(_fit(label, width).ljust(width) for (_, label, _), width in zip(columns, widths))
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        line = "  ".join(
            _fit(_cell(row.get(key)), width).ljust(width)
            for (key, _, _), width in zip(columns, widths)
        )
        print("  " + line.rstrip())


def show_help():
    """Interactive help center with input formats, function descriptions and shortcuts."""
    topics = {
        "1": ("Input format instructions", [
            "Student ID : 1-20 letters or digits, no spaces or special characters (e.g. 2024001).",
            "Name       : 1-20 characters; English or Chinese letters, digits, spaces, . ' -",
            "Password   : required, up to 64 characters; stored only as an MD5 hash.",
            "Contact    : optional, up to 30 characters; phone number or e-mail address.",
            "Book ID    : 1-30 characters; letters, digits, hyphens, underscores, dots (ISBN recommended).",
            "Title      : 1-30 characters.  Author: 1-20 characters.",
            "Category   : optional, up to 10 characters.  Publisher: optional, up to 30 characters.",
            "Dates      : YYYY-MM-DD, e.g. 2024-05-31 (publication date is optional).",
            "Stock      : a non-negative whole number.",
            "Cancel     : type :back at any prompt to abandon the current action.",
        ]),
        "2": ("Function descriptions", [
            "Borrow      : borrow a copy of an in-stock book (max 5 books, 30-day loan period).",
            "Return      : return a borrowed book; the reservation queue is notified in order.",
            "Reserve     : join the queue for a book that is currently out of stock.",
            "History     : view currently borrowed, reserved and returned items.",
            "Search      : fuzzy title search and exact author/category/publisher/ID filters.",
            "Book status : details and circulation status of one book.",
            "User admin  : list, add, update, delete users and grant/revoke administrator rights.",
            "Book admin  : add, modify (stock changes keep loan counts), delete (with confirmation), search.",
            "Circulation : process borrow/return on behalf of a student; view loans, overdue items, queues.",
            "Statistics  : totals, low-stock books (< 3 copies), circulation ranking, PNG charts in data/charts.",
            "Data        : export/import users and books (JSON/CSV), backup/restore, view the system log.",
        ]),
        "3": ("Shortcut key prompts", [
            "Each menu shows numbered options with a letter shortcut in brackets, e.g. [o].",
            "Type the number or the letter to choose an option.",
            "0 or b  : go back to the previous menu (Logout in the user/admin menus).",
            "h       : open this help center from any menu.",
            "Confirmations accept y (yes) or Enter/n (no).",
            "Typing :back at any prompt cancels the current action.",
        ]),
    }
    while True:
        print_header("HELP CENTER")
        print("  1. Input format instructions")
        print("  2. Function descriptions")
        print("  3. Shortcut key prompts")
        print("  0. Back [b]")
        try:
            choice = read_input("\nSelect a help topic: ").lower()
        except CancelAction:
            return
        if choice in BACK_KEYS:
            return
        if choice in topics:
            title, lines = topics[choice]
            print_header(title)
            for line in lines:
                print(f"  {line}")
            pause()
        else:
            print("  Invalid option. Please try again.")


def _match_item(items, choice):
    if choice.isdigit():
        index = int(choice)
        if 1 <= index <= len(items):
            return items[index - 1]
        return None
    for item in items:
        if item.shortcut == choice:
            return item
    return None


def run_menu(title, items, back_label="Back"):
    """Show a menu and dispatch choices until the user goes back."""
    while True:
        print_header(title)
        for number, item in enumerate(items, start=1):
            print(f"  {number}. {item.label} [{item.shortcut}]")
        print(f"  0. {back_label} [b]")
        print("  h. Help (input formats, functions, shortcut keys)")
        try:
            choice = read_input("\nSelect an option: ").lower()
        except CancelAction:
            return
        if choice in BACK_KEYS:
            return
        if choice == HELP_KEY:
            show_help()
            continue
        selected = _match_item(items, choice)
        if selected is None:
            print("  Invalid option. Please try again, or press h for help.")
            continue
        try:
            selected.action()
        except CancelAction:
            print("  Action cancelled.")
        except ExitProgram:
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("MENU", f"{title}: {exc!r}")
            print("  An unexpected error occurred. The operation was not completed.")
