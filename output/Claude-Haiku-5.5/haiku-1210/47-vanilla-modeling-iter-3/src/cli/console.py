"""Low-level console helpers: prompts, validated input, confirmation and tables."""
import getpass

CANCEL_TOKEN = "/cancel"


class BackToMenu(Exception):
    """Raised when the user cancels the current operation."""


class ExitRequested(Exception):
    """Raised when the user asks to terminate the program."""


def prompt(message=""):
    """Read a stripped line of input; EOF or Ctrl+C ends the program gracefully."""
    try:
        return input(message).strip()
    except EOFError:
        raise ExitRequested()
    except KeyboardInterrupt:
        print()
        raise ExitRequested()


def _read_secret(message):
    try:
        return getpass.getpass(message).strip()
    except EOFError:
        raise ExitRequested()
    except KeyboardInterrupt:
        print()
        raise ExitRequested()


def ask_field(label, validator_fn=None, optional=False, secret=False):
    """Prompt until the value passes validator_fn.

    Returns the entered text, or None for an optional field left blank.
    Raises BackToMenu when the user types /cancel.
    """
    hint = " (optional, Enter to skip)" if optional else ""
    while True:
        if secret:
            raw = _read_secret(f"{label}{hint}: ")
        else:
            raw = prompt(f"{label}{hint} [{CANCEL_TOKEN} to abort]: ")
        if raw == CANCEL_TOKEN:
            raise BackToMenu()
        if raw == "" and optional:
            return None
        if validator_fn is not None:
            ok, message = validator_fn(raw)
            if not ok:
                print(f"  Invalid input: {message}")
                continue
        elif raw == "":
            print("  Input cannot be empty.")
            continue
        return raw


def confirm(message):
    """Ask a yes/no question. Returns True only for an explicit yes."""
    answer = prompt(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause():
    prompt("Press Enter to continue...")


def print_header(title):
    line = "-" * 64
    print()
    print(line)
    print(f" {title}")
    print(line)


def _fmt(value):
    return "" if value is None else str(value)


def print_rows(rows, columns):
    """Print rows as a simple aligned table. columns: list of (key, header)."""
    if not rows:
        print("  (no records)")
        return
    headers = [header for _, header in columns]
    table = [[_fmt(row.get(key)) for key, _ in columns] for row in rows]
    widths = []
    for index, header in enumerate(headers):
        widths.append(max([len(header)] + [len(line[index]) for line in table]))
    print("  " + " | ".join(header.ljust(widths[i]) for i, header in enumerate(headers)))
    print("  " + "-+-".join("-" * width for width in widths))
    for line in table:
        print("  " + " | ".join(line[i].ljust(widths[i]) for i in range(len(headers))))
    print(f"  Total: {len(rows)} record(s)")
