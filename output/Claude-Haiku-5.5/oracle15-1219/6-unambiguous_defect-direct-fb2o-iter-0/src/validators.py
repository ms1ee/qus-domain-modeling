"""Input validation helpers. All error prompts are in Chinese.

Global shortcuts available at any prompt:
    #m      return to the main menu
    #q      quit the program
    #<n>    jump directly to main function n
"""
import os
import re


class NavigationRequest(Exception):
    """Raised when the user issues a global navigation shortcut."""

    def __init__(self, kind, target=None):
        super().__init__(kind)
        self.kind = kind  # "main", "quit" or "jump"
        self.target = target


_HELP = "可用快捷指令：#m 返回主菜单，#q 退出程序，#数字 直接跳转到对应主功能（例如 #3）"


def read_raw(prompt):
    """Read one line from the user, handling global shortcuts."""
    while True:
        raw = input(prompt).strip()
        if not raw.startswith("#"):
            return raw
        cmd = raw[1:].strip().lower()
        if cmd == "m":
            raise NavigationRequest("main")
        if cmd == "q":
            raise NavigationRequest("quit")
        if cmd.isdigit():
            raise NavigationRequest("jump", int(cmd))
        print(f"无效的快捷指令。{_HELP}")


def ask_text(prompt, default=None, allow_empty=False):
    """Ask for a non-empty text value (or return the default / empty string)."""
    hint = f"（默认：{default}）" if default not in (None, "") else ""
    while True:
        raw = read_raw(f"{prompt}{hint}: ")
        if raw:
            return raw
        if default is not None:
            return str(default)
        if allow_empty:
            return ""
        print("输入不能为空，请重新输入。")


def ask_int(prompt, default=None, min_value=None, max_value=None):
    """Ask for an integer within an optional range."""
    while True:
        raw = ask_text(prompt, default=default, allow_empty=False)
        try:
            value = int(raw)
        except ValueError:
            print("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}，请重新输入。")
            continue
        return value


def ask_float(prompt, default=None, min_value=None, max_value=None):
    """Ask for a finite floating point number within an optional range."""
    while True:
        raw = ask_text(prompt, default=default, allow_empty=False)
        try:
            value = float(raw)
        except ValueError:
            print("请输入有效的数字。")
            continue
        if value != value or value in (float("inf"), float("-inf")):
            print("请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}，请重新输入。")
            continue
        return value


def show_options(options):
    """Print a numbered list of options."""
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")


def ask_choice(options, prompt="请输入编号"):
    """Show numbered options and return the 0-based index of the selection."""
    show_options(options)
    return ask_int(prompt, min_value=1, max_value=len(options)) - 1


def ask_column(prompt, columns):
    """Ask for a single column by name or 1-based index."""
    print("可用字段：")
    show_options(columns)
    while True:
        raw = read_raw(f"{prompt}（输入序号或字段名）: ")
        if raw in columns:
            return raw
        if raw.isdigit() and 1 <= int(raw) <= len(columns):
            return columns[int(raw) - 1]
        print("字段不存在，请重新输入。")


def ask_columns(prompt, columns, allow_empty=False):
    """Ask for multiple columns separated by commas (names or indices)."""
    print("可用字段：")
    show_options(columns)
    while True:
        raw = read_raw(f"{prompt}（多个字段用逗号分隔，可输入序号或字段名）: ")
        if not raw:
            if allow_empty:
                return []
            print("请至少选择一个字段。")
            continue
        tokens = [t.strip() for t in re.split(r"[,，;；]+", raw) if t.strip()]
        chosen = []
        bad = None
        for token in tokens:
            if token in columns:
                name = token
            elif token.isdigit() and 1 <= int(token) <= len(columns):
                name = columns[int(token) - 1]
            else:
                bad = token
                break
            if name not in chosen:
                chosen.append(name)
        if bad is not None:
            print(f"字段不存在：{bad}，请重新输入。")
            continue
        if not chosen:
            print("请至少选择一个字段。")
            continue
        return chosen


def ask_yes_no(prompt, default=False):
    """Ask a yes/no question."""
    hint = "Y/n" if default else "y/N"
    while True:
        raw = read_raw(f"{prompt}（{hint}）: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_file_path(prompt, must_exist=True, extensions=None):
    """Ask for a file path, optionally checking existence and extension."""
    while True:
        raw = ask_text(prompt).strip().strip('"').strip("'")
        if must_exist and not os.path.isfile(raw):
            print(f"文件不存在：{raw}，请重新输入。")
            continue
        if extensions and os.path.splitext(raw)[1].lower() not in extensions:
            print(f"文件格式不支持，允许的格式：{', '.join(extensions)}")
            continue
        return raw
