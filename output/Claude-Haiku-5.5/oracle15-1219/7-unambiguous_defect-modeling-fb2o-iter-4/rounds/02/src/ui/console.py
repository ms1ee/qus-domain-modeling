"""Console input helpers and text formatting."""

import datetime


def ask(prompt):
    return input(prompt).strip()


def choose(prompt, options):
    """Ask until the user enters one of the given options (case-insensitive)."""
    lookup = {option.lower(): option for option in options}
    while True:
        raw = ask(f"{prompt} ({'/'.join(options)}): ").lower()
        if raw in lookup:
            return lookup[raw]
        print("输入无效，请输入列表中的有效编号。")


def choose_number(prompt, minimum, maximum):
    while True:
        raw = ask(prompt)
        if raw.isdigit() and minimum <= int(raw) <= maximum:
            return int(raw)
        print(f"输入无效，请输入 {minimum} 到 {maximum} 之间的数字。")


def display_width(text):
    return sum(2 if ord(ch) > 0x2E80 else 1 for ch in str(text))


def print_table(headers, rows):
    table = [[str(h) for h in headers]] + [[str(cell) for cell in row] for row in rows]
    widths = [max(display_width(line[i]) for line in table) for i in range(len(headers))]
    for index, line in enumerate(table):
        text = "  ".join(cell + " " * (widths[i] - display_width(cell))
                         for i, cell in enumerate(line))
        print(text.rstrip())
        if index == 0:
            print("-" * (sum(widths) + 2 * (len(widths) - 1)))


def format_time(timestamp):
    if timestamp is None:
        return "-"
    return datetime.datetime.fromtimestamp(float(timestamp)).strftime("%Y-%m-%d %H:%M:%S")


def pause():
    ask("按回车键继续...")
