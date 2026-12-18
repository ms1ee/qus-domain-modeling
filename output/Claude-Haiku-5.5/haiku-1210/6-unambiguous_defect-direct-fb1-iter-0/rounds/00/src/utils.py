"""通用工具：命令行输入校验、结果打印与数值转换辅助函数。"""
import pandas as pd

BACK_KEY = "m"
NUMERIC_RATIO = 0.95


class ReturnToMain(Exception):
    """用户在输入提示中输入 m，请求直接返回主菜单。"""


def _range_text(min_val, max_val):
    lo = "不限" if min_val is None else str(min_val)
    hi = "不限" if max_val is None else str(max_val)
    return f"{lo} 至 {hi}"


def ask(prompt, default=None, allow_empty=False):
    """读取一行用户输入。输入 m 抛出 ReturnToMain；空输入按默认值或 allow_empty 处理。"""
    hint = f" [默认: {default}]" if default is not None else ""
    while True:
        raw = input(f"{prompt}{hint}: ").strip()
        if raw.lower() == BACK_KEY:
            raise ReturnToMain()
        if raw:
            return raw
        if default is not None:
            return str(default)
        if allow_empty:
            return ""
        print("输入不能为空，请重新输入。")


def ask_int(prompt, default=None, min_val=None, max_val=None):
    """读取整数并校验范围。"""
    while True:
        raw = ask(prompt, default)
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if (min_val is not None and value < min_val) or (max_val is not None and value > max_val):
            print(f"输入超出范围：请输入 {_range_text(min_val, max_val)} 之间的整数。")
            continue
        return value


def ask_float(prompt, default=None, min_val=None, max_val=None):
    """读取浮点数并校验范围。"""
    while True:
        raw = ask(prompt, default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if (min_val is not None and value < min_val) or (max_val is not None and value > max_val):
            print(f"输入超出范围：请输入 {_range_text(min_val, max_val)} 之间的数字。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    """读取是/否选择。"""
    default_text = "y" if default else "n"
    while True:
        raw = ask(f"{prompt} (y/n)", default_text).lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_choice(prompt, options):
    """显示编号选项，返回用户选择的 0 基索引。"""
    print(prompt)
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    return ask_int("请输入编号", min_val=1, max_val=len(options)) - 1


def print_df(df, max_rows=10):
    """打印 DataFrame 的前 max_rows 行。"""
    if df is None:
        print("(无数据)")
        return
    if len(df.columns) == 0:
        print("(无列)")
        return
    print(df.head(max_rows).to_string())
    if len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")


def try_numeric(series):
    """尝试将序列识别为数值序列。数值型直接返回；文本中 95% 以上可转换时返回转换结果；否则返回 None。"""
    if pd.api.types.is_bool_dtype(series):
        return None
    if pd.api.types.is_numeric_dtype(series):
        return series
    non_null = series.dropna()
    if non_null.empty:
        return None
    cleaned = non_null.astype(str).str.replace(",", "", regex=False).str.strip()
    converted = pd.to_numeric(cleaned, errors="coerce")
    if converted.notna().mean() < NUMERIC_RATIO:
        return None
    full = series.astype(str).str.replace(",", "", regex=False).str.strip()
    full = full.where(series.notna(), None)
    return pd.to_numeric(full, errors="coerce")
