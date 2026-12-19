"""Console helpers: validated input, cancellation, confirmation and table output."""
import getpass

CANCEL_WORD = "/cancel"


class CancelOperation(Exception):
    """The user cancelled the current operation (typed /cancel or pressed Ctrl+C)."""


class ExitProgram(Exception):
    """The input stream ended or the user chose to exit the program."""


def ask(prompt, allow_empty=False):
    while True:
        try:
            raw = input(f"{prompt}: ")
        except EOFError:
            raise ExitProgram()
        except KeyboardInterrupt:
            print()
            raise CancelOperation()
        value = raw.strip()
        if value.lower() == CANCEL_WORD:
            raise CancelOperation()
        if value == "" and not allow_empty:
            print("  Input cannot be empty. (type /cancel to abort)")
            continue
        return value


def ask_valid(prompt, check, allow_empty=False):
    """Ask until the value passes check(value) -> (bool, message)."""
    while True:
        value = ask(prompt, allow_empty=allow_empty)
        if value == "":
            return ""
        ok, msg = check(value)
        if ok:
            return value
        print(f"  Invalid input: {msg}")


def ask_optional(prompt, check, clearable=False):
    """Optional field: returns None when left blank, '' when cleared with '-' (if clearable)."""
    while True:
        value = ask(prompt, allow_empty=True)
        if value == "":
            return None
        if clearable and value == "-":
            return ""
        ok, msg = check(value)
        if ok:
            return value
        print(f"  Invalid input: {msg}")


def ask_password(prompt, allow_empty=False):
    while True:
        try:
            raw = getpass.getpass(f"{prompt}: ")
        except EOFError:
            raise ExitProgram()
        except KeyboardInterrupt:
            print()
            raise CancelOperation()
        if raw == CANCEL_WORD:
            raise CancelOperation()
        if raw == "" and not allow_empty:
            print("  Password cannot be empty.")
            continue
        return raw


def confirm(message):
    answer = ask(f"{message} (y/n)", allow_empty=True).lower()
    return answer in ("y", "yes")


def pause():
    try:
        input("\nPress Enter to continue...")
    except (EOFError, KeyboardInterrupt):
        pass


def show_result(ok, message):
    print(("\n[SUCCESS] " if ok else "\n[FAILED] ") + message)
    pause()


def print_title(title):
    line = "=" * 64
    print(f"\n{line}\n{title.center(64)}\n{line}")


def print_rows(rows, columns):
    """Print dict rows as a table. columns: list of (key, label)."""
    if not rows:
        print("  (no records)")
        return

    def fmt(value):
        if value is None:
            return ""
        if isinstance(value, bool):
            return "Yes" if value else "No"
        text = str(value)
        return text if len(text) <= 30 else text[:27] + "..."

    headers = [label for _, label in columns]
    table = [[fmt(row.get(key)) for key, _ in columns] for row in rows]
    widths = [max([len(headers[i])] + [len(line[i]) for line in table]) for i in range(len(columns))]
    header_line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    print(header_line)
    print("-" * len(header_line))
    for line in table:
        print("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(line)))
