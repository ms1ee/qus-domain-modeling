"""Console input helpers with validation and Chinese error prompts."""


def prompt(text=""):
    """Read a stripped line from stdin."""
    return input(text).strip()


def read_choice(text, options):
    """Repeatedly ask until the user enters a number contained in options."""
    valid = set(options)
    while True:
        raw = prompt(text)
        if raw.isdigit() and int(raw) in valid:
            return int(raw)
        print("输入错误：请输入菜单中列出的数字编号。")


def read_int(text):
    """Read an integer; returns None if the input is not numeric."""
    raw = prompt(text)
    try:
        return int(raw)
    except ValueError:
        return None


def confirm(text):
    """Yes/no confirmation."""
    raw = prompt(text).lower()
    return raw in ("y", "yes", "是")
