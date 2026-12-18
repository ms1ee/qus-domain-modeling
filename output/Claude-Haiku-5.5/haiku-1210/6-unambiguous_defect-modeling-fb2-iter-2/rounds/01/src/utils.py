"""Input helpers with validation and Chinese error prompts."""
import pandas as pd


class BackToMain(Exception):
    """Raised when the user asks to return to the main menu (input "/m")."""


class SwitchTo(Exception):
    """Raised when the user directly switches to another category (input "/编号")."""

    def __init__(self, category):
        super().__init__(category)
        self.category = category


def read_raw(prompt):
    """Read one raw line, handling navigation commands and end-of-input."""
    try:
        raw = input(prompt)
    except EOFError:
        print("\n检测到输入结束，程序退出。")
        raise SystemExit(0)
    except KeyboardInterrupt:
        print("\n已取消，程序退出。")
        raise SystemExit(0)
    raw = raw.strip()
    low = raw.lower()
    if low == "/m":
        raise BackToMain()
    if len(low) >= 2 and low[0] == "/" and low[1:].isdigit():
        raise SwitchTo(int(low[1:]))
    return raw


def ask_int(prompt, min_value=None, max_value=None, default=None):
    """Ask for an integer within an optional range."""
    while True:
        raw = read_raw(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：请输入不小于 {min_value} 的整数。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：请输入不大于 {max_value} 的整数。")
            continue
        return value


def ask_float(prompt, allow_empty=False, default=None):
    """Ask for a float. Returns None for empty input when allow_empty is True."""
    while True:
        raw = read_raw(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return None
            print("输入不能为空，请重新输入。")
            continue
        try:
            return float(raw)
        except ValueError:
            print("输入无效：请输入数字。")


def ask_text(prompt, allow_empty=False, default=None):
    """Ask for a text value."""
    while True:
        raw = read_raw(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_yes_no(prompt, default=None):
    """Ask a yes/no question. Accepts y/n, yes/no, 是/否."""
    truthy = {"y", "yes", "是", "1"}
    falsy = {"n", "no", "否", "0"}
    while True:
        raw = read_raw(prompt).lower()
        if raw == "" and default is not None:
            return default
        if raw in truthy:
            return True
        if raw in falsy:
            return False
        print("输入无效：请输入 y/n 或 是/否。")


def resolve_column(df, token):
    """Return the real column label matching a number or a name, or None."""
    columns = list(df.columns)
    token = str(token).strip()
    if token.isdigit() and 1 <= int(token) <= len(columns):
        return columns[int(token) - 1]
    lookup = {str(c): c for c in columns}
    return lookup.get(token)


def _print_columns(df):
    print("可选字段：")
    for i, col in enumerate(df.columns, 1):
        print(f"  {i}. {col}")


def ask_column(df, prompt):
    """Ask the user to choose one column by number or name."""
    _print_columns(df)
    while True:
        raw = read_raw(prompt)
        column = resolve_column(df, raw)
        if column is not None:
            return column
        print("输入无效：请输入有效的字段编号或字段名。")


def ask_columns(df, prompt, min_count=1):
    """Ask the user to choose several columns separated by commas."""
    _print_columns(df)
    while True:
        raw = read_raw(prompt).replace("，", ",")
        tokens = [t.strip() for t in raw.split(",") if t.strip()]
        if len(tokens) < min_count:
            print(f"输入无效：至少需要选择 {min_count} 个字段。")
            continue
        resolved = []
        bad = None
        for token in tokens:
            column = resolve_column(df, token)
            if column is None:
                bad = token
                break
            if column not in resolved:
                resolved.append(column)
        if bad is not None:
            print(f"输入无效：字段“{bad}”不存在，请重新输入。")
            continue
        if len(resolved) < min_count:
            print(f"输入无效：至少需要选择 {min_count} 个不同的字段。")
            continue
        return resolved


def print_dataframe(df, limit=20):
    """Print a DataFrame, limited to the first `limit` rows."""
    if df is None or len(df) == 0:
        print("（无数据）")
        return
    print(df.head(limit).to_string())
    if len(df) > limit:
        print(f"... 共 {len(df)} 行，仅显示前 {limit} 行")


def is_numeric_column(df, column):
    """True if the column can be interpreted as numeric (at least one numeric value)."""
    values = pd.to_numeric(df[column], errors="coerce")
    return values.notna().sum() > 0
