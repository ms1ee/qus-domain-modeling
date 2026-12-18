"""Console helpers shared by all menus: prompts, validation loops and formatting."""
import getpass

from utils.validators import validator

CANCEL_TOKEN = "/cancel"
RULE = "=" * 64


class CancelInput(Exception):
    """Raised when the user types the cancel token at a prompt."""


def ask(prompt):
    return input(prompt).strip()


def read_secret(prompt):
    return getpass.getpass(prompt)


def ask_field(label, check=None, optional=False):
    """Prompt until a valid value is entered. Returns '' for skipped optional fields."""
    suffix = " (optional, Enter to skip)" if optional else ""
    while True:
        raw = ask(f"{label}{suffix}: ")
        if raw.lower() == CANCEL_TOKEN:
            raise CancelInput()
        if not raw:
            if optional:
                return ""
            print("  ! This field is required.")
            continue
        if check is not None:
            ok, msg = check(raw)
            if not ok:
                print(f"  ! {msg}")
                continue
        return raw


def ask_password(label="Password", confirm=False, optional=False):
    """Prompt for a hidden password. Returns '' if optional and skipped."""
    suffix = " (Enter to keep current)" if optional else ""
    while True:
        pwd = read_secret(f"{label}{suffix}: ")
        if pwd.strip().lower() == CANCEL_TOKEN:
            raise CancelInput()
        if optional and pwd == "":
            return ""
        ok, msg = validator.validate_password(pwd)
        if not ok:
            print(f"  ! {msg}")
            continue
        if confirm:
            again = read_secret("Confirm password: ")
            if again != pwd:
                print("  ! Passwords do not match. Please try again.")
                continue
        return pwd


def ask_yes_no(question):
    """Confirmation prompt; anything other than 'y' or 'yes' counts as no."""
    return ask(f"{question} (y/n): ").lower() in ("y", "yes")


def pause():
    ask("Press Enter to continue...")


def print_header(title):
    print()
    print(RULE)
    print(f" {title}")
    print(RULE)


def print_result(ok, message):
    print(f"  [OK] {message}" if ok else f"  [FAILED] {message}")


def _clip(value, width=30):
    text = "" if value is None else str(value)
    return text if len(text) <= width else text[: width - 3] + "..."


def print_table(headers, rows):
    if not rows:
        print("  (no records)")
        return
    cells = [[_clip(value) for value in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in cells:
        for index, value in enumerate(row):
            widths[index] = max(widths[index], len(value))
    fmt = "  " + "  ".join("{:<" + str(width) + "}" for width in widths)
    print(fmt.format(*[str(h) for h in headers]))
    print("  " + "  ".join("-" * width for width in widths))
    for row in cells:
        print(fmt.format(*row))
