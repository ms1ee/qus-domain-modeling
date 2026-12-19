"""Console helpers: safe input, validated prompts, confirmations and message printing."""
import getpass


class ExitProgram(Exception):
    """Raised when the input stream ends or the program must stop."""


class CancelInput(Exception):
    """Raised when the user types 'cancel' at a prompt to abandon the current operation."""


CANCEL_KEYWORD = "cancel"


def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        raise ExitProgram()


def ask_field(label, validate=None, optional=False):
    """Prompt until the value passes validation. Returns '' for a skipped optional field."""
    hint = " (optional, Enter to skip)" if optional else ""
    while True:
        raw = ask(f"{label}{hint}: ")
        if raw.lower() == CANCEL_KEYWORD:
            raise CancelInput()
        if raw == "" and optional:
            return ""
        if validate is None:
            if raw:
                return raw
            print_error(f"{label} cannot be empty.")
            continue
        ok, message = validate(raw)
        if ok:
            return raw
        print_error(message)


def ask_secret(label):
    """Read a password without echoing it."""
    try:
        return getpass.getpass(f"{label}: ").strip()
    except EOFError:
        raise ExitProgram()


def confirm(message):
    answer = ask(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause():
    ask("Press Enter to continue...")


def print_header(title):
    print()
    print("-" * 60)
    print(f" {title}")
    print("-" * 60)


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_info(message):
    print(f"[INFO] {message}")


def show_result(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)
