"""Console helpers: validated prompts, confirmations and table output."""
import getpass

from utils.validators import MAX_INPUT_LENGTH

LINE = "-" * 64
CANCEL_WORD = "cancel"


def print_title(title):
    print(f"\n{LINE}\n {title}\n{LINE}")


def ask(prompt):
    """Read a line of input (stripped). May raise EOFError/KeyboardInterrupt."""
    return input(prompt).strip()


def ask_password(prompt="Password: "):
    return getpass.getpass(prompt)


def ask_valid(prompt, checker):
    """Ask until the checker accepts the input. Returns the value, or None if cancelled."""
    while True:
        value = ask(f"{prompt} (or '{CANCEL_WORD}'): ")
        if value.lower() == CANCEL_WORD:
            return None
        if len(value) > MAX_INPUT_LENGTH:
            print("Invalid input: the input is too long.")
            continue
        ok, message = checker(value)
        if ok:
            return value
        print(f"Invalid input: {message}")


def ask_optional(prompt, checker):
    """Ask an optional field. Returns '' when skipped, None when cancelled, else the value."""
    while True:
        value = ask(f"{prompt} (Enter to skip, '{CANCEL_WORD}' to abort): ")
        if value.lower() == CANCEL_WORD:
            return None
        if value == "":
            return ""
        if len(value) > MAX_INPUT_LENGTH:
            print("Invalid input: the input is too long.")
            continue
        ok, message = checker(value)
        if ok:
            return value
        print(f"Invalid input: {message}")


def ask_path(prompt):
    """Ask for a file path. Returns the path, or None if cancelled."""
    while True:
        value = ask(f"{prompt} (or '{CANCEL_WORD}'): ")
        if value.lower() == CANCEL_WORD:
            return None
        if not value:
            print("Invalid input: a file path is required.")
            continue
        if len(value) > 260:
            print("Invalid input: the path is too long.")
            continue
        return value


def confirm(message):
    """Ask a yes/no question. Default is no."""
    while True:
        answer = ask(f"{message} [y/N]: ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("", "n", "no"):
            return False
        print("Please answer y or n.")


def _format(value):
    if value is None:
        text = ""
    elif isinstance(value, bool):
        text = "Yes" if value else "No"
    else:
        text = str(value)
    return text if len(text) <= 30 else text[:27] + "..."


def print_table(rows, columns):
    """Print dict rows as a table. columns is a list of (key, header) pairs."""
    if not rows:
        print("No records found.")
        return
    widths = [len(header) for _, header in columns]
    cells = []
    for row in rows:
        line = []
        for i, (key, _) in enumerate(columns):
            text = _format(row.get(key))
            widths[i] = max(widths[i], len(text))
            line.append(text)
        cells.append(line)
    header_line = " | ".join(header.ljust(widths[i]) for i, (_, header) in enumerate(columns))
    print(header_line)
    print("-+-".join("-" * w for w in widths))
    for line in cells:
        print(" | ".join(text.ljust(widths[i]) for i, text in enumerate(line)))
    print(f"({len(rows)} record(s))")


def pause():
    ask("Press Enter to continue...")
