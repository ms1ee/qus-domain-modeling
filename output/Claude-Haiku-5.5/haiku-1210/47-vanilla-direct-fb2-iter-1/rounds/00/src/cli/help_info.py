"""Help texts shown from the help menus."""

HELP_TEXTS = {
    "input": (
        "INPUT FORMAT INSTRUCTIONS\n"
        "  Student ID : 1-20 characters, letters and digits only.\n"
        "  Password   : 6-32 characters.\n"
        "  Name       : 1-20 characters; Chinese or English letters, spaces, . ' -\n"
        "  Contact    : optional phone number or email address (max 30 characters).\n"
        "  Book ID    : 1-30 characters; letters, digits, - _ . (ISBN recommended).\n"
        "  Title      : 1-30 characters.   Author: 1-20 characters.\n"
        "  Category   : optional, max 10 characters.   Publisher: optional, max 30 characters.\n"
        "  Date       : YYYY-MM-DD (e.g. 2024-03-15), must be a real calendar date.\n"
        "  Stock      : non-negative whole number.\n"
        "  Any prompt: type /back to cancel and return to the previous menu."
    ),
    "functions": (
        "FUNCTION DESCRIPTIONS\n"
        "  Login / Register : access your account; new readers can self-register.\n"
        "  Borrow           : borrow an available book (regular users up to 5, administrators up to 10).\n"
        "  Return           : return a book you borrowed; the next reservation is assigned automatically.\n"
        "  Reserve          : join the waiting queue for a book that is out of stock.\n"
        "  Records          : view your borrowed books (with due dates), reservations and history.\n"
        "  Search           : find books by title (fuzzy), author, category, book ID or publisher.\n"
        "  Book status      : see stock, borrowers and reservation queue for one book.\n"
        "  Administrator    : manage users, books, circulation, statistics, data import/export,\n"
        "                     backups and system logs."
    ),
    "shortcuts": (
        "SHORTCUT KEYS\n"
        "  Every menu item can be chosen by its number or by its shortcut letter.\n"
        "  Main menu     : l=login  r=register  i=system info  h=help  q=exit\n"
        "  User menu     : b=borrow r=return v=reserve m=records s=search t=status q=logout\n"
        "  Admin menu    : u=users k=books c=circulation s=statistics d=data f=user functions q=logout\n"
        "  Back to parent: q (or 0)\n"
        "  Cancel input  : /back"
    ),
    "rules": (
        "CIRCULATION RULES\n"
        "  - You must be logged in to borrow, return or reserve.\n"
        "  - A book with no copies available cannot be borrowed; reserve it instead.\n"
        "  - You cannot borrow the same book twice at the same time.\n"
        "  - Borrowing limit: 5 books for regular users, 10 for administrators.\n"
        "  - Loan period is 30 days; overdue items are marked in your records.\n"
        "  - Books with circulation records cannot be deleted from the catalogue."
    ),
}
