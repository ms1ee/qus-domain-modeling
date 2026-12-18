"""Console helpers: prompts, menus, tables, confirmations and help text."""

CANCEL_TOKEN = "!cancel"


class ExitProgram(Exception):
    """Raised when the user chooses to exit the system."""


class GoToMain(Exception):
    """Raised when the user asks to jump straight back to the main menu."""


class CancelInput(Exception):
    """Raised when the user types the cancel token inside a form."""


def prompt(text=""):
    """Read a stripped line of input; exits cleanly on EOF or Ctrl+C."""
    try:
        return input(text).strip()
    except EOFError:
        raise ExitProgram()
    except KeyboardInterrupt:
        print()
        raise ExitProgram()


def confirm(message):
    """Ask a yes/no question. Returns True only for an explicit yes."""
    return prompt(f"{message} [y/N]: ").lower() in ("y", "yes")


def print_header(title):
    print()
    print("=" * 64)
    print(f" {title}")
    print("=" * 64)


def print_menu(title, options):
    print_header(title)
    for key, label in options:
        print(f"  [{key}] {label}")
    print("  Shortcuts: [h] help   [b] back   [m] main menu   [q] quit")


def menu_choice(title, options):
    """Display a menu and return the selected key ('0' for back)."""
    valid_keys = {key for key, _ in options}
    print_menu(title, options)
    while True:
        choice = prompt("Select> ").lower()
        if choice == "h":
            show_help()
        elif choice == "q":
            raise ExitProgram()
        elif choice == "m":
            raise GoToMain()
        elif choice == "b":
            return "0"
        elif choice in valid_keys:
            return choice
        else:
            print("Invalid option. Enter a number from the menu, or h for help.")


def _cell(row, key):
    value = row.get(key)
    return "" if value is None else str(value)


def print_table(rows, columns):
    """Print rows as a table. columns is a list of (key, label) tuples."""
    if not rows:
        print("  (no records)")
        return
    widths = []
    for key, label in columns:
        longest = max([len(label)] + [len(_cell(row, key)) for row in rows])
        widths.append(min(longest, 40))
    header = "  ".join(label.ljust(width) for (_, label), width in zip(columns, widths))
    print(header)
    print("-" * len(header))
    for row in rows:
        line = "  ".join(
            _cell(row, key)[:width].ljust(width) for (key, _), width in zip(columns, widths)
        )
        print(line)


def show_help():
    """Print input format instructions, function descriptions and shortcut keys."""
    print_header("HELP")
    print("INPUT FORMATS")
    print("  Student ID : 1-20 letters or digits, no spaces or special characters")
    print("  Name       : 1-20 characters, Chinese or English letters, spaces, dots, hyphens")
    print("  Password   : 6-40 characters (stored as an MD5 hash)")
    print("  Contact    : optional phone number (e.g. +86 13800000000) or email address")
    print("  Book ID    : 1-30 characters, letters/digits/hyphens (ISBN recommended, need not be unique)")
    print("  Book title : 1-30 characters; Author: 1-20; Category: 1-10; Publisher: 1-30")
    print("  Date       : YYYY-MM-DD (must be a real calendar date)")
    print("  Stock      : non-negative whole number")
    print()
    print("FUNCTIONS")
    print("  Register   : create a regular user account (student ID, name, password, contact)")
    print("  Borrow     : borrow a book; regular users up to 5 books, administrators up to 10;")
    print("               at most 2 copies of the same book; loan period 30 days")
    print("  Return     : return a borrowed book; stock is restored and the reservation queue advances")
    print("  Reserve    : join the queue for a book that is currently out of stock")
    print("  Query      : search books (title fuzzy; author, category, book ID, publisher exact),")
    print("               view book status and your circulation history")
    print("  Admin      : user management, book management, circulation management,")
    print("               statistics with charts (PNG in data/charts), import/export, backup/restore")
    print()
    print("SHORTCUT KEYS")
    print("  h = help    b = back to previous menu    m = main menu    q = quit the system")
    print(f"  {CANCEL_TOKEN} = cancel the current form (typed in place of any field value)")
    print()
