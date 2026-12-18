"""Interactive command-line interface of the data preprocessing and analysis tool."""
from __future__ import annotations

import codecs
import math
import os
import re
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from analysis import (
    DEFAULT_ZSCORE_THRESHOLD,
    correlation_matrix,
    detect_outliers,
    frequency_distribution,
    get_descriptive_stats,
    get_outlier_bounds,
    numeric_values,
    outlier_mask,
)
from data_loader import (
    DataLoadError,
    TYPE_LABELS,
    TYPE_NUMERICAL,
    classify_column,
    get_metadata,
    list_sheet_names,
    preview_data,
    validate_file_path,
)
from data_processor import (
    apply_formatting_rules,
    column_to_row,
    drop_missing_rows,
    handle_missing_values_fill,
    handle_outliers,
    load_mapping_file,
    missing_value_summary,
    row_to_column,
    zscore_transform,
)
from exporter import (
    build_sheet_names,
    export_csv_batch,
    export_excel,
    export_split_excel,
    split_by_field,
)
from state import AppState, DEFAULT_EXPORT_DIR, StateError, load_table_file

OPERATION_ERRORS = (ValueError, KeyError, TypeError, StateError, DataLoadError, OSError, ZeroDivisionError)
FUNCTION_TITLES = {
    "1": "数据导入",
    "2": "数据格式操作",
    "3": "数据内容清洗",
    "4": "统计分析",
    "5": "数据拆分与导出",
}
YES_WORDS = ("y", "yes", "是")
NO_WORDS = ("n", "no", "否")
MAX_DISPLAY_ROWS = 50


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------
def print_title(text: str) -> None:
    line = "=" * 60
    print(f"\n{line}\n{text}\n{line}")


def print_error(message: str) -> None:
    print(f"错误：{message}")


def print_info(message: str) -> None:
    print(f"提示：{message}")


def show_table(df: Optional[pd.DataFrame], max_rows: int = MAX_DISPLAY_ROWS) -> None:
    if df is None or len(df) == 0:
        print("（无数据）")
        return
    with pd.option_context("display.max_columns", None, "display.width", 200,
                           "display.max_colwidth", 40):
        print(df.head(max_rows).to_string(index=False))
    if len(df) > max_rows:
        print(f"...（共 {len(df)} 行，仅显示前 {max_rows} 行）")


def print_columns(df: pd.DataFrame) -> None:
    print("可选字段：")
    for index, column in enumerate(df.columns, 1):
        label = TYPE_LABELS[classify_column(df[column])]
        print(f"  {index}. {column}（{label}）")


# ---------------------------------------------------------------------------
# Input helpers (global navigation commands: !m 主菜单, !h 历史, !q 退出, !1~!5 直接切换功能)
# ---------------------------------------------------------------------------
class Navigate(Exception):
    """Signal to switch to another part of the program."""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


def ask(prompt: str) -> str:
    raw = input(prompt).strip()
    lowered = raw.lower()
    if lowered == "!m":
        raise Navigate("main")
    if lowered == "!h":
        raise Navigate("history")
    if lowered == "!q":
        raise Navigate("quit")
    if raw.startswith("!") and raw[1:] in FUNCTION_TITLES:
        raise Navigate(f"func:{raw[1:]}")
    return raw


def ask_text(prompt: str, default: Optional[str] = None, allow_empty: bool = False) -> str:
    while True:
        raw = ask(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_int(prompt: str, default: Optional[int] = None, minimum: Optional[int] = None,
            maximum: Optional[int] = None) -> int:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
            print(f"输入无效：请输入 {minimum} 到 {maximum} 之间的整数。")
            continue
        return value


def ask_float(prompt: str, default: Optional[float] = None, minimum: Optional[float] = None,
              exclusive_min: bool = False) -> float:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if math.isnan(value) or math.isinf(value):
            print("输入无效：请输入有限的数字。")
            continue
        if minimum is not None:
            if exclusive_min and value <= minimum:
                print(f"输入无效：数值必须大于 {minimum}。")
                continue
            if not exclusive_min and value < minimum:
                print(f"输入无效：数值不能小于 {minimum}。")
                continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    while True:
        raw = ask(prompt).lower()
        if raw == "":
            return default
        if raw in YES_WORDS:
            return True
        if raw in NO_WORDS:
            return False
        print("输入无效，请输入 y 或 n。")


def ask_choice(prompt: str, options: Sequence[Tuple[str, str]], default: Optional[str] = None) -> str:
    for index, (_, label) in enumerate(options, 1):
        print(f"  {index}. {label}")
    values = [value for value, _ in options]
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return values[int(raw) - 1]
        if raw in values:
            return raw
        print("输入无效，请输入列表中的编号。")


def _split_tokens(raw: str) -> List[str]:
    return [token for token in re.split(r"[,，\s]+", raw.strip()) if token]


def _resolve_column(columns: Sequence[Any], token: str) -> Any:
    for column in columns:
        if str(column) == token:
            return column
    if token.isdigit():
        index = int(token)
        if 1 <= index <= len(columns):
            return columns[index - 1]
    return None


def ask_column(df: pd.DataFrame, prompt: str, numeric: bool = False, allow_empty: bool = False) -> Optional[Any]:
    columns = list(df.columns)
    print_columns(df)
    while True:
        raw = ask(prompt)
        if raw == "":
            if allow_empty:
                return None
            print("输入不能为空，请重新选择字段。")
            continue
        column = _resolve_column(columns, raw)
        if column is None:
            print("字段不存在，请输入字段编号或字段名。")
            continue
        if numeric and classify_column(df[column]) != TYPE_NUMERICAL:
            print("该字段不是数值型字段，请重新选择。")
            continue
        return column


def ask_columns(df: pd.DataFrame, prompt: str, numeric: bool = False, allow_empty: bool = False) -> List[Any]:
    columns = list(df.columns)
    print_columns(df)
    while True:
        tokens = _split_tokens(ask(prompt))
        if not tokens:
            if allow_empty:
                return []
            print("输入不能为空，请重新选择字段。")
            continue
        resolved: List[Any] = []
        error = None
        for token in tokens:
            column = _resolve_column(columns, token)
            if column is None:
                error = f"字段不存在：{token}"
                break
            if numeric and classify_column(df[column]) != TYPE_NUMERICAL:
                error = f"字段“{token}”不是数值型字段。"
                break
            if column not in resolved:
                resolved.append(column)
        if error:
            print(error)
            continue
        return resolved


def select_sheets(names: Sequence[str], prompt: str, multi: bool) -> List[str]:
    print("工作表列表：")
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    while True:
        tokens = _split_tokens(ask(prompt))
        if not tokens:
            print("输入不能为空。")
            continue
        if not multi and len(tokens) != 1:
            print("只能选择一个工作表。")
            continue
        selected: List[str] = []
        error = None
        for token in tokens:
            if token in names:
                name = token
            elif token.isdigit() and 1 <= int(token) <= len(names):
                name = names[int(token) - 1]
            else:
                error = f"无效的工作表：{token}"
                break
            if name not in selected:
                selected.append(name)
        if error:
            print(error)
            continue
        return selected


# ---------------------------------------------------------------------------
# Submenu runner
# ---------------------------------------------------------------------------
def run_submenu(title: str, state: AppState,
                options: Sequence[Tuple[str, str, Callable[[AppState], None]]]) -> None:
    table = {key: (label, handler) for key, label, handler in options}
    while True:
        print_title(title)
        for key, label, _ in options:
            print(f"  {key}. {label}")
        print("  0. 返回主菜单")
        choice = ask("请选择操作编号：")
        if choice == "0":
            return
        if choice not in table:
            print_error("无效的操作编号，请重新输入。")
            continue
        try:
            table[choice][1](state)
        except OPERATION_ERRORS as exc:
            print_error(str(exc))


# ---------------------------------------------------------------------------
# 1. Data import
# ---------------------------------------------------------------------------
def import_menu(state: AppState) -> None:
    run_submenu("数据导入", state, [
        ("1", "导入Excel文件（单表/多表/全部工作表）", import_workbook),
        ("2", "查看当前数据元数据", show_metadata),
        ("3", "数据预览", preview_action),
        ("4", "切换活动工作表", switch_sheet),
        ("5", "恢复当前工作表原始数据", restore_original),
    ])


def import_workbook(state: AppState) -> None:
    path = ask_text("请输入Excel文件路径（.xlsx/.xls）：")
    path = validate_file_path(path)
    names = list_sheet_names(path)
    print(f"该文件包含 {len(names)} 个工作表：")
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    mode = ask_choice("请选择导入方式：", [
        ("single", "导入单个工作表"),
        ("multi", "导入多个工作表"),
        ("all", "批量导入全部工作表"),
    ])
    if mode == "single":
        selected = select_sheets(names, "请输入要导入的工作表编号或名称：", multi=False)
    elif mode == "multi":
        selected = select_sheets(names, "请输入要导入的工作表编号或名称（多个用逗号分隔）：", multi=True)
    else:
        selected = list(names)
    state.load_workbook(path, selected)
    print_info(f"已导入 {len(selected)} 个工作表，当前活动工作表：{state.active_sheet}")
    show_metadata(state)


def show_metadata(state: AppState) -> None:
    df = state.require_data()
    print(f"当前工作表：{state.active_sheet}    记录数：{len(df)}    字段数：{df.shape[1]}")
    show_table(get_metadata(df), max_rows=500)


def preview_action(state: AppState) -> None:
    df = state.require_data()
    rows = ask_int("请输入预览行数（默认10，范围1-500）：", default=10, minimum=1, maximum=500)
    show_table(preview_data(df, rows), max_rows=rows)


def switch_sheet(state: AppState) -> None:
    if len(state.sheets) <= 1:
        print_info("当前文件只有一个已导入的工作表。")
        return
    names = list(state.sheets.keys())
    name = select_sheets(names, "请输入要切换到的工作表编号或名称：", multi=False)[0]
    if name == state.active_sheet:
        print_info("该工作表已是当前活动工作表。")
        return
    if ask_yes_no("切换工作表将丢弃当前工作副本中的修改，是否继续？(y/n，默认n)：", default=False):
        state.set_active_sheet(name)
        print_info(f"已切换到工作表：{name}")


def restore_original(state: AppState) -> None:
    state.require_data()
    if ask_yes_no("恢复原始数据将丢弃当前所有修改，是否继续？(y/n，默认n)：", default=False):
        state.set_active_sheet(state.active_sheet)
        print_info("已恢复为原始数据。")


# ---------------------------------------------------------------------------
# 2. Data format operations
# ---------------------------------------------------------------------------
def format_menu(state: AppState) -> None:
    run_submenu("数据格式操作", state, [
        ("1", "行转列（聚合关键字段 + 列字段 + 值字段）", row_to_column_action),
        ("2", "列转行（逐行拆分，自动识别分隔符）", column_to_row_action),
        ("3", "枚举值替换（映射表）", enum_action),
        ("4", "数值格式化（小数位/百分比/科学计数法）", number_action),
        ("5", "日期标准化（ISO 8601/自定义格式）", date_action),
        ("6", "字符串处理（大小写/去空格/特殊字符过滤）", string_action),
        ("7", "查看当前数据预览", preview_action),
    ])


def _apply_rule(state: AppState, rule: Dict[str, Any], label: str) -> None:
    df = state.require_data()
    result = apply_formatting_rules(df, [rule])
    state.set_data(result)
    print_info(f"已应用：{label}")
    show_table(result, 10)
    if ask_yes_no("是否将该规则保存为导出时的格式化规则？(y/n，默认n)：", default=False):
        state.rules.append(rule)
        print_info("已保存为导出格式化规则。")
    state.history.record("数据格式操作", label, None)


def row_to_column_action(state: AppState) -> None:
    df = state.require_data()
    keys = ask_columns(df, "请选择聚合关键字段（多个用逗号分隔）：")
    pivot = ask_column(df, "请选择列字段（其取值将成为新列名）：")
    value = ask_column(df, "请选择值字段：")
    aggfunc = ask_choice("请选择聚合方式：", [
        ("first", "保留首个值"),
        ("sum", "求和（仅数值字段）"),
        ("join", "连接为文本"),
    ])
    connector = ", "
    if aggfunc == "join":
        connector = ask_text("请输入连接符（默认“, ”）：", default=", ")
    prefix = ask_text("请输入新列名前缀（可直接回车留空）：", allow_empty=True)
    suffix = ask_text("请输入新列名后缀（可直接回车留空）：", allow_empty=True)
    result = row_to_column(df, keys, pivot, value, aggfunc, connector, prefix, suffix)
    state.set_data(result)
    print_info(f"行转列完成，结果 {len(result)} 行、{result.shape[1]} 列。")
    show_table(result, 20)
    state.history.record("行转列", f"关键字段={keys}，列字段={pivot}，值字段={value}，方式={aggfunc}", result)


def column_to_row_action(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择需要拆分的字段：")
    delimiter_choice = ask_choice("请选择分隔符：", [
        ("auto", "自动识别"),
        (",", "逗号 ,"),
        (";", "分号 ;"),
        (" ", "空格"),
        ("\t", "制表符"),
    ])
    delimiter = None if delimiter_choice == "auto" else delimiter_choice
    quote_mode = ask_choice("请选择文本标记方式：", [
        ("none", "不标记"),
        ("single", "单引号"),
        ("double", "双引号"),
    ])
    prefix = ask_text("请输入前缀文本（可直接回车留空）：", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可直接回车留空）：", allow_empty=True)
    merge = ask_yes_no("是否合并回单行（默认n，即逐行拆分）？(y/n)：", default=False)
    connector = ", "
    if merge:
        connector = ask_text("请输入连接符（默认“, ”）：", default=", ")
    result = column_to_row(df, column, delimiter, quote_mode, prefix, suffix, merge, connector)
    state.set_data(result)
    print_info(f"列转行完成，结果 {len(result)} 行。")
    show_table(result, 20)
    state.history.record("列转行", f"字段={column}，分隔符={delimiter_choice}，标记={quote_mode}", result)


def enum_action(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择需要替换枚举值的字段：")
    path = ask_text("请输入映射表路径（.xlsx/.xls/.csv，第一列为原值，第二列为新值）：")
    mapping = load_mapping_file(path)
    print_info(f"已读取 {len(mapping)} 条映射关系。")
    _apply_rule(state, {"op": "enum", "column": column, "mapping": mapping}, f"枚举值替换：{column}")


def number_action(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择需要格式化的数值字段：", numeric=True)
    decimals = ask_int("请输入小数位数（0-15，默认2）：", default=2, minimum=0, maximum=15)
    style = ask_choice("请选择数值格式：", [
        ("decimal", "普通小数"),
        ("percent", "百分比"),
        ("scientific", "科学计数法"),
    ])
    _apply_rule(state, {"op": "number", "column": column, "decimals": decimals, "style": style},
                f"数值格式化：{column}（{style}，{decimals}位小数）")


def date_action(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择需要标准化的日期字段：")
    choice = ask_choice("请选择日期格式：", [
        ("iso_date", "ISO 8601 日期（YYYY-MM-DD）"),
        ("iso_datetime", "ISO 8601 日期时间（YYYY-MM-DDTHH:MM:SS）"),
        ("custom", "自定义格式"),
    ])
    if choice == "custom":
        date_format = ask_text("请输入日期格式（strftime 格式，如 %Y/%m/%d）：")
    else:
        date_format = choice
    _apply_rule(state, {"op": "date", "column": column, "date_format": date_format},
                f"日期标准化：{column}（{date_format}）")


def string_action(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择需要处理的字符串字段：")
    mode = ask_choice("请选择字符串处理方式：", [
        ("upper", "转为大写"),
        ("lower", "转为小写"),
        ("title", "首字母大写"),
        ("remove_spaces", "去除所有空格"),
        ("trim", "去除首尾空格并压缩中间空格"),
        ("filter_special", "过滤特殊字符（保留字母、数字、汉字、下划线和空格）"),
    ])
    _apply_rule(state, {"op": "string", "column": column, "mode": mode}, f"字符串处理：{column}（{mode}）")


# ---------------------------------------------------------------------------
# 3. Data content cleaning
# ---------------------------------------------------------------------------
def cleaning_menu(state: AppState) -> None:
    run_submenu("数据内容清洗", state, [
        ("1", "缺失值统计（按字段与记录）", missing_stats_action),
        ("2", "缺失值处理（删除/均值/中位数/众数/自定义值）", missing_handle_action),
        ("3", "IQR异常值检测", iqr_detect_action),
        ("4", "Z-score标准化与异常检测", zscore_action),
        ("5", "异常值处理（标记/截断/替换/删除）", outlier_handle_action),
    ])


def missing_stats_action(state: AppState) -> None:
    df = state.require_data()
    summary = missing_value_summary(df)
    print(f"记录总数：{summary['total_records']}")
    print(f"含缺失值的记录数：{summary['records_with_missing']}")
    print(f"含缺失值记录比例：{summary['record_missing_ratio'] * 100:.2f}%")
    show_table(summary["fields"], 200)
    state.history.record("缺失值统计", f"记录总数={summary['total_records']}", summary["fields"])


def missing_handle_action(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择需要处理缺失值的字段：")
    method = ask_choice("请选择处理方式：", [
        ("delete", "删除该字段存在缺失值的记录"),
        ("mean", "均值填充（数值型）"),
        ("median", "中位数填充（数值型）"),
        ("mode", "众数填充"),
        ("custom", "自定义值填充"),
    ])
    before = int(df[column].isna().sum())
    if method == "delete":
        result = drop_missing_rows(df, [column])
        print_info(f"已删除 {len(df) - len(result)} 条记录。")
    elif method == "custom":
        raw = ask_text("请输入自定义填充值：")
        result = handle_missing_values_fill(df, column, f"custom:{raw}")
    else:
        result = handle_missing_values_fill(df, column, method)
    after = int(result[column].isna().sum()) if column in result.columns else 0
    state.set_data(result)
    print_info(f"处理前缺失 {before} 个，处理后缺失 {after} 个，当前记录数 {len(result)}。")
    state.history.record("缺失值处理", f"字段={column}，方式={method}", None)


def iqr_detect_action(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择需要检测异常值的数值字段：", numeric=True)
    low, high = get_outlier_bounds(df, column, "iqr")
    outliers = detect_outliers(df, column, "iqr")
    print(f"IQR 下界：{low:.4f}    上界：{high:.4f}")
    print(f"异常值数量：{len(outliers)}    比例：{len(outliers) / len(df) * 100 if len(df) else 0:.2f}%")
    show_table(outliers, MAX_DISPLAY_ROWS)
    state.history.record("IQR异常值检测", f"字段={column}，异常值数量={len(outliers)}", outliers)


def zscore_action(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择需要计算Z-score的数值字段：", numeric=True)
    threshold = ask_float(f"请输入Z-score阈值（默认{DEFAULT_ZSCORE_THRESHOLD}，必须大于0）：",
                          default=DEFAULT_ZSCORE_THRESHOLD, minimum=0, exclusive_min=True)
    outliers = detect_outliers(df, column, "zscore", threshold)
    print(f"阈值 {threshold}：异常值数量 {len(outliers)}，比例 "
          f"{len(outliers) / len(df) * 100 if len(df) else 0:.2f}%")
    show_table(outliers, MAX_DISPLAY_ROWS)
    if ask_yes_no("是否将Z-score结果作为新字段添加到当前数据？(y/n，默认y)：", default=True):
        result = zscore_transform(df, column)
        state.set_data(result)
        print_info(f"已新增字段：{column}_zscore")
    state.history.record("Z-score异常检测", f"字段={column}，阈值={threshold}，异常值数量={len(outliers)}", outliers)


def outlier_handle_action(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择需要处理异常值的数值字段：", numeric=True)
    method = ask_choice("请选择异常值检测算法：", [("iqr", "IQR算法"), ("zscore", "Z-score算法")])
    threshold = DEFAULT_ZSCORE_THRESHOLD
    if method == "zscore":
        threshold = ask_float(f"请输入Z-score阈值（默认{DEFAULT_ZSCORE_THRESHOLD}，必须大于0）：",
                              default=DEFAULT_ZSCORE_THRESHOLD, minimum=0, exclusive_min=True)
    strategy = ask_choice("请选择处理方式：", [
        ("mark", "标记异常值（新增标记字段）"),
        ("clip", "截断至上下边界"),
        ("median", "替换为中位数"),
        ("delete", "删除异常值所在记录"),
    ])
    count = int(outlier_mask(numeric_values(df, column), method, threshold).sum())
    result = handle_outliers(df, column, strategy, method, threshold)
    state.set_data(result)
    print_info(f"检测到异常值 {count} 个，已按“{strategy}”方式处理，当前记录数 {len(result)}。")
    state.history.record("异常值处理", f"字段={column}，算法={method}，方式={strategy}", None)


# ---------------------------------------------------------------------------
# 4. Statistical analysis
# ---------------------------------------------------------------------------
def stats_menu(state: AppState) -> None:
    run_submenu("统计分析", state, [
        ("1", "描述性统计（数值/分类字段）", descriptive_action),
        ("2", "数据分布（频数分布表）", distribution_action),
        ("3", "字段相关系数分析（Pearson/Spearman）", correlation_action),
    ])


def descriptive_action(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择需要统计的字段：")
    stats = get_descriptive_stats(df, column)
    if "mean" in stats:
        print(f"字段“{column}”描述性统计（数值型）：")
        rows = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差", stats["std"]),
            ("极差", stats["range"]),
            ("25%分位数（Q1）", stats["quartiles"]["25%"]),
            ("75%分位数（Q3）", stats["quartiles"]["75%"]),
        ]
        for name, value in rows:
            print(f"  {name}：{value:.4f}")
    else:
        print(f"字段“{column}”描述性统计（分类型）：")
        print(f"  唯一值数量：{stats['unique_count']}")
        print(f"  众数：{stats['mode']}")
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [round(stats["frequencies"][k], 4) for k in stats["counts"]],
        })
        show_table(table, MAX_DISPLAY_ROWS)
    state.history.record("描述性统计", f"字段={column}", stats)


def distribution_action(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择需要分析分布的数值字段：", numeric=True)
    method = ask_choice("请选择分箱方式：", [("width", "等宽分箱"), ("frequency", "等频分箱")])
    bins = ask_int("请输入分箱数（默认10，范围2-100）：", default=10, minimum=2, maximum=100)
    table = frequency_distribution(df, column, bins, method)
    print(f"字段“{column}”频数分布表：")
    show_table(table, 100)
    state.history.record("频数分布", f"字段={column}，方式={method}，分箱数={bins}", table)


def correlation_action(state: AppState) -> None:
    df = state.require_data()
    selected = ask_columns(df, "请输入参与分析的数值字段（多个用逗号分隔，直接回车使用全部数值字段）：",
                           numeric=True, allow_empty=True)
    if not selected:
        selected = [c for c in df.columns if classify_column(df[c]) == TYPE_NUMERICAL]
    method = ask_choice("请选择相关系数方法：", [("pearson", "Pearson"), ("spearman", "Spearman")])
    matrix = correlation_matrix(df, selected, method).round(4)
    print(f"相关系数矩阵（{method}）：")
    show_table(matrix.reset_index(), 100)
    state.history.record("相关系数分析", f"方法={method}，字段={[str(c) for c in selected]}", matrix.reset_index())


# ---------------------------------------------------------------------------
# 5. Data splitting and export
# ---------------------------------------------------------------------------
def export_menu(state: AppState) -> None:
    run_submenu("数据拆分与导出", state, [
        ("1", "按字段拆分预览（检查工作表名称）", split_preview_action),
        ("2", "按字段值拆分导出为独立Excel文件", split_excel_action),
        ("3", "批量导出为CSV文件", csv_export_action),
        ("4", "导出当前数据为Excel文件", single_excel_action),
        ("5", "设置默认导出目录", set_output_dir_action),
        ("6", "查看/清空已保存的导出格式化规则", rules_action),
    ])


def _ask_rules(state: AppState) -> Optional[List[Dict[str, Any]]]:
    if state.rules and ask_yes_no("是否应用已保存的格式化规则？(y/n，默认y)：", default=True):
        return list(state.rules)
    return None


def split_preview_action(state: AppState) -> None:
    df = state.require_data()
    field = ask_column(df, "请选择拆分字段：")
    groups = split_by_field(df, field)
    mapping = build_sheet_names(list(groups.keys()))
    rows = []
    for label, data in groups.items():
        sheet = mapping[label]
        rows.append({
            "字段值": label,
            "记录数": len(data),
            "工作表名称": sheet,
            "是否调整": "是" if sheet != label else "否",
        })
    print(f"共拆分为 {len(groups)} 组：")
    show_table(pd.DataFrame(rows), 200)


def split_excel_action(state: AppState) -> None:
    df = state.require_data()
    field = ask_column(df, "请选择拆分字段：")
    groups = split_by_field(df, field)
    rules = _ask_rules(state)
    out_dir = ask_text(f"请输入导出目录（默认 {state.output_dir}）：", default=state.output_dir)
    paths = export_split_excel(groups, out_dir, rules)
    print_info(f"已导出 {len(paths)} 个Excel文件：")
    for path in paths:
        print(f"  {path}")
    state.history.record("拆分导出Excel", f"字段={field}，文件数={len(paths)}", None)


def csv_export_action(state: AppState) -> None:
    df = state.require_data()
    if ask_yes_no("是否按字段值拆分后导出？(y/n，默认y)：", default=True):
        field = ask_column(df, "请选择拆分字段：")
        groups = split_by_field(df, field)
    else:
        groups = {"全部数据": df.reset_index(drop=True)}
    delimiter = ask_choice("请选择CSV分隔符：", [
        (",", "逗号 ,"),
        (";", "分号 ;"),
        ("\t", "制表符"),
        ("|", "竖线 |"),
    ])
    encoding = ask_choice("请选择文件编码：", [
        ("utf-8-sig", "UTF-8（带BOM，便于Excel识别）"),
        ("utf-8", "UTF-8"),
        ("gbk", "GBK"),
        ("gb18030", "GB18030"),
    ])
    codecs.lookup(encoding)
    rules = _ask_rules(state)
    out_dir = ask_text(f"请输入导出目录（默认 {state.output_dir}）：", default=state.output_dir)
    paths = export_csv_batch(groups, out_dir, delimiter, encoding, rules)
    print_info(f"已导出 {len(paths)} 个CSV文件：")
    for path in paths:
        print(f"  {path}")
    state.history.record("批量导出CSV", f"文件数={len(paths)}，分隔符={delimiter!r}，编码={encoding}", None)


def single_excel_action(state: AppState) -> None:
    df = state.require_data()
    default_path = os.path.join(state.output_dir, "当前数据.xlsx")
    path = ask_text(f"请输入导出文件路径（默认 {default_path}）：", default=default_path)
    rules = _ask_rules(state)
    saved = export_excel(df, path, "数据", rules)
    print_info(f"已导出到：{saved}")
    state.history.record("导出Excel", f"文件={saved}", None)


def set_output_dir_action(state: AppState) -> None:
    state.output_dir = ask_text(f"请输入默认导出目录（当前 {state.output_dir}）：", default=state.output_dir)
    print_info(f"默认导出目录已设置为：{state.output_dir}")


def rules_action(state: AppState) -> None:
    if not state.rules:
        print_info("当前没有已保存的导出格式化规则。")
        return
    for index, rule in enumerate(state.rules, 1):
        details = {k: v for k, v in rule.items() if k != "mapping"}
        if "mapping" in rule:
            details["映射条数"] = len(rule["mapping"])
        print(f"  {index}. {details}")
    if ask_yes_no("是否清空所有已保存的导出格式化规则？(y/n，默认n)：", default=False):
        state.rules.clear()
        print_info("已清空导出格式化规则。")


# ---------------------------------------------------------------------------
# History
# ---------------------------------------------------------------------------
def history_menu(state: AppState) -> None:
    run_submenu("操作历史记录", state, [
        ("1", "查看历史记录列表", list_history_action),
        ("2", "查看某条历史记录内容", show_history_action),
        ("3", "保存当前数据为历史结果", save_current_action),
        ("4", "加载历史结果为当前数据", load_history_action),
        ("5", "从文件加载结果为当前数据（CSV/Excel）", load_file_action),
    ])


def list_history_action(state: AppState) -> None:
    records = state.history.list_records()
    if not records:
        print_info("暂无历史记录。")
        return
    rows = []
    for index, entry in enumerate(records, 1):
        rows.append({
            "编号": index,
            "时间": entry["time"],
            "操作": entry["operation"],
            "说明": entry["description"],
            "结果类型": entry["kind"],
        })
    show_table(pd.DataFrame(rows), 500)


def show_history_action(state: AppState) -> None:
    records = state.history.list_records()
    if not records:
        print_info("暂无历史记录。")
        return
    index = ask_int(f"请输入历史记录编号（1-{len(records)}）：", minimum=1, maximum=len(records))
    print(state.history.show_record(index))


def save_current_action(state: AppState) -> None:
    df = state.require_data()
    description = ask_text("请输入备注说明（直接回车使用默认说明）：", default="当前数据快照")
    entry = state.history.record("保存当前数据", description, df.copy())
    print_info(f"已保存历史记录，编号ID：{entry['id']}")


def load_history_action(state: AppState) -> None:
    records = state.history.list_records()
    if not records:
        print_info("暂无历史记录。")
        return
    index = ask_int(f"请输入要加载的历史记录编号（1-{len(records)}）：", minimum=1, maximum=len(records))
    result = state.history.load_result(index)
    if isinstance(result, pd.DataFrame):
        state.set_data(result.copy())
        print_info(f"已将历史记录 {index} 加载为当前数据（{len(result)} 行）。")
        show_table(result, 20)
    else:
        print_info("该历史记录不是表格结果，无法加载为当前数据。")


def load_file_action(state: AppState) -> None:
    path = ask_text("请输入结果文件路径（.csv/.xlsx）：")
    table = load_table_file(path)
    state.set_data(table)
    print_info(f"已从文件加载数据（{len(table)} 行，{table.shape[1]} 列）。")
    show_table(table, 20)


# ---------------------------------------------------------------------------
# Main menu and loop
# ---------------------------------------------------------------------------
def run_function(state: AppState, key: str) -> None:
    if key == "1":
        import_menu(state)
    elif key == "2":
        format_menu(state)
    elif key == "3":
        cleaning_menu(state)
    elif key == "4":
        stats_menu(state)
    elif key == "5":
        export_menu(state)


def main_menu(state: AppState) -> str:
    while True:
        print_title("主菜单")
        for key, title in FUNCTION_TITLES.items():
            print(f"  {key}. {title}")
        print("  6. 操作历史记录")
        print("  0. 退出程序")
        print("  提示：任意输入框可输入 !m 返回主菜单，!h 历史记录，!q 退出，!1~!5 直接切换功能。")
        choice = ask("请选择功能编号：")
        if choice in FUNCTION_TITLES:
            return f"func:{choice}"
        if choice == "6":
            return "history"
        if choice == "0":
            return "quit"
        print_error("无效的功能编号，请输入 0-6 之间的数字。")


def main_loop(state: AppState) -> None:
    target = "main"
    while True:
        try:
            if target == "main":
                result = main_menu(state)
                if result == "quit":
                    break
                target = result
                continue
            if target == "history":
                history_menu(state)
            elif target.startswith("func:"):
                run_function(state, target.split(":", 1)[1])
            target = "main"
        except Navigate as nav:
            if nav.target == "quit":
                break
            target = nav.target


def run() -> None:
    """Start the interactive program."""
    print("=" * 60)
    print("数据预处理与分析命令行工具")
    print("=" * 60)
    state = AppState()
    main_loop(state)
    print("感谢使用，程序已退出。")
