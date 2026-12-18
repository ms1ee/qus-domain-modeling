"""Help information screens."""
from cli.console import pause_screen, print_section, print_title, run_menu

HELP_OPTIONS = [
    ("1", "in", "Input format instructions"),
    ("2", "fn", "Function descriptions"),
    ("3", "sk", "Shortcut keys"),
    ("4", "rl", "Borrowing and reservation rules"),
]


def _show_input_formats():
    print_title("INPUT FORMAT INSTRUCTIONS")
    print("  Student ID : 1-20 characters, letters and digits only.")
    print("  Name       : 1-20 characters, Chinese characters, letters, spaces, . ' -")
    print("  Password   : 6-32 characters (stored as an MD5 hash).")
    print("  Contact    : optional, up to 30 characters (phone or e-mail).")
    print("  Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended).")
    print("  Book title : 1-30 characters.   Author: 1-20 characters.")
    print("  Category   : optional, up to 10 characters.   Publisher: optional, up to 30.")
    print("  Date       : YYYY-MM-DD (for example 2024-05-31). Invalid dates are rejected.")
    print("  Quantity   : non-negative whole number.")
    print("  File path  : full or relative path ending in .json or .csv.")
    print("  At any prompt type /cancel to abort the current operation.")
    pause_screen()


def _show_functions():
    print_title("FUNCTION DESCRIPTIONS")
    print("  Regular users : borrow, return, reserve/cancel reservation, query history,")
    print("                  search books, book status, change password.")
    print("  Administrators: user management, book management, circulation management,")
    print("                  system statistics and charts, backup/restore, import/export,")
    print("                  plus all regular user functions.")
    print("  Main menu     : login, register, system information, help, exit.")
    pause_screen()


def _show_shortcuts():
    print_title("SHORTCUT KEYS")
    print("  Numbers  : type the number shown in brackets, e.g. 1")
    print("  Words    : type the shortcut shown in brackets, e.g. bo (borrow), ad (add book)")
    print("  0 or b   : go back to the previous menu")
    print("  h        : show help from any menu")
    print("  q        : quit the system (from any menu)")
    print("  /cancel  : cancel the current input prompt")
    pause_screen()


def _show_rules():
    print_title("BORROWING AND RESERVATION RULES")
    print("  - Each loan period is 30 days; loans older than that are shown as OVERDUE.")
    print("  - Regular users may hold up to 5 books; administrators up to 10.")
    print("  - A user may borrow at most 2 copies of the same book at the same time.")
    print("  - Books with no available copies cannot be borrowed; reserve them instead.")
    print("  - Reservations join a first-come, first-served queue (up to the stock quantity).")
    print("  - When a book is returned, the first user in the queue is notified.")
    pause_screen()


def show_help_menu():
    handlers = {
        "1": _show_input_formats,
        "2": _show_functions,
        "3": _show_shortcuts,
        "4": _show_rules,
    }
    run_menu("HELP INFORMATION", HELP_OPTIONS, handlers, back_label="Back to previous menu")
