"""Help screens: input formats, function descriptions and shortcut keys."""

HELP_TOPICS = {
    "1": ("Input format instructions", """
  Student ID : 4-10 letters or digits (no spaces or symbols), e.g. 2023001
  Name       : 1-20 characters; letters, digits, spaces, dots, hyphens
  Password   : 6-20 characters, no control characters (stored as MD5 hash)
  Contact    : optional phone number (digits, + - ( ) allowed) or email
  Book ID    : 1-30 characters, letters/digits/hyphens (ISBN recommended)
  Book title : 1-30 characters | Author: 1-20 | Category: optional, up to 10
  Publisher  : optional, up to 30 characters
  Pub. date  : optional, YYYY-MM-DD (must be a real calendar date)
  Stock      : non-negative whole number, e.g. 5
  Search key : 1-30 characters
  Files      : .json or .csv for import; exports go to data/export
"""),
    "2": ("Function descriptions", """
  Borrow      : borrow an available copy (limit: 3 for users, 10 for admins;
                30-day loan period; no duplicate loans of the same book)
  Return      : return a borrowed copy; the next reservation is notified
  Reserve     : join the queue for a book with no copies available
  Records     : view current loans, reservations and returned history
  Search      : fuzzy title search; exact search by author, category,
                book ID or publisher
  Book status : stock, loans, due dates and the reservation queue
  Users (adm) : register, update, delete users; grant/revoke admin rights
  Books (adm) : add, update, delete (only if no loans/reservations), search
  Circulation : view loans and queues; borrow/return on behalf of users
  Statistics  : totals, low-stock books (<3 copies), circulation ranking,
                matplotlib charts saved as PNG in data/charts
  Data (adm)  : backup, restore, export users (CSV) / books (JSON), import
"""),
    "3": ("Shortcut keys", """
  Numbers    : select a menu item (e.g. 1)
  Letters    : menu shortcuts shown next to each item (e.g. l = log in)
  h          : help at any menu
  b          : back to the previous menu (top-level: log out)
  m          : main menu
  q          : quit the program
  /cancel    : abort the current data-entry operation (at any prompt)
"""),
}


def show_help_menu():
    """Interactive help screen; returns when the user goes back."""
    while True:
        print("\n" + "=" * 64)
        print(" HELP")
        print("=" * 64)
        for key, (title, _) in HELP_TOPICS.items():
            print(f"  [{key}] {title}")
        print("  [0] Back")
        try:
            choice = input("Help topic: ").strip().lower()
        except EOFError:
            return
        if choice in ("0", "b", ""):
            return
        if choice in HELP_TOPICS:
            title, body = HELP_TOPICS[choice]
            print(f"\n--- {title} ---")
            print(body)
        else:
            print("Unknown topic.")
