"""Command-line entry point of the data preprocessing and analysis tool."""

import json
import math
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import pandas as pd  # noqa: E402

import analysis  # noqa: E402
import data_io  # noqa: E402
import data_processor as dp  # noqa: E402
import splitter  # noqa: E402
from state import AppState, load_result_file, to_jsonable  # noqa: E402

pd.set_option("display.max_columns", 50)
pd.set_option("display.width", 200)
pd.set_option("display.max_rows", 200)
pd.set_option("display.unicode.east_asian_width", True)

GLOBAL_COMMANDS = {
    "/1": "1",
    "/2": "2",
    "/3": "3",
    "/4": "4",
    "/5": "5",
    "/h": "6",
    "/m": "menu",
    "/q": "quit",
}

MAIN_MENU = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史"),
    ("0", "退出程序"),
]

DELIMITER_OPTIONS = [("逗号 ,", ","), ("分号 ;", ";"), ("空格", " "), ("制表符 Tab", "\t")]


class JumpRequest(Exception):
    """Raised when the user issues a global navigation command (e.g. /1, /m, /q)."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


# ---------------------------------------------------------------------------
# Input helpers
# ---------------------------------------------------------------------------

def ask(prompt):
    raw = input(prompt).strip()
    command = GLOBAL_COMMANDS.get(raw.lower())
    if command is not None:
        raise JumpRequest(command)
    return raw


def ask_text(prompt, default=None, allow_empty=False):
    while True:
        raw = ask(prompt)
        if raw:
            return raw
        if default is not None:
            return default
        if allow_empty:
            return ""
        print("输入错误：内容不能为空，请重新输入。")


def ask_int(prompt, min_value=None, max_value=None, default=None):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：数值不能小于 {min_value}。")
        elif max_value is not None and value > max_value:
            print(f"输入错误：数值不能大于 {max_value}。")
        else:
            return value


def ask_float(prompt, min_value=None, default=None):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入错误：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入错误：请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：数值不能小于 {min_value}。")
            continue
        return value


def ask_yes_no(prompt, default=True):
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {suffix}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入错误：请输入 y 或 n。")


def ask_option(title, options, default_index=None):
    """Show a numbered list and return the value of the chosen option."""
    print(title)
    for i, (label, _) in enumerate(options, 1):
        print(f"  {i}. {label}")
    while True:
        hint = f"（默认 {default_index + 1}）" if default_index is not None else ""
        raw = ask(f"请输入编号{hint}：")
        if raw == "" and default_index is not None:
            return options[default_index][1]
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][1]
        print("输入错误：请输入列表中的有效编号。")


def print_menu(title, options):
    print(f"\n===== {title} =====")
    for key, label in options:
        print(f"  {key}. {label}")
    print("  提示：/m 返回主菜单，/1~/5 直接切换功能，/h 操作历史，/q 退出程序")


def menu_choice(title, options):
    valid = {key for key, _ in options}
    print_menu(title, options)
    while True:
        raw = ask("请选择操作编号：")
        if raw in valid:
            return raw
        print("输入错误：请输入菜单中列出的编号。")


def is_numeric_series(series):
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def require_data(state):
    if state.df is None:
        print("提示：请先在“数据导入”中载入数据。")
        return False
    return True


def resolve_column(token, columns):
    """Resolve a user token (1-based index or column name) to a column label."""
    token = token.strip()
    if token.isdigit():
        index = int(token)
        if 1 <= index <= len(columns):
            return columns[index - 1]
    for col in columns:
        if str(col) == token:
            return col
    return None


def print_columns(columns):
    for i, col in enumerate(columns, 1):
        print(f"  {i}. {col}")


def candidate_columns(df, numeric_only=False):
    columns = list(df.columns)
    if numeric_only:
        columns = [c for c in columns if is_numeric_series(df[c])]
    return columns


def ask_column(df, prompt, numeric_only=False):
    columns = candidate_columns(df, numeric_only)
    if not columns:
        print("提示：当前数据中没有符合条件的字段。")
        return None
    print_columns(columns)
    while True:
        raw = ask(prompt)
        col = resolve_column(raw, columns)
        if col is not None:
            return col
        print("输入错误：请输入字段编号或字段名。")


def parse_column_list(raw, columns):
    """Parse comma separated column tokens. Returns list or None on error."""
    tokens = [t for t in re.split(r"[,，]", raw) if t.strip()]
    result = []
    for token in tokens:
        col = resolve_column(token, columns)
        if col is None:
            print(f"输入错误：无法识别字段 '{token.strip()}'。")
            return None
        if col not in result:
            result.append(col)
    return result


def ask_columns(df, prompt, numeric_only=False, min_count=1):
    columns = candidate_columns(df, numeric_only)
    if len(columns) < min_count:
        print("提示：当前数据中符合条件的字段数量不足。")
        return None
    print_columns(columns)
    while True:
        raw = ask(prompt)
        selected = parse_column_list(raw, columns)
        if selected is None:
            continue
        if len(selected) < min_count:
            print(f"输入错误：至少需要选择 {min_count} 个字段。")
            continue
        return selected


def parse_sheet_selection(raw, names):
    """Parse sheet selection: 'all', indices or names (comma separated). None on error."""
    text = raw.strip()
    if text.lower() == "all":
        return list(names)
    lower_map = {str(n).lower(): n for n in names}
    selected = []
    for token in re.split(r"[,，\s]+", text):
        if not token:
            continue
        if token.isdigit():
            index = int(token)
            if not 1 <= index <= len(names):
                return None
            name = names[index - 1]
        elif token.lower() in lower_map:
            name = lower_map[token.lower()]
        else:
            return None
        if name not in selected:
            selected.append(name)
    return selected or None


def parse_mapping_text(raw):
    """Parse 'old=new;old2=new2' into a dict. None on error."""
    mapping = {}
    for item in re.split(r"[;；]", raw):
        if not item.strip():
            continue
        if "=" not in item:
            return None
        old, new = item.split("=", 1)
        old, new = old.strip(), new.strip()
        if not old:
            return None
        mapping[old] = new
    return mapping or None


# ---------------------------------------------------------------------------
# Section 1: data import
# ---------------------------------------------------------------------------

def show_metadata(state):
    df = state.df
    print(data_io.get_metadata(df).to_string(index=False))
    print(f"数据规模：{len(df)} 行 × {len(df.columns)} 列")


def import_excel(state):
    raw = ask_text("请输入 Excel 文件路径（.xlsx/.xls）：")
    try:
        path = data_io.validate_excel_path(raw)
        names = data_io.get_sheet_names(path)
    except Exception as exc:
        print(f"输入错误：{exc}")
        return
    print(f"文件包含 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    while True:
        raw_sel = ask_text("请输入要导入的工作表编号或名称（多个用逗号分隔，输入 all 批量导入全部）：")
        selected = parse_sheet_selection(raw_sel, names)
        if selected:
            break
        print("输入错误：工作表选择无效，请重新输入。")
    try:
        sheets = data_io.read_sheets(path, selected)
    except Exception as exc:
        print(f"读取失败：{exc}")
        return
    state.load_workbook(path, sheets)
    state.add_history("数据导入", f"文件 {os.path.basename(path)}，工作表 {', '.join(map(str, selected))}")
    print(f"导入成功，共 {len(sheets)} 个工作表，当前工作表：{state.current_sheet}")
    show_metadata(state)


def switch_sheet(state):
    if not state.workbook:
        print("提示：尚未导入任何工作表。")
        return
    options = [(str(name), name) for name in state.workbook]
    name = ask_option("请选择工作表：", options)
    state.switch_sheet(name)
    print(f"已切换到工作表：{name}（工作数据已重置为该工作表原始数据）")


def preview_data(state):
    n = ask_int("请输入预览行数（默认 10）：", 1, 1000, default=10)
    print(data_io.preview(state.df, n).to_string())


def section_import(state):
    while True:
        choice = menu_choice("数据导入", [
            ("1", "载入 Excel 文件（单个或批量工作表）"),
            ("2", "切换当前工作表"),
            ("3", "查看数据元数据"),
            ("4", "数据预览"),
            ("0", "返回主菜单"),
        ])
        if choice == "0":
            return
        if choice == "1":
            import_excel(state)
        elif choice == "2":
            switch_sheet(state)
        elif not require_data(state):
            continue
        elif choice == "3":
            show_metadata(state)
        elif choice == "4":
            preview_data(state)


# ---------------------------------------------------------------------------
# Section 2: data format operations
# ---------------------------------------------------------------------------

def action_rows_to_columns(state):
    df = state.df
    keys = ask_columns(df, "请选择聚合关键字段（多个用逗号分隔，编号或名称）：")
    if not keys:
        return
    value_col = ask_column(df, "请选择需要合并的值字段（编号或名称）：")
    if value_col is None:
        return
    if value_col in keys:
        print("输入错误：值字段不能同时作为聚合关键字段。")
        return
    connector = ask_text("请输入中间连接符（默认逗号）：", default=",")
    prefix = ask_text("请输入前缀（可直接回车留空）：", default="")
    suffix = ask_text("请输入后缀（可直接回车留空）：", default="")
    try:
        result = dp.rows_to_columns(df, keys, value_col, connector, prefix, suffix)
    except ValueError as exc:
        print(f"操作失败：{exc}")
        return
    state.replace_df(result, "行转列",
                     f"关键字段={[str(k) for k in keys]}，值字段={value_col}，"
                     f"{len(df)}行→{len(result)}行")
    print(result.head(10).to_string(index=False))


def action_columns_to_rows(state):
    df = state.df
    col = ask_column(df, "请选择需要拆分的字段（编号或名称）：")
    if col is None:
        return
    delimiter = ask_option("请选择分隔符（默认自动识别）：",
                           [("自动识别", None)] + DELIMITER_OPTIONS, default_index=0)
    if delimiter is None:
        detected = dp.detect_delimiter(df[col])
        names = {",": "逗号", ";": "分号", " ": "空格", "\t": "制表符"}
        print(f"自动识别分隔符：{names.get(detected, repr(detected))}")
    mark = ask_option("请选择文本标记方式：", [
        ("不加标记", "none"),
        ("单引号 '", "single"),
        ("双引号 \"", "double"),
    ], default_index=0)
    prefix = ask_text("请输入前缀（可直接回车留空）：", default="")
    suffix = ask_text("请输入后缀（可直接回车留空）：", default="")
    try:
        result = dp.columns_to_rows(df, col, delimiter, prefix, suffix, mark)
    except ValueError as exc:
        print(f"操作失败：{exc}")
        return
    state.replace_df(result, "列转行", f"字段={col}，{len(df)}行→{len(result)}行")
    print(result.head(10).to_string(index=False))


def action_add_enum_rule(state):
    df = state.df
    col = ask_column(df, "请选择需要替换枚举值的字段（编号或名称）：")
    if col is None:
        return
    source = ask_option("请选择映射表来源：", [
        ("手动输入键值对", "manual"),
        ("从 Excel/CSV 文件读取", "file"),
    ], default_index=0)
    if source == "manual":
        raw = ask_text("请输入映射（格式：原值=新值，多组用分号分隔）：")
        mapping = parse_mapping_text(raw)
        if not mapping:
            print("输入错误：映射格式无效。")
            return
    else:
        path = ask_text("请输入映射文件路径：")
        try:
            mapping = dp.load_mapping_file(path.strip().strip('"'))
        except Exception as exc:
            print(f"输入错误：{exc}")
            return
    state.format_rules.append({
        "type": "enum",
        "column": col,
        "mapping": mapping,
        "desc": f"枚举替换[{col}]，共 {len(mapping)} 组映射",
    })
    print("已添加枚举替换规则（使用“应用格式化规则”或导出时生效）。")


def action_add_number_rule(state):
    df = state.df
    col = ask_column(df, "请选择需要格式化的数值字段（编号或名称）：", numeric_only=True)
    if col is None:
        return
    decimals = ask_int("请输入小数位数（0-10，默认 2）：", 0, 10, default=2)
    mode = ask_option("请选择数值格式：", [
        ("保留小数", "decimal"),
        ("百分比", "percent"),
        ("科学计数法", "scientific"),
    ], default_index=0)
    mode_names = {"decimal": "保留小数", "percent": "百分比", "scientific": "科学计数法"}
    state.format_rules.append({
        "type": "number",
        "column": col,
        "decimals": decimals,
        "mode": mode,
        "desc": f"数值格式化[{col}]：{mode_names[mode]}，{decimals} 位小数",
    })
    print("已添加数值格式化规则。")


def action_add_date_rule(state):
    df = state.df
    col = ask_column(df, "请选择需要标准化的日期字段（编号或名称）：")
    if col is None:
        return
    fmt = ask_option("请选择日期格式：", [
        ("ISO 8601（%Y-%m-%d）", "%Y-%m-%d"),
        ("斜杠（%Y/%m/%d）", "%Y/%m/%d"),
        ("中文（%Y年%m月%d日）", "%Y年%m月%d日"),
        ("自定义格式", "custom"),
    ], default_index=0)
    if fmt == "custom":
        fmt = ask_text("请输入 strftime 格式（如 %d/%m/%Y %H:%M）：")
    try:
        pd.Timestamp("2000-01-01").strftime(fmt)
    except (ValueError, TypeError):
        print("输入错误：日期格式无效。")
        return
    state.format_rules.append({
        "type": "date",
        "column": col,
        "format": fmt,
        "desc": f"日期标准化[{col}]：格式 {fmt}",
    })
    print("已添加日期标准化规则。")


def action_add_string_rule(state):
    df = state.df
    col = ask_column(df, "请选择需要处理的字符串字段（编号或名称）：")
    if col is None:
        return
    mode = ask_option("请选择字符串处理模式：", [
        ("转大写", "upper"),
        ("转小写", "lower"),
        ("首字母大写", "title"),
        ("去除首尾空格", "trim"),
        ("去除所有空格", "remove_spaces"),
        ("过滤特殊字符（保留中英文和数字）", "filter_special"),
    ])
    labels = {
        "upper": "转大写", "lower": "转小写", "title": "首字母大写",
        "trim": "去除首尾空格", "remove_spaces": "去除所有空格",
        "filter_special": "过滤特殊字符",
    }
    state.format_rules.append({
        "type": "string",
        "column": col,
        "mode": mode,
        "desc": f"字符串处理[{col}]：{labels[mode]}",
    })
    print("已添加字符串处理规则。")


def show_rules(state):
    if not state.format_rules:
        print("暂无待应用的格式化规则。")
        return
    print("待应用的格式化规则：")
    for i, rule in enumerate(state.format_rules, 1):
        print(f"  {i}. {rule.get('desc')}")


def action_apply_rules(state):
    rules = state.format_rules
    if not rules:
        print("暂无待应用的格式化规则。")
        return
    try:
        result = dp.apply_format_rules(state.df, rules)
    except Exception as exc:
        print(f"应用失败：{exc}")
        return
    count = len(rules)
    state.replace_df(result, "应用格式化规则", f"应用 {count} 条规则")
    state.format_rules = []
    print(f"已应用 {count} 条格式化规则，规则列表已清空。")


def action_clear_rules(state):
    if not state.format_rules:
        print("暂无待应用的格式化规则。")
        return
    if ask_yes_no("确定清空所有待应用的格式化规则吗？", default=False):
        state.format_rules = []
        print("已清空格式化规则。")


def section_format(state):
    handlers = {
        "1": action_rows_to_columns,
        "2": action_columns_to_rows,
        "3": action_add_enum_rule,
        "4": action_add_number_rule,
        "5": action_add_date_rule,
        "6": action_add_string_rule,
        "8": action_apply_rules,
    }
    while True:
        choice = menu_choice("数据格式操作", [
            ("1", "行转列（分组聚合，支持连接符/前缀/后缀）"),
            ("2", "列转行（自动识别分隔符，支持文本标记）"),
            ("3", "枚举值替换（添加规则）"),
            ("4", "数值格式化（添加规则）"),
            ("5", "日期标准化（添加规则）"),
            ("6", "字符串处理（添加规则）"),
            ("7", "查看待应用的格式化规则"),
            ("8", "应用格式化规则到当前数据"),
            ("9", "清空格式化规则"),
            ("0", "返回主菜单"),
        ])
        if choice == "0":
            return
        if choice == "7":
            show_rules(state)
            continue
        if choice == "9":
            action_clear_rules(state)
            continue
        if not require_data(state):
            continue
        handlers[choice](state)


# ---------------------------------------------------------------------------
# Section 3: data content cleaning
# ---------------------------------------------------------------------------

def action_missing_stats(state):
    field_stats, record = dp.missing_statistics(state.df)
    print("\n字段维度缺失统计：")
    print(field_stats.to_string(index=False))
    print("\n记录维度缺失统计：")
    for key, value in record.items():
        print(f"  {key}：{value}")
    state.add_history("缺失值统计", f"含缺失值记录 {record['含缺失值记录数']} 条", field_stats)


def action_delete_missing(state):
    df = state.df
    raw = ask_text("请输入参与判断的字段（多个用逗号分隔，直接回车表示全部字段）：", default="")
    columns = None
    if raw:
        columns = parse_column_list(raw, list(df.columns))
        if columns is None:
            return
    result = dp.delete_missing(df, columns)
    removed = len(df) - len(result)
    state.replace_df(result, "删除缺失值", f"删除 {removed} 条记录，剩余 {len(result)} 行")
    print(f"已删除 {removed} 条含缺失值的记录，剩余 {len(result)} 行。")


def action_fill_missing(state):
    df = state.df
    col = ask_column(df, "请选择需要填充的字段（编号或名称）：")
    if col is None:
        return
    choice = ask_option("请选择填充方式：", [
        ("均值（mean）", "mean"),
        ("中位数（median）", "median"),
        ("众数（mode）", "mode"),
        ("自定义值", "custom"),
    ])
    if choice == "custom":
        value = ask_text("请输入自定义填充值：")
        method = f"custom:{value}"
    else:
        method = choice
    try:
        result = dp.handle_missing_values_fill(df, col, method)
    except ValueError as exc:
        print(f"操作失败：{exc}")
        return
    filled = int(df[col].isna().sum() - result[col].isna().sum())
    state.replace_df(result, "缺失值填充", f"字段 {col} 使用 {choice} 填充 {filled} 个缺失值")
    print(f"已填充 {filled} 个缺失值。")


def action_iqr_detect(state):
    df = state.df
    col = ask_column(df, "请选择需要检测异常值的数值字段（编号或名称）：", numeric_only=True)
    if col is None:
        return
    try:
        lower, upper = analysis.iqr_bounds(df[col])
        outliers = analysis.detect_outliers_iqr(df, col)
    except ValueError as exc:
        print(f"操作失败：{exc}")
        return
    count = len(outliers)
    print(f"IQR 正常范围：[{lower:.4f}, {upper:.4f}]")
    print(f"异常值数量：{count}（占比 {count / max(len(df), 1) * 100:.2f}%）")
    if count:
        print(outliers.head(20).to_string())
    state.add_history("IQR异常检测", f"字段 {col}，异常值 {count} 条", outliers)


def action_zscore(state):
    df = state.df
    col = ask_column(df, "请选择需要 Z-score 标准化的数值字段（编号或名称）：", numeric_only=True)
    if col is None:
        return
    try:
        result = dp.zscore_normalize(df, col)
    except ValueError as exc:
        print(f"操作失败：{exc}")
        return
    state.replace_df(result, "Z-score标准化", f"字段 {col}，新增列 {col}_zscore")
    print(f"已新增列：{col}_zscore")


def action_handle_outliers(state):
    df = state.df
    col = ask_column(df, "请选择需要处理异常值的数值字段（编号或名称）：", numeric_only=True)
    if col is None:
        return
    method = ask_option("请选择异常检测方法：", [
        ("IQR 算法", "iqr"),
        ("Z-score（需指定阈值）", "zscore"),
    ], default_index=0)
    threshold = 3.0
    if method == "zscore":
        threshold = ask_float("请输入 Z-score 阈值（大于 0，默认 3.0）：", min_value=0, default=3.0)
        if threshold <= 0:
            print("输入错误：阈值必须大于 0。")
            return
    action = ask_option("请选择处理方式：", [
        ("标记异常值（新增标记列）", "mark"),
        ("替换异常值", "replace"),
    ], default_index=0)
    try:
        result, count = dp.handle_outliers(df, col, method, action, threshold)
    except ValueError as exc:
        print(f"操作失败：{exc}")
        return
    state.replace_df(result, "异常值处理", f"字段 {col}，方法 {method}，处理方式 {action}，异常值 {count} 个")
    print(f"检测到 {count} 个异常值，已完成处理。")


def section_clean(state):
    handlers = {
        "1": action_missing_stats,
        "2": action_delete_missing,
        "3": action_fill_missing,
        "4": action_iqr_detect,
        "5": action_zscore,
        "6": action_handle_outliers,
    }
    while True:
        choice = menu_choice("数据内容清洗", [
            ("1", "缺失值统计（字段/记录维度）"),
            ("2", "删除缺失值"),
            ("3", "缺失值填充（均值/中位数/众数/自定义）"),
            ("4", "IQR 异常值检测"),
            ("5", "Z-score 标准化"),
            ("6", "异常值处理（标记/替换）"),
            ("0", "返回主菜单"),
        ])
        if choice == "0":
            return
        if not require_data(state):
            continue
        handlers[choice](state)


# ---------------------------------------------------------------------------
# Section 4: statistical analysis
# ---------------------------------------------------------------------------

def print_stats(column, stats):
    print(f"\n字段：{column}")
    if "mean" in stats:
        print(f"  均值：{stats['mean']:.4f}")
        print(f"  中位数：{stats['median']:.4f}")
        print(f"  标准差：{stats['std']:.4f}")
        print(f"  极差：{stats['range']:.4f}")
        print(f"  25% 分位数：{stats['quartiles']['25%']:.4f}")
        print(f"  75% 分位数：{stats['quartiles']['75%']:.4f}")
    else:
        print(f"  唯一值数量：{stats['unique_count']}")
        print(f"  众数：{stats['mode']}")
        table = pd.DataFrame({
            "频数": pd.Series(stats["counts"]),
            "频率(%)": pd.Series(stats["frequencies"]) * 100,
        })
        print(table.head(50).to_string())
        if len(table) > 50:
            print(f"  （仅显示前 50 个取值，共 {len(table)} 个）")


def action_descriptive(state):
    df = state.df
    col = ask_column(df, "请选择需要统计的字段（编号或名称）：")
    if col is None:
        return
    try:
        stats = analysis.get_descriptive_stats(df, col)
    except ValueError as exc:
        print(f"操作失败：{exc}")
        return
    print_stats(col, stats)
    state.add_history("描述性统计", f"字段 {col}", stats)


def action_distribution(state):
    df = state.df
    col = ask_column(df, "请选择需要分析分布的数值字段（编号或名称）：", numeric_only=True)
    if col is None:
        return
    bins = ask_int("请输入分箱数量（1-100，默认 10）：", 1, 100, default=10)
    method = ask_option("请选择分箱方式：", [
        ("等宽分箱", "width"),
        ("等频分箱", "frequency"),
    ], default_index=0)
    try:
        table = analysis.frequency_distribution(df, col, bins, method)
    except ValueError as exc:
        print(f"操作失败：{exc}")
        return
    print(table.to_string(index=False))
    state.add_history("频数分布", f"字段 {col}，{method} 分箱 {bins} 组", table)


def action_correlation(state):
    df = state.df
    cols = ask_columns(df, "请选择数值字段（至少 2 个，逗号分隔）：", numeric_only=True, min_count=2)
    if cols is None:
        return
    method = ask_option("请选择相关系数方法：", [
        ("Pearson（线性相关）", "pearson"),
        ("Spearman（秩相关）", "spearman"),
    ], default_index=0)
    try:
        corr = analysis.correlation_matrix(df, cols, method)
    except ValueError as exc:
        print(f"操作失败：{exc}")
        return
    print(corr.round(4).to_string())
    out = corr.round(6).reset_index()
    out = out.rename(columns={out.columns[0]: "字段"})
    state.add_history("相关系数", f"{method}，字段 {', '.join(str(c) for c in cols)}", out)


def section_stats(state):
    handlers = {
        "1": action_descriptive,
        "2": action_distribution,
        "3": action_correlation,
    }
    while True:
        choice = menu_choice("统计分析", [
            ("1", "描述性统计（数值/分类字段）"),
            ("2", "数值字段频数分布（等宽/等频分箱）"),
            ("3", "字段间相关系数（Pearson/Spearman）"),
            ("0", "返回主菜单"),
        ])
        if choice == "0":
            return
        if not require_data(state):
            continue
        handlers[choice](state)


# ---------------------------------------------------------------------------
# Section 5: splitting and export
# ---------------------------------------------------------------------------

def build_export_transform(state):
    if not state.format_rules:
        return None
    if not ask_yes_no("是否在导出前应用已配置的格式化规则？", default=True):
        return None
    rules = list(state.format_rules)
    return lambda frame: dp.apply_format_rules(frame, rules)


def choose_split_groups(state):
    df = state.df
    col = ask_column(df, "请选择拆分字段（编号或名称）：")
    if col is None:
        return None, None
    groups = splitter.split_by_column(df, col)
    if not groups:
        print("提示：拆分字段没有有效取值。")
        return None, None
    missing = int(df[col].isna().sum())
    if missing:
        print(f"提示：字段 {col} 中有 {missing} 条缺失记录，已排除在拆分结果之外。")
    names = list(groups.keys())
    print(f"共拆分为 {len(groups)} 组：{', '.join(names[:20])}"
          + (" ..." if len(names) > 20 else ""))
    return col, groups


def action_split_excel(state):
    col, groups = choose_split_groups(state)
    if groups is None:
        return
    transform = build_export_transform(state)
    out_dir = ask_text("请输入输出目录（默认 output/excel）：",
                       default=os.path.join("output", "excel"))
    paths = splitter.export_split_excel(groups, out_dir, transform)
    for path in paths:
        print(f"已导出：{path}")
    state.add_history("拆分导出Excel", f"字段 {col}，共 {len(paths)} 个文件，目录 {out_dir}")


def action_split_csv(state):
    col, groups = choose_split_groups(state)
    if groups is None:
        return
    delimiter = ask_option("请选择 CSV 分隔符：", DELIMITER_OPTIONS, default_index=0)
    encoding = ask_option("请选择文件编码：", [
        ("UTF-8（带 BOM，Excel 友好）", "utf-8-sig"),
        ("UTF-8", "utf-8"),
        ("GBK", "gbk"),
    ], default_index=0)
    transform = build_export_transform(state)
    out_dir = ask_text("请输入输出目录（默认 output/csv）：",
                       default=os.path.join("output", "csv"))
    paths = splitter.export_split_csv(groups, out_dir, delimiter, encoding, transform)
    for path in paths:
        print(f"已导出：{path}")
    state.add_history("拆分导出CSV", f"字段 {col}，共 {len(paths)} 个文件，目录 {out_dir}")


def section_split(state):
    handlers = {
        "1": action_split_excel,
        "2": action_split_csv,
    }
    while True:
        choice = menu_choice("数据拆分与导出", [
            ("1", "按字段拆分并导出为独立 Excel 文件"),
            ("2", "按字段拆分并批量导出 CSV 文件"),
            ("0", "返回主菜单"),
        ])
        if choice == "0":
            return
        if not require_data(state):
            continue
        handlers[choice](state)


# ---------------------------------------------------------------------------
# Section 6: history
# ---------------------------------------------------------------------------

def show_history_list(state):
    if not state.history:
        print("暂无历史记录。")
        return
    rows = [{
        "序号": e["序号"],
        "时间": e["时间"],
        "操作": e["操作"],
        "摘要": e["摘要"],
        "含结果": "是" if e["结果"] is not None else "否",
    } for e in state.history]
    print(pd.DataFrame(rows).to_string(index=False))


def show_history_detail(state):
    if not state.history:
        print("暂无历史记录。")
        return
    index = ask_int(f"请输入记录序号（1-{len(state.history)}）：", 1, len(state.history))
    entry = state.get_entry(index)
    print(f"序号：{entry['序号']}  时间：{entry['时间']}  操作：{entry['操作']}")
    print(f"摘要：{entry['摘要']}")
    result = entry["结果"]
    if result is None:
        print("该记录没有结果数据。")
    elif isinstance(result, pd.DataFrame):
        print(f"结果共 {len(result)} 行、{len(result.columns)} 列，前 20 行：")
        print(result.head(20).to_string())
    else:
        print(json.dumps(to_jsonable(result), ensure_ascii=False, indent=2))


def save_history_result(state):
    if not state.history:
        print("暂无历史记录。")
        return
    index = ask_int(f"请输入要保存的记录序号（1-{len(state.history)}）：", 1, len(state.history))
    try:
        path = state.save_result(index)
    except ValueError as exc:
        print(f"操作失败：{exc}")
        return
    print(f"结果已保存到：{os.path.abspath(path)}")


def load_history_result(state):
    raw = ask_text("请输入结果文件路径（.csv/.xlsx/.json）：")
    path = raw.strip().strip('"').strip("'")
    try:
        result = load_result_file(path)
    except Exception as exc:
        print(f"加载失败：{exc}")
        return
    state.add_history("加载历史结果", f"来源：{os.path.abspath(path)}", result)
    print("结果已加载并加入历史记录。")
    if isinstance(result, pd.DataFrame):
        print(result.head(10).to_string())
    else:
        print(json.dumps(to_jsonable(result), ensure_ascii=False, indent=2))


def section_history(state):
    while True:
        choice = menu_choice("操作历史", [
            ("1", "查看历史记录列表"),
            ("2", "查看某条记录详情"),
            ("3", "保存某条历史结果到文件"),
            ("4", "加载结果文件到历史记录"),
            ("0", "返回主菜单"),
        ])
        if choice == "0":
            return
        if choice == "1":
            show_history_list(state)
        elif choice == "2":
            show_history_detail(state)
        elif choice == "3":
            save_history_result(state)
        elif choice == "4":
            load_history_result(state)


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

SECTIONS = {
    "1": section_import,
    "2": section_format,
    "3": section_clean,
    "4": section_stats,
    "5": section_split,
    "6": section_history,
}


def main():
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具")
    pending = None
    while True:
        try:
            if pending is None:
                pending = menu_choice("主菜单", MAIN_MENU)
            if pending == "0" or pending == "quit":
                break
            if pending == "menu":
                pending = None
                continue
            SECTIONS[pending](state)
            pending = None
        except JumpRequest as jump:
            if jump.target == "quit":
                break
            pending = jump.target
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            break
        except Exception as exc:
            print(f"操作失败：{exc}")
            pending = None
    print("再见！")


if __name__ == "__main__":
    main()
