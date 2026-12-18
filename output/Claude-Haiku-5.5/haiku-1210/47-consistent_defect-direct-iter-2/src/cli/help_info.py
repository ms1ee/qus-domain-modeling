"""Help text for the command-line interface."""

HELP_TOPICS = {
    "general": (
        "GENERAL HELP",
        [
            "The system has two roles:",
            "  - Regular users: borrow, return, reserve and query books.",
            "  - Administrators: everything above plus user management, book management,",
            "    circulation management, system statistics, data import/export and backups.",
            "Log in from the main menu with your student ID and password.",
            "Default administrator account: student ID 'admin', password 'admin123'.",
            "Change the default password after the first login (User management > Update user).",
        ],
    ),
    "input": (
        "INPUT FORMAT INSTRUCTIONS",
        [
            "Student ID : 1-20 letters or digits, no spaces or symbols (e.g. 2024001).",
            "Name       : 1-20 characters; Chinese or English letters, spaces, '.', '-' or apostrophe.",
            "Password   : 6-40 characters (stored only as an MD5 hash). Typing is hidden.",
            "Contact    : optional phone number (digits, +, -, brackets) or e-mail address (max 30).",
            "Book ID    : 1-30 letters, digits, hyphens, dots or underscores (ISBN recommended).",
            "Title      : 1-30 characters.   Author: 1-20 characters.",
            "Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.",
            "Dates      : YYYY-MM-DD (e.g. 2024-03-15). The date must exist.",
            "Stock      : a non-negative whole number.",
            "Type /cancel at any prompt to abort the current operation.",
        ],
    ),
    "functions": (
        "FUNCTION DESCRIPTIONS",
        [
            "Borrow   : up to 5 books for regular users, 10 for administrators; at most 2 copies",
            "           of the same book; loan period 30 days.",
            "Return   : returns one copy; the next user in the reservation queue is notified.",
            "Reserve  : join the queue for a book that is out of stock (queue number is shown).",
            "Query    : search books (title fuzzy; author/category/ID/publisher exact), book status,",
            "           and your own borrowed, returned and reserved records.",
            "Admin    : user CRUD and permissions, book add/update/delete (delete needs confirmation),",
            "           loan and queue lists, statistics, PNG charts, CSV/JSON import and export,",
            "           database backup and restore. Automatic backups run every 24 hours.",
            "Logs     : logs/operation.log and logs/system.log.",
        ],
    ),
    "shortcuts": (
        "SHORTCUT KEYS",
        [
            "Numbers : choose the menu item shown in brackets.",
            "h       : show help.",
            "b       : go back to the previous menu (not available on the main menu).",
            "q       : quit the program from any menu.",
            "/cancel : abort the current input or operation.",
        ],
    ),
    "menu": (
        "MENU NAVIGATION",
        [
            "Main menu -> Administrator menu -> Book management (three levels).",
            "Main menu -> Regular user menu -> Query -> Search / Status / History.",
            "Use [b] to return to the previous level, [q] to quit.",
        ],
    ),
}


def _print_topic(name):
    title, lines = HELP_TOPICS[name]
    print("\n" + "-" * 64)
    print(f" {title}")
    print("-" * 64)
    for line in lines:
        print(f"  {line}")


def show_help(topic="general"):
    """Print one help topic, or every topic when topic == 'all'."""
    if topic == "all":
        for name in ("general", "input", "functions", "shortcuts"):
            _print_topic(name)
        return
    _print_topic(topic if topic in HELP_TOPICS else "general")
