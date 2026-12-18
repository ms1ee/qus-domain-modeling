"""Help information: input formats, function descriptions, shortcut keys and rules."""

HELP_TOPICS = {
    "1": ("Input format instructions", """
Input format instructions
-------------------------
Student ID : 4-20 characters, letters and digits only (e.g. 2024001, admin).
Name       : 1-20 characters; Chinese characters, letters, spaces, dots, hyphens.
Password   : 6-20 characters, no spaces.
Contact    : optional, up to 30 characters (phone number or e-mail).
Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended).
Title      : 1-30 characters.   Author : 1-20 characters.
Category   : optional, up to 10 characters.   Publisher : optional, up to 30 characters.
Date       : YYYY-MM-DD (e.g. 2024-03-15). Real calendar dates only.
Stock      : whole number, 0 or greater.
Confirm    : type y or yes to confirm critical actions; anything else cancels.
"""),
    "2": ("Function descriptions", """
Function descriptions
---------------------
Main menu     : Login, register a new account, system information, help, exit.
Regular user  : Borrow (max 5 books), return, reserve (queue when out of stock),
                cancel reservation, my records (loans, history, reservations),
                search books (title/author/category/ID/publisher), book status.
Administrator : User management (list, view, register, update, role change, delete),
                book management (add, update, delete, search, status, list),
                circulation management (borrow/return on behalf, loan lists, overdue,
                reservation queues), statistics and charts (saved to data/charts),
                data management (export users CSV, export books JSON, import JSON/CSV,
                backup, restore, view logs), and all regular user functions.
Administrators may hold up to 10 books at a time. Loans are due after 30 days.
"""),
    "3": ("Shortcut keys", """
Shortcut keys
-------------
Every menu item has a number and a letter shortcut shown as (shortcut: x).
Type either one, for example '1' or 'b' in the regular user menu.
  0 or back : return to the previous menu (main menu: exit the system)
  h         : show this help at any menu
  Ctrl+C    : cancel the current operation and return to the menu
"""),
    "4": ("Borrowing and reservation rules", """
Borrowing and reservation rules
-------------------------------
* You must be logged in and registered.
* A book with no available copies cannot be borrowed; reserve it to join the queue.
* You cannot borrow the same book twice while it is on loan to you.
* Borrowing limit: 5 books for regular users, 10 for administrators.
* Reservation queue: first come, first served; the queue cannot exceed the stock.
* When a book is returned, the first user in the queue is notified and may borrow it.
* Loans are due 30 days after the borrow date; overdue loans are marked OVERDUE.
"""),
}


def show_help() -> None:
    """Interactive help screen with topic selection."""
    while True:
        print("\n===== Help =====")
        for key, (title, _) in HELP_TOPICS.items():
            print(f"  [{key}] {title}")
        print("  [0] Back")
        choice = input("Select a help topic: ").strip()
        if choice in ("0", "", "back"):
            return
        topic = HELP_TOPICS.get(choice)
        if topic is None:
            print("Invalid topic. Please choose a listed number.")
            continue
        print(topic[1])
