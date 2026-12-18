"""Console input helpers with validation and Chinese error prompts."""


def prompt_text(prompt):
    """Read a stripped line from stdin. Exits cleanly on end of input."""
    try:
        return input(prompt).strip()
    except EOFError:
        raise SystemExit("\n输入已结束，程序退出。")


def prompt_choice(prompt, options):
    """Keep asking until the user enters one of the given options."""
    options = [str(option) for option in options]
    while True:
        text = prompt_text(prompt)
        if text in options:
            return text
        print(f"输入无效：请输入 {' / '.join(options)} 中的编号。")


def confirm(prompt):
    """Ask a yes/no question. Returns True for 'y' or '是'."""
    text = prompt_text(prompt + " [y/n]: ").lower()
    return text in ("y", "yes", "是")
