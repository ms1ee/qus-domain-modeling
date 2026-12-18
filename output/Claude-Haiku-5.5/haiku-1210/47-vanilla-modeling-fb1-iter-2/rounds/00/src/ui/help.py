"""Help information: input formats, function descriptions and shortcut keys."""

HELP_TEXT = {
    "input": """
INPUT FORMAT INSTRUCTIONS
  Student ID : 1-20 characters, letters and digits only (no special characters).
  Name       : 1-20 characters, Chinese characters, English letters and spaces.
  Password   : 6-32 characters.
  Contact    : optional; phone number (digits, spaces, '-', '+') or e-mail address.
  Book ID    : 1-30 characters, letters, digits and hyphens (ISBN format recommended).
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.
  Date       : YYYY-MM-DD (the date must exist, e.g. 2024-02-29).
  Stock      : non-negative integer.
  Any prompt : type !cancel to abandon the current operation.
""",
    "functions": """
FUNCTION DESCRIPTIONS
  Main menu        : log in, register, view system information, help and exit.
  Regular user     : borrow (max 5 books), return, reserve (queue when out of stock),
                     cancel a reservation, search books, book status, personal records.
  Administrator    : user management (CRUD, roles), book management (CRUD, import/export),
                     circulation management (active and overdue loans), system statistics,
                     charts, backup/restore, system logs (administrators may borrow up to 10).
  Loan period      : 30 days. Books with 0 stock cannot be borrowed but can be reserved.
  Search           : title (partial match), author (exact), category, publisher, book ID (exact).
""",
    "shortcuts": """
SHORTCUT KEYS
  Enter the menu number, or the shortcut shown in brackets, e.g. 'bo' for Borrow.
  0 or b  : go back to the previous menu (exit from the main menu).
  q       : exit the system from any menu.
  h       : show help.
  !cancel : cancel the current input or operation.
""",
}


def show_help(topic=None):
    """Show a help topic. If no topic is given, ask which topic to display."""
    if topic is None:
        print("\nHELP TOPICS")
        print("  1. Input format instructions")
        print("  2. Function descriptions")
        print("  3. Shortcut keys")
        print("  Press Enter to return.")
        try:
            choice = input("Topic: ").strip()
        except (EOFError, KeyboardInterrupt):
            return None
        topic = {"1": "input", "2": "functions", "3": "shortcuts"}.get(choice)
        if topic is None:
            return None
    print(HELP_TEXT.get(topic, "No help available for this topic."))
    return None
