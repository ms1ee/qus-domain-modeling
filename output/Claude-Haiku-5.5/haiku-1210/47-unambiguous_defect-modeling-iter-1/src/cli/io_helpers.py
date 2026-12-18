"""Input and output helpers for the command-line interface."""
import getpass

from config.settings import MAX_INPUT_LENGTH

CANCEL_WORD = "/cancel"


def sanitize_input(raw: str) -> str:
    """Remove non-printable control characters and surrounding whitespace."""
    return "".join(ch for ch in raw if ch.isprintable()).strip()


def read_input(prompt: str = "") -> str:
    try:
        raw = input(prompt)
    except EOFError:
        raise SystemExit("\nInput stream closed. Exiting the system.")
    return sanitize_input(raw)


def ask(prompt, validator_fn=None, optional=False):
    """Ask for a value with real-time validation.

    Returns the string value, "" for an empty optional field, or None if the user cancels.
    """
    while True:
        raw = read_input(f"{prompt}: ")
        if raw.lower() == CANCEL_WORD:
            return None
        if raw == "":
            if optional:
                return ""
            print("  ! This field cannot be empty. Type /cancel to abort.")
            continue
        if len(raw) > MAX_INPUT_LENGTH:
            print(f"  ! Input is too long (maximum {MAX_INPUT_LENGTH} characters).")
            continue
        if validator_fn is not None:
            ok, err = validator_fn(raw)
            if not ok:
                print(f"  ! {err}")
                continue
        return raw


def ask_password(prompt, validator_fn=None):
    """Ask for a hidden password. Returns the password or None on cancel."""
    while True:
        try:
            raw = getpass.getpass(f"{prompt}: ")
        except EOFError:
            raise SystemExit("\nInput stream closed. Exiting the system.")
        if raw.strip().lower() == CANCEL_WORD:
            return None
        if len(raw) > MAX_INPUT_LENGTH:
            print(f"  ! Input is too long (maximum {MAX_INPUT_LENGTH} characters).")
            continue
        if validator_fn is not None:
            ok, err = validator_fn(raw)
            if not ok:
                print(f"  ! {err}")
                continue
        return raw


def confirm(message) -> bool:
    answer = read_input(f"{message} (y/n): ").lower()
    return answer in ("y", "yes")


def pause():
    read_input("\nPress Enter to continue...")


def print_title(title):
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def print_result(result):
    ok, message = result
    tag = "OK" if ok else "ERROR"
    print(f"\n  [{tag}] {message}")


def print_table(headers, rows):
    if not rows:
        print("  (no records)")
        return
    str_rows = [["" if cell is None else str(cell) for cell in row] for row in rows]
    widths = [len(str(h)) for h in headers]
    for row in str_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    fmt = "  " + " | ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*headers))
    print("  " + "-+-".join("-" * w for w in widths))
    for row in str_rows:
        print(fmt.format(*row))
