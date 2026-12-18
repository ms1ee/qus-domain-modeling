"""Console input helpers shared by the lobby and the battle modules."""


def read_line(prompt=""):
    """Read one line from standard input.

    Raises SystemExit when the input stream is closed so that the main
    program can persist its state and terminate cleanly.
    """
    try:
        return input(prompt)
    except EOFError:
        print()
        raise SystemExit("输入已结束，系统退出。")
