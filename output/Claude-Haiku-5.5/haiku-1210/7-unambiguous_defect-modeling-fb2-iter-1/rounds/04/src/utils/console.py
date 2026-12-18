"""Console input helpers shared by all modules."""


class ExitRequested(Exception):
    """Raised when the user asks to leave (EOF / Ctrl+C / exit command)."""


def ask(prompt=""):
    """Read one line from standard input, converting EOF/Ctrl+C into ExitRequested."""
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        raise ExitRequested()


def confirm(question):
    """Ask a yes/no question and return True when the answer is affirmative."""
    answer = ask(f"{question} (y/n): ").strip().lower()
    return answer in ("y", "yes", "是")
