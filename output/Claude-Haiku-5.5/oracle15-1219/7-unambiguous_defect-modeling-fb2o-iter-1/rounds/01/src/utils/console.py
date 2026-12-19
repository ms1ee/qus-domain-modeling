"""Console input/output helpers with validation and table rendering."""

import unicodedata


def display_width(text):
    """Return the terminal display width, counting wide (CJK) characters as 2 columns."""
    width = 0
    for ch in str(text):
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def pad_text(text, width, align="left"):
    text = str(text)
    gap = width - display_width(text)
    if gap <= 0:
        return text
    if align == "right":
        return " " * gap + text
    return text + " " * gap


def print_table(headers, rows):
    """Print a simple ASCII table."""
    widths = [display_width(h) for h in headers]
    str_rows = []
    for row in rows:
        cells = [str(cell) for cell in row]
        str_rows.append(cells)
        for i, cell in enumerate(cells):
            widths[i] = max(widths[i], display_width(cell))
    border = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    print(border)
    print("| " + " | ".join(pad_text(h, widths[i]) for i, h in enumerate(headers)) + " |")
    print(border)
    if not str_rows:
        print("| " + pad_text("(无记录)", sum(widths) + 3 * (len(widths) - 1)) + " |")
    for cells in str_rows:
        print("| " + " | ".join(pad_text(c, widths[i]) for i, c in enumerate(cells)) + " |")
    print(border)


def read_choice(prompt, valid_options):
    """Read input until it matches one of the valid options."""
    options = tuple(str(option) for option in valid_options)
    while True:
        raw = input(prompt).strip()
        if raw in options:
            return raw
        print(f"输入无效：'{raw}'。请输入有效选项：{' / '.join(options)}")


def read_int(prompt, minimum=None, maximum=None):
    """Read an integer within an optional range."""
    while True:
        raw = input(prompt).strip()
        if raw.lstrip("-").isdigit():
            value = int(raw)
            if (minimum is None or value >= minimum) and (maximum is None or value <= maximum):
                return value
        print(f"输入无效：请输入 {minimum} 到 {maximum} 之间的整数。")


def read_yes_no(prompt):
    raw = input(prompt).strip().lower()
    return raw in ("y", "yes", "是", "确认")
