"""Help information: input formats, function descriptions, shortcut keys and borrowing rules."""

HELP_TOPICS = {
    "1": ("Input format instructions", [
        "Student ID : 1-30 characters, letters and digits only (no spaces or symbols).",
        "Password   : 6-40 characters. It is stored as an MD5 hash, never in plain text.",
        "Name       : 1-20 characters; Chinese or English letters, spaces, dots, hyphens.",
        "Contact    : optional phone number (digits, spaces, hyphens) or e-mail address.",
        "Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended).",
        "Title      : 1-30 characters.   Author: 1-20 characters.",
        "Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.",
        "Dates      : YYYY-MM-DD (e.g. 2024-03-15); the calendar date must exist.",
        "Stock      : a non-negative whole number.",
        "Import/export files: JSON (a list of objects) or CSV (with a header row).",
        "Type /cancel at any prompt to abandon the current operation.",
    ]),
    "2": ("Function descriptions", [
        "Regular users : borrow, return, reserve (queue), cancel reservation,",
        "                personal history, book search and book status.",
        "Administrators: user management (CRUD, permissions), book management (CRUD,",
        "                search, status), circulation (loans, overdue, reservation queues),",
        "                statistics and charts, backup/restore, import and export.",
        "Borrowing     : up to 5 books for regular users, 10 for administrators; at most",
        "                2 copies of the same book; loan period 30 days.",
        "Reservations  : possible only when no free copies remain; queue is first-come,",
        "                first-served and is limited to the stock quantity.",
    ]),
    "3": ("Shortcut keys", [
        "Every menu item has a number and a letter shortcut shown in brackets.",
        "0 or q : return to the previous menu (exit the system from the main menu).",
        "h      : show this help from any menu.",
        "/cancel: cancel the current input and return to the menu.",
    ]),
    "4": ("Borrowing and return rules", [
        "1. Borrowing requires a free copy; out-of-stock books must be reserved.",
        "2. The same book can be held by one user in at most two copies.",
        "3. A reservation holder is served first when a copy is returned.",
        "4. Books with circulation records cannot be deleted.",
        "5. Users with active loans or reservations cannot be deleted.",
        "6. Overdue loans (older than 30 days) are flagged in every loan view.",
    ]),
}


def show_help():
    """Interactive help screen with selectable topics."""
    while True:
        print()
        print("=" * 64)
        print("HELP".center(64))
        print("=" * 64)
        for key, (title, _) in HELP_TOPICS.items():
            print(f"  [{key}] {title}")
        print("  [0] Back to previous menu")
        choice = input("Select a help topic: ").strip().lower()
        if choice in ("", "0", "q"):
            return
        if choice in HELP_TOPICS:
            title, lines = HELP_TOPICS[choice]
            print(f"\n--- {title} ---")
            for line in lines:
                print("  " + line)
            input("\nPress Enter to continue...")
        else:
            print("Invalid topic. Please choose a number shown above.")
