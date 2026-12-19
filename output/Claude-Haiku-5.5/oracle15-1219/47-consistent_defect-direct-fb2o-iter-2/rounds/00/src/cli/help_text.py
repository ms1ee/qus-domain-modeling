"""Help content and the interactive help viewer."""

HELP_TOPICS = [
    (
        "1",
        "Input format instructions",
        """
Student ID : 1-30 characters, letters and digits only (no spaces or symbols).
Name       : 1-20 characters, Chinese or English letters; spaces, dots and hyphens allowed.
Password   : 6-40 characters. Passwords are stored as MD5 hashes.
Contact    : phone number (digits, + and - allowed) or e-mail address, up to 30 characters.
Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended).
Title      : 1-30 characters.  Author: 1-20.  Category: 1-10.  Publisher: 1-30.
Publish date: YYYY-MM-DD, must be a real calendar date.
Stock      : whole number, 0 or greater.
Any prompt accepts 'cancel' to abort the current operation.
""",
    ),
    (
        "2",
        "Function descriptions",
        """
Main menu     : log in, register, search the catalogue without login, system information.
User menu     : borrow, return, reserve, cancel a reservation, search, personal records, book status.
Admin menu    : user management, book management, circulation, statistics and charts,
                data import/export and backups, regular user functions, operation log.
Book search   : title is a fuzzy match; author, category, publisher and book ID are exact matches.
Backups       : automatic daily backups and manual backups are stored in data/backup.
Charts        : PNG charts are saved in data/charts.
Logs          : logs/operation.log (business operations) and logs/system.log (system events, errors).
""",
    ),
    (
        "3",
        "Shortcut keys",
        """
Every menu lists a number and a single-letter shortcut for each option.
Type either one, for example '1' or 'b' in the user menu.
  h  show help at any menu
  x  go back to the previous menu (or exit from the main menu)
  cancel  abort the current input prompt
""",
    ),
    (
        "4",
        "Borrowing and reservation rules",
        """
- A book can be borrowed only when at least one copy is available.
- A user may hold at most 2 copies of the same book.
- Borrowing limit: regular users 5 books, administrators 10 books.
- Loan period is 30 days; loans past the due date are shown as overdue.
- When no copy is available, you may reserve the book. Reservations are a first-come,
  first-served queue; the queue is limited by the number of copies in the library.
- Returning a book notifies the next user in the reservation queue.
""",
    ),
]


def show_help():
    """Display the help topic picker until the user goes back."""
    while True:
        print("\n==================== HELP ====================")
        for key, title, _ in HELP_TOPICS:
            print(f"  [{key}] {title}")
        print("  [0] Back to the previous menu")
        try:
            raw = input("Help topic: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if raw in ("0", "x", ""):
            return
        for key, title, text in HELP_TOPICS:
            if raw == key:
                print(f"\n--- {title} ---")
                print(text.strip("\n"))
                break
        else:
            print("[ERROR] Unknown help topic.")
