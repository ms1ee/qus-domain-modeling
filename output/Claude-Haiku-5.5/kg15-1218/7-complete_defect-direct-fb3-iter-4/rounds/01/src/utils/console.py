"""Console input helpers with Chinese error prompts."""


def prompt(message: str) -> str:
    """Read a stripped line; end-of-input terminates the program cleanly."""
    try:
        return input(message).strip()
    except EOFError:
        raise SystemExit("\n输入已结束，程序退出。")


def ask_int(message: str, low: int, high: int) -> int:
    """Repeat the prompt until an integer in [low, high] is entered."""
    while True:
        text = prompt(message)
        if text.isdigit() and low <= int(text) <= high:
            return int(text)
        print(f"输入无效，请输入 {low} 到 {high} 之间的数字。")


def confirm(message: str) -> bool:
    return prompt(message).lower() in ("y", "yes", "是")
