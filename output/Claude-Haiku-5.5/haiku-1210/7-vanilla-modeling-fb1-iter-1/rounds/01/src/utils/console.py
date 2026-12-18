"""Console input/output helpers with Chinese error prompts."""

INVALID_CHOICE_MESSAGE = "输入无效，请输入有效的选项编号。"


def print_separator(char="=", width=60):
    print(char * width)


def prompt(message):
    return input(message).strip()


def prompt_choice(message, valid_choices):
    """Keep asking until the user enters one of valid_choices (case-insensitive)."""
    valid = {str(choice).lower() for choice in valid_choices}
    while True:
        text = prompt(message).lower()
        if text in valid:
            return text
        print(INVALID_CHOICE_MESSAGE)


def prompt_int(message, minimum, maximum):
    """Keep asking until the user enters an integer within [minimum, maximum]."""
    while True:
        text = prompt(message)
        if text.isdigit() and minimum <= int(text) <= maximum:
            return int(text)
        print(f"输入无效，请输入 {minimum}-{maximum} 之间的数字。")


def prompt_yes_no(message):
    while True:
        text = prompt(f"{message} (y/n): ").lower()
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y 或 n。")
