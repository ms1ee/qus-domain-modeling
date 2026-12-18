"""交互式命令行界面：菜单系统、功能操作与导航控制。"""
from __future__ import annotations

import os
from typing import Callable, List, Optional, Tuple

import pandas as pd

from . import analysis, data_loader, data_processor, splitter, transform
from .history import HistoryManager
from .utils import (
    NavigationRequest,
    ask,
    ask_choice,
    ask_column,
    ask_columns,
    ask_int,
    ask_yes_no,
    print_dict,
    print_df,
    print_error,
    print_info,
    print_title,
)

DATE_FORMAT_OPTIONS = [
    ("YYYY-MM-DD", "%Y-%m-%d"),
    ("YYYY/MM/DD", "%Y/%m/%d"),
    ("YYYY年MM月DD日", "%Y年%m月%d日"),
    ("YYYYMMDD", "%Y%m%d"),
]
NUMBER_MODE_OPTIONS = [
    ("小数位数保留（保持数值）", "decimal"),
    ("百分比格式（文本）", "percent"),
    ("科学计数法（文本）", "scientific"),
]
STRING_MODE_OPTIONS = [
    ("转大写", "upper"),
    ("转小写", "lower"),
    ("首字母大写", "title"),
    ("去除首尾空格并合并中间空格", "trim"),
    ("去除所有空格", "remove_spaces"),
    ("过滤特殊字符（保留字母、数字、汉字、下划线）", "remove_special"),
]
FILL_OPTIONS = [
    ("均值（仅数值字段）", "mean"),
    ("中位数（仅数值字段）", "median"),
    ("众数", "mode"),
    ("填充0（仅数值字段）", "zero"),
    ("前向填充", "ffill"),
    ("后向填充", "bfill"),
]
DELIMITER_OPTIONS = [
    ("逗号 ,", ","),
    ("分号 ;", ";"),
    ("换行符", "\n"),
    ("空格", " "),
    ("竖线 |", "|"),
    ("自定义", None),
]
TEXT_MARK_OPTIONS = [
    ("单引号 '", "single"),
    ("双引号 \"", "double"),
    ("不加文本标记", "none"),
]
OUTLIER_HANDLE_OPTIONS = [
    ("标记异常值（新增异常标记列）", "mark"),
    ("替换为边界值（缩尾处理）", "replace"),
    ("删除异常值所在记录", "delete"),
]
DISTRIBUTION_OPTIONS = [("等宽分箱", "width"), ("等频分箱", "frequency")]
CORRELATION_OPTIONS = [("Pearson", "pearson"), ("Spearman", "spearman")]


class AppState:
    """应用全局状态：已导入的工作簿、当前工作数据、历史记录与格式规则。"""

    def __init__(self) -> None:
        self.file_path: Optional[str] = None
        self.sheets: dict = {}
        self.active_sheet: Optional[str] = None
        self.df: Optional[pd.DataFrame] = None
        self.history = HistoryManager()
        self.format_config: dict = {}
        self.preview_rows: int = 5


def _require_data(state: AppState) -> bool:
    if state.df is None:
        print_error("尚未导入数据，请先在【数据导入】中导入 Excel 文件。")
        return False
    return True


def _choose_delimiter() -> str:
    idx = ask_choice("请选择分隔符", [label for label, _ in DELIMITER_OPTIONS])
    value = DELIMITER_OPTIONS[idx][1]
    if value is None:
        value = ask("请输入自定义分隔符: ")
    return value


def _commit(state: AppState, operation: str, summary: str,
            result: pd.DataFrame, ask_apply: bool = True) -> None:
    """记录历史、展示结果，并按需将结果应用为当前工作数据。"""
    state.history.add(operation, summary, result.copy())
    print_info(f"{operation}完成：结果共 {len(result)} 行 {result.shape[1]} 列，已记入历史记录。")
    print_df(result, max_rows=state.preview_rows)
    if ask_apply and ask_yes_no("是否将结果应用为当前工作数据？", default=True):
        state.df = result
        print_info("已应用为当前工作数据。")


def _numeric_count(df: pd.DataFrame) -> int:
    return len(analysis._numeric_series.__globals__["pd"].Index(
        [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])
         and not pd.api.types.is_bool_dtype(df[c])]))


def run_submenu(title: str, items: List[Tuple[str, Callable[[], None]]]) -> None:
    """通用子菜单循环。输入 0 返回上一级；导航指令通过异常向上传递。"""
    while True:
        print_title(title)
        for i, (label, _) in enumerate(items, 1):
            print(f"  {i}. {label}")
        print("  0. 返回")
        print("  导航：!1~!5 直接切换功能 | !h 历史记录 | !m 返回主菜单 | !q 退出")
        raw = ask("请选择操作编号: ")
        if raw == "0":
            return
        if not raw.isdigit() or not 1 <= int(raw) <= len(items):
            print_error(f"请输入 0 到 {len(items)} 之间的有效编号。")
            continue
        action = items[int(raw) - 1][1]
        try:
            action()
        except NavigationRequest:
            raise
        except Exception as exc:  # 保证单个操作失败不会导致程序退出
            print_error(f"操作失败：{exc}")


# ---------------------------------------------------------------- 1. 数据导入

def action_load_file(state: AppState) -> None:
    raw = ask("请输入 Excel 文件路径（.xlsx/.xls，可直接拖入文件）: ")
    path = data_loader.validate_excel_path(raw)
    names = data_loader.list_sheet_names(path)
    print_info(f"检测到 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    if len(names) == 1:
        selected = names
    else:
        mode = ask_choice("请选择导入方式", ["导入单个工作表", "批量导入全部工作表"])
        if mode == 0:
            idx = ask_choice("请选择要导入的工作表", names)
            selected = [names[idx]]
        else:
            selected = names
    sheets = data_loader.read_sheets(path, selected)
    state.file_path = path
    state.sheets = sheets
    state.active_sheet = selected[0]
    state.df = sheets[selected[0]]
    rows, cols = state.df.shape
    print_info(f"已导入 {len(sheets)} 个工作表，当前工作表：{selected[0]}（{rows} 行 × {cols} 列）。")


def action_switch_sheet(state: AppState) -> None:
    if not state.sheets:
        print_error("尚未批量导入任何工作表，请先导入 Excel 文件。")
        return
    names = list(state.sheets.keys())
    idx = ask_choice("请选择要切换的工作表", names)
    state.active_sheet = names[idx]
    state.df = state.sheets[names[idx]]
    print_info(f"已切换到工作表：{names[idx]}（注意：未保存的处理结果已被替换）。")


def action_metadata(state: AppState) -> None:
    if not _require_data(state):
        return
    print_info(f"当前工作表：{state.active_sheet or '（未命名）'}，共 {len(state.df)} 行 {state.df.shape[1]} 列。")
    print_df(data_loader.get_metadata(state.df), max_rows=1000)


def action_preview(state: AppState) -> None:
    if not _require_data(state):
        return
    n = ask_int("请输入预览行数（1-1000，直接回车默认 %d）: " % state.preview_rows,
                default=state.preview_rows, min_value=1, max_value=1000)
    state.preview_rows = n
    print_df(data_loader.preview_data(state.df, n), max_rows=n)


def import_menu(state: AppState) -> None:
    run_submenu("1. 数据导入", [
        ("导入 Excel 文件（单个或批量工作表）", lambda: action_load_file(state)),
        ("切换当前工作表", lambda: action_switch_sheet(state)),
        ("查看数据元信息（字段名、类型、缺失比例）", lambda: action_metadata(state)),
        ("数据预览（前 N 行）", lambda: action_preview(state)),
    ])


# ---------------------------------------------------------------- 2. 数据格式操作

def action_row_to_column(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    key = ask_column(df, "请选择聚合关键字段（分组依据）: ")
    value = ask_column(df, "请选择需要汇总的值字段: ")
    delimiter = _choose_delimiter()
    connector = ask("请输入关键字与汇总值之间的连接符（直接回车默认 ': '）: ", allow_empty=True) or ": "
    prefix = ask("请输入每个值的前缀文本（可留空）: ", allow_empty=True)
    suffix = ask("请输入每个值的后缀文本（可留空）: ", allow_empty=True)
    result = transform.row_to_column(df, key, value, delimiter=delimiter,
                                     connector=connector, prefix=prefix, suffix=suffix)
    _commit(state, "行转列", f"按[{key}]聚合[{value}]，分隔符'{delimiter}'",
            result, ask_apply=False)


def action_column_to_row(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    column = ask_column(df, "请选择需要按行转换的字段: ")
    mark_idx = ask_choice("请选择文本标记方式（行模式）", [label for label, _ in TEXT_MARK_OPTIONS])
    text_mark = TEXT_MARK_OPTIONS[mark_idx][1]
    prefix = ask("请输入每行的前缀文本（可留空）: ", allow_empty=True)
    suffix = ask("请输入每行的后缀文本（可留空）: ", allow_empty=True)
    joined = ask_yes_no("是否将所有行合并为一个文本（使用分隔符）？", default=False)
    delimiter = _choose_delimiter() if joined else ","
    result = transform.column_to_row(df, column, text_mark=text_mark, prefix=prefix,
                                     suffix=suffix, delimiter=delimiter, joined=joined)
    _commit(state, "列转行", f"字段[{column}]逐行转换，标记={text_mark}",
            result, ask_apply=False)


def transform_menu(state: AppState) -> None:
    run_submenu("2.1 行列转换", [
        ("行转列（分组聚合）", lambda: action_row_to_column(state)),
        ("列转行（逐行模式，支持文本标记）", lambda: action_column_to_row(state)),
    ])


def configure_format_rules(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    cfg = dict(state.format_config)

    if ask_yes_no("是否导入枚举值映射表（第一列原值，第二列新值）？", default=False):
        path = ask("请输入映射表文件路径（.xlsx/.xls/.csv）: ")
        mapping = data_processor.load_mapping_file(path)
        column = ask_column(df, "请选择应用映射的字段: ")
        cfg["mapping"] = mapping
        cfg["mapping_column"] = column
        print_info(f"已加载映射规则 {len(mapping)} 条，作用字段：{column}")

    if ask_yes_no("是否配置数值格式化？", default=True):
        if _numeric_fields_exist(df):
            cfg["number_columns"] = ask_columns(df, "请选择需要格式化的数值字段: ", numeric=True)
            cfg["decimals"] = ask_int("请输入小数位数（0-10，直接回车默认 2）: ",
                                      default=2, min_value=0, max_value=10)
            idx = ask_choice("请选择数值格式", [label for label, _ in NUMBER_MODE_OPTIONS])
            cfg["number_mode"] = NUMBER_MODE_OPTIONS[idx][1]
        else:
            print_info("当前数据没有数值字段，已跳过数值格式化配置。")

    if ask_yes_no("是否配置日期标准化？", default=True):
        cfg["date_columns"] = ask_columns(df, "请选择日期字段: ")
        idx = ask_choice("请选择目标日期格式", [label for label, _ in DATE_FORMAT_OPTIONS])
        cfg["date_format"] = DATE_FORMAT_OPTIONS[idx][1]

    if ask_yes_no("是否配置字符串处理？", default=True):
        cfg["string_columns"] = ask_columns(df, "请选择字符串字段: ")
        idx = ask_choice("请选择字符串处理方式", [label for label, _ in STRING_MODE_OPTIONS])
        cfg["string_mode"] = STRING_MODE_OPTIONS[idx][1]

    state.format_config = cfg
    print_info("格式规则已保存，可通过【应用格式规则到当前数据】或导出时使用。")
    print_dict({k: v for k, v in cfg.items() if k != "mapping"})


def _numeric_fields_exist(df: pd.DataFrame) -> bool:
    return any(pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
               for c in df.columns)


def apply_format_rules_action(state: AppState) -> None:
    if not _require_data(state):
        return
    if not state.format_config:
        print_error("尚未配置格式规则，请先执行【配置格式规则】。")
        return
    result = data_processor.apply_formatting(state.df, state.format_config)
    _commit(state, "应用格式规则", "按已配置的格式规则处理当前数据", result, ask_apply=True)


def enum_replace_action(state: AppState) -> None:
    if not _require_data(state):
        return
    path = ask("请输入映射表文件路径（.xlsx/.xls/.csv）: ")
    mapping = data_processor.load_mapping_file(path)
    column = ask_column(state.df, "请选择需要替换枚举值的字段: ")
    result = data_processor.enum_replace(state.df, column, mapping)
    _commit(state, "枚举值替换", f"字段[{column}]，映射{len(mapping)}条", result, ask_apply=True)


def format_menu(state: AppState) -> None:
    run_submenu("2. 数据格式操作", [
        ("行列转换（行转列 / 列转行）", lambda: transform_menu(state)),
        ("配置格式规则（映射/数值/日期/字符串）", lambda: configure_format_rules(state)),
        ("应用格式规则到当前数据", lambda: apply_format_rules_action(state)),
        ("枚举值替换（使用映射表）", lambda: enum_replace_action(state)),
    ])


# ---------------------------------------------------------------- 3. 数据内容清洗

def action_missing_stats(state: AppState) -> None:
    if not _require_data(state):
        return
    field_df, record_df = data_processor.missing_statistics(state.df)
    print_info("字段维度缺失统计：")
    print_df(field_df, max_rows=1000)
    print_info("记录维度缺失统计：")
    print_df(record_df, max_rows=1000)
    state.history.add("缺失值统计", f"共 {len(state.df)} 条记录", field_df.copy())


def action_drop_missing(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    scope = ask_choice("请选择删除范围", ["删除所有字段中含缺失值的记录", "仅针对指定字段删除缺失记录"])
    columns = None
    if scope == 1:
        columns = ask_columns(df, "请选择用于判断缺失的字段: ")
    before = len(df)
    result = data_processor.drop_missing_rows(df, columns)
    _commit(state, "删除缺失值", f"删除 {before - len(result)} 条记录", result, ask_apply=True)


def action_fill_missing(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    column = ask_column(df, "请选择需要填充缺失值的字段: ")
    idx = ask_choice("请选择填充方式", [label for label, _ in FILL_OPTIONS])
    method = FILL_OPTIONS[idx][1]
    before = int(df[column].isna().sum())
    result = data_processor.handle_missing_values_fill(df, column, method)
    print_info(f"字段[{column}]缺失数：{before} -> {int(result[column].isna().sum())}")
    _commit(state, "填充缺失值", f"字段[{column}]，方式={method}", result, ask_apply=True)


def action_outlier_detect(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    column = ask_column(df, "请选择需要检测异常值的数值字段: ", numeric=True)
    q1, q3, lo, hi = analysis.outlier_bounds(df, column)
    print_info(f"IQR 统计：Q1={q1:.4f}, Q3={q3:.4f}, 下界={lo:.4f}, 上界={hi:.4f}")
    outliers = analysis.detect_outliers_iqr(df, column)
    print_info(f"检测到 {len(outliers)} 条异常记录。")
    print_df(outliers, max_rows=state.preview_rows)
    state.history.add("异常值检测", f"字段[{column}]，异常记录{len(outliers)}条", outliers.copy())


def action_zscore(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    column = ask_column(df, "请选择需要 Z-score 标准化的数值字段: ", numeric=True)
    z = analysis.zscore_normalize(df, column)
    result = df.copy()
    idx = ask_choice("请选择输出方式", ["新增标准化列", "替换原字段"])
    if idx == 0:
        result[f"{column}_zscore"] = z.to_numpy()
    else:
        result[column] = z.to_numpy()
    _commit(state, "Z-score标准化", f"字段[{column}]", result, ask_apply=True)


def action_outlier_handle(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    column = ask_column(df, "请选择需要处理异常值的数值字段: ", numeric=True)
    idx = ask_choice("请选择异常值处理方式", [label for label, _ in OUTLIER_HANDLE_OPTIONS])
    mode = OUTLIER_HANDLE_OPTIONS[idx][1]
    result = analysis.handle_outliers(df, column, mode)
    print_info(f"异常值处理完成，记录数：{len(df)} -> {len(result)}")
    _commit(state, "异常值处理", f"字段[{column}]，方式={mode}", result, ask_apply=True)


def cleaning_menu(state: AppState) -> None:
    run_submenu("3. 数据内容清洗", [
        ("缺失值统计（字段/记录维度）", lambda: action_missing_stats(state)),
        ("删除缺失值", lambda: action_drop_missing(state)),
        ("填充缺失值", lambda: action_fill_missing(state)),
        ("异常值检测（IQR）", lambda: action_outlier_detect(state)),
        ("Z-score 标准化", lambda: action_zscore(state)),
        ("异常值处理（标记/替换/删除）", lambda: action_outlier_handle(state)),
    ])


# ---------------------------------------------------------------- 4. 统计分析

def action_descriptive(state: AppState) -> None:
    if not _require_data(state):
        return
    column = ask_column(state.df, "请选择需要统计的字段: ")
    stats = analysis.get_descriptive_stats(state.df, column)
    print_info(f"字段[{column}]描述性统计：")
    print_dict(stats)
    state.history.add("描述性统计", f"字段[{column}]", stats)


def action_distribution(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    column = ask_column(df, "请选择需要分布分析的数值字段: ", numeric=True)
    idx = ask_choice("请选择分箱方式", [label for label, _ in DISTRIBUTION_OPTIONS])
    method = DISTRIBUTION_OPTIONS[idx][1]
    bins = ask_int("请输入分箱数（2-100，直接回车默认 10）: ", default=10, min_value=2, max_value=100)
    table = analysis.frequency_distribution(df, column, bins=bins, method=method)
    print_info(f"字段[{column}]频数分布表：")
    print_df(table, max_rows=1000)
    state.history.add("频数分布", f"字段[{column}]，{bins}箱，{method}", table.copy())


def action_correlation(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    columns = ask_columns(df, "请选择参与相关分析的数值字段（至少两个）: ", numeric=True)
    if len(columns) < 2:
        print_error("相关性分析至少需要选择两个数值字段。")
        return
    idx = ask_choice("请选择相关系数方法", [label for label, _ in CORRELATION_OPTIONS])
    method = CORRELATION_OPTIONS[idx][1]
    corr = analysis.correlation_matrix(df, columns, method=method)
    table = corr.round(4).rename_axis("字段").reset_index()
    print_info(f"{CORRELATION_OPTIONS[idx][0]} 相关系数矩阵：")
    print_df(table, max_rows=1000)
    state.history.add("相关性分析", f"{method}，字段{len(columns)}个", table.copy())


def analysis_menu(state: AppState) -> None:
    run_submenu("4. 统计分析", [
        ("描述性统计（数值/分类字段）", lambda: action_descriptive(state)),
        ("数据分布分析（频数分布表）", lambda: action_distribution(state)),
        ("相关系数分析（Pearson/Spearman）", lambda: action_correlation(state)),
    ])


# ---------------------------------------------------------------- 5. 数据拆分与导出

def action_split_export(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    column = ask_column(df, "请选择用于拆分的分类字段: ")
    groups = splitter.split_by_column(df, column)
    print_info(f"按字段[{column}]共拆分为 {len(groups)} 组：")
    for label, part in groups.items():
        print(f"  {label}: {len(part)} 行")
    default_dir = os.getcwd()
    out_dir = ask(f"请输入输出目录（直接回车默认 {default_dir}）: ", allow_empty=True) or default_dir
    default_base = os.path.splitext(os.path.basename(state.file_path))[0] if state.file_path else "数据"
    base = ask(f"请输入输出文件名前缀（直接回车默认 {default_base}）: ", allow_empty=True) or default_base
    use_format = False
    if state.format_config:
        use_format = ask_yes_no("是否应用已配置的格式规则后导出？", default=True)
    paths = splitter.export_split(groups, out_dir, base,
                                  state.format_config if use_format else None)
    summary = pd.DataFrame({
        "分组": list(groups.keys()),
        "行数": [len(p) for p in groups.values()],
        "文件路径": paths,
    })
    print_info(f"导出完成，共生成 {len(paths)} 个 Excel 文件：")
    print_df(summary, max_rows=1000)
    state.history.add("数据拆分导出", f"字段[{column}]，{len(paths)}个文件", summary.copy())


def split_menu(state: AppState) -> None:
    run_submenu("5. 数据拆分与导出", [
        ("按分类字段拆分并导出为独立 Excel 文件", lambda: action_split_export(state)),
    ])


# ---------------------------------------------------------------- 6. 历史记录

def _show_entry_detail(state: AppState) -> None:
    if len(state.history) == 0:
        print_info("暂无历史记录。")
        return
    idx = ask_int(f"请输入历史序号（1-{len(state.history)}）: ",
                  min_value=1, max_value=len(state.history)) - 1
    entry = state.history.get(idx)
    print_info(f"[{entry.time}] {entry.operation}：{entry.summary}")
    if isinstance(entry.result, pd.DataFrame):
        print_df(entry.result, max_rows=1000)
    elif isinstance(entry.result, dict):
        print_dict(entry.result)
    else:
        print("(无结果数据)")


def _save_entry(state: AppState) -> None:
    if len(state.history) == 0:
        print_info("暂无历史记录。")
        return
    idx = ask_int(f"请输入要保存的历史序号（1-{len(state.history)}）: ",
                  min_value=1, max_value=len(state.history)) - 1
    path = ask("请输入保存路径（.xlsx 仅适用于表格结果，.pkl 适用于所有结果）: ")
    saved = state.history.save_result(idx, path)
    print_info(f"历史结果已保存到：{saved}")


def _load_entry(state: AppState) -> None:
    path = ask("请输入历史结果文件路径（.pkl）: ")
    idx = state.history.load_result(path)
    print_info(f"已加载历史结果为第 {idx + 1} 条记录。")


def history_menu(state: AppState) -> None:
    run_submenu("6. 操作历史记录", [
        ("查看历史记录列表", lambda: state.history.show()),
        ("查看某条历史结果详情", lambda: _show_entry_detail(state)),
        ("保存某条历史结果", lambda: _save_entry(state)),
        ("加载历史结果文件", lambda: _load_entry(state)),
    ])


# ---------------------------------------------------------------- 主菜单

MAIN_HANDLERS = {
    "1": import_menu,
    "2": format_menu,
    "3": cleaning_menu,
    "4": analysis_menu,
    "5": split_menu,
}


def print_main_menu() -> None:
    print_title("命令行数据预处理与分析工具")
    print("  1. 数据导入")
    print("  2. 数据格式操作")
    print("  3. 数据内容清洗")
    print("  4. 统计分析")
    print("  5. 数据拆分与导出")
    print("  6. 操作历史记录")
    print("  0. 退出程序")
    print("  导航：!1~!5 直接切换功能 | !h 历史记录 | !m 主菜单 | !q 退出")


def run_app() -> None:
    """程序主循环。"""
    state = AppState()
    pending: Optional[str] = None
    while True:
        try:
            if pending is None:
                print_main_menu()
                raw = ask("请选择功能编号: ")
                if raw == "0":
                    print_info("感谢使用，再见！")
                    return
                if raw not in ("1", "2", "3", "4", "5", "6"):
                    print_error("请输入 0 到 6 之间的有效编号。")
                    continue
                target = raw
            else:
                target = pending
                pending = None
            if target == "6":
                history_menu(state)
            else:
                MAIN_HANDLERS[target](state)
        except NavigationRequest as nav:
            if nav.target == "quit":
                print_info("感谢使用，再见！")
                return
            if nav.target == "main":
                pending = None
            elif nav.target == "history":
                pending = "6"
            elif nav.target in MAIN_HANDLERS:
                pending = nav.target
