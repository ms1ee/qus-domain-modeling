"""Console helpers: validated prompts, confirmations and table output."""
import getpass

CANCEL_WORDS = ("b", "back", "cancel")


class CancelInput(Exception):
    """The user typed a cancel word; the current operation is abandoned."""


class ExitProgram(Exception):
    """Input stream closed or interrupted; the program should exit."""


def _read(prompt):
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()


def raw_choice(prompt):
    """Read a menu choice without interpreting cancel words."""
    return _read(prompt).strip()


def ask(prompt):
    """Read text input; cancel words raise CancelInput."""
    text = raw_choice(prompt)
    if text.lower() in CANCEL_WORDS:
        raise CancelInput()
    return text


def ask_valid(label, check, optional=False):
    """Prompt repeatedly until check(value) passes (real-time validation).
    Optional fields return '' when left empty."""
    hint = " (Enter to skip)" if optional else ""
    while True:
        value = ask(f"{label}{hint}: ")
        if optional and value == "":
            return ""
        valid, message = check(value)
        if valid:
            return value
        print(f"  Invalid input: {message}")


def ask_secret(prompt):
    """Read a password without echoing it."""
    try:
        return getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()


def confirm(message):
    """Require the user to type 'yes' before a critical action."""
    answer = ask(f"{message} Type 'yes' to confirm: ").lower()
    return answer == "yes"


def pause():
    raw_choice("Press Enter to continue...")


def print_header(title):
    print()
    print("=" * 60)
    print(f" {title}")
    print("=" * 60)


def _fmt(value):
    if value is None or value == "":
        return "-"
    return str(value)


def _cut(text, width):
    return text if len(text) <= width else text[:max(width - 2, 1)] + ".."


def print_table(rows, columns):
    """Print dict rows as an aligned text table with the given columns."""
    if not rows:
        print("  (no records)")
        return
    lines = [{column: _fmt(row.get(column)) for column in columns} for row in rows]
    widths = {column: min(max(len(column), *(len(line[column]) for line in lines)), 40)
              for column in columns}
    header = " | ".join(column.ljust(widths[column]) for column in columns)
    print(header)
    print("-" * len(header))
    for line in lines:
        print(" | ".join(_cut(line[column], widths[column]).ljust(widths[column]) for column in columns))
