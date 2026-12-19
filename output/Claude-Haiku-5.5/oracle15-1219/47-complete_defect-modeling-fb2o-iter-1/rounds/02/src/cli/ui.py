"""Reusable command-line interaction helpers (prompts, validation, tables)."""
import getpass

MAX_CELL_WIDTH = 30
BANNER_WIDTH = 64


class BackRequested(Exception):
    """The user typed 'b' to cancel the current operation and go back."""


class ExitProgram(Exception):
    """The user asked to quit the whole program."""


def print_banner(title):
    print()
    print("=" * BANNER_WIDTH)
    print(title.center(BANNER_WIDTH))
    print("=" * BANNER_WIDTH)


def read_line(prompt):
    try:
        return input(prompt)
    except EOFError:
        raise ExitProgram() from None
    except KeyboardInterrupt:
        print()
        raise ExitProgram() from None


def ask(prompt, allow_back=True):
    """Prompt for a line of text. Raises BackRequested when 'b' is typed."""
    suffix = " (b = back)" if allow_back else ""
    value = read_line(f"{prompt}{suffix}: ").strip()
    if allow_back and value.lower() == "b":
        raise BackRequested()
    return value


def ask_valid(prompt, validate, allow_empty=False, allow_back=True):
    """Prompt until the input passes the validator (real-time validation)."""
    while True:
        value = ask(prompt, allow_back=allow_back)
        if value == "" and allow_empty:
            return ""
        ok, message = validate(value)
        if ok:
            return value
        print(f"  Invalid input: {message} Please try again.")


def ask_password(prompt, validate):
    """Prompt for a hidden password until it passes the validator."""
    while True:
        try:
            value = getpass.getpass(f"{prompt}: ")
        except EOFError:
            raise ExitProgram() from None
        except KeyboardInterrupt:
            print()
            raise ExitProgram() from None
        ok, message = validate(value)
        if ok:
            return value
        print(f"  Invalid input: {message} Please try again.")


def confirm(message) -> bool:
    """Ask a yes/no question for critical operations. Default answer is no."""
    answer = ask(f"{message} [y/N]", allow_back=False).lower()
    return answer in ("y", "yes")


def pause():
    read_line("\nPress Enter to continue...")


def print_result(ok, message):
    status = "SUCCESS" if ok else "FAILED"
    print(f"\n  [{status}] {message}")


def print_pairs(pairs):
    for label, value in pairs:
        print(f"  {label:<22}: {value}")


def _cell(value):
    if value is None or value == "":
        return "-"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    text = str(value)
    if len(text) > MAX_CELL_WIDTH:
        text = text[: MAX_CELL_WIDTH - 3] + "..."
    return text


def print_table(rows, columns):
    """Print dict rows as a table. columns is a list of (key, header) tuples."""
    if not rows:
        print("  (no records found)")
        return
    headers = [title for _, title in columns]
    body = [[_cell(row.get(key)) for key, _ in columns] for row in rows]
    widths = [max([len(headers[i])] + [len(line[i]) for line in body]) for i in range(len(columns))]
    print("  " + " | ".join(headers[i].ljust(widths[i]) for i in range(len(columns))))
    print("  " + "-+-".join("-" * width for width in widths))
    for line in body:
        print("  " + " | ".join(line[i].ljust(widths[i]) for i in range(len(columns))))
