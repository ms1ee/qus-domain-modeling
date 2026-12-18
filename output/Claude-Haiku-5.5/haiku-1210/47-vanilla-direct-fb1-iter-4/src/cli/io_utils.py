"""Console input helpers, validated prompts, confirmations and table printing."""
import getpass

CANCEL_TOKEN = "!"


class CancelInput(Exception):
    """Raised when the user types the cancel token to abandon the current action."""


class ExitApplication(Exception):
    """Raised to leave the whole application."""


def read_text(prompt):
    try:
        value = input(prompt)
    except EOFError:
        raise ExitApplication()
    value = value.strip()
    if value == CANCEL_TOKEN:
        raise CancelInput()
    return value


def read_secret(prompt):
    try:
        value = getpass.getpass(prompt)
    except EOFError:
        raise ExitApplication()
    except (OSError, RuntimeError):
        try:
            value = input(prompt)
        except EOFError:
            raise ExitApplication()
    if value == CANCEL_TOKEN:
        raise CancelInput()
    return value


def read_menu_choice():
    try:
        return input("Select an option: ").strip().lower()
    except EOFError:
        raise ExitApplication()


def prompt_required(label, validate):
    while True:
        value = read_text(f"{label}: ")
        ok, message = validate(value)
        if ok:
            return value
        print(f"  Invalid input: {message} (type ! to cancel)")


def prompt_optional(label, validate):
    while True:
        value = read_text(f"{label} (press Enter to skip): ")
        if value == "":
            return None
        ok, message = validate(value)
        if ok:
            return value
        print(f"  Invalid input: {message} (press Enter to skip or type ! to cancel)")


def prompt_secret(label, validate):
    while True:
        value = read_secret(f"{label}: ")
        ok, message = validate(value)
        if ok:
            return value
        print(f"  Invalid input: {message} (type ! to cancel)")


def prompt_secret_optional(label, validate):
    while True:
        value = read_secret(f"{label} (press Enter to keep current): ")
        if value == "":
            return None
        ok, message = validate(value)
        if ok:
            return value
        print(f"  Invalid input: {message}")


def confirm(message):
    """Ask a yes/no question. Returns True only for an explicit yes."""
    answer = read_text(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def _cell(row, key):
    value = row.get(key)
    if value is None or value == "":
        return "-"
    return str(value)


def print_table(rows, columns):
    """Print dict rows as a plain-text table. columns: list of (key, header)."""
    if not rows:
        print("  (no records found)")
        return
    widths = []
    for key, header in columns:
        width = len(header)
        for row in rows:
            width = max(width, len(_cell(row, key)))
        widths.append(width)
    header_line = "  ".join(header.ljust(w) for (_, header), w in zip(columns, widths))
    print("  " + header_line)
    print("  " + "-" * len(header_line))
    for row in rows:
        line = "  ".join(_cell(row, key).ljust(w) for (key, _), w in zip(columns, widths))
        print("  " + line)
