"""Console formatting and input helpers."""


def format_table(headers, rows):
    """Return a plain-text table built from headers and rows."""
    str_headers = [str(h) for h in headers]
    str_rows = [[str(cell) for cell in row] for row in rows]
    widths = [len(h) for h in str_headers]
    for row in str_rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))

    def fmt(cells):
        return " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells))

    separator = "-+-".join("-" * w for w in widths)
    lines = [fmt(str_headers), separator]
    lines.extend(fmt(row) for row in str_rows)
    return "\n".join(lines)


def ask_text(prompt):
    """Read a stripped line of text from the user."""
    return input(prompt).strip()


def ask_yes_no(prompt, default=False):
    """Ask a yes/no question and return a boolean."""
    while True:
        answer = input(prompt).strip().lower()
        if answer == "":
            return default
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter y or n.")


def ask_positive_int(prompt):
    """Ask the user until a positive integer is entered."""
    while True:
        text = input(prompt).strip()
        try:
            value = int(text)
        except ValueError:
            print("Please enter a valid integer.")
            continue
        if value > 0:
            return value
        print("The value must be a positive integer.")
