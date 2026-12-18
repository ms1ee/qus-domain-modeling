"""Reusable input validation helpers. Invalid input is re-requested with Chinese prompts."""

YES_VALUES = {"y", "yes", "是", "1"}
NO_VALUES = {"n", "no", "否", "0"}


def read_input(prompt_text=""):
    """Read and strip one line of user input."""
    try:
        return input(prompt_text).strip()
    except EOFError as exc:
        raise SystemExit("\n检测到输入结束，程序退出。") from exc


def ask_non_empty(prompt_text):
    """Ask until a non-empty string is entered."""
    while True:
        value = read_input(prompt_text)
        if value:
            return value
        print("输入错误：内容不能为空，请重新输入。")


def _range_phrase(min_value, max_value):
    if min_value is not None and max_value is not None:
        return f"{min_value} 到 {max_value} 之间"
    if min_value is not None:
        return f"不小于 {min_value}"
    return f"不大于 {max_value}"


def ask_int(prompt_text, min_value=None, max_value=None, default=None):
    """Ask until a valid integer within the optional bounds is entered."""
    while True:
        raw = read_input(prompt_text)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入有效的整数。")
            continue
        if (min_value is not None and value < min_value) or (
            max_value is not None and value > max_value
        ):
            print(f"输入错误：请输入{_range_phrase(min_value, max_value)}的整数。")
            continue
        return value


def ask_choice(prompt_text, options):
    """Show a dict {key: label} of options and return the chosen key."""
    print("可选项：")
    for key, label in options.items():
        print(f"  {key}. {label}")
    while True:
        raw = read_input(prompt_text)
        if raw in options:
            return raw
        print("输入错误：请输入上方列出的编号。")


def ask_yes_no(prompt_text, default=None):
    """Ask a yes/no question and return a bool."""
    while True:
        raw = read_input(prompt_text + "（y/n）：").lower()
        if raw == "" and default is not None:
            return default
        if raw in YES_VALUES:
            return True
        if raw in NO_VALUES:
            return False
        print("输入错误：请输入 y（是）或 n（否）。")


def _resolve_column(raw, columns):
    if raw in columns:
        return raw
    if raw.isdigit() and 1 <= int(raw) <= len(columns):
        return columns[int(raw) - 1]
    return None


def ask_column(prompt_text, columns):
    """Ask for a single column by index (1-based) or by name."""
    cols = list(columns)
    if not cols:
        raise ValueError("当前没有可选字段。")
    for i, name in enumerate(cols, 1):
        print(f"  {i}. {name}")
    while True:
        raw = read_input(prompt_text)
        resolved = _resolve_column(raw, cols)
        if resolved is not None:
            return resolved
        print("输入错误：请输入上方列出的字段编号或字段名称。")


def ask_columns(prompt_text, columns):
    """Ask for several columns separated by commas (Chinese or English)."""
    cols = list(columns)
    if not cols:
        raise ValueError("当前没有可选字段。")
    for i, name in enumerate(cols, 1):
        print(f"  {i}. {name}")
    while True:
        raw = read_input(prompt_text).replace("，", ",")
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        if not parts:
            print("输入错误：请至少选择一个字段。")
            continue
        selected = []
        valid = True
        for part in parts:
            resolved = _resolve_column(part, cols)
            if resolved is None:
                print(f"输入错误：字段 '{part}' 不存在，请重新输入。")
                valid = False
                break
            if resolved not in selected:
                selected.append(resolved)
        if valid:
            return selected


def parse_index_list(raw, count):
    """Parse '1,3,4' (1-based) into a list of 0-based indices. Raises ValueError."""
    text = raw.replace("，", ",").replace(" ", "")
    parts = [p for p in text.split(",") if p]
    if not parts:
        raise ValueError("请输入至少一个工作表编号。")
    result = []
    for part in parts:
        if not part.isdigit():
            raise ValueError(f"无效的编号：{part}，请输入数字编号。")
        idx = int(part)
        if not 1 <= idx <= count:
            raise ValueError(f"编号 {idx} 超出范围（1-{count}）。")
        if idx - 1 not in result:
            result.append(idx - 1)
    return result
