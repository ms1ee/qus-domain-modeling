"""Shared command-line helpers: input handling, validation prompts, menus and help text."""
import getpass

from utils.logger import log_error
from utils.validators import validator

BACK_KEYS = ("b",)
HOME_KEYS = ("m",)
HELP_KEYS = ("h",)


class NavigateBack(Exception):
    """Raised when the user asks to return to the previous menu."""


class NavigateHome(Exception):
    """Raised when the user asks to return to the main menu."""


class ExitProgram(BaseException):
    """Raised when the user chooses to exit the whole system."""


def read_line(prompt, allow_nav=True):
    raw = input(prompt).strip()
    if allow_nav:
        low = raw.lower()
        if low in BACK_KEYS:
            raise NavigateBack()
        if low in HOME_KEYS:
            raise NavigateHome()
    return raw


def ask_valid(prompt, check, optional=False):
    """Prompt until the input passes check(raw) -> (bool, message). Empty optional input returns ''."""
    while True:
        raw = read_line(prompt)
        if raw == "" and optional:
            return ""
        ok, err = check(raw)
        if ok:
            return raw
        print(f"  Input error: {err} (type 'b' to go back)")


def prompt_password(prompt, allow_nav=True):
    raw = getpass.getpass(prompt)
    if allow_nav and raw.strip().lower() == "b":
        raise NavigateBack()
    return raw


def ask_new_password():
    """Ask for a valid password twice. Returns the password."""
    while True:
        password = prompt_password("New password (6-20 characters, no spaces): ")
        ok, err = validator.validate_password(password)
        if not ok:
            print(f"  Input error: {err}")
            continue
        confirm_value = prompt_password("Confirm password: ")
        if confirm_value != password:
            print("  Input error: passwords do not match. Please try again.")
            continue
        return password


def confirm(message):
    """Ask a yes/no question. Returns True only for an explicit yes."""
    answer = read_line(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause():
    input("Press Enter to continue...")


def show_result(success, message):
    status = "SUCCESS" if success else "FAILED"
    print(f"\n[{status}] {message}")


def print_table(headers, rows):
    str_rows = [["" if cell is None else str(cell) for cell in row] for row in rows]
    widths = [len(h) for h in headers]
    for row in str_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    line = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    print(line)
    print("| " + " | ".join(h.ljust(w) for h, w in zip(headers, widths)) + " |")
    print(line)
    for row in str_rows:
        print("| " + " | ".join(c.ljust(w) for c, w in zip(row, widths)) + " |")
    print(line)
    if not str_rows:
        print("  (no records)")


class Option:
    def __init__(self, label, handler, shortcut=None):
        self.label = label
        self.handler = handler
        self.shortcut = shortcut


class Menu:
    """A numbered menu with letter shortcuts, Back (b), Main menu (m) and Help (h)."""

    def __init__(self, title, options, root=False):
        self.title = title
        self.options = list(options)
        self.root = root

    def _print(self):
        width = 64
        print()
        print("=" * width)
        print(f" {self.title}")
        print("=" * width)
        for index, option in enumerate(self.options, start=1):
            hint = f"   (shortcut: {option.shortcut})" if option.shortcut else ""
            print(f"  {index}. {option.label}{hint}")
        print("-" * width)
        if self.root:
            print("  [b] Exit   [h] Help")
        else:
            print("  [b] Back   [m] Main menu   [h] Help")

    def _resolve(self, choice):
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(self.options):
                return self.options[index - 1]
            return None
        for option in self.options:
            if option.shortcut and option.shortcut == choice:
                return option
        return None

    def run(self):
        while True:
            self._print()
            choice = read_line("Select an option: ", allow_nav=False).lower()
            if choice in BACK_KEYS:
                return
            if choice in HOME_KEYS:
                if self.root:
                    continue
                raise NavigateHome()
            if choice in HELP_KEYS:
                show_help_index()
                continue
            option = self._resolve(choice)
            if option is None:
                print("Invalid option. Please try again (or type 'h' for help).")
                continue
            try:
                option.handler()
            except NavigateBack:
                continue
            except NavigateHome:
                if self.root:
                    continue
                raise
            except (EOFError, KeyboardInterrupt):
                raise
            except Exception as exc:  # keep the program running on unexpected errors
                log_error("MENU", f"{self.title}: {exc}")
                print("An unexpected error occurred. The operation was cancelled; please try again.")


def show_help_index():
    Menu("HELP INFORMATION", [
        Option("Input format instructions", show_input_help, "i"),
        Option("Function descriptions", show_function_help, "f"),
        Option("Shortcut keys", show_shortcut_help, "k"),
    ]).run()


def show_input_help():
    print("""
INPUT FORMAT INSTRUCTIONS
  Student ID : 4-10 letters or digits, no special characters.
  Password   : 6-20 characters, no spaces.
  Name       : 1-20 characters; Chinese characters, English letters, spaces, '.' or '-'.
  Contact    : optional; phone number (digits, +, - and spaces) or e-mail address.
  Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended).
  Book title : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, up to 10 characters.   Publisher: optional, up to 30 characters.
  Pub. date  : optional; YYYY-MM-DD, must be a real calendar date (e.g. 2024-02-29).
  Stock      : non-negative whole number.
  Characters < > ` \\ and control characters are not accepted in text fields.
""")
    pause()


def show_function_help():
    print("""
FUNCTION DESCRIPTIONS
  Regular users : borrow, return, reserve (queue), cancel reservation, search books,
                  book status, personal circulation history, profile.
  Administrators: user management (list, view, register, update, role, delete),
                  book management (search, add, update, delete), circulation management
                  (borrow/return/reserve for a student, overdue and active loans),
                  system statistics and charts, JSON/CSV import and export,
                  backup and recovery, system log viewer, and all regular user functions.
  Borrow limits : 5 books for regular users, 10 for administrators; loan period 30 days.
  Reservations  : possible only when no copies are free; queue is first-come, first-served.
""")
    pause()


def show_shortcut_help():
    print("""
SHORTCUT KEYS
  Numbers or the letter shortcut shown next to each option select that option.
  b : go back to the previous menu (Exit on the main menu)
  m : return to the main menu
  h : show help information
  Ctrl+C : stop the program safely at any time
""")
    pause()
