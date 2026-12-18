"""Interactive command-line application: menus and workflows."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from src import analysis, data_io, data_processor, exporter
from src.cli_utils import (
    CATEGORIES,
    SwitchRequest,
    ask,
    ask_choice,
    ask_column,
    ask_columns,
    ask_int,
    ask_text,
    ask_yes_no,
    error,
    info,
    print_title,
)
from src.data_processor import FormattingRule, TransformationConfig
from src.history import HistoryEntry, OperationHistory

OUTPUT_DIR = "output"
EXIT_KEY = "exit"

DATE_FORMAT_OPTIONS: List[Tuple[str, str]] = [
    ("%Y-%m-%d", "%Y-%m-%d（如 2024-01-31）"),
    ("%Y/%m/%d", "%Y/%m/%d（如 2024/01/31）"),
    ("%Y年%m月%d日", "%Y年%m月%d日（如 2024年01月31日）"),
    ("%d/%m/%Y", "%d/%m/%Y（如 31/01/2024）"),
    ("custom", "自定义格式"),
]
NUMBER_FORMAT_OPTIONS: List[Tuple[str, str]] = [
    ("fixed", "普通小数"),
    ("percent", "百分比"),
    ("scientific", "科学计数法"),
]
STRING_MODE_OPTIONS: List[Tuple[str, str]] = [
    ("upper", "转大写"),
    ("lower", "转小写"),
    ("title", "首字母大写"),
    ("strip", "去除首尾空格"),
    ("remove_spaces", "去除所有空格"),
    ("filter_special", "过滤特殊字符"),
]
FILL_OPTIONS: List[Tuple[str, str]] = [
    ("mean", "均值"),
    ("median", "中位数"),
    ("mode", "众数"),
    ("zero", "零值"),
    ("ffill", "前向填充"),
    ("bfill", "后向填充"),
]
MARK_OPTIONS: List[Tuple[str, str]] = [
    ("single", "单引号 'value'"),
    ("double", '双引号 "value"'),
    ("none", "无标记"),
]
OUTLIER_MODE_OPTIONS: List[Tuple[str, str]] = [
    ("mark", "标记异常值（新增标记列）"),
    ("nan", "替换为缺失值"),
    ("clip", "截断至上下边界"),
    ("median", "替换为正常值中位数"),
]
BINNING_OPTIONS: List[Tuple[str, str]] = [
    ("equal_width", "等宽分箱"),
    ("equal_frequency", "等频分箱"),
]
CORR_OPTIONS: List[Tuple[str, str]] = [
    ("pearson", "Pearson 相关系数"),
    ("spearman", "Spearman 秩相关系数"),
]
META_LABELS = {
    "name": "字段名",
    "dataType": "数据类型",
    "missingCount": "缺失数量",
    "missingRatio": "缺失比例",
}


@dataclass
class AppState:
    workbook_path: Optional[str] = None
    sheets: Dict[str, pd.DataFrame] = field(default_factory=dict)
    sheet_names: List[str] = field(default_factory=list)
    current_sheet: Optional[str] = None
    df: Optional[pd.DataFrame] = None
    preview_rows: int = 5
    rule: FormattingRule = field(default_factory=FormattingRule)
    output_dir: str = OUTPUT_DIR
    history: OperationHistory = field(default_factory=lambda: OperationHistory(OUTPUT_DIR))


# ---------------------------------------------------------------------------
# Common helpers
# ---------------------------------------------------------------------------

def require_data(state: AppState) -> bool:
    if state.df is None:
        error("尚未导入数据，请先执行「数据导入」。")
        return False
    return True


def show_table(df: pd.DataFrame, title: str, rows: Optional[int] = None) -> None:
    limit = len(df) if rows is None else min(rows, len(df))
    print(f"{title}（显示 {limit}/{len(df)} 行）")
    if len(df.columns) == 0:
        print("（无字段）")
        return
    with pd.option_context("display.max_columns", None, "display.width", 200,
                           "display.max_colwidth", 40):
        print(df.head(limit).to_string(index=False))


def finish_operation(state: AppState, result: pd.DataFrame, operation: str) -> None:
    show_table(result, f"【{operation}】结果预览", state.preview_rows)
    print(f"结果共 {len(result)} 行、{len(result.columns)} 列。")
    if ask_yes_no("是否用该结果替换当前工作数据", default=True):
        state.df = result
        print("已更新当前工作数据。")
    if ask_yes_no("是否将结果保存为 Excel 文件", default=False):
        entry = state.history.save_result(result, operation)
        print(f"结果已保存: {entry.result_path}")
    else:
        state.history.record(operation, "")
        print("已记录到操作历史。")


def run_submenu(
    state: AppState,
    title: str,
    options: Sequence[Tuple[str, str]],
    actions: Dict[str, Callable[[AppState], None]],
) -> None:
    """Generic submenu loop. Returns when the user chooses 0 (back)."""
    while True:
        print_title(title)
        choice = ask_choice("请选择操作", options)
        if choice is None:
            return
        try:
            actions[choice](state)
        except (SwitchRequest, EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # report errors in Chinese and keep the menu alive
            error(f"操作失败：{exc}")


def parse_sheet_selection(raw: str, names: List[str]) -> List[str]:
    if raw.lower() == "all":
        return list(names)
    chosen: List[str] = []
    for token in raw.split(","):
        token = token.strip()
        if not token:
            continue
        if token.isdigit() and 1 <= int(token) <= len(names):
            name = names[int(token) - 1]
        elif token in names:
            name = token
        else:
            raise ValueError(f"无效的工作表: {token}")
        if name not in chosen:
            chosen.append(name)
    if not chosen:
        raise ValueError("请至少选择一个工作表。")
    return chosen


def select_sheets(names: List[str]) -> List[str]:
    if len(names) == 1:
        return list(names)
    print("提示：输入序号或名称选择单个工作表；多个用逗号分隔；输入 all 批量导入全部。")
    while True:
        raw = ask("请选择要导入的工作表: ")
        try:
            return parse_sheet_selection(raw, names)
        except ValueError as exc:
            error(str(exc))


def choose_date_format() -> Optional[str]:
    choice = ask_choice("请选择日期格式", DATE_FORMAT_OPTIONS)
    if choice is None:
        return None
    if choice == "custom":
        return ask_text("请输入自定义日期格式（如 %Y-%m-%d）")
    return choice


def ask_transform_config(mode: str, with_marking: bool = False) -> TransformationConfig:
    delimiter = ask_text("请输入分隔符", default=",")
    connector = ask_text("请输入连接符（用于拼接关键字段，可留空）", default="")
    prefix = ask_text("请输入前缀文本（可留空）", default="")
    suffix = ask_text("请输入后缀文本（可留空）", default="")
    marking = "none"
    if with_marking:
        chosen = ask_choice("请选择文本标记方式", MARK_OPTIONS, allow_back=False)
        marking = chosen or "none"
    return TransformationConfig(
        mode=mode,
        delimiter=delimiter,
        connector=connector,
        prefix=prefix,
        suffix=suffix,
        text_marking=marking,
    )


def _load_all_entries(state: AppState) -> List[HistoryEntry]:
    try:
        sessions = state.history.load_index()
    except FileNotFoundError:
        return list(state.history.entries)
    flat: List[HistoryEntry] = []
    for entries in sessions.values():
        flat.extend(entries)
    return flat


def _entries_table(entries: List[HistoryEntry]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "序号": idx,
                "操作类型": entry.operation_type,
                "时间": entry.timestamp,
                "结果路径": entry.result_path or "-",
            }
            for idx, entry in enumerate(entries, start=1)
        ],
        columns=["序号", "操作类型", "时间", "结果路径"],
    )


def _pick_result_entry(state: AppState) -> Optional[HistoryEntry]:
    entries = [
        e for e in _load_all_entries(state)
        if e.result_path and os.path.isfile(e.result_path)
    ]
    if not entries:
        info("没有可加载的历史结果文件。")
        return None
    show_table(_entries_table(entries), "可加载的历史结果")
    idx = ask_int("请输入要选择的记录序号（0 取消）", 0, len(entries))
    if idx == 0:
        return None
    return entries[idx - 1]


# ---------------------------------------------------------------------------
# Main menu and dispatch
# ---------------------------------------------------------------------------

def main_menu() -> str:
    print_title("数据预处理与分析工具 - 主菜单")
    options = list(CATEGORIES) + [(EXIT_KEY, "退出程序")]
    choice = ask_choice("请选择功能", options, allow_back=False)
    return choice or EXIT_KEY


# ---------------------------------------------------------------------------
# 2.1 Data import
# ---------------------------------------------------------------------------

def _load_workbook(state: AppState, path: str) -> None:
    info_obj = data_io.read_workbook_info(path)
    print(f"工作簿: {info_obj.file_path}")
    print(f"格式: {info_obj.file_format}，工作表数量: {info_obj.sheet_count}")
    for idx, name in enumerate(info_obj.sheet_names, start=1):
        print(f"  {idx}. {name}")
    selected = select_sheets(info_obj.sheet_names)
    sheets = data_io.read_sheets(info_obj.file_path, selected)
    state.workbook_path = info_obj.file_path
    state.sheets = sheets
    state.sheet_names = selected
    state.current_sheet = selected[0]
    state.df = sheets[selected[0]].copy()
    state.history.record("数据导入", info_obj.file_path)
    print(f"已导入 {len(selected)} 个工作表，当前工作表: {selected[0]}")


def action_import_file(state: AppState) -> None:
    path = ask_text("请输入 Excel 文件路径（.xlsx/.xls）").strip('"').strip("'")
    try:
        _load_workbook(state, path)
    except ImportError:
        error("读取 .xls 文件需要安装 xlrd 库，或请使用 .xlsx 格式文件。")
    except (FileNotFoundError, ValueError) as exc:
        error(str(exc))


def action_reload_sheets(state: AppState) -> None:
    if not state.workbook_path:
        error("请先导入 Excel 文件。")
        return
    _load_workbook(state, state.workbook_path)


def action_switch_sheet(state: AppState) -> None:
    if not state.sheet_names:
        error("尚未导入工作表。")
        return
    choice = ask_choice(
        "请选择当前工作表", [(n, n) for n in state.sheet_names]
    )
    if choice is None:
        return
    if state.df is not None and choice != state.current_sheet:
        if not ask_yes_no("切换工作表将丢失当前工作数据的未保存修改，是否继续", default=False):
            return
    state.current_sheet = choice
    state.df = state.sheets[choice].copy()
    print(f"当前工作表已切换为: {choice}")


def action_preview(state: AppState) -> None:
    if not require_data(state):
        return
    show_table(state.df, "数据预览", state.preview_rows)


def action_metadata(state: AppState) -> None:
    if not require_data(state):
        return
    meta = data_io.get_metadata(state.df)
    print(f"当前工作表: {state.current_sheet}，行数: {len(state.df)}，列数: {len(state.df.columns)}")
    show_table(meta.rename(columns=META_LABELS), "字段元数据", len(meta))


def action_set_preview_rows(state: AppState) -> None:
    state.preview_rows = ask_int("请输入预览行数", 1, 1000, default=state.preview_rows)
    print(f"预览行数已设置为 {state.preview_rows}")


def handle_import(state: AppState) -> None:
    run_submenu(
        state,
        "数据导入",
        [
            ("import", "导入 Excel 文件"),
            ("batch", "选择/批量导入工作表"),
            ("switch", "切换当前工作表"),
            ("preview", "数据预览"),
            ("meta", "查看字段元数据"),
            ("rows", "设置预览行数"),
        ],
        {
            "import": action_import_file,
            "batch": action_reload_sheets,
            "switch": action_switch_sheet,
            "preview": action_preview,
            "meta": action_metadata,
            "rows": action_set_preview_rows,
        },
    )


# ---------------------------------------------------------------------------
# 2.2 Data format operations
# ---------------------------------------------------------------------------

def action_row_to_column(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.df
    keys = ask_columns(df, "请选择聚合关键字段")
    value = ask_column(df, "请选择值字段")
    if value in keys:
        error("值字段不能与关键字段相同。")
        return
    config = ask_transform_config("row_to_column")
    result = data_processor.row_to_column(df, keys, value, config)
    finish_operation(state, result, "行转列")


def action_column_to_row(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.df
    column = ask_column(df, "请选择要拆分的字段")
    keys = ask_columns(df, "请选择关联键字段（可留空，留空则不保留关联键）", allow_empty=True)
    config = ask_transform_config("column_to_row", with_marking=True)
    result = data_processor.column_to_row(df, column, config, keys or None)
    finish_operation(state, result, "列转行")


def handle_transform(state: AppState) -> None:
    run_submenu(
        state,
        "行列转换",
        [
            ("row_to_column", "行转列（按关键字段聚合）"),
            ("column_to_row", "列转行（逐项拆分为行）"),
        ],
        {
            "row_to_column": action_row_to_column,
            "column_to_row": action_column_to_row,
        },
    )


def action_enum_replace(state: AppState) -> None:
    if not require_data(state):
        return
    column = ask_column(state.df, "请选择要替换的字段")
    path = ask_text(
        "请输入映射表路径（第一列为原始值，第二列为目标值，支持 .xlsx/.xls/.csv）"
    ).strip('"').strip("'")
    mapping = data_processor.load_mapping_table(path)
    info(f"已加载映射条目 {len(mapping)} 条。")
    result = data_processor.replace_enum_values(state.df, column, mapping)
    finish_operation(state, result, "枚举值替换")


def action_number_format(state: AppState) -> None:
    if not require_data(state):
        return
    column = ask_column(state.df, "请选择数值型字段", numeric_only=True)
    number_format = ask_choice("请选择数值格式", NUMBER_FORMAT_OPTIONS)
    if number_format is None:
        return
    decimals = ask_int("请输入小数位数", 0, 10, default=2)
    result = data_processor.format_numbers(state.df, column, number_format, decimals)
    finish_operation(state, result, "数值格式化")


def action_date_format(state: AppState) -> None:
    if not require_data(state):
        return
    column = ask_column(state.df, "请选择日期字段")
    date_format = choose_date_format()
    if date_format is None:
        return
    result = data_processor.standardize_dates(state.df, column, date_format)
    finish_operation(state, result, "日期标准化")


def action_string_process(state: AppState) -> None:
    if not require_data(state):
        return
    column = ask_column(state.df, "请选择要处理的字段")
    mode = ask_choice("请选择字符串处理方式", STRING_MODE_OPTIONS)
    if mode is None:
        return
    result = data_processor.process_strings(state.df, column, mode)
    finish_operation(state, result, "字符串处理")


def action_set_rule(state: AppState) -> None:
    rule = state.rule
    print("当前格式化规则：")
    print(f"  小数位数: {rule.decimal_places}")
    print(f"  数值格式: {rule.number_format}")
    print(f"  日期格式: {rule.date_format}")
    print(f"  字符串处理: {rule.string_processing_mode}")
    print(f"  映射表: {rule.mapping_path}")

    if ask_yes_no("是否设置小数位数", default=rule.decimal_places is not None):
        rule.decimal_places = ask_int("请输入小数位数", 0, 10, default=2)
    else:
        rule.decimal_places = None

    chosen_format = ask_choice("请选择数值格式（回车保持不变请输入 0）", NUMBER_FORMAT_OPTIONS)
    if chosen_format is not None:
        rule.number_format = chosen_format

    if ask_yes_no("是否设置日期格式", default=rule.date_format is not None):
        rule.date_format = choose_date_format()
    else:
        rule.date_format = None

    string_choice = ask_choice(
        "请选择字符串处理方式", STRING_MODE_OPTIONS + [("none", "不处理")]
    )
    if string_choice is None or string_choice == "none":
        rule.string_processing_mode = None
    else:
        rule.string_processing_mode = string_choice

    if ask_yes_no("是否设置枚举值映射表", default=bool(rule.mapping_path)):
        path = ask_text("请输入映射表路径").strip('"').strip("'")
        rule.mapping = data_processor.load_mapping_table(path)
        rule.mapping_path = path
    else:
        rule.mapping = None
        rule.mapping_path = None
    print("格式化规则已更新。")


def handle_formatting(state: AppState) -> None:
    run_submenu(
        state,
        "数据格式化",
        [
            ("enum", "枚举值替换"),
            ("number", "数值格式化"),
            ("date", "日期标准化"),
            ("string", "字符串处理"),
        ],
        {
            "enum": action_enum_replace,
            "number": action_number_format,
            "date": action_date_format,
            "string": action_string_process,
        },
    )


def handle_format(state: AppState) -> None:
    run_submenu(
        state,
        "数据格式操作",
        [
            ("transform", "行列转换"),
            ("format", "数据格式化"),
            ("rule", "设置格式化规则（用于导出）"),
        ],
        {
            "transform": handle_transform,
            "format": handle_formatting,
            "rule": action_set_rule,
        },
    )


# ---------------------------------------------------------------------------
# 2.3 Data content cleaning
# ---------------------------------------------------------------------------

def action_missing_stats(state: AppState) -> None:
    if not require_data(state):
        return
    stats = data_processor.missing_statistics(state.df)
    field_df = stats["field"].rename(
        columns={"field": "字段", "missing_count": "缺失数量", "missing_ratio": "缺失比例"}
    )
    show_table(field_df, "字段维度缺失统计", len(field_df))
    rec = stats["record"]
    print(f"记录总数: {rec['total_records']}")
    print(f"含缺失值的记录数: {rec['records_with_missing']}")
    print(f"完整记录数: {rec['complete_records']}")
    print(f"单条记录最大缺失字段数: {rec['max_missing_per_record']}")


def action_missing_handle(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.df
    mode = ask_choice(
        "请选择处理方式", [("delete", "删除含缺失值的记录"), ("fill", "填充缺失值")]
    )
    if mode is None:
        return
    if mode == "delete":
        cols = ask_columns(df, "请选择判断缺失的字段（留空则对所有字段判断）", allow_empty=True)
        result = data_processor.delete_missing_values(df, cols or None)
        finish_operation(state, result, "删除缺失值")
    else:
        column = ask_column(df, "请选择要填充的字段")
        method = ask_choice("请选择填充方式", FILL_OPTIONS)
        if method is None:
            return
        result = data_processor.handle_missing_values_fill(df, column, method)
        finish_operation(state, result, "缺失值填充")


def action_outlier_detect(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.df
    column = ask_column(df, "请选择数值型字段", numeric_only=True)
    lower, upper, q1, q3 = analysis.iqr_bounds(df[column])
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"Q1={q1:.4f}，Q3={q3:.4f}，下界={lower:.4f}，上界={upper:.4f}")
    ratio = len(outliers) / len(df) if len(df) else 0.0
    print(f"异常值数量: {len(outliers)}（占比 {ratio:.2%}）")
    if not outliers.empty:
        show_table(outliers, "异常值记录", state.preview_rows)
        if ask_yes_no("是否保存异常值记录为 Excel 文件", default=False):
            entry = state.history.save_result(outliers, "异常值检测")
            print(f"已保存: {entry.result_path}")


def action_outlier_handle(state: AppState) -> None:
    if not require_data(state):
        return
    column = ask_column(state.df, "请选择数值型字段", numeric_only=True)
    mode = ask_choice("请选择异常值处理方式", OUTLIER_MODE_OPTIONS)
    if mode is None:
        return
    result = data_processor.handle_outliers(state.df, column, mode)
    finish_operation(state, result, "异常值处理")


def action_zscore(state: AppState) -> None:
    if not require_data(state):
        return
    column = ask_column(state.df, "请选择数值型字段", numeric_only=True)
    result = data_processor.zscore_normalize(state.df, column)
    finish_operation(state, result, "Z-score标准化")


def handle_clean(state: AppState) -> None:
    run_submenu(
        state,
        "数据内容清洗",
        [
            ("stats", "缺失值统计"),
            ("handle", "缺失值处理（删除/填充）"),
            ("detect", "异常值检测（IQR）"),
            ("outlier", "异常值处理"),
            ("zscore", "Z-score 标准化"),
        ],
        {
            "stats": action_missing_stats,
            "handle": action_missing_handle,
            "detect": action_outlier_detect,
            "outlier": action_outlier_handle,
            "zscore": action_zscore,
        },
    )


# ---------------------------------------------------------------------------
# 2.4 Statistical analysis
# ---------------------------------------------------------------------------

def action_describe(state: AppState) -> None:
    if not require_data(state):
        return
    column = ask_column(state.df, "请选择要统计的字段")
    stats = analysis.get_descriptive_stats(state.df, column)
    if "counts" in stats:
        print(f"字段 {column} 为分类型字段")
        print(f"唯一值数量: {stats['unique_count']}")
        print(f"众数: {stats['mode']}")
        counts = stats["counts"]
        table = pd.DataFrame(
            {
                "值": list(counts.keys()),
                "频数": list(counts.values()),
                "占比": [stats["frequencies"][k] for k in counts],
            }
        )
        table["占比"] = table["占比"].round(4)
        show_table(table, "频数统计", min(len(table), 50))
    else:
        quartiles = stats["quartiles"]
        rows = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差", stats["std"]),
            ("极差", stats["range"]),
            ("25%分位数(Q1)", quartiles["25%"]),
            ("75%分位数(Q3)", quartiles["75%"]),
        ]
        table = pd.DataFrame(rows, columns=["指标", "数值"])
        table["数值"] = table["数值"].round(4)
        show_table(table, f"字段 {column} 描述性统计（数值型）", len(table))


def action_distribution(state: AppState) -> None:
    if not require_data(state):
        return
    column = ask_column(state.df, "请选择数值型字段", numeric_only=True)
    method = ask_choice("请选择分箱方式", BINNING_OPTIONS)
    if method is None:
        return
    bins = ask_int("请输入分箱数量", 2, 100, default=10)
    table = analysis.frequency_distribution(state.df, column, method, bins)
    show_table(table, "频数分布表", len(table))
    if ask_yes_no("是否保存频数分布表为 Excel 文件", default=False):
        entry = state.history.save_result(table, "频数分布")
        print(f"已保存: {entry.result_path}")


def action_correlation(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.df
    numeric_cols = [c for c in df.columns if analysis.infer_field_type(df[c]) == analysis.FIELD_NUMERIC]
    if len(numeric_cols) < 2:
        error("至少需要两个数值型字段才能计算相关系数。")
        return
    cols = ask_columns(
        df,
        "请选择参与计算的数值型字段（至少两个，留空使用全部数值型字段）",
        numeric_only=True,
        allow_empty=True,
    )
    method = ask_choice("请选择相关系数方法", CORR_OPTIONS)
    if method is None:
        return
    corr = analysis.correlation_matrix(df, cols or None, method)
    table = corr.round(4)
    table.index.name = "字段"
    show_table(table.reset_index(), f"相关系数矩阵（{method}）", len(table))
    if ask_yes_no("是否保存相关系数矩阵为 Excel 文件", default=False):
        entry = state.history.save_result(table.reset_index(), "相关系数")
        print(f"已保存: {entry.result_path}")


def handle_stats(state: AppState) -> None:
    run_submenu(
        state,
        "统计分析",
        [
            ("describe", "描述性统计"),
            ("distribution", "数据分布分析（频数分布）"),
            ("correlation", "相关系数分析"),
        ],
        {
            "describe": action_describe,
            "distribution": action_distribution,
            "correlation": action_correlation,
        },
    )


# ---------------------------------------------------------------------------
# 2.5 Splitting and export
# ---------------------------------------------------------------------------

def action_split_export(state: AppState) -> None:
    if not require_data(state):
        return
    field_name = ask_column(state.df, "请选择拆分字段")
    use_rule = ask_yes_no("导出时是否应用格式化规则", default=False)
    base = ask_text("请输入输出文件名前缀", default="split")
    output_dir = ask_text("请输入输出目录", default=state.output_dir)
    outputs = exporter.export_split(
        state.df,
        field_name,
        output_dir,
        base,
        state.rule if use_rule else None,
    )
    print(f"共导出 {len(outputs)} 个文件：")
    for out in outputs:
        print(f"  工作表 [{out.sheet_name}] -> {out.file_path}（格式化: {'是' if out.formatting_applied else '否'}）")
        state.history.record("数据拆分导出", out.file_path)


def action_export_current(state: AppState) -> None:
    if not require_data(state):
        return
    path = ask_text(
        "请输入导出文件路径", default=os.path.join(state.output_dir, "export.xlsx")
    ).strip('"').strip("'")
    sheet = ask_text("请输入工作表名称", default="Sheet1")
    use_rule = ask_yes_no("导出时是否应用格式化规则", default=False)
    out = exporter.export_dataframe(
        state.df, path, sheet, state.rule if use_rule else None
    )
    state.history.record("导出当前数据", out.file_path)
    print(f"已导出: {out.file_path}（工作表: {out.sheet_name}，格式化: {'是' if out.formatting_applied else '否'}）")


def handle_export(state: AppState) -> None:
    run_submenu(
        state,
        "数据拆分与导出",
        [
            ("split", "按字段值拆分并导出（每个值一个文件）"),
            ("current", "导出当前工作数据"),
        ],
        {
            "split": action_split_export,
            "current": action_export_current,
        },
    )


# ---------------------------------------------------------------------------
# Operation history
# ---------------------------------------------------------------------------

def action_show_session(state: AppState) -> None:
    entries = state.history.entries
    if not entries:
        info("本次会话暂无操作记录。")
        return
    show_table(_entries_table(entries), "本次会话操作记录", len(entries))


def action_show_all(state: AppState) -> None:
    try:
        sessions = state.history.load_index()
    except FileNotFoundError:
        info("暂无历史记录文件。")
        return
    for sid, entries in sessions.items():
        print(f"\n会话 {sid}（共 {len(entries)} 条）")
        if entries:
            show_table(_entries_table(entries), "操作记录", len(entries))


def action_view_result(state: AppState) -> None:
    entry = _pick_result_entry(state)
    if entry is None:
        return
    df = state.history.load_result(entry.result_path)
    show_table(df, f"历史结果: {entry.result_path}", state.preview_rows)


def action_load_result(state: AppState) -> None:
    entry = _pick_result_entry(state)
    if entry is None:
        return
    df = state.history.load_result(entry.result_path)
    state.df = df.copy()
    state.current_sheet = "历史结果"
    state.history.record("加载历史结果", entry.result_path)
    print(f"已将历史结果加载为当前工作数据，共 {len(df)} 行。")


def action_save_current(state: AppState) -> None:
    if not require_data(state):
        return
    entry = state.history.save_result(state.df, "保存当前数据")
    print(f"已保存: {entry.result_path}")


def handle_history(state: AppState) -> None:
    run_submenu(
        state,
        "操作历史",
        [
            ("session", "查看本次会话操作记录"),
            ("all", "查看全部历史记录"),
            ("view", "查看历史结果"),
            ("load", "加载历史结果为当前工作数据"),
            ("save", "保存当前工作数据为结果文件"),
        ],
        {
            "session": action_show_session,
            "all": action_show_all,
            "view": action_view_result,
            "load": action_load_result,
            "save": action_save_current,
        },
    )


# ---------------------------------------------------------------------------
# Application loop
# ---------------------------------------------------------------------------

HANDLERS: Dict[str, Callable[[AppState], None]] = {
    "import": handle_import,
    "format": handle_format,
    "clean": handle_clean,
    "stats": handle_stats,
    "export": handle_export,
    "history": handle_history,
}


def run_app() -> None:
    state = AppState()
    print_title("欢迎使用命令行数据预处理与分析工具")
    next_key: Optional[str] = None
    while True:
        try:
            if next_key is None:
                next_key = main_menu()
                if next_key == EXIT_KEY:
                    print("已退出程序，再见！")
                    return
            HANDLERS[next_key](state)
            next_key = None
        except SwitchRequest as request:
            next_key = request.target
        except (KeyboardInterrupt, EOFError):
            print("\n程序已退出。")
            return
