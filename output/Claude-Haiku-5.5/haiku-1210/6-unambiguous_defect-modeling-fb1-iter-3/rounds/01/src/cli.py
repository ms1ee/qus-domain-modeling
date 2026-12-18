"""Interactive command-line interface of the data preprocessing and analysis tool."""

from __future__ import annotations

import json
import os
from typing import Any, Callable, Dict, List, Optional, Sequence

import pandas as pd

from src import analysis
from src import data_processor as dp
from src import excel_io
from src import history
from src.data_processor import FormattingRule

OUTPUT_DIR = "output"
SESSION_HISTORY_FILE = "session_history.json"
DEFAULT_PREVIEW_ROWS = 10
MAX_PREVIEW_ROWS = 1000
SECTION_KEYS = ("1", "2", "3", "4", "5", "6")

MAIN_MENU_ITEMS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史"),
]

NUMBER_FORMAT_LABELS = {
    "decimal": "普通小数 (如 12.35)",
    "percent": "百分比 (如 12.35%)",
    "scientific": "科学计数法 (如 1.23e+01)",
}
TEXT_MARKING_LABELS = {
    "none": "不加标记",
    "double": '双引号  "文本"',
    "single": "单引号  '文本'",
    "minimal": "按需加引号 (CSV 风格)",
    "bracket": "方括号  [文本]",
}
DELIMITER_LABELS = {
    "1": "自动识别 (逗号/分号/空格/Tab)",
    "2": "逗号 ,",
    "3": "分号 ;",
    "4": "空格",
    "5": "Tab 制表符",
}
DELIMITER_VALUES = {"1": None, "2": ",", "3": ";", "4": " ", "5": "\t"}
STRING_MODE_LABELS = {
    "none": "不处理",
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "trim": "去除首尾空格并合并中间空格",
    "remove_spaces": "去除所有空格",
    "filter_special": "过滤特殊字符 (保留字母、数字、汉字、空格)",
}
FILL_LABELS = {
    "mean": "均值 (仅数值字段)",
    "median": "中位数 (仅数值字段)",
    "mode": "众数",
    "zero": "填充 0",
    "ffill": "前向填充",
    "bfill": "后向填充",
}
DATE_FORMAT_LABELS = {"1": "ISO 8601 (YYYY-MM-DD)", "2": "自定义格式 (如 %Y/%m/%d)"}
SEP_OPTIONS = {"1": ",", "2": ";", "3": "\t"}
SEP_LABELS = {"1": "逗号 ,", "2": "分号 ;", "3": "Tab 制表符"}
ENCODING_OPTIONS = {"1": "utf-8-sig", "2": "utf-8", "3": "gbk"}
ENCODING_LABELS = {"1": "utf-8-sig (Excel 兼容)", "2": "utf-8", "3": "gbk"}
CORRELATION_LABELS = {"pearson": "Pearson (皮尔逊)", "spearman": "Spearman (斯皮尔曼)"}


class BackToMain(Exception):
    """Raised when the user asks to return to the main menu."""


class GoTo(Exception):
    """Raised when the user jumps directly to another function (#编号)."""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


class AppState:
    """Shared state of the interactive session."""

    def __init__(self) -> None:
        self.file_path: Optional[str] = None
        self.sheet_names: List[str] = []
        self.datasets: Dict[str, pd.DataFrame] = {}
        self.current_sheet: Optional[str] = None
        self.df: Optional[pd.DataFrame] = None
        self.session = history.Session()
        self.output_dir = OUTPUT_DIR


# ---------------------------------------------------------------------------
# Input helpers (all user input is validated here)
# ---------------------------------------------------------------------------

def read_input(prompt: str) -> str:
    raw = input(prompt).strip()
    if raw.lower() == "m":
        raise BackToMain()
    if raw.startswith("#") and raw[1:] in SECTION_KEYS:
        raise GoTo(raw[1:])
    return raw


def ask_int(prompt: str, minimum: int, maximum: int, default: Optional[int] = None) -> int:
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if value < minimum or value > maximum:
            print(f"输入无效：请输入 {minimum} 到 {maximum} 之间的整数。")
            continue
        return value


def ask_float(prompt: str, minimum: Optional[float] = None, maximum: Optional[float] = None,
              default: Optional[float] = None) -> float:
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
            print(f"输入无效：请输入 {minimum} 到 {maximum} 之间的数字。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    while True:
        raw = read_input(prompt).lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y(是) 或 n(否)。")


def ask_choice(prompt: str, options: Dict[str, str], default: Optional[str] = None) -> str:
    print("可选项:")
    for key, label in options.items():
        print(f"  {key}. {label}")
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        if raw in options:
            return raw
        print("输入无效：请输入列表中的编号。")


def ask_text(prompt: str, default: str = "") -> str:
    raw = read_input(prompt)
    if raw == "":
        return default
    if raw == "-":
        return ""
    return raw


def ask_path(prompt: str) -> str:
    while True:
        raw = excel_io.normalize_path(read_input(prompt))
        if raw:
            return raw
        print("输入无效：路径不能为空。")


def _resolve_item(items: Sequence[Any], token: str) -> Any:
    for item in items:
        if str(item) == token:
            return item
    if token.isdigit():
        index = int(token) - 1
        if 0 <= index < len(items):
            return items[index]
    return None


def print_columns(columns: Sequence[Any]) -> None:
    print("字段列表:")
    for index, col in enumerate(columns, 1):
        print(f"  {index}. {col}")


def ask_column(df: pd.DataFrame, prompt: str, numeric_only: bool = False) -> str:
    candidates = list(df.columns)
    print_columns(candidates)
    while True:
        raw = read_input(prompt)
        col = _resolve_item(candidates, raw)
        if col is None:
            print("输入无效：请输入列表中存在的字段编号或名称。")
            continue
        if numeric_only and not analysis.is_numeric_column(df[col]):
            print(f"输入无效：字段 {col} 不是数值字段。")
            continue
        return col


def ask_columns(df: pd.DataFrame, prompt: str, exclude: Sequence[Any] = (),
                numeric_only: bool = False, min_count: int = 1,
                allow_all: bool = False) -> List[Any]:
    candidates = [c for c in df.columns if c not in exclude]
    print_columns(candidates)
    while True:
        raw = read_input(prompt)
        if raw == "" and allow_all:
            return list(candidates)
        tokens = [t.strip() for t in raw.replace("，", ",").split(",") if t.strip()]
        chosen: List[Any] = []
        error = None
        for token in tokens:
            col = _resolve_item(candidates, token)
            if col is None:
                error = f"字段不存在或不可选: {token}"
                break
            if numeric_only and not analysis.is_numeric_column(df[col]):
                error = f"字段 {token} 不是数值字段"
                break
            if col not in chosen:
                chosen.append(col)
        if error:
            print(f"输入无效：{error}")
            continue
        if len(chosen) < min_count:
            print(f"输入无效：至少需要选择 {min_count} 个字段。")
            continue
        return chosen


def ask_sheet(state: AppState) -> str:
    print("工作表列表:")
    for index, name in enumerate(state.sheet_names, 1):
        print(f"  {index}. {name}")
    while True:
        raw = read_input("请输入工作表编号或名称: ")
        sheet = _resolve_item(state.sheet_names, raw)
        if sheet is not None:
            return str(sheet)
        print("输入无效：请输入列表中存在的工作表编号或名称。")


def parse_connector(text: str) -> str:
    """Convert escape sequences in a connector: \\s -> space, \\t -> Tab."""
    return text.replace("\\t", "\t").replace("\\s", " ")


def print_dataframe(df: pd.DataFrame, max_rows: int = 20) -> None:
    if df.empty:
        print("(结果为空)")
        return
    print(df.head(max_rows).to_string())
    if len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")


def _fmt(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def print_stats(stats: Dict[str, Any]) -> None:
    for key, value in stats.items():
        if isinstance(value, dict):
            print(f"{key}:")
            for sub_key, sub_value in value.items():
                print(f"    {sub_key}: {_fmt(sub_value)}")
        elif isinstance(value, list):
            print(f"{key}: {', '.join(str(v) for v in value)}")
        else:
            print(f"{key}: {_fmt(value)}")


def current_df(state: AppState) -> Optional[pd.DataFrame]:
    if state.df is None:
        print("尚未加载数据，请先在【数据导入】中选择并导入工作表。")
    return state.df


def offer_save_dataframe(state: AppState, df: pd.DataFrame, name: str, operation: str) -> None:
    if not ask_yes_no("是否将结果保存到输出目录? (y/n): ", default=False):
        return
    fmt_choice = ask_choice("请选择保存格式: ", {"1": "Excel (.xlsx)", "2": "CSV (.csv)"}, default="1")
    fmt = "xlsx" if fmt_choice == "1" else "csv"
    path = history.save_dataframe(df, state.output_dir, name, fmt, index=False)
    state.session.record(operation, f"保存结果: {name}", path)
    print(f"已保存: {path}")


def offer_save_json(state: AppState, obj: Any, name: str, operation: str) -> None:
    if not ask_yes_no("是否将结果保存为 JSON 文件? (y/n): ", default=False):
        return
    path = history.save_json_result(obj, state.output_dir, name)
    state.session.record(operation, f"保存结果: {name}", path)
    print(f"已保存: {path}")


def run_menu(state: AppState, title: str, items: Sequence[Sequence[str]],
             handlers: Dict[str, Callable[[AppState], None]]) -> None:
    """Generic sub-menu loop. Errors from operations are reported in Chinese and the menu continues."""
    while True:
        print(f"\n===== {title} =====")
        for key, label in items:
            print(f"  {key}. {label}")
        print("  0. 返回主菜单")
        print("  提示: 输入 m 返回主菜单，输入 #编号 直接跳转到其他功能 (如 #3)")
        choice = read_input("请选择操作编号: ")
        if choice == "0":
            return
        handler = handlers.get(choice)
        if handler is None:
            print("输入无效：请输入菜单中列出的编号。")
            continue
        try:
            handler(state)
        except (ValueError, KeyError, OSError, IndexError) as exc:
            message = str(exc).strip("'\"") or "未知错误"
            print(f"操作失败：{message}")


# ---------------------------------------------------------------------------
# 1. Data import
# ---------------------------------------------------------------------------

def load_sheet(state: AppState, name: str) -> pd.DataFrame:
    if name not in state.datasets:
        state.datasets[name] = excel_io.read_worksheet(state.file_path, name)
    state.current_sheet = name
    state.df = state.datasets[name].copy()
    return state.df


def _require_file(state: AppState) -> bool:
    if not state.file_path:
        print("尚未选择Excel文件，请先执行【选择Excel文件并读取工作表列表】。")
        return False
    return True


def import_file(state: AppState) -> None:
    raw = ask_path("请输入Excel文件路径 (.xlsx/.xls): ")
    path = excel_io.validate_excel_path(raw)
    sheets = excel_io.list_worksheets(path)
    state.file_path = path
    state.sheet_names = sheets
    state.datasets = {}
    state.current_sheet = None
    state.df = None
    print(f"文件包含 {len(sheets)} 个工作表:")
    for index, name in enumerate(sheets, 1):
        print(f"  {index}. {name}")
    state.session.record("数据导入", f"打开文件: {os.path.basename(path)}，工作表数 {len(sheets)}")


def import_single(state: AppState) -> None:
    if not _require_file(state):
        return
    name = ask_sheet(state)
    df = load_sheet(state, name)
    index = state.sheet_names.index(name) + 1
    info = excel_io.worksheet_info(name, index, df)
    print(f"已导入工作表 [{name}]: {info['rowCount']} 行, {info['columnCount']} 列")
    state.session.record("数据导入", f"导入工作表: {name}")


def import_all(state: AppState) -> None:
    if not _require_file(state):
        return
    for name in state.sheet_names:
        df = load_sheet(state, name) if name not in state.datasets else state.datasets[name]
        state.datasets[name] = df
        print(f"  工作表 [{name}]: {df.shape[0]} 行, {df.shape[1]} 列")
    first = state.sheet_names[0]
    load_sheet(state, first)
    print(f"批量导入完成，共 {len(state.sheet_names)} 个工作表；当前工作表为 [{first}]。")
    state.session.record("数据导入", f"批量导入 {len(state.sheet_names)} 个工作表")


def show_metadata(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    print(f"工作表: {state.current_sheet}  行数: {df.shape[0]}  列数: {df.shape[1]}")
    meta = dp.get_field_metadata(df)
    table = pd.DataFrame(meta)
    table.columns = ["字段名", "数据类型", "缺失比例"]
    table["缺失比例"] = table["缺失比例"].map(lambda v: f"{v:.2%}")
    print(table.to_string(index=False))


def preview_data(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    n = ask_int(f"请输入预览行数 (1-{MAX_PREVIEW_ROWS}, 默认 {DEFAULT_PREVIEW_ROWS}): ",
                1, MAX_PREVIEW_ROWS, default=DEFAULT_PREVIEW_ROWS)
    print(excel_io.preview_rows(df, n).to_string())


def restore_original(state: AppState) -> None:
    if state.current_sheet is None:
        print("尚未加载工作表。")
        return
    state.df = state.datasets[state.current_sheet].copy()
    print(f"已恢复工作表 [{state.current_sheet}] 的原始数据。")
    state.session.record("数据导入", f"恢复原始数据: {state.current_sheet}")


def section_import(state: AppState) -> None:
    run_menu(state, "数据导入", [
        ("1", "选择Excel文件并读取工作表列表"),
        ("2", "选择并导入单个工作表"),
        ("3", "批量导入全部工作表"),
        ("4", "查看数据元数据 (字段名/数据类型/缺失比例)"),
        ("5", "数据预览"),
        ("6", "恢复当前工作表原始数据"),
    ], {
        "1": import_file,
        "2": import_single,
        "3": import_all,
        "4": show_metadata,
        "5": preview_data,
        "6": restore_original,
    })


# ---------------------------------------------------------------------------
# 2. Data format operations
# ---------------------------------------------------------------------------

def format_row_to_column(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    key = ask_column(df, "请选择聚合关键字段 (编号或名称): ")
    values = ask_columns(df, "请选择需要汇总的字段 (逗号分隔，可多选): ", exclude=[key])
    connector = parse_connector(ask_text(
        "请输入连接符 (默认 ', '；输入 '-' 表示无，'\\s' 表示空格): ", default=", "))
    prefix = ask_text("请输入前缀 (无则直接回车): ")
    suffix = ask_text("请输入后缀 (无则直接回车): ")
    result = dp.row_to_column(df, key, values, connector, prefix, suffix)
    state.df = result
    print(f"行转列完成，结果 {result.shape[0]} 行 x {result.shape[1]} 列:")
    print_dataframe(result)
    state.session.record("数据格式操作", f"行转列: 关键字段 {key}, 汇总字段 {values}")


def format_column_to_row(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要拆分的字段 (编号或名称): ")
    delim_key = ask_choice("请选择分隔符: ", DELIMITER_LABELS, default="1")
    prefix = ask_text("请输入前缀 (无则直接回车): ")
    suffix = ask_text("请输入后缀 (无则直接回车): ")
    marking = ask_choice("请选择文本标记方式: ", TEXT_MARKING_LABELS, default="none")
    marking_mode = list(TEXT_MARKING_LABELS.keys())[list(TEXT_MARKING_LABELS.values()).index(
        TEXT_MARKING_LABELS[marking])]
    result = dp.column_to_row(df, column, DELIMITER_VALUES[delim_key], prefix, suffix, marking_mode)
    state.df = result
    print(f"列转行完成，结果 {result.shape[0]} 行:")
    print_dataframe(result)
    state.session.record("数据格式操作", f"列转行: 字段 {column}")


def format_map_values(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要替换枚举值的字段 (编号或名称): ")
    path = ask_path("请输入映射表路径 (.xlsx/.csv，第一列为原值，第二列为新值): ")
    mapping = dp.load_mapping_table(path)
    result = dp.map_values(df, column, mapping)
    changed = int((result[column].astype(str) != df[column].astype(str)).sum())
    state.df = result
    print(f"枚举值替换完成，共替换 {changed} 个单元格。")
    state.session.record("数据格式操作", f"枚举值替换: 字段 {column}, 映射表 {os.path.basename(path)}")


def format_numeric(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    columns = ask_columns(df, "请选择需要格式化的数值字段 (逗号分隔): ", numeric_only=True)
    places = ask_int("请输入小数位数 (0-10, 默认 2): ", 0, dp.MAX_DECIMAL_PLACES, default=2)
    number_format = ask_choice("请选择数字格式: ", NUMBER_FORMAT_LABELS, default="decimal")
    result = df
    for col in columns:
        result = dp.format_numeric(result, col, places, number_format)
    state.df = result
    print("数值格式化完成:")
    print_dataframe(result)
    state.session.record("数据格式操作", f"数值格式化: 字段 {columns}, {number_format}, {places}位小数")


def format_date(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择日期字段 (编号或名称): ")
    choice = ask_choice("请选择日期格式: ", DATE_FORMAT_LABELS, default="1")
    if choice == "1":
        fmt = "iso"
    else:
        fmt = ask_text("请输入自定义日期格式 (如 %Y/%m/%d): ")
        if not fmt:
            print("输入无效：自定义格式不能为空。")
            return
    result = dp.standardize_dates(df, column, fmt)
    state.df = result
    print("日期标准化完成:")
    print_dataframe(result)
    state.session.record("数据格式操作", f"日期标准化: 字段 {column}, 格式 {fmt}")


def format_string(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要处理的字段 (编号或名称): ")
    mode = ask_choice("请选择字符串处理方式: ", STRING_MODE_LABELS, default="none")
    result = dp.string_process(df, column, mode)
    state.df = result
    print("字符串处理完成:")
    print_dataframe(result)
    state.session.record("数据格式操作", f"字符串处理: 字段 {column}, 方式 {mode}")


def section_format(state: AppState) -> None:
    run_menu(state, "数据格式操作", [
        ("1", "行转列 (聚合关键字段 + 汇总字段)"),
        ("2", "列转行 (自动识别分隔符，可加文本标记)"),
        ("3", "枚举值替换 (使用映射表)"),
        ("4", "数值格式化 (小数位数/百分比/科学计数法)"),
        ("5", "日期标准化 (ISO 8601 或自定义格式)"),
        ("6", "字符串处理 (大小写/去空格/过滤特殊字符)"),
    ], {
        "1": format_row_to_column,
        "2": format_column_to_row,
        "3": format_map_values,
        "4": format_numeric,
        "5": format_date,
        "6": format_string,
    })


# ---------------------------------------------------------------------------
# 3. Data content cleaning
# ---------------------------------------------------------------------------

def clean_missing_stats(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    stats = dp.missing_statistics(df)
    print("按字段统计:")
    fields = stats["fields"].copy()
    fields["missing_proportion"] = fields["missing_proportion"].map(lambda v: f"{v:.2%}")
    print(fields.to_string(index=False))
    print(f"\n按记录统计: 总记录数 {stats['total_records']}, "
          f"含缺失值的记录数 {stats['records_with_missing']}, "
          f"占比 {stats['record_missing_ratio']:.2%}")
    counts = stats["record_missing_counts"]
    affected = counts[counts > 0].head(20)
    if not affected.empty:
        print("含缺失值的记录 (行索引: 缺失字段数，最多显示 20 条):")
        for idx, count in affected.items():
            print(f"  行 {idx}: {count}")
    offer_save_dataframe(state, stats["fields"], f"{state.current_sheet}_missing_fields",
                         "数据内容清洗")


def clean_missing_delete(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    choice = ask_choice("请选择删除方式: ", {
        "1": "删除含缺失值的记录 (可指定参与判断的字段)",
        "2": "删除缺失比例超过阈值的字段",
    }, default="1")
    if choice == "1":
        columns = ask_columns(df, "请选择参与判断的字段 (逗号分隔，直接回车表示全部字段): ",
                              allow_all=True)
        result = dp.remove_missing_records(df, columns)
        print(f"已删除 {len(df) - len(result)} 条记录，剩余 {len(result)} 条。")
        state.session.record("数据内容清洗", f"删除缺失记录: 字段 {columns}")
    else:
        threshold = ask_float("请输入缺失比例阈值 (0-1, 默认 0.5): ", 0, 1, default=0.5)
        result = dp.remove_missing_fields(df, threshold)
        dropped = [c for c in df.columns if c not in result.columns]
        print(f"已删除 {len(dropped)} 个字段: {dropped}")
        state.session.record("数据内容清洗", f"删除缺失字段: 阈值 {threshold}, 字段 {dropped}")
    state.df = result


def clean_missing_fill(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要填充缺失值的字段 (编号或名称): ")
    method = ask_choice("请选择填充方式: ", FILL_LABELS, default="median")
    result = dp.handle_missing_values_fill(df, column, method)
    state.df = result
    print(f"字段 {column} 的缺失值已使用 [{FILL_LABELS[method]}] 填充。")
    state.session.record("数据内容清洗", f"缺失值填充: 字段 {column}, 方式 {method}")


def clean_iqr(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段进行 IQR 异常值检测 (编号或名称): ", numeric_only=True)
    lower, upper = analysis.iqr_bounds(df[column])
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"IQR 正常范围: [{lower:.4f}, {upper:.4f}]")
    print(f"检测到异常值 {len(outliers)} 条 ({len(outliers) / max(len(df), 1):.2%}).")
    if not outliers.empty:
        print_dataframe(outliers, max_rows=20)
    state.session.record("数据内容清洗", f"IQR异常值检测: 字段 {column}, 异常值 {len(outliers)} 条")
    offer_save_dataframe(state, outliers, f"{column}_iqr_outliers", "数据内容清洗")


def clean_zscore(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段进行 Z-score 转换 (编号或名称): ", numeric_only=True)
    threshold = ask_float("请输入 Z-score 阈值 (默认 3.0): ", 0.0001, None, default=3.0)
    result = dp.zscore_normalize(df, column)
    count = len(analysis.detect_outliers_zscore(df, column, threshold))
    state.df = result
    print(f"已新增列 {column}_zscore。按阈值 {threshold} 判定的异常值 {count} 条。")
    state.session.record("数据内容清洗", f"Z-score转换: 字段 {column}, 阈值 {threshold}")


def clean_outlier_handle(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段 (编号或名称): ", numeric_only=True)
    method = ask_choice("请选择异常值检测算法: ", {"iqr": "IQR 四分位距", "zscore": "Z-score"},
                        default="iqr")
    threshold = None
    if method == "zscore":
        threshold = ask_float("请输入 Z-score 阈值 (默认 3.0): ", 0.0001, None, default=3.0)
    mode = ask_choice("请选择异常值处理方式: ", {
        "mark": "标记异常值 (新增标记列)",
        "replace": "使用中位数替换",
        "remove": "删除异常记录",
    }, default="mark")
    result, count = dp.handle_outliers(df, column, method, threshold, mode)
    state.df = result
    print(f"检测到异常值 {count} 条，处理方式: {mode}，当前 {len(result)} 条记录。")
    state.session.record("数据内容清洗", f"异常值处理: 字段 {column}, 算法 {method}, 方式 {mode}")


def section_clean(state: AppState) -> None:
    run_menu(state, "数据内容清洗", [
        ("1", "缺失值统计 (按字段/记录)"),
        ("2", "缺失值删除"),
        ("3", "缺失值填充"),
        ("4", "IQR 异常值检测"),
        ("5", "Z-score 标准化转换"),
        ("6", "异常值处理 (标记/替换/删除)"),
    ], {
        "1": clean_missing_stats,
        "2": clean_missing_delete,
        "3": clean_missing_fill,
        "4": clean_iqr,
        "5": clean_zscore,
        "6": clean_outlier_handle,
    })


# ---------------------------------------------------------------------------
# 4. Statistical analysis
# ---------------------------------------------------------------------------

def stats_descriptive(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要统计的字段 (编号或名称): ")
    stats = analysis.get_descriptive_stats(df, column)
    print(f"字段 {column} 的描述性统计:")
    print_stats(stats)
    state.session.record("统计分析", f"描述性统计: 字段 {column}")
    offer_save_json(state, {"field": str(column), "statistics": stats},
                    f"{column}_descriptive", "统计分析")


def stats_distribution(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段 (编号或名称): ", numeric_only=True)
    method_key = ask_choice("请选择分箱方式: ", {
        "1": "等宽分箱 (equal width)",
        "2": "等频分箱 (equal frequency)",
    }, default="1")
    method = "equal_width" if method_key == "1" else "equal_frequency"
    bins = ask_int(f"请输入分箱数量 ({analysis.MIN_BINS}-{analysis.MAX_BINS}, 默认 10): ",
                   analysis.MIN_BINS, analysis.MAX_BINS, default=10)
    table = analysis.frequency_distribution(df, column, method, bins)
    print(table.to_string(index=False))
    state.session.record("统计分析", f"频数分布: 字段 {column}, {method}, {bins} 箱")
    offer_save_dataframe(state, table, f"{column}_distribution", "统计分析")


def stats_correlation(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    columns = ask_columns(df, "请选择至少 2 个数值字段 (逗号分隔): ", numeric_only=True, min_count=2)
    method = ask_choice("请选择相关系数方法: ", CORRELATION_LABELS, default="pearson")
    matrix = analysis.correlation_matrix(df, columns, method)
    print(f"{CORRELATION_LABELS[method]} 相关系数矩阵:")
    print(matrix.round(4).to_string())
    state.session.record("统计分析", f"相关性分析: 字段 {columns}, {method}")
    result_table = matrix.reset_index().rename(columns={"index": "field"})
    offer_save_dataframe(state, result_table, "correlation", "统计分析")


def section_stats(state: AppState) -> None:
    run_menu(state, "统计分析", [
        ("1", "描述性统计 (数值: 均值/中位数/标准差/极差/四分位数; 分类: 频数/众数)"),
        ("2", "数值字段频数分布 (等宽/等频分箱)"),
        ("3", "字段间相关系数 (Pearson/Spearman)"),
    ], {
        "1": stats_descriptive,
        "2": stats_distribution,
        "3": stats_correlation,
    })


# ---------------------------------------------------------------------------
# 5. Data splitting and export
# ---------------------------------------------------------------------------

def _ask_formatting_rule() -> FormattingRule:
    places = ask_int("请输入小数位数 (0-10, 默认 2): ", 0, dp.MAX_DECIMAL_PLACES, default=2)
    number_format = ask_choice("请选择数字格式: ", NUMBER_FORMAT_LABELS, default="decimal")
    date_choice = ask_choice("请选择日期格式: ", DATE_FORMAT_LABELS, default="1")
    if date_choice == "1":
        date_format = "iso"
    else:
        date_format = ask_text("请输入自定义日期格式 (如 %Y/%m/%d): ") or "iso"
    string_mode = ask_choice("请选择字符串处理方式: ", STRING_MODE_LABELS, default="none")
    return FormattingRule(decimal_places=places, number_format=number_format,
                          date_format=date_format, string_mode=string_mode)


def _base_name(state: AppState) -> str:
    file_part = os.path.splitext(os.path.basename(state.file_path or "data"))[0]
    return f"{file_part}_{state.current_sheet or 'sheet'}"


def split_excel(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择拆分字段 (编号或名称): ")
    output_dir = ask_text(f"请输入输出目录 (默认 {OUTPUT_DIR}): ", default=OUTPUT_DIR)
    rule = None
    if ask_yes_no("是否应用格式化规则到导出数据? (y/n): ", default=False):
        rule = _ask_formatting_rule()
    paths = excel_io.export_split_excel(df, column, output_dir, _base_name(state), rule)
    print(f"已按字段 {column} 拆分导出 {len(paths)} 个 Excel 文件:")
    for path in paths:
        print(f"  {path}")
    state.session.record("数据拆分与导出", f"拆分导出Excel: 字段 {column}, {len(paths)} 个文件",
                         output_dir)


def split_csv(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    mode = ask_choice("请选择导出方式: ", {"1": "导出整个数据集", "2": "按字段拆分导出"}, default="1")
    sep_key = ask_choice("请选择 CSV 分隔符: ", SEP_LABELS, default="1")
    encoding_key = ask_choice("请选择文件编码: ", ENCODING_LABELS, default="1")
    output_dir = ask_text(f"请输入输出目录 (默认 {OUTPUT_DIR}): ", default=OUTPUT_DIR)
    sep = SEP_OPTIONS[sep_key]
    encoding = ENCODING_OPTIONS[encoding_key]
    if mode == "1":
        path = os.path.join(output_dir, f"{_base_name(state)}.csv")
        excel_io.export_csv(df, path, sep, encoding)
        print(f"已导出 CSV: {path}")
        state.session.record("数据拆分与导出", "导出CSV: 整个数据集", path)
    else:
        column = ask_column(df, "请选择拆分字段 (编号或名称): ")
        paths = excel_io.export_split_csv(df, column, output_dir, _base_name(state), sep, encoding)
        print(f"已按字段 {column} 拆分导出 {len(paths)} 个 CSV 文件:")
        for path in paths:
            print(f"  {path}")
        state.session.record("数据拆分与导出", f"拆分导出CSV: 字段 {column}, {len(paths)} 个文件",
                             output_dir)


def section_split(state: AppState) -> None:
    run_menu(state, "数据拆分与导出", [
        ("1", "按字段值拆分并导出为独立 Excel 文件 (工作表以字段值命名)"),
        ("2", "批量导出 CSV (整体或按字段拆分)"),
    ], {
        "1": split_excel,
        "2": split_csv,
    })


# ---------------------------------------------------------------------------
# 6. Operation history
# ---------------------------------------------------------------------------

def history_view(state: AppState) -> None:
    for line in history.format_entries(state.session.entries):
        print(line)


def history_save_current(state: AppState) -> None:
    df = current_df(state)
    if df is None:
        return
    fmt_choice = ask_choice("请选择保存格式: ", {"1": "Excel (.xlsx)", "2": "CSV (.csv)"}, default="1")
    fmt = "xlsx" if fmt_choice == "1" else "csv"
    name = ask_text("请输入文件名 (不含扩展名，默认 current_data): ", default="current_data")
    path = history.save_dataframe(df, state.output_dir, name, fmt, index=False)
    state.session.record("操作历史", f"保存当前数据: {name}", path)
    print(f"已保存: {path}")


def history_load_result(state: AppState) -> None:
    files = history.list_result_files(state.output_dir)
    if files:
        print(f"输出目录 {state.output_dir} 中的结果文件:")
        for index, path in enumerate(files, 1):
            print(f"  {index}. {os.path.basename(path)}")
    else:
        print(f"输出目录 {state.output_dir} 中暂无结果文件。")
    raw = read_input("请输入结果文件编号或完整路径: ")
    if raw.isdigit() and files and 1 <= int(raw) <= len(files):
        path = files[int(raw) - 1]
    else:
        path = excel_io.normalize_path(raw)
    if not path:
        raise ValueError("文件路径不能为空。")
    df = history.load_result_file(path)
    state.df = df
    print(f"已加载结果文件 {os.path.basename(path)}: {df.shape[0]} 行, {df.shape[1]} 列")
    print_dataframe(df)
    state.session.record("操作历史", f"加载结果文件: {os.path.basename(path)}", path)


def history_load_session(state: AppState) -> None:
    path = ask_path("请输入历史记录 JSON 文件路径: ")
    entries = history.load_history(path)
    print(f"历史记录文件共 {len(entries)} 条记录:")
    for line in history.format_entries(entries):
        print(line)


def history_save_session(state: AppState) -> None:
    name = ask_text("请输入历史记录文件名 (不含扩展名，默认 session_history): ",
                    default="session_history")
    path = os.path.join(state.output_dir, f"{history._safe_name(name)}.json")
    state.session.save(path)
    state.session.record("操作历史", "保存会话历史记录", path)
    print(f"历史记录已保存: {path}")


def section_history(state: AppState) -> None:
    run_menu(state, "操作历史", [
        ("1", "查看操作历史记录"),
        ("2", "保存当前数据到文件"),
        ("3", "加载已保存的结果文件"),
        ("4", "保存会话历史记录 (JSON)"),
        ("5", "查看历史记录 JSON 文件"),
    ], {
        "1": history_view,
        "2": history_save_current,
        "3": history_load_result,
        "4": history_save_session,
        "5": history_load_session,
    })


# ---------------------------------------------------------------------------
# Main loop and navigation
# ---------------------------------------------------------------------------

SECTIONS: Dict[str, Callable[[AppState], None]] = {
    "1": section_import,
    "2": section_format,
    "3": section_clean,
    "4": section_stats,
    "5": section_split,
    "6": section_history,
}


def print_main_menu() -> None:
    print("\n==============================================")
    print("       命令行数据预处理与分析工具 - 主菜单")
    print("==============================================")
    for key, label in MAIN_MENU_ITEMS:
        print(f"  {key}. {label}")
    print("  0. 退出程序")
    print("  提示: 在任意子菜单输入 m 返回主菜单，输入 #编号 直接跳转 (如 #4)")


def run_section(state: AppState, key: str) -> None:
    current = key
    while True:
        try:
            SECTIONS[current](state)
            return
        except BackToMain:
            return
        except GoTo as jump:
            current = jump.target


def _save_session(state: AppState) -> None:
    path = os.path.join(state.output_dir, SESSION_HISTORY_FILE)
    try:
        state.session.save(path)
    except OSError as exc:
        print(f"警告：无法保存历史记录: {exc}")


def main() -> None:
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具。")
    try:
        while True:
            print_main_menu()
            try:
                choice = read_input("请选择功能编号: ")
            except GoTo as jump:
                choice = jump.target
            except BackToMain:
                continue
            if choice == "0":
                _save_session(state)
                print("感谢使用，再见！")
                return
            if choice in SECTIONS:
                run_section(state, choice)
            else:
                print("输入无效：请输入主菜单中列出的编号。")
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
        _save_session(state)
