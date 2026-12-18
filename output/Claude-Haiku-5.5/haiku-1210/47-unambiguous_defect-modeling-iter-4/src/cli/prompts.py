"""Console input helpers with validation, confirmation and table printing."""
import getpass

MAX_INPUT_LENGTH = 100


class InputCancelled(Exception):
    """Raised when the user interrupts an input prompt with Ctrl+C."""


def _read(prompt: str) -> str:
    try:
        return input(prompt)
    except KeyboardInterrupt as exc:
        raise InputCancelled() from exc


def ask(prompt: str, allow_empty: bool = False) -> str:
    """Read a line of text, rejecting overly long, empty or control-character input."""
    while True:
        value = _read(prompt).strip()
        if len(value) > MAX_INPUT_LENGTH:
            print(f"Input is too long (max {MAX_INPUT_LENGTH} characters). Please try again.")
        elif not allow_empty and not value:
            print("Input cannot be empty. Please try again.")
        elif any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
            print("Input contains illegal control characters. Please try again.")
        else:
            return value


def ask_validated(prompt: str, validate, allow_empty: bool = False) -> str:
    """Read input and re-prompt until validate(value) returns (True, '')."""
    while True:
        value = ask(prompt, allow_empty=allow_empty)
        if not value and allow_empty:
            return ""
        ok, error = validate(value)
        if ok:
            return value
        print(f"Invalid input: {error}")


def ask_password(prompt: str, validate=None, allow_empty: bool = False) -> str:
    """Read a password without echo. Optionally validate it."""
    while True:
        try:
            value = getpass.getpass(prompt)
        except KeyboardInterrupt as exc:
            raise InputCancelled() from exc
        if value == "" and allow_empty:
            return ""
        if value == "":
            print("Password cannot be empty. Please try again.")
            continue
        if validate is None:
            return value
        ok, error = validate(value)
        if ok:
            return value
        print(f"Invalid input: {error}")


def ask_int(prompt: str, min_value: int = 0, max_value=None) -> int:
    while True:
        raw = ask(prompt)
        try:
            number = int(raw)
        except ValueError:
            print("Please enter a whole number.")
            continue
        if number < min_value or (max_value is not None and number > max_value):
            upper = "" if max_value is None else f" and {max_value}"
            print(f"Please enter a number between {min_value}{upper}.")
            continue
        return number


def confirm(message: str) -> bool:
    """Ask a yes/no question. Only 'y' or 'yes' confirms."""
    answer = ask(f"{message} [y/N]: ", allow_empty=True).lower()
    return answer in ("y", "yes")


def pause() -> None:
    ask("Press Enter to continue...", allow_empty=True)


def print_header(title: str) -> None:
    print(f"\n--- {title} ---")


def print_result(ok: bool, message: str) -> None:
    prefix = "[OK] " if ok else "[FAILED] "
    print(prefix + str(message))


def _fmt(value) -> str:
    return "" if value is None else str(value)


def _truncate(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 3] + "..."


def print_table(rows: list, columns: list, max_width: int = 30) -> None:
    """Print rows (dicts) as an aligned text table. columns: list of (key, header)."""
    if not rows:
        print("No records found.")
        return
    headers = [header for _, header in columns]
    data = [[_fmt(row.get(key)) for key, _ in columns] for row in rows]
    widths = []
    for index, header in enumerate(headers):
        longest = max(len(line[index]) for line in data)
        widths.append(min(max_width, max(len(header), longest)))
    header_line = " | ".join(headers[i].ljust(widths[i]) for i in range(len(headers)))
    print(header_line)
    print("-" * len(header_line))
    for line in data:
        print(" | ".join(_truncate(line[i], widths[i]).ljust(widths[i]) for i in range(len(line))))
    print(f"Total: {len(rows)} record(s)")
