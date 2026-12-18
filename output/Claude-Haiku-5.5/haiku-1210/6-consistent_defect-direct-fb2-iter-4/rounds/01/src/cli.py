"""Interactive command-line menus for the data preprocessing and analysis tool."""

from __future__ import annotations

import codecs
import os
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd

import analysis
import data_io
import data_processor as dp
import splitter
from app_state import AppState
from ui import (
    BackToMain,
    ExitProgram,
    JumpTo,
    ask_choice,
    ask_float,
    ask_int,
    ask_text,
    ask_yes_no,
    print_error,
    print_frame,
    print_info,
    print_title,
    read_input,
)

# (label, value) tables for interactive option selection.
ENCODING_CHOICES: Dict[str, Tuple[str, str]] = {
    "1": ("UTF-8（带 BOM，Excel 兼容）", "utf-8-sig"),
    "2": ("UTF-8", "utf-8"),
    "3": ("GBK", "gbk"),
}
NUMERIC_MODE_CHOICES: Dict[str, Tuple[str, str]] = {
    "1": ("保留小数位", "decimal"),
    "2": ("百分比", "percent"),
    "3": ("科学计数法", "scientific"),
}
DATE_FORMAT_CHOICES: Dict[str, Tuple[str, str]] = {
    "1": ("ISO 8601 日期 YYYY-MM-DD", "date"),
    "2": ("ISO 8601 日期时间 YYYY-MM-DDTHH:MM:SS", "datetime"),
}
STRING_MODE_CHOICES: Dict[str, Tuple[str, str]] = {
    "1": ("转换为大写", "upper"),
    "2": ("转换为小写", "lower"),
    "3": ("首字母大写", "title"),
    "4": ("去除首尾及多余空格", "trim"),
    "5": ("删除所有空格", "remove_spaces"),
    "6": ("过滤特殊字符", "remove_special"),
}
QUOTE_CHOICES: Dict[str, Tuple[str, str]] = {
    "1": ("不加标记", "none"),
    "2": ("单引号 '", "single"),
    "3": ("双引号 \"", "double"),
}
OUTLIER_CHOICES: Dict[str, Tuple[str, Optional[str]]] = {
    "1": ("仅标记异常值（新增标记列）", "mark"),
    "2": ("截断为边界值（替换）", "clip"),
    "3": ("替换为非异常值中位数", "median"),
    "0": ("不做处理", None),
}
FILL_CHOICES: Dict[str, Tuple[str, str]] = {
    "1": ("均值", "mean"),
    "2": ("中位数", "median"),
    "3": ("众数", "mode"),
}
BIN_CHOICES: Dict[str, Tuple[str, str]] = {
    "1": ("等宽分箱", "equal_width"),
    "2": ("等频分箱", "equal_frequency"),
}
CORR_CHOICES: Dict[str, Tuple[str, str]] = {
    "1": ("Pearson", "pearson"),
    "2": ("Spearman", "spearman"),
}
SPLIT_OUTPUT_CHOICES: Dict[str, Tuple[str, str]] = {
    "1": ("单个 Excel 文件（每组一个工作表）", "single"),
    "2": ("每组独立的 Excel 文件", "separate"),
}
CSV_SOURCE_CHOICES: Dict[str, Tuple[str, str]] = {
    "1": ("按字段拆分后导出", "split"),
    "2": ("导出全部已导入工作表", "sheets"),
    "3": ("导出当前工作表数据", "current"),
}


def _option_labels(table: Dict[str, Tuple[str, Any]]) -> Dict[str, str]:
    return {key: value[0] for key, value in table.items()}


def ask_option(prompt: str, table: Dict[str, Tuple[str, Any]], default: Optional[str] = None) -> Any:
    """Ask the user to select an option from a (label, value) table."""
    key = ask_choice(prompt, _option_labels(table), default)
    return table[key][1]


# ---------------------------------------------------------------- column helpers

def print_columns(df: pd.DataFrame) -> None:
    print_info("字段列表:")
    for index, column in enumerate(df.columns, 1):
        kind = analysis.get_field_kind(df[column])
        print(f"  {index}. {column}  [{data_io.KIND_LABELS[kind]}]")


def parse_columns(df: pd.DataFrame, text: str, numeric_only: bool = False) -> List[Any]:
    """Parse comma separated field names or numbers into column labels."""
    lookup = {str(column): column for column in df.columns}
    selected: List[Any] = []
    items = [part.strip() for part in text.split(",") if part.strip()]
    if not items:
        raise ValueError("请至少选择一个字段。")
    for item in items:
        if item in lookup:
            column = lookup[item]
        elif item.isdigit() and 1 <= int(item) <= len(df.columns):
            column = df.columns[int(item) - 1]
        else:
            raise ValueError(f"字段不存在: {item}")
        if numeric_only and analysis.detect_field_type(df[column]) != "numerical":
            raise ValueError(f"字段 {column} 不是数值字段。")
        if column not in selected:
            selected.append(column)
    return selected


def ask_column(df: pd.DataFrame, prompt: str, numeric_only: bool = False) -> Any:
    print_columns(df)
    while True:
        text = read_input(prompt).strip()
        try:
            columns = parse_columns(df, text, numeric_only)
            if len(columns) != 1:
                raise ValueError("请只选择一个字段。")
            return columns[0]
        except ValueError as exc:
            print_error(str(exc))


def ask_columns(df: pd.DataFrame, prompt: str, numeric_only: bool = False) -> List[Any]:
    print_columns(df)
    while True:
        text = read_input(prompt).strip()
        try:
            return parse_columns(df, text, numeric_only)
        except ValueError as exc:
            print_error(str(exc))


def parse_sheet_selection(text: str, sheets: List[str]) -> List[str]:
    text = text.strip()
    if not text:
        raise ValueError("请选择至少一个工作表。")
    if text.lower() in ("all", "全部"):
        return list(sheets)
    chosen: List[str] = []
    for item in [part.strip() for part in text.split(",") if part.strip()]:
        if item in sheets:
            name = item
        elif item.isdigit() and 1 <= int(item) <= len(sheets):
            name = sheets[int(item) - 1]
        else:
            raise ValueError(f"无效的工作表选择: {item}")
        if name not in chosen:
            chosen.append(name)
    return chosen


def _ensure_extension(path: str, extension: str) -> str:
    if not path.lower().endswith(extension):
        return path + extension
    return path


def _format_value(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.4f}"
    if isinstance(value, dict):
        inner = ", ".join(f"{k}: {_format_value(v)}" for k, v in value.items())
        return "{" + inner + "}"
    return str(value)


def print_stats(title: str, stats: Dict[str, Any]) -> None:
    print_title(title)
    for key, value in stats.items():
        if isinstance(value, dict):
            print(f"{key}:")
            for sub_key, sub_value in value.items():
                print(f"    {sub_key}: {_format_value(sub_value)}")
        else:
            print(f"{key}: {_format_value(value)}")


def commit(state: AppState, operation: str, new_df: pd.DataFrame, summary: str) -> None:
    state.set_df(new_df)
    state.record(operation, summary)
    print_info(f"{summary}。当前数据 {len(new_df)} 行、{len(new_df.columns)} 列。")


def offer_result(state: AppState, operation: str, result: pd.DataFrame, summary: str) -> None:
    """Show a reshaped result; optionally replace the working data with it."""
    print_frame(result)
    if ask_yes_no("是否将该结果替换为当前工作表数据?", default=False):
        state.set_df(result.copy())
        state.record(operation, f"{summary}（已替换当前数据）", data=result)
        print_info("已替换当前数据。")
    else:
        state.record(operation, f"{summary}（未替换当前数据）", data=result)


def apply_or_save_rule(state: AppState, rule: dict, operation: str) -> None:
    """Either apply the formatting rule now or only store it for export."""
    mode = ask_choice(
        "请选择处理方式",
        {"1": "立即应用到当前数据", "2": "仅保存为导出格式规则（导出时应用）"},
        default="1",
    )
    description = dp.describe_rule(rule)
    if mode == "2":
        state.format_rules.append(rule)
        state.record(operation, f"保存导出规则: {description}")
        print_info(f"已保存导出规则，共 {len(state.format_rules)} 条。")
        return
    new_df = dp.apply_format_rule(state.df, rule)
    commit(state, operation, new_df, f"已应用: {description}")


def ask_formatter(state: AppState) -> Optional[Callable[[pd.DataFrame], pd.DataFrame]]:
    if not state.format_rules:
        return None
    if not ask_yes_no(f"是否在导出时应用已配置的 {len(state.format_rules)} 条格式规则?", default=True):
        return None
    rules = list(state.format_rules)
    return lambda frame: dp.apply_format_rules(frame, rules)


# ---------------------------------------------------------------- 1. data import

def action_import_file(state: AppState) -> None:
    raw_path = ask_text("请输入 Excel 文件路径（.xlsx/.xls）")
    path = data_io.validate_excel_file(raw_path)
    sheets = data_io.list_sheet_names(path)
    if not sheets:
        raise ValueError("该文件中没有工作表。")
    print_info(f"共检测到 {len(sheets)} 个工作表:")
    for index, name in enumerate(sheets, 1):
        print(f"  {index}. {name}")
    selection = ask_text("请选择工作表（编号或名称，多个用逗号分隔；输入 all 批量导入全部）")
    chosen = parse_sheet_selection(selection, sheets)
    frames = data_io.read_sheets(path, chosen)
    state.load_workbook(path, frames)
    print_info(f"已导入 {len(frames)} 个工作表，当前工作表: {state.current_sheet}，共 {len(state.df)} 行。")
    state.record("数据导入", f"导入文件 {os.path.basename(path)}，工作表: {', '.join(chosen)}")


def action_metadata(state: AppState) -> None:
    df = state.df
    print_info(f"当前工作表: {state.current_sheet}；记录数: {len(df)}；字段数: {len(df.columns)}")
    print_frame(data_io.get_metadata(df), max_rows=500)


def action_preview(state: AppState) -> None:
    rows = ask_int("请输入预览行数", default=state.preview_rows, minimum=1, maximum=10000)
    state.preview_rows = rows
    print_frame(state.df.head(rows), max_rows=rows)


def action_switch_sheet(state: AppState) -> None:
    names = list(state.workbooks.keys())
    if len(names) <= 1:
        print_info("当前仅有一个工作表。")
        return
    options = {str(index): name for index, name in enumerate(names, 1)}
    key = ask_choice("请选择工作表", {k: v for k, v in options.items()})
    state.switch_sheet(options[key])
    print_info(f"已切换到工作表: {state.current_sheet}")


# ---------------------------------------------------------------- 2. format operations

def action_row_to_column(state: AppState) -> None:
    df = state.df
    key_column = ask_column(df, "请选择聚合关键字段（编号或名称）: ")
    value_columns = ask_columns(df, "请选择值字段（多个用逗号分隔）: ")
    delimiter = ask_option("请选择元素之间的分隔符", dp.DELIMITER_CHOICES, "1")
    connector = read_input("请输入字段之间的连接符（可留空）: ")
    prefix = read_input("请输入每个值的前缀文本（可留空）: ")
    suffix = read_input("请输入每个值的后缀文本（可留空）: ")
    result = dp.row_to_column(df, key_column, value_columns, delimiter, connector, prefix, suffix)
    offer_result(state, "行转列", result, f"按字段 {key_column} 聚合为 {len(result)} 组")


def action_column_to_row(state: AppState) -> None:
    df = state.df
    columns = ask_columns(df, "请选择需要逐行合并的字段（多个用逗号分隔）: ")
    print_info("逐行模式的分隔符固定为逗号。")
    connector = read_input("请输入连接符（插入在每个逗号之后，可留空）: ")
    prefix = read_input("请输入每个值的前缀文本（可留空）: ")
    suffix = read_input("请输入每个值的后缀文本（可留空）: ")
    quote_mode = ask_option("请选择文本标记方式", QUOTE_CHOICES, "1")
    result = dp.column_to_row(df, columns, connector, prefix, suffix, quote_mode)
    offer_result(state, "列转行", result, f"逐行合并 {len(result)} 条记录")


def action_enum_replace(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择需要替换的字段（编号或名称）: ")
    text = ask_text("请输入映射关系（格式 原值=新值，多组用分号分隔，例如 1=男;2=女）")
    mapping = dp.parse_mapping_text(text)
    rule = {"type": "enum", "column": column, "params": {"mapping": mapping}}
    apply_or_save_rule(state, rule, "枚举值替换")


def action_numeric_format(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择数值字段（编号或名称）: ", numeric_only=True)
    mode = ask_option("请选择数值格式", NUMERIC_MODE_CHOICES, "1")
    decimals = ask_int("请输入小数位数", default=2, minimum=0, maximum=10)
    rule = {"type": "numeric", "column": column, "params": {"mode": mode, "decimals": decimals}}
    apply_or_save_rule(state, rule, "数值格式化")


def action_date_standardize(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择日期字段（编号或名称）: ")
    fmt = ask_option("请选择日期格式", DATE_FORMAT_CHOICES, "1")
    rule = {"type": "date", "column": column, "params": {"fmt": fmt}}
    apply_or_save_rule(state, rule, "日期标准化")


def action_string_process(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择文本字段（编号或名称）: ")
    mode = ask_option("请选择字符串处理模式", STRING_MODE_CHOICES, "4")
    rule = {"type": "string", "column": column, "params": {"mode": mode}}
    apply_or_save_rule(state, rule, "字符串处理")


# ---------------------------------------------------------------- 3. content cleaning

def action_missing_stats(state: AppState) -> None:
    stats = dp.missing_record_stats(state.df)
    print_title("缺失值统计（记录维度）")
    print(f"记录总数: {stats['total_records']}")
    print(f"完整记录数: {stats['complete_records']}")
    print(f"含缺失值的记录数: {stats['records_with_missing']}")
    print(f"含缺失值记录占比: {stats['missing_record_ratio']:.2%}")
    for count, records in stats["missing_count_distribution"].items():
        print(f"  缺失 {count} 个字段的记录: {records} 条")
    state.record(
        "缺失值统计",
        f"记录总数 {stats['total_records']}，含缺失记录 {stats['records_with_missing']} "
        f"（{stats['missing_record_ratio']:.2%}）",
    )


def action_delete_missing(state: AppState) -> None:
    df = state.df
    stats = dp.missing_record_stats(df)
    count = stats["records_with_missing"]
    if count == 0:
        print_info("没有包含缺失值的记录。")
        return
    if not ask_yes_no(f"将删除 {count} 条含缺失值的记录，是否继续?", default=False):
        print_info("已取消删除。")
        return
    new_df = dp.delete_missing_records(df)
    commit(state, "删除缺失记录", new_df, f"已删除 {count} 条含缺失值的记录")


def action_fill_missing(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择需要填充的数值字段（编号或名称）: ", numeric_only=True)
    missing = int(df[column].isna().sum())
    if missing == 0:
        print_info("该字段没有缺失值。")
        return
    choice = ask_choice(
        "请选择填充方式",
        {"1": "均值", "2": "中位数", "3": "众数", "4": "自定义数值"},
        default="1",
    )
    if choice == "4":
        value = ask_float("请输入自定义填充值")
        method = f"custom:{value}"
        method_label = f"自定义值 {value}"
    else:
        method = {"1": "mean", "2": "median", "3": "mode"}[choice]
        method_label = {"mean": "均值", "median": "中位数", "mode": "众数"}[method]
    new_df = dp.handle_missing_values_fill(df, column, method)
    commit(state, "缺失值填充", new_df, f"字段 {column} 使用 {method_label} 填充 {missing} 个缺失值")


def action_iqr_outliers(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择数值字段（编号或名称）: ", numeric_only=True)
    lower, upper = analysis.iqr_bounds(df[column])
    outliers = analysis.detect_outliers_iqr(df, column)
    print_info(f"IQR 正常区间: [{lower:.4f}, {upper:.4f}]，检测到异常值 {len(outliers)} 条。")
    if outliers.empty:
        state.record("IQR异常值检测", f"字段 {column}: 未检测到异常值")
        return
    print_frame(outliers)
    action = ask_option("请选择异常值处理方式", OUTLIER_CHOICES, "1")
    if action is None:
        state.record("IQR异常值检测", f"字段 {column}: 检测到 {len(outliers)} 条异常值，未处理")
        return
    new_df, count = dp.handle_outliers(df, column, "iqr", action)
    commit(state, "IQR异常值处理", new_df, f"字段 {column} 按 IQR 方法处理 {count} 条异常值（{action}）")


def action_zscore(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择数值字段（编号或名称）: ", numeric_only=True)
    threshold = ask_float("请输入 Z-score 阈值", default=3.0, minimum=0.0)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    mask = analysis.zscore_outlier_mask(df, column, threshold)
    print_info(f"Z-score 阈值 {threshold}，检测到 {int(mask.sum())} 条异常值。")
    choice = ask_choice(
        "请选择操作",
        {
            "1": "添加 Z-score 标准化列",
            "2": "标记异常值（按阈值）",
            "3": "截断为阈值边界（按阈值）",
            "4": "替换为非异常值中位数（按阈值）",
        },
        default="1",
    )
    if choice == "1":
        new_df = dp.normalize_zscore(df, column)
        commit(state, "Z-score标准化", new_df, f"已新增字段 {column}_zscore")
        return
    action = {"2": "mark", "3": "clip", "4": "median"}[choice]
    new_df, count = dp.handle_outliers(df, column, "zscore", action, threshold)
    commit(state, "Z-score异常值处理", new_df, f"字段 {column} 按阈值 {threshold} 处理 {count} 条异常值（{action}）")


# ---------------------------------------------------------------- 4. statistical analysis

def action_descriptive(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择统计字段（编号或名称）: ")
    stats = analysis.get_descriptive_stats(df, column)
    print_stats(f"字段 {column} 描述性统计", stats)
    state.record("描述性统计", f"字段 {column}: {_format_value(stats)}")


def action_frequency(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择数值字段（编号或名称）: ", numeric_only=True)
    bins = ask_int("请输入分箱数", default=10, minimum=1, maximum=1000)
    method = ask_option("请选择分箱方式", BIN_CHOICES, "1")
    result = analysis.frequency_distribution(df, column, bins, method)
    print_frame(result)
    state.record("频数分布", f"字段 {column}，{len(result)} 个区间（{method}）", data=result)


def action_correlation(state: AppState) -> None:
    df = state.df
    numeric = analysis.numeric_fields(df, include_categorical=True)
    if len(numeric) < 2:
        raise ValueError("数值字段少于两个，无法计算相关系数。")
    text = read_input("请输入参与计算的字段（逗号分隔，留空表示全部数值字段）: ")
    columns = parse_columns(df, text, numeric_only=True) if text.strip() else numeric
    method = ask_option("请选择相关系数方法", CORR_CHOICES, "1")
    corr = analysis.correlation_matrix(df, columns, method)
    display = corr.copy()
    display.insert(0, "字段", [str(index) for index in corr.index])
    print_frame(display)
    state.record("相关系数", f"{method} 相关系数，字段数 {len(columns)}", data=display)


# ---------------------------------------------------------------- 5. splitting & export

def action_split_export_excel(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择拆分依据字段（编号或名称）: ")
    parts = splitter.split_by_field(df, column)
    print_info(f"按字段 {column} 拆分为 {len(parts)} 组:")
    for name, frame in parts.items():
        print(f"  {name}: {len(frame)} 行")
    formatter = ask_formatter(state)
    output_mode = ask_option("请选择输出方式", SPLIT_OUTPUT_CHOICES, "1")
    if output_mode == "single":
        path = _ensure_extension(ask_text("请输入输出 Excel 文件路径", default="split_output.xlsx"), ".xlsx")
    else:
        path = ask_text("请输入输出目录", default="split_output")
    written = splitter.export_split_excel(parts, path, formatter, separate_files=(output_mode == "separate"))
    state.record("拆分导出Excel", f"字段 {column} 拆分为 {len(parts)} 组，输出 {len(written)} 个文件")
    print_info("导出完成: " + ", ".join(written))


def action_batch_csv(state: AppState) -> None:
    source = ask_option("请选择导出内容", CSV_SOURCE_CHOICES, "3")
    if source == "split":
        column = ask_column(state.df, "请选择拆分依据字段（编号或名称）: ")
        parts = splitter.split_by_field(state.df, column)
    elif source == "sheets":
        parts = dict(state.workbooks)
    else:
        parts = {str(state.current_sheet): state.df}
    delimiter = ask_option("请选择分隔符", dp.DELIMITER_CHOICES, "1")
    encoding = ask_option("请选择文件编码", ENCODING_CHOICES, "1")
    codecs.lookup(encoding)
    formatter = ask_formatter(state)
    out_dir = ask_text("请输入输出目录", default="csv_output")
    written = splitter.export_split_csv(parts, out_dir, delimiter, encoding, formatter)
    state.record("批量导出CSV", f"导出 {len(written)} 个 CSV 文件到 {out_dir}")
    print_info("导出完成: " + ", ".join(written))


def action_export_current_excel(state: AppState) -> None:
    formatter = ask_formatter(state)
    path = _ensure_extension(ask_text("请输入输出 Excel 文件路径", default="export.xlsx"), ".xlsx")
    frame = formatter(state.df) if formatter else state.df
    data_io.export_excel({str(state.current_sheet): frame}, path)
    state.record("导出Excel", f"当前工作表 {state.current_sheet} 导出到 {path}")
    print_info(f"导出完成: {path}")


def action_manage_rules(state: AppState) -> None:
    if not state.format_rules:
        print_info("暂无导出格式规则。")
        return
    for index, rule in enumerate(state.format_rules, 1):
        print(f"  {index}. {dp.describe_rule(rule)}")
    if ask_yes_no("是否清空所有导出格式规则?", default=False):
        state.format_rules.clear()
        print_info("已清空导出格式规则。")


# ---------------------------------------------------------------- 6. history

def action_history_list(state: AppState) -> None:
    records = state.history.records
    if not records:
        print_info("暂无操作历史。")
        return
    for record in records:
        summary = record.summary if len(record.summary) <= 60 else record.summary[:57] + "..."
        print(f"{record.index:>4}  {record.timestamp}  {record.operation:<12}  {summary}")


def action_history_detail(state: AppState) -> None:
    if len(state.history) == 0:
        print_info("暂无操作历史。")
        return
    index = ask_int("请输入历史记录编号", minimum=1, maximum=len(state.history))
    record = state.history.get(index)
    print_title(f"历史记录 #{record.index}")
    print(f"时间: {record.timestamp}")
    print(f"操作: {record.operation}")
    print(f"摘要: {record.summary}")
    if record.data is not None:
        print_frame(record.data)


def action_history_save(state: AppState) -> None:
    path = ask_text("请输入历史保存路径", default="history.json")
    state.history.save(path)
    print_info(f"已保存 {len(state.history)} 条历史记录到 {path}")


def action_history_load(state: AppState) -> None:
    path = ask_text("请输入历史文件路径", default="history.json")
    count = state.history.load(path)
    print_info(f"已加载 {count} 条历史记录。")


def action_history_clear(state: AppState) -> None:
    if ask_yes_no("确定清空当前全部历史记录?", default=False):
        state.history.clear()
        print_info("历史记录已清空。")


# ---------------------------------------------------------------- menu structure

IMPORT_ACTIONS = {
    "1": ("导入 Excel 文件（单个或批量工作表）", action_import_file),
    "2": ("查看数据元数据", action_metadata),
    "3": ("数据预览", action_preview),
    "4": ("切换工作表", action_switch_sheet),
}
FORMAT_ACTIONS = {
    "1": ("行列转换 - 行转列", action_row_to_column),
    "2": ("行列转换 - 列转行（逐行模式）", action_column_to_row),
    "3": ("枚举值替换", action_enum_replace),
    "4": ("数值格式化", action_numeric_format),
    "5": ("日期标准化（ISO 8601）", action_date_standardize),
    "6": ("字符串处理", action_string_process),
}
CLEAN_ACTIONS = {
    "1": ("缺失值统计（记录维度）", action_missing_stats),
    "2": ("删除含缺失值的记录", action_delete_missing),
    "3": ("缺失值填充（数值字段）", action_fill_missing),
    "4": ("IQR 异常值检测与处理", action_iqr_outliers),
    "5": ("Z-score 标准化与异常值处理", action_zscore),
}
ANALYSIS_ACTIONS = {
    "1": ("描述性统计", action_descriptive),
    "2": ("数值字段频数分布", action_frequency),
    "3": ("相关系数计算", action_correlation),
}
EXPORT_ACTIONS = {
    "1": ("按字段拆分并导出 Excel", action_split_export_excel),
    "2": ("批量导出 CSV", action_batch_csv),
    "3": ("导出当前数据为 Excel", action_export_current_excel),
    "4": ("管理导出格式规则", action_manage_rules),
}
HISTORY_ACTIONS = {
    "1": ("查看历史记录列表", action_history_list),
    "2": ("查看历史记录详情", action_history_detail),
    "3": ("保存历史记录到文件", action_history_save),
    "4": ("加载历史记录文件", action_history_load),
    "5": ("清空历史记录", action_history_clear),
}
MODULES: Dict[str, Tuple[str, Dict[str, Tuple[str, Callable[[AppState], None]]]]] = {
    "1": ("数据导入", IMPORT_ACTIONS),
    "2": ("数据格式操作", FORMAT_ACTIONS),
    "3": ("数据内容清洗", CLEAN_ACTIONS),
    "4": ("统计分析", ANALYSIS_ACTIONS),
    "5": ("数据拆分与导出", EXPORT_ACTIONS),
    "6": ("操作历史", HISTORY_ACTIONS),
}


def show_main_menu() -> None:
    print_title("主菜单")
    for key, (title, _) in MODULES.items():
        print(f"  {key}. {title}")
    print("  0. 退出程序")
    print("（任意菜单中可输入 /menu 返回主菜单，或输入 /goto N 直接切换到模块 N）")


def run_submenu(title: str, actions: Dict[str, Tuple[str, Callable[[AppState], None]]], state: AppState) -> None:
    while True:
        print_title(title)
        for key, (label, _) in actions.items():
            print(f"  {key}. {label}")
        print("  0. 返回主菜单")
        choice = read_input("请输入操作编号: ").strip()
        if choice == "0":
            return
        if choice not in actions:
            print_error("无效的操作编号，请重新输入。")
            continue
        try:
            actions[choice][1](state)
        except (ValueError, TypeError, KeyError, IndexError, OSError) as exc:
            print_error(str(exc) or "操作失败，请检查输入。")


def main_loop(state: AppState) -> None:
    choice: Optional[str] = None
    while True:
        try:
            if choice is None:
                show_main_menu()
                choice = read_input("请输入功能编号: ").strip()
            if choice == "0":
                print_info("感谢使用，再见！")
                return
            if choice not in MODULES:
                print_error("无效的功能编号，请重新输入。")
                choice = None
                continue
            title, actions = MODULES[choice]
            run_submenu(title, actions, state)
            choice = None
        except JumpTo as jump:
            choice = jump.key
        except BackToMain:
            choice = None


def main() -> int:
    state = AppState()
    print_title("命令行数据预处理与分析工具")
    try:
        main_loop(state)
    except ExitProgram:
        print_info("输入已结束，程序退出。")
    except KeyboardInterrupt:
        print()
        print_info("程序已中断，退出。")
    return 0
