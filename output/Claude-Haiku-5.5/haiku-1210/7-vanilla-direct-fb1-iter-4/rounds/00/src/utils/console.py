"""Console input helpers shared by the lobby and the battle modules."""


class InputClosed(Exception):
    """Raised when standard input has been closed (e.g. Ctrl+D / end of pipe)."""


def read_line(prompt=""):
    """Read one line from the user, converting EOF into InputClosed."""
    try:
        return input(prompt)
    except EOFError as exc:
        raise InputClosed() from exc


def ask_choice(prompt, valid_choices):
    """Keep asking until the user enters one of the valid choices."""
    while True:
        text = read_line(prompt).strip()
        if text in valid_choices:
            return text
        print("输入无效，请输入有效的编号：" + "/".join(valid_choices))
