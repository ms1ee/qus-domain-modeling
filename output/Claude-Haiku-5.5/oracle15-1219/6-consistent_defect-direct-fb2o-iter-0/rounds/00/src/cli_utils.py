"""Interactive input helpers with validation and Chinese prompts."""


def ask(prompt, default=None, allow_empty=False):
    """Read a string from the user. Enter returns the default when provided."""
    hint = f" (默认: {default})" if default not in (None, "") else ""
    while True:
        raw = input(f"{prompt}{hint}: ").strip()
        if raw:
            return raw
        if default is not None:
            return str(default)
        if allow_empty:
            return ""
        print("输入不能为空，请重新输入。")


def ask_int(prompt, default=None, min_value=None, max_value=None):
    """Read an integer within optional bounds."""
    while True:
        raw = ask(prompt, default)
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：数值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt, default=None, min_value=None):
    """Read a floating point number with an optional lower bound (exclusive)."""
    while True:
        raw = ask(prompt, default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数值。")
            continue
        if value != value or value in (float("inf"), float("-inf")):
            print("输入无效：数值必须为有限数。")
            continue
        if min_value is not None and value <= min_value:
            print(f"输入无效：数值必须大于 {min_value}。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    """Read a yes/no answer."""
    hint = "y" if default else "n"
    while True:
        raw = ask(f"{prompt} (y/n)", hint).lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_choice(prompt, options, default=None):
    """Let the user pick one option by 1-based index or exact text."""
    if not options:
        raise ValueError("没有可供选择的选项。")
    print(prompt)
    for index, option in enumerate(options, 1):
        print(f"  {index}. {option}")
    while True:
        raw = ask("请输入编号或名称", default)
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1]
        if raw in options:
            return raw
        print("输入无效：请输入列表中的有效编号或名称。")


def ask_multi_choice(prompt, options):
    """Let the user pick several options (comma separated indices or names)."""
    if not options:
        raise ValueError("没有可供选择的选项。")
    print(prompt)
    for index, option in enumerate(options, 1):
        print(f"  {index}. {option}")
    while True:
        raw = ask("请输入多个编号或名称，用逗号分隔")
        parts = [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]
        selected = []
        valid = bool(parts)
        for part in parts:
            if part.isdigit() and 1 <= int(part) <= len(options):
                item = options[int(part) - 1]
            elif part in options:
                item = part
            else:
                valid = False
                break
            if item not in selected:
                selected.append(item)
        if valid and selected:
            return selected
        print("输入无效：请输入列表中的有效编号或名称，且至少选择一项。")
