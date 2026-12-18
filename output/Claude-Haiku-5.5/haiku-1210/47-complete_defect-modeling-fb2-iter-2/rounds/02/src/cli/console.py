"""Console input and output helpers."""
import getpass

CANCEL_WORD = "/cancel"


class CancelInput(Exception):
    """Raised when the user types /cancel at a prompt."""


def read_line(prompt):
    text = input(prompt).strip()
    if text.lower() == CANCEL_WORD:
        raise CancelInput()
    return text


def ask(prompt, validate=None, optional=False, max_length=None):
    """Prompt until a valid value is entered. Optional fields may return ''."""
    while True:
        text = read_line(f"{prompt}: ")
        if not text:
            if optional:
                return ""
            print("  ! This field cannot be empty. Type /cancel to abort.")
            continue
        if max_length and len(text) > max_length:
            print(f"  ! Input is too long (maximum {max_length} characters).")
            continue
        if validate:
            ok, msg = validate(text)
            if not ok:
                print(f"  ! {msg}")
                continue
        return text


def _read_secret(prompt):
    try:
        return getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt):
        raise
    except Exception:
        return input(prompt)


def ask_password(prompt, validate=None, confirm=True, optional=False):
    """Read a hidden password. Returns '' when optional and left blank."""
    while True:
        first = _read_secret(f"{prompt}: ")
        if not first:
            if optional:
                return ""
            print("  ! Password cannot be empty.")
            continue
        if validate:
            ok, msg = validate(first)
            if not ok:
                print(f"  ! {msg}")
                continue
        if confirm:
            second = _read_secret("Confirm password: ")
            if second != first:
                print("  ! Passwords do not match. Please try again.")
                continue
        return first


def ask_yes_no(message):
    answer = read_line(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def confirm_action(description):
    """Require the user to type 'yes' before a critical operation runs."""
    print(f"  WARNING: {description}")
    answer = read_line("  Type 'yes' to confirm: ").lower()
    return answer == "yes"


def print_result(ok, message):
    tag = "[OK]" if ok else "[FAILED]"
    print(f"  {tag} {message}")


def print_title(title):
    print()
    print("=" * 66)
    print(f" {title}")
    print("=" * 66)


def _cut(text, width):
    return text if len(text) <= width else text[:width - 3] + "..."


def print_table(headers, rows, max_width=36):
    if not rows:
        print("  (no records)")
        return
    str_rows = [["-" if cell is None or cell == "" else str(cell) for cell in row] for row in rows]
    widths = []
    for index, header in enumerate(headers):
        longest = max(len(row[index]) for row in str_rows)
        widths.append(min(max_width, max(len(header), longest)))
    header_line = "  " + "  ".join(_cut(h, w).ljust(w) for h, w in zip(headers, widths))
    print(header_line)
    print("  " + "  ".join("-" * w for w in widths))
    for row in str_rows:
        print("  " + "  ".join(_cut(cell, w).ljust(w) for cell, w in zip(row, widths)))


def pause():
    try:
        input("\nPress Enter to continue...")
    except EOFError:
        pass
