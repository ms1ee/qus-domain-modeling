"""Console input helpers and display utilities."""

MENU_WIDTH = 50


def print_title(title):
    print("=" * MENU_WIDTH)
    print(title.center(MENU_WIDTH))
    print("=" * MENU_WIDTH)


def read_input(prompt=""):
    return input(prompt).strip()


def read_menu_choice(prompt, valid_choices):
    """Keep asking until the user enters one of the valid choices."""
    valid = [str(choice) for choice in valid_choices]
    while True:
        text = read_input(prompt)
        if text in valid:
            return text
        print(f"输入无效，请输入以下编号之一：{'/'.join(valid)}")


def read_int_in_range(prompt, min_value, max_value):
    while True:
        text = read_input(prompt)
        try:
            value = int(text)
        except ValueError:
            print("输入无效，请输入数字。")
            continue
        if min_value <= value <= max_value:
            return value
        print(f"输入无效，请输入 {min_value} 到 {max_value} 之间的数字。")


def confirm(prompt):
    return read_input(prompt).lower() in ("y", "yes", "是")
