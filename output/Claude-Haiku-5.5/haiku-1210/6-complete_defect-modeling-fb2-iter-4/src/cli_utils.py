"""命令行输入与输出辅助函数（含输入校验，中文提示）。"""


def print_title(text):
    print("\n" + "=" * 60)
    print(text)
    print("=" * 60)


def ask(prompt, allow_empty=False):
    """读取字符串输入。"""
    while True:
        value = input(prompt).strip()
        if value or allow_empty:
            return value
        print("输入错误：内容不能为空，请重新输入。")


def ask_int(prompt, min_value=None, max_value=None, default=None):
    """读取整数输入，支持范围校验与默认值。"""
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    """读取是/否输入。"""
    hint = "Y/n" if default else "y/N"
    while True:
        raw = input(f"{prompt} ({hint}): ").strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入错误：请输入 y（是）或 n（否）。")


def ask_choice(prompt, options, default=None):
    """从选项中选择。options 为 (值, 说明) 列表，返回选中的值。"""
    print(prompt)
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}. {label}")
    while True:
        raw = input("请输入编号: ").strip()
        if raw == "" and default is not None:
            return default
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        print(f"输入错误：请输入 1 到 {len(options)} 之间的编号。")


def print_columns(df):
    print("可选字段：")
    for i, col in enumerate(df.columns, 1):
        print(f"  {i}. {col}")


def _resolve_column(columns, token):
    for col in columns:
        if str(col) == token:
            return col
    if token.isdigit() and 1 <= int(token) <= len(columns):
        return columns[int(token) - 1]
    return None


def ask_column(df, prompt):
    """选择单个字段（编号或字段名）。"""
    columns = list(df.columns)
    print_columns(df)
    while True:
        raw = input(prompt).strip()
        col = _resolve_column(columns, raw) if raw else None
        if col is not None:
            return col
        print("输入错误：字段不存在，请输入列表中的编号或字段名。")


def ask_columns(df, prompt, exclude=None):
    """选择多个字段（逗号分隔，编号或字段名）。"""
    columns = list(df.columns)
    exclude = exclude or []
    print_columns(df)
    while True:
        raw = input(prompt).strip()
        tokens = [t.strip() for t in raw.split(",") if t.strip()]
        selected = []
        valid = True
        for token in tokens:
            col = _resolve_column(columns, token)
            if col is None or col in exclude:
                print(f"输入错误：字段“{token}”不存在或不可选。")
                valid = False
                break
            if col not in selected:
                selected.append(col)
        if valid and selected:
            return selected
        if valid:
            print("输入错误：请至少选择一个字段。")


def print_df(df, max_rows=200):
    """打印 DataFrame。"""
    if df is None or len(df) == 0:
        print("(无数据)")
        return
    print(df.to_string(index=False, max_rows=max_rows))
