"""Interactive command-line interface."""

from __future__ import annotations

import json
import math
import os
import re
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from . import analysis, data_processor as dp, excel_io
from .analysis import TYPE_LABELS, infer_column_type
from .history import HistoryManager, to_jsonable

Action = Callable[["AppState"], None]

# ---------------------------------------------------------------------------
# Choice tables: key -> (label, value)
# ---------------------------------------------------------------------------
NUMERIC_MODE_TABLE = {
    "1": ("保留指定小数位（decimal）", "decimal"),
    "2": ("百分比格式（如 0.1234 → 12.34%）", "percent"),
    "3": ("科学计数法（scientific）", "scientific"),
}
STRING_MODE_TABLE = {
    "1": ("转大写", "upper"),
    "2": ("转小写", "lower"),
    "3": ("首字母大写", "title"),
    "4": ("去除首尾空格", "strip"),
    "5": ("去除所有空格", "remove_spaces"),
    "6": ("过滤特殊字符", "filter_special"),
}
DATE_FORMAT_TABLE = {
    "1": ("ISO 8601（YYYY-MM-DD）", "%Y-%m-%d"),
    "2": ("YYYY/MM/DD", "%Y/%m/%d"),
    "3": ("YYYY年MM月DD日", "%Y年%m月%d日"),
    "4": ("自定义格式（如 %d/%m/%Y）", None),
}
DELIMITER_TABLE = {
    "1": ("自动识别", None),
    "2": ("逗号 ,", ","),
    "3": ("分号 ;", ";"),
    "4": ("空格", " "),
    "5": ("Tab 制表符", "\t"),
}
QUOTE_TABLE = {
    "1": ("无文本标记", "none"),
    "2": ("单引号 '", "single"),
    "3": ("双引号 \"", "double"),
}
C2R_MODE_TABLE = {
    "1": ("逐行转换为一个字符串（行内连接）", "join"),
    "2": ("每个值拆分为独立的行", "explode"),
}
CSV_DELIMITER_TABLE = {
    "1": ("逗号 ,", ","),
    "2": ("分号 ;", ";"),
    "3": ("Tab 制表符", "\t"),
    "4": ("空格", " "),
}
ENCODING_TABLE = {
    "1": ("UTF-8 带BOM（utf-8-sig）", "utf-8-sig"),
    "2": ("UTF-8", "utf-8"),
    "3": ("GBK", "gbk"),
}
MISSING_HOW_TABLE = {
    "1": ("任一检查字段缺失即删除该行", "any"),
    "2": ("全部检查字段缺失才删除该行", "all"),
}
FILL_TABLE = {
    "1": ("均值", "mean"),
    "2": ("中位数", "median"),
    "3": ("众数", "mode"),
    "4": ("自定义值", "custom"),
}
OUTLIER_METHOD_TABLE = {
    "1": ("IQR（四分位距）方法", "iqr"),
    "2": ("Z-score 方法", "zscore"),
}
OUTLIER_ACTION_TABLE = {
    "1": ("仅标记异常值", "mark"),
    "2": ("用中位数替换异常值", "replace"),
}
CORR_METHOD_TABLE = {
    "1": ("Pearson 相关系数", "pearson"),
    "2": ("Spearman 秩相关系数", "spearman"),
}
BINNING_TABLE = {
    "1": ("等宽分箱", "width"),
    "2": ("等频分箱", "frequency"),
}
RULE_TYPE_TABLE = {
    "1": ("数值格式规则", "numeric"),
    "2": ("日期格式规则", "date"),
    "3": ("字符串处理规则", "string"),
}


class Navigate(Exception):
    """Raised when the user types '/<target>' to jump to another function."""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


class AppState:
    """Shared application state."""

    def __init__(self) -> None:
        self.datasets: Dict[str, pd.DataFrame] = {}
        self.current_name: Optional[str] = None
        self.file_path: Optional[str] = None
        self.format_rules: List[Dict[str, Any]] = []
        self.history = HistoryManager()

    @property
    def has_data(self) -> bool:
        return self.current_name is not None and self.current_name in self.datasets

    def current_df(self) -> pd.DataFrame:
        return self.datasets[self.current_name]

    def set_current_df(self, df: pd.DataFrame) -> None:
        self.datasets[self.current_name] = df


# ---------------------------------------------------------------------------
# Input helpers (all user input is validated here)
# ---------------------------------------------------------------------------

def read_input(message: str) -> str:
    """Read one line. Input starting with '/' triggers navigation to another function."""
    raw = input(message).strip()
    if raw.startswith("/"):
        raise Navigate(raw[1:].strip().lower())
    return raw


def ask_text(message: str, default: Optional[str] = None, allow_empty: bool = False) -> str:
    while True:
        raw = read_input(message)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_int(
    message: str,
    default: Optional[int] = None,
    minimum: Optional[int] = None,
    maximum: Optional[int] = None,
) -> int:
    while True:
        raw = read_input(message)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("请输入有效的整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入值不能小于 {minimum}，请重新输入。")
            continue
        if maximum is not None and value > maximum:
            print(f"输入值不能大于 {maximum}，请重新输入。")
            continue
        return value


def ask_float(
    message: str,
    default: Optional[float] = None,
    minimum: Optional[float] = None,
    exclusive: bool = False,
) -> float:
    while True:
        raw = read_input(message)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("请输入有效的数字。")
            continue
        if not math.isfinite(value):
            print("请输入有限的数字。")
            continue
        if minimum is not None:
            if value < minimum or (exclusive and value == minimum):
                op = "大于" if exclusive else "不小于"
                print(f"输入值必须{op} {minimum}，请重新输入。")
                continue
        return value


def ask_yes_no(message: str, default: Optional[bool] = None) -> bool:
    while True:
        raw = read_input(message).lower()
        if raw == "" and default is not None:
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_option(title: str, options: Sequence[Tuple[str, str]]) -> str:
    print(title)
    for key, label in options:
        print(f"  {key}. {label}")
    keys = [key for key, _ in options]
    while True:
        raw = read_input("请选择编号: ")
        if raw in keys:
            return raw
        print(f"无效选项，请输入以下编号之一: {', '.join(keys)}")


def pick(title: str, table: Dict[str, Tuple[str, Any]]) -> Any:
    """Show a choice table and return the value of the selected entry."""
    key = ask_option(title, [(k, label) for k, (label, _) in table.items()])
    return table[key][1]


def ask_excel_path(message: str) -> str:
    while True:
        raw = read_input(message)
        if not raw:
            print("路径不能为空，请重新输入。")
            continue
        try:
            return excel_io.validate_excel_path(raw)
        except (FileNotFoundError, ValueError) as exc:
            print(f"{exc}，请重新输入。")


def ask_mapping_path(message: str) -> str:
    while True:
        raw = read_input(message).strip().strip('"').strip("'")
        if not raw:
            print("路径不能为空，请重新输入。")
            continue
        if not os.path.isfile(raw):
            print("文件不存在，请重新输入。")
            continue
        return raw


def resolve_column(df: pd.DataFrame, token: str) -> Any:
    """Resolve a column by name or 1-based index. Returns None if not found."""
    names = [str(c) for c in df.columns]
    token = token.strip()
    if token in names:
        return df.columns[names.index(token)]
    if token.isdigit():
        index = int(token)
        if 1 <= index <= len(names):
            return df.columns[index - 1]
    return None


def print_columns(df: pd.DataFrame) -> None:
    print("可选字段：")
    for i, col in enumerate(df.columns, 1):
        kind = TYPE_LABELS[infer_column_type(df[col])]
        print(f"  {i}. {col}（{kind}）")


def ask_column(
    df: pd.DataFrame,
    message: str,
    predicate: Optional[Callable[[pd.Series], bool]] = None,
    allow_empty: bool = False,
) -> Optional[Any]:
    print_columns(df)
    while True:
        raw = read_input(message).strip()
        if raw == "" and allow_empty:
            return None
        if raw == "":
            print("输入不能为空，请重新输入。")
            continue
        col = resolve_column(df, raw)
        if col is None:
            print("字段不存在，请输入字段编号或名称。")
            continue
        if predicate is not None and not predicate(df[col]):
            print("该字段类型不符合要求，请重新选择。")
            continue
        return col


def ask_columns(
    df: pd.DataFrame,
    message: str,
    predicate: Optional[Callable[[pd.Series], bool]] = None,
    allow_empty: bool = False,
    exclude: Sequence[Any] = (),
) -> List[Any]:
    print_columns(df)
    while True:
        raw = read_input(message).strip()
        if raw == "":
            if allow_empty:
                return []
            print("输入不能为空，请重新输入。")
            continue
        tokens = [t for t in re.split(r"[,，]", raw) if t.strip()]
        selected: List[Any] = []
        error: Optional[str] = None
        for token in tokens:
            col = resolve_column(df, token)
            if col is None:
                error = f"字段不存在: {token.strip()}"
                break
            if col in exclude:
                error = f"字段 {col} 不能作为此项的选择"
                break
            if predicate is not None and not predicate(df[col]):
                error = f"字段 {col} 的类型不符合要求"
                break
            if col not in selected:
                selected.append(col)
        if error:
            print(f"{error}，请重新输入。")
            continue
        if not selected:
            print("未选择有效字段，请重新输入。")
            continue
        return selected


def parse_sheet_selection(raw: str, names: Sequence[str]) -> Optional[List[str]]:
    selected: List[str] = []
    for token in re.split(r"[,，\s]+", raw.strip()):
        if not token:
            continue
        if token in names:
            name = token
        elif token.isdigit() and 1 <= int(token) <= len(names):
            name = names[int(token) - 1]
        else:
            return None
        if name not in selected:
            selected.append(name)
    return selected or None


def show_frame(df: pd.DataFrame, max_rows: Optional[int] = None) -> None:
    view = df if max_rows is None else df.head(max_rows)
    print(view.to_string(index=False))
    if max_rows is not None and len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")


def _fmt_value(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def print_dict(data: Dict[str, Any], indent: int = 2) -> None:
    pad = " " * indent
    for key, value in data.items():
        if isinstance(value, dict):
            print(f"{pad}{key}:")
            print_dict(value, indent + 2)
        else:
            print(f"{pad}{key}: {_fmt_value(value)}")


def print_menu(title: str, items: Sequence[Tuple[str, str]]) -> None:
    print(f"\n===== {title} =====")
    for key, label in items:
        print(f"  {key}. {label}")
    print("  0. 返回主菜单")
    print("  提示：输入 /编号 可直接切换功能（如 /1），输入 /q 退出程序")


def require_data(state: AppState) -> bool:
    if not state.has_data:
        print("尚未导入数据，请先在【数据导入】中导入工作表。")
        return False
    return True


def apply_result(state: AppState, new_df: pd.DataFrame, operation: str, summary: str) -> None:
    print("\n结果预览（前5行）：")
    print(new_df.head(5).to_string())
    print(f"结果形状：{new_df.shape[0]} 行 × {new_df.shape[1]} 列")
    if ask_yes_no("是否将结果应用到当前数据集？(y/n，默认 y): ", default=True):
        state.set_current_df(new_df)
        state.history.add(operation, summary, new_df.copy())
        print("已应用到当前数据集。")
    else:
        print("已放弃本次结果。")


def _is_numeric(series: pd.Series) -> bool:
    return infer_column_type(series) == "numerical"


def _is_categorical(series: pd.Series) -> bool:
    return infer_column_type(series) == "categorical"


def run_action(state: AppState, action: Action) -> None:
    """Run an action, reporting errors in Chinese without exiting the program."""
    try:
        action(state)
    except (Navigate, EOFError, KeyboardInterrupt):
        raise
    except Exception as exc:  # noqa: BLE001 - keep the interactive loop alive
        print(f"操作失败：{exc}")


def run_submenu(state: AppState, title: str, actions: Sequence[Tuple[str, str, Action]]) -> None:
    while True:
        print_menu(title, [(key, label) for key, label, _ in actions])
        choice = read_input("请输入功能编号: ")
        if choice == "0":
            return
        matched = [fn for key, _, fn in actions if key == choice]
        if not matched:
            print("无效的功能编号，请重新输入。")
            continue
        run_action(state, matched[0])


# ---------------------------------------------------------------------------
# 2.1 Data import and metadata
# ---------------------------------------------------------------------------

def import_workbook(state: AppState) -> None:
    path = ask_excel_path("请输入 Excel 文件路径（.xlsx/.xls）: ")
    names = excel_io.list_sheets(path)
    if not names:
        print("该文件中没有工作表。")
        return
    print(f"共发现 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")

    while True:
        raw = read_input("请输入要导入的工作表编号或名称（逗号分隔，all 表示全部）: ")
        if raw.lower() == "all":
            selected = list(names)
            break
        selected_names = parse_sheet_selection(raw, names)
        if selected_names:
            selected = selected_names
            break
        print("工作表编号或名称无效，请重新输入。")

    datasets = excel_io.load_sheets(path, selected)
    state.datasets = datasets
    state.current_name = selected[0]
    state.file_path = path
    print(f"已导入 {len(datasets)} 个工作表：")
    for name, df in datasets.items():
        print(f"  {name}: {df.shape[0]} 行 × {df.shape[1]} 列")
    state.history.add("数据导入", f"文件 {os.path.basename(path)}，工作表 {', '.join(selected)}")


def show_metadata(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    print(f"当前工作表：{state.current_name}，{df.shape[0]} 行 × {df.shape[1]} 列")
    show_frame(excel_io.build_metadata(df))


def preview_action(state: AppState) -> None:
    if not require_data(state):
        return
    rows = ask_int("请输入预览行数（默认 10）: ", default=10, minimum=1)
    show_frame(excel_io.preview_data(state.current_df(), rows))


def switch_sheet(state: AppState) -> None:
    if not state.datasets:
        print("尚未导入数据。")
        return
    names = list(state.datasets.keys())
    for i, name in enumerate(names, 1):
        mark = "  <- 当前" if name == state.current_name else ""
        print(f"  {i}. {name}{mark}")
    index = ask_int("请输入要切换的工作表编号: ", minimum=1, maximum=len(names))
    state.current_name = names[index - 1]
    print(f"已切换到工作表：{state.current_name}")


def menu_import(state: AppState) -> None:
    run_submenu(
        state,
        "数据导入",
        [
            ("1", "选择 Excel 文件并导入工作表", import_workbook),
            ("2", "查看当前数据元信息", show_metadata),
            ("3", "数据预览", preview_action),
            ("4", "切换当前工作表", switch_sheet),
        ],
    )


# ---------------------------------------------------------------------------
# 2.2 Data format operations
# ---------------------------------------------------------------------------

def action_row_to_column(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    keys = ask_columns(df, "请选择聚合关键字段（分组键，多个用逗号分隔）: ")
    values = ask_columns(df, "请选择需要合并的值字段（多个用逗号分隔）: ", exclude=keys)
    connector = ask_text("中间连接符（默认 ,，直接回车使用默认）: ", default=",")
    prefix = ask_text("前缀文本（可留空）: ", default="")
    suffix = ask_text("后缀文本（可留空）: ", default="")
    result = dp.row_to_column(df, keys, values, connector, prefix, suffix)
    summary = f"按 {keys} 聚合 {values}，连接符 '{connector}'"
    apply_result(state, result, "行转列", summary)


def action_column_to_row(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    column = ask_column(df, "请选择需要转换的字段: ")
    delimiter = pick("请选择分隔符：", DELIMITER_TABLE)
    quote = pick("请选择文本标记方式：", QUOTE_TABLE)
    mode = pick("请选择转换模式：", C2R_MODE_TABLE)
    connector = ","
    if mode == "join":
        connector = ask_text("中间连接符（默认 ,）: ", default=",")
    prefix = ask_text("前缀文本（可留空）: ", default="")
    suffix = ask_text("后缀文本（可留空）: ", default="")
    result = dp.column_to_row(df, column, delimiter, quote, prefix, suffix, connector, mode)
    summary = f"字段 {column} 列转行，模式 {mode}，标记 {quote}，结果列 {column}_converted"
    apply_result(state, result, "列转行", summary)


def action_enum_replace(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    column = ask_column(df, "请选择需要替换枚举值的字段: ")
    while True:
        path = ask_mapping_path("请输入映射表路径（csv/xlsx，第一列原值、第二列新值，首行为表头）: ")
        try:
            mapping = excel_io.load_mapping_file(path)
            break
        except Exception as exc:  # noqa: BLE001
            print(f"映射表读取失败：{exc}，请重新输入。")
    result = dp.replace_enum(df, column, mapping)
    changed = int((result[column].astype(str) != df[column].astype(str)).sum())
    apply_result(state, result, "枚举值替换", f"字段 {column} 替换 {changed} 个值")


def _ask_numeric_columns(df: pd.DataFrame) -> List[Any]:
    return ask_columns(df, "请选择数值字段（多个用逗号分隔）: ", predicate=_is_numeric)


def _ask_numeric_mode() -> str:
    return pick("请选择数值格式化方式：", NUMERIC_MODE_TABLE)


def _ask_date_format() -> str:
    fmt = pick("请选择日期格式：", DATE_FORMAT_TABLE)
    if fmt is None:
        while True:
            fmt = ask_text("请输入自定义日期格式（strftime 格式）: ")
            try:
                datetime(2000, 1, 2, 3, 4, 5).strftime(fmt)
                break
            except ValueError:
                print("日期格式无效，请重新输入。")
    return fmt


def _ask_string_mode() -> str:
    return pick("请选择字符串处理方式：", STRING_MODE_TABLE)


def action_numeric_format(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    columns = _ask_numeric_columns(df)
    decimals = ask_int("请输入小数位数（默认 2）: ", default=2, minimum=0, maximum=15)
    mode = _ask_numeric_mode()
    result = dp.format_numeric(df, columns, decimals, mode)
    apply_result(state, result, "数值格式化", f"字段 {columns}，{mode}，小数位 {decimals}")


def action_date_format(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    column = ask_column(df, "请选择日期字段: ")
    fmt = _ask_date_format()
    result = dp.convert_dates(df, column, fmt)
    before = int(df[column].notna().sum())
    after = int(result[column].notna().sum())
    if before > after:
        print(f"提示：有 {before - after} 个值无法识别为日期，已置为空。")
    apply_result(state, result, "日期标准化", f"字段 {column}，格式 {fmt}")


def action_string_process(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    column = ask_column(df, "请选择需要处理的字符串字段: ")
    mode = _ask_string_mode()
    result = dp.process_strings(df, column, mode)
    apply_result(state, result, "字符串处理", f"字段 {column}，模式 {mode}")


def action_add_export_rule(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    rule_type = pick("请选择规则类型：", RULE_TYPE_TABLE)
    if rule_type == "numeric":
        columns = _ask_numeric_columns(df)
        decimals = ask_int("请输入小数位数（默认 2）: ", default=2, minimum=0, maximum=15)
        mode = _ask_numeric_mode()
        rule: Dict[str, Any] = {"type": "numeric", "columns": columns, "decimals": decimals, "mode": mode}
    elif rule_type == "date":
        column = ask_column(df, "请选择日期字段: ")
        rule = {"type": "date", "column": column, "fmt": _ask_date_format()}
    else:
        column = ask_column(df, "请选择字符串字段: ")
        rule = {"type": "string", "column": column, "mode": _ask_string_mode()}
    state.format_rules.append(rule)
    print(f"已添加导出格式规则，当前共 {len(state.format_rules)} 条。")


def action_view_export_rules(state: AppState) -> None:
    if not state.format_rules:
        print("当前没有导出格式规则。")
        return
    for i, rule in enumerate(state.format_rules, 1):
        print(f"  {i}. {rule}")
    if ask_yes_no("是否清空所有导出格式规则？(y/n，默认 n): ", default=False):
        state.format_rules.clear()
        print("已清空导出格式规则。")


def menu_format(state: AppState) -> None:
    run_submenu(
        state,
        "数据格式操作",
        [
            ("1", "行转列（分组聚合）", action_row_to_column),
            ("2", "列转行（分隔拆分与文本标记）", action_column_to_row),
            ("3", "枚举值替换（映射表）", action_enum_replace),
            ("4", "数值格式化", action_numeric_format),
            ("5", "日期标准化", action_date_format),
            ("6", "字符串处理", action_string_process),
            ("7", "添加导出格式规则", action_add_export_rule),
            ("8", "查看/清空导出格式规则", action_view_export_rules),
        ],
    )


# ---------------------------------------------------------------------------
# 2.3 Data content cleaning
# ---------------------------------------------------------------------------

def action_missing_stats(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    field_stats, record_stats = dp.missing_statistics(df)
    print("字段维度缺失统计：")
    show_frame(field_stats)
    print("\n记录维度缺失统计：")
    show_frame(record_stats)
    state.history.add("缺失值统计", f"共 {len(df)} 条记录", field_stats)


def action_delete_missing(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    how = pick("请选择删除方式：", MISSING_HOW_TABLE)
    columns = ask_columns(df, "请选择检查字段（留空表示全部字段）: ", allow_empty=True)
    result = dp.delete_missing(df, how, columns or None)
    removed = len(df) - len(result)
    scope = "、".join(str(c) for c in columns) if columns else "全部字段"
    apply_result(state, result, "删除缺失值", f"范围 {scope}，方式 {how}，删除 {removed} 行")


def action_fill_missing(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    column = ask_column(df, "请选择需要填充的字段: ")
    print(f"该字段缺失数量：{int(df[column].isna().sum())}")
    method = pick("请选择填充方式：", FILL_TABLE)
    if method == "custom":
        value = ask_text("请输入自定义填充值: ")
        method = f"custom:{value}"
    result = dp.handle_missing_values_fill(df, column, method)
    apply_result(state, result, "缺失值填充", f"字段 {column}，方式 {method}")


def action_iqr_detect(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    column = ask_column(df, "请选择需要检测异常值的数值字段: ", predicate=_is_numeric)
    q1, q3, lower, upper = analysis.iqr_bounds(df[column])
    print(f"Q1={q1:.4f}  Q3={q3:.4f}  下界={lower:.4f}  上界={upper:.4f}")
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"检测到异常值 {len(outliers)} 条，占比 {len(outliers) / len(df) * 100:.2f}%" if len(df) else "数据为空")
    if not outliers.empty:
        show_frame(outliers, 20)
    state.history.add(
        "IQR异常值检测",
        f"字段 {column}，异常值 {len(outliers)} 条，范围 [{lower:.4f}, {upper:.4f}]",
        outliers.copy(),
    )


def action_zscore(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    column = ask_column(df, "请选择数值字段: ", predicate=_is_numeric)
    threshold = ask_float("请输入 Z-score 阈值（默认 3.0）: ", default=3.0, minimum=0.0, exclusive=True)
    result = dp.zscore_normalize(df, column, threshold)
    count = int(result[f"{column}_zscore_outlier"].sum())
    print(f"|Z| > {threshold} 的异常记录共 {count} 条（已新增 {column}_zscore 与 {column}_zscore_outlier 列）")
    apply_result(state, result, "Z-score标准化", f"字段 {column}，阈值 {threshold}，异常 {count} 条")


def action_outlier_handle(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    column = ask_column(df, "请选择数值字段: ", predicate=_is_numeric)
    method = pick("请选择异常值检测方法：", OUTLIER_METHOD_TABLE)
    threshold = 3.0
    if method == "zscore":
        threshold = ask_float("请输入 Z-score 阈值（默认 3.0）: ", default=3.0, minimum=0.0, exclusive=True)
    action = pick("请选择异常值处理方式：", OUTLIER_ACTION_TABLE)
    result = dp.handle_outliers(df, column, method, action, threshold)
    apply_result(state, result, "异常值处理", f"字段 {column}，方法 {method}，处理 {action}")


def menu_clean(state: AppState) -> None:
    run_submenu(
        state,
        "数据内容清洗",
        [
            ("1", "缺失值统计", action_missing_stats),
            ("2", "删除缺失值", action_delete_missing),
            ("3", "缺失值填充", action_fill_missing),
            ("4", "IQR 异常值检测", action_iqr_detect),
            ("5", "Z-score 标准化与异常标记", action_zscore),
            ("6", "异常值处理（标记/替换）", action_outlier_handle),
        ],
    )


# ---------------------------------------------------------------------------
# 2.4 Statistical analysis
# ---------------------------------------------------------------------------

def action_descriptive(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    columns = ask_columns(df, "请选择字段（留空表示全部字段）: ", allow_empty=True) or list(df.columns)
    collected: Dict[str, Any] = {}
    for col in columns:
        print(f"\n--- 字段：{col}（{TYPE_LABELS[infer_column_type(df[col])]}）---")
        try:
            stats = analysis.get_descriptive_stats(df, col)
        except ValueError as exc:
            print(f"跳过：{exc}")
            continue
        collected[str(col)] = stats
        if "counts" in stats:
            counts = stats["counts"]
            table = pd.DataFrame(
                {
                    "取值": [str(k) for k in counts.keys()],
                    "频数": list(counts.values()),
                    "频率": [stats["frequencies"][k] for k in counts.keys()],
                }
            )
            show_frame(table, 20)
            print(f"  众数: {stats['mode']}")
            print(f"  唯一值数量: {stats['unique_count']}")
        else:
            print_dict(stats)
    if collected:
        state.history.add("描述性统计", f"字段 {list(collected.keys())}", collected)


def action_distribution(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    column = ask_column(df, "请选择数值字段: ", predicate=_is_numeric)
    bins = ask_int("请输入分箱数（默认 10）: ", default=10, minimum=1)
    method = pick("请选择分箱方式：", BINNING_TABLE)
    table = analysis.frequency_distribution(df, column, bins, method)
    show_frame(table)
    state.history.add("频数分布", f"字段 {column}，{method}，{bins} 箱", table)


def action_correlation(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    columns = ask_columns(
        df, "请选择数值字段（留空表示全部数值字段）: ", predicate=_is_numeric, allow_empty=True
    )
    method = pick("请选择相关系数方法：", CORR_METHOD_TABLE)
    corr = analysis.correlation_matrix(df, columns or None, method)
    view = corr.round(4).reset_index().rename(columns={"index": "字段"})
    show_frame(view)
    state.history.add("相关系数矩阵", f"方法 {method}", view)


def menu_analysis(state: AppState) -> None:
    run_submenu(
        state,
        "统计分析",
        [
            ("1", "描述性统计", action_descriptive),
            ("2", "数值字段频数分布（分箱）", action_distribution),
            ("3", "字段相关系数矩阵", action_correlation),
        ],
    )


# ---------------------------------------------------------------------------
# 2.5 Data splitting and export
# ---------------------------------------------------------------------------

def _apply_rules_if_wanted(state: AppState, df: pd.DataFrame) -> pd.DataFrame:
    if state.format_rules and ask_yes_no("是否应用已配置的导出格式规则？(y/n，默认 y): ", default=True):
        return dp.apply_format_rules(df, state.format_rules)
    return df


def _ensure_suffix(path: str, suffix: str) -> str:
    if os.path.splitext(path)[1].lower() != suffix:
        path = path + suffix
    return path


def action_split_excel(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    column = ask_column(df, "请选择用于拆分的分类字段: ")
    groups = excel_io.split_by_column(df, column)
    if not groups:
        print("该字段没有有效取值，无法拆分。")
        return
    missing = int(df[column].isna().sum())
    print(f"按字段 {column} 拆分为 {len(groups)} 个分组（缺失值 {missing} 条已排除）：")
    for name, group in groups.items():
        print(f"  {name}: {len(group)} 行")
    groups = {k: _apply_rules_if_wanted(state, v) for k, v in groups.items()}
    path = ask_text("请输入导出 Excel 路径（默认 split_output.xlsx）: ", default="split_output.xlsx")
    path = _ensure_suffix(path, ".xlsx")
    mapping = excel_io.export_excel(groups, path)
    print(f"已导出到：{os.path.abspath(path)}")
    for original, sheet in mapping.items():
        note = "" if original == sheet else "（工作表名已调整为合法名称）"
        print(f"  {original} -> {sheet} {note}")
    state.history.add("拆分导出Excel", f"字段 {column}，{len(groups)} 个工作表，文件 {path}")


def action_batch_csv(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.current_df()
    mode = ask_option(
        "请选择导出范围：",
        [("1", "导出当前数据为单个 CSV 文件"), ("2", "按分类字段拆分后批量导出为多个 CSV 文件")],
    )
    delimiter = pick("请选择分隔符：", CSV_DELIMITER_TABLE)
    encoding = pick("请选择编码：", ENCODING_TABLE)
    if mode == "1":
        path = ask_text("请输入导出 CSV 路径（默认 export.csv）: ", default="export.csv")
        path = _ensure_suffix(path, ".csv")
        out = _apply_rules_if_wanted(state, df)
        excel_io.export_csv(out, path, delimiter, encoding)
        print(f"已导出到：{os.path.abspath(path)}")
        state.history.add("导出CSV", f"文件 {path}，分隔符 {repr(delimiter)}，编码 {encoding}")
    else:
        column = ask_column(df, "请选择用于拆分的字段: ")
        groups = excel_io.split_by_column(df, column)
        if not groups:
            print("该字段没有有效取值，无法拆分。")
            return
        groups = {k: _apply_rules_if_wanted(state, v) for k, v in groups.items()}
        directory = ask_text("请输入导出目录（默认 csv_output）: ", default="csv_output")
        paths = excel_io.export_csv_batch(groups, directory, delimiter, encoding)
        print(f"已批量导出 {len(paths)} 个 CSV 文件到：{os.path.abspath(directory)}")
        for p in paths:
            print(f"  {os.path.basename(p)}")
        state.history.add("批量导出CSV", f"字段 {column}，{len(paths)} 个文件，目录 {directory}")


def action_export_current_excel(state: AppState) -> None:
    if not require_data(state):
        return
    df = _apply_rules_if_wanted(state, state.current_df())
    path = ask_text("请输入导出 Excel 路径（默认 export.xlsx）: ", default="export.xlsx")
    path = _ensure_suffix(path, ".xlsx")
    mapping = excel_io.export_excel({state.current_name: df}, path)
    print(f"已导出到：{os.path.abspath(path)}（工作表：{list(mapping.values())[0]}）")
    state.history.add("导出Excel", f"工作表 {state.current_name}，文件 {path}")


def menu_export(state: AppState) -> None:
    run_submenu(
        state,
        "数据拆分与导出",
        [
            ("1", "按分类字段拆分并导出为多工作表 Excel", action_split_excel),
            ("2", "导出 CSV（单文件或按字段批量导出）", action_batch_csv),
            ("3", "导出当前数据为 Excel", action_export_current_excel),
        ],
    )


# ---------------------------------------------------------------------------
# 2.6 History
# ---------------------------------------------------------------------------

def action_history_list(state: AppState) -> None:
    records = state.history.records()
    if not records:
        print("暂无历史记录。")
        return
    print(f"{'编号':<6}{'时间':<22}{'操作':<16}{'结果':<6}摘要")
    for rec in records:
        has_data = "是" if rec.data is not None else "否"
        print(f"{rec.record_id:<6}{rec.timestamp:<22}{rec.operation:<16}{has_data:<6}{rec.summary}")


def action_history_view(state: AppState) -> None:
    if len(state.history) == 0:
        print("暂无历史记录。")
        return
    record_id = ask_int("请输入历史记录编号: ", minimum=1)
    rec = state.history.get(record_id)
    if rec is None:
        print("未找到该编号的历史记录。")
        return
    print(f"编号：{rec.record_id}  时间：{rec.timestamp}  操作：{rec.operation}")
    print(f"摘要：{rec.summary}")
    if rec.data is None:
        print("该记录没有保存结果数据。")
    elif isinstance(rec.data, pd.DataFrame):
        show_frame(rec.data, 50)
    elif isinstance(rec.data, dict):
        print(json.dumps(to_jsonable(rec.data), ensure_ascii=False, indent=2))
    else:
        print(str(rec.data))


def action_history_save(state: AppState) -> None:
    if len(state.history) == 0:
        print("暂无历史记录可保存。")
        return
    directory = ask_text("请输入保存目录（默认 history_records）: ", default="history_records")
    count = state.history.save(directory)
    print(f"已保存 {count} 条历史记录到：{os.path.abspath(directory)}")


def action_history_load(state: AppState) -> None:
    directory = ask_text("请输入历史记录目录: ")
    count = state.history.load(directory)
    print(f"已加载 {count} 条历史记录。")


def action_history_clear(state: AppState) -> None:
    if len(state.history) == 0:
        print("暂无历史记录。")
        return
    if ask_yes_no("确认清空所有历史记录？(y/n，默认 n): ", default=False):
        state.history.clear()
        print("历史记录已清空。")


def menu_history(state: AppState) -> None:
    run_submenu(
        state,
        "操作历史",
        [
            ("1", "查看历史记录列表", action_history_list),
            ("2", "查看某条记录的结果", action_history_view),
            ("3", "保存历史结果到目录", action_history_save),
            ("4", "从目录加载历史记录", action_history_load),
            ("5", "清空历史记录", action_history_clear),
        ],
    )


# ---------------------------------------------------------------------------
# Main menu and application loop
# ---------------------------------------------------------------------------

MAIN_MENU: List[Tuple[str, str, Action]] = [
    ("1", "数据导入", menu_import),
    ("2", "数据格式操作", menu_format),
    ("3", "数据内容清洗", menu_clean),
    ("4", "统计分析", menu_analysis),
    ("5", "数据拆分与导出", menu_export),
    ("6", "操作历史", menu_history),
]


def _print_main_menu() -> None:
    print("\n===== 主菜单 =====")
    for key, label, _ in MAIN_MENU:
        print(f"  {key}. {label}")
    print("  0. 退出程序")


def run_app() -> None:
    """Run the interactive application until the user exits."""
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具")
    print("提示：在任意菜单输入 /编号 可直接切换功能，/main 返回主菜单，/q 退出程序。")

    pending: Optional[str] = None
    handlers = {key: fn for key, _, fn in MAIN_MENU}
    while True:
        if pending is None:
            _print_main_menu()
            try:
                raw = input("请输入功能编号: ").strip()
            except EOFError:
                print("\n程序已退出。")
                break
        else:
            raw = pending
            pending = None

        command = raw[1:].strip().lower() if raw.startswith("/") else raw.strip().lower()
        if command in ("0", "q", "quit", "exit"):
            print("程序已退出。")
            break
        if command in ("main", "m", ""):
            continue
        handler = handlers.get(command)
        if handler is None:
            print("无效的功能编号，请重新输入。")
            continue
        try:
            run_action(state, handler)
        except Navigate as nav:
            pending = nav.target
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            break
