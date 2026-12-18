"""Interactive command-line application: menus and workflow orchestration."""

import os
from typing import Callable, List, Optional, Tuple

import pandas as pd

from analysis import (
    BINNING_METHODS,
    bins_to_table,
    correlation,
    correlation_matrix,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
    missing_statistics,
)
from data_import import (
    DATA_TYPE_LABELS,
    SUPPORTED_EXTENSIONS,
    get_field_metadata,
    open_workbook,
    preview_data,
)
from data_processor import (
    FormattingRule,
    apply_formatting_rules,
    delete_missing_rows,
    format_numbers,
    handle_missing_values_fill,
    handle_outliers,
    load_mapping_table,
    process_strings,
    replace_by_mapping,
    standardize_dates,
    zscore_normalize,
)
from export import (
    export_csv_batch,
    export_split_excel_files,
    export_split_workbook,
    split_by_field,
    validate_encoding,
)
from history import OperationHistory
from messages import get_message
from transform import (
    DELIMITER_CHARS,
    column_to_row,
    detect_delimiter,
    row_to_column,
)
from utils import (
    BackToMainMenu,
    JumpToMenu,
    ask,
    ask_choice,
    ask_existing_file,
    ask_float,
    ask_index_list,
    ask_int,
    ask_output_dir,
    ask_text,
    ask_yes_no,
    choose_column,
    choose_columns,
    is_numeric_series,
    print_error,
    print_info,
    print_title,
)

CSV_DELIMITERS = (
    ("comma", "逗号 ,"),
    ("semicolon", "分号 ;"),
    ("tab", "制表符 Tab"),
    ("pipe", "竖线 |"),
)
CSV_DELIMITER_CHARS = {"comma": ",", "semicolon": ";", "tab": "\t", "pipe": "|"}

STRING_MODE_OPTIONS = (
    ("upper", "转换为大写"),
    ("lower", "转换为小写"),
    ("title", "首字母大写"),
    ("trim", "去除首尾空格"),
    ("remove_spaces", "去除所有空格"),
    ("remove_special", "过滤特殊字符"),
)

NUMBER_FORMAT_OPTIONS = (
    ("decimal", "普通小数（四舍五入）"),
    ("percent", "百分比"),
    ("scientific", "科学计数法"),
)


class AppState:
    """Holds the whole session state: imported workbook, datasets, rules and history."""

    def __init__(self):
        self.workbook = None
        self.datasets: dict = {}
        self.current_sheet: Optional[str] = None
        self.preview_rows: int = 10
        self.formatting_rule = FormattingRule()
        self.history = OperationHistory(max_entries=50)
        self.export_dir = os.getcwd()

    @property
    def working_df(self) -> Optional[pd.DataFrame]:
        if self.current_sheet is None:
            return None
        return self.datasets.get(self.current_sheet)

    @working_df.setter
    def working_df(self, df: pd.DataFrame) -> None:
        if self.current_sheet is None:
            raise ValueError("当前没有工作表。")
        self.datasets[self.current_sheet] = df


def _require_data(state: AppState) -> bool:
    if state.working_df is None:
        print_error(get_message("no_data"))
        return False
    return True


def _print_frame(state: AppState, df: pd.DataFrame) -> None:
    print(df.head(state.preview_rows).to_string())


def _commit(state: AppState, result: pd.DataFrame, operation: str, summary: str) -> None:
    """Replace the working data with the operation result and log it in history."""
    state.working_df = result
    state.history.add(operation, result, summary)
    print_info(f"操作完成：{summary}。当前数据共 {result.shape[0]} 行 × {result.shape[1]} 列。")
    _print_frame(state, result)


def _record_only(state: AppState, operation: str, table: Optional[pd.DataFrame], summary: str) -> None:
    state.history.add(operation, table, summary)
    print_info(f"结果已记录到操作历史（{operation}）。")


def run_submenu(title: str, items: List[Tuple[str, Callable[[], None]]]) -> None:
    """Interactive submenu; returns only when the user chooses 0 (back to main menu)."""
    while True:
        print_title(title)
        for index, (label, _) in enumerate(items, 1):
            print(f"  {index}. {label}")
        print("  0. 返回主菜单")
        raw = ask("请选择功能编号（输入 m 返回主菜单，输入 @编号 跳转其他菜单）：")
        if raw == "0":
            return
        if not (raw.isdigit() and 1 <= int(raw) <= len(items)):
            print_error("无效的功能编号，请重新输入。")
            continue
        try:
            items[int(raw) - 1][1]()
        except (BackToMainMenu, JumpToMenu, SystemExit):
            raise
        except Exception as exc:
            print_error(f"操作失败：{exc}")


# ---------------------------------------------------------------- 1. 数据导入

def import_workbook(state: AppState) -> None:
    path = ask_existing_file("请输入Excel文件路径（.xlsx/.xls）：", SUPPORTED_EXTENSIONS)
    workbook = open_workbook(path)
    print_info(f"共发现 {workbook.worksheet_count} 个工作表：")
    for index, sheet in enumerate(workbook.worksheets, 1):
        print(f"  {index}. {sheet.name}（{sheet.row_count} 行 × {sheet.column_count} 列）")
    mode = ask_choice("请选择导入方式：", [
        ("single", "选择单个工作表"),
        ("multi", "选择多个工作表"),
        ("all", "批量导入全部工作表"),
    ])
    if mode == "all":
        indices = list(range(1, workbook.worksheet_count + 1))
    else:
        indices = ask_index_list("请输入工作表编号（多个用逗号分隔）：", workbook.worksheet_count,
                                 single=(mode == "single"))
    selected = [workbook.worksheets[i - 1].name for i in indices]
    for sheet in workbook.worksheets:
        sheet.selected_for_import = sheet.name in selected
    state.workbook = workbook
    state.datasets = {name: workbook.data[name].copy() for name in selected}
    state.current_sheet = selected[0]
    print_info(f"已导入工作表：{', '.join(selected)}")
    print_info(f"当前工作表：{state.current_sheet}")
    show_metadata(state)


def switch_worksheet(state: AppState) -> None:
    if not state.datasets:
        print_error(get_message("no_data"))
        return
    names = list(state.datasets.keys())
    print_info("已导入的工作表：")
    for index, name in enumerate(names, 1):
        marker = "（当前）" if name == state.current_sheet else ""
        print(f"  {index}. {name}{marker}")
    index = ask_index_list("请输入要切换的工作表编号：", len(names), single=True)[0]
    state.current_sheet = names[index - 1]
    print_info(f"已切换到工作表：{state.current_sheet}")


def show_metadata(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.working_df
    rows = []
    for meta in get_field_metadata(df):
        rows.append({
            "字段": meta.name,
            "数据类型": DATA_TYPE_LABELS[meta.data_type],
            "缺失比例": f"{meta.missing_value_proportion:.2%}",
        })
    print_info(f"工作表 '{state.current_sheet}'：{df.shape[0]} 行 × {df.shape[1]} 列")
    print(pd.DataFrame(rows, columns=["字段", "数据类型", "缺失比例"]).to_string(index=False))


def show_preview(state: AppState) -> None:
    if not _require_data(state):
        return
    rows = ask_int(f"请输入预览行数（回车默认 {state.preview_rows}）：",
                   default=state.preview_rows, min_value=1, max_value=100000)
    state.preview_rows = rows
    print(preview_data(state.working_df, rows).to_string())


def import_menu(state: AppState) -> None:
    run_submenu("一、数据导入", [
        ("导入Excel文件（选择工作表）", lambda: import_workbook(state)),
        ("切换当前工作表", lambda: switch_worksheet(state)),
        ("查看字段元数据", lambda: show_metadata(state)),
        ("数据预览", lambda: show_preview(state)),
    ])


# ---------------------------------------------------------------- 2. 数据格式操作

def row_to_column_action(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.working_df
    key = choose_column(df, "请选择聚合关键字段：")
    values = choose_columns(df, "请选择需要聚合的值字段（多个用逗号分隔）：", exclude=[key])
    connector = ask_text("请输入中间连接符（回车默认为 ', '）：", allow_empty=True, default=", ")
    prefix = ask_text("请输入前缀（可留空，直接回车）：", allow_empty=True, default="")
    suffix = ask_text("请输入后缀（可留空，直接回车）：", allow_empty=True, default="")
    result = row_to_column(df, key, values, connector=connector, prefix=prefix, suffix=suffix)
    _commit(state, result, "行转列", f"按字段 '{key}' 聚合 {len(values)} 个值字段")


def column_to_row_action(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.working_df
    column = choose_column(df, "请选择需要按分隔符拆分的字段：")
    mode = ask_choice("请选择分隔符方式：", [
        ("auto", "自动识别（逗号/分号/空格/Tab）"),
        ("comma", "逗号 ,"),
        ("semicolon", "分号 ;"),
        ("space", "空格"),
        ("tab", "Tab制表符"),
    ])
    if mode == "auto":
        detected = detect_delimiter(df[column])
        if detected is None:
            print_error("无法自动识别分隔符，请手动选择。")
            mode = ask_choice("请选择分隔符：", [
                ("comma", "逗号 ,"),
                ("semicolon", "分号 ;"),
                ("space", "空格"),
                ("tab", "Tab制表符"),
            ])
            delimiter = DELIMITER_CHARS[mode]
        else:
            name = {",": "逗号", ";": "分号", " ": "空格", "\t": "Tab"}[detected]
            print_info(f"自动识别分隔符：{name}")
            delimiter = detected
    else:
        delimiter = DELIMITER_CHARS[mode]
    mark = ask_choice("请选择文本标记方式：", [
        ("single", "单引号 '"),
        ("double", "双引号 \""),
        ("none", "不加标记"),
    ])
    prefix = ask_text("请输入前缀（可留空，直接回车）：", allow_empty=True, default="")
    suffix = ask_text("请输入后缀（可留空，直接回车）：", allow_empty=True, default="")
    result = column_to_row(df, column, delimiter, text_mark=mark, prefix=prefix, suffix=suffix)
    _commit(state, result, "列转行", f"按分隔符拆分字段 '{column}'")


def enum_replace_action(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.working_df
    column = choose_column(df, "请选择需要替换枚举值的字段：")
    source = ask_choice("请选择映射表来源：", [
        ("file", "从文件读取映射表（CSV/Excel，两列：原值、新值）"),
        ("manual", "手动输入映射对"),
    ])
    if source == "file":
        path = ask_existing_file("请输入映射表文件路径：", (".csv", ".xlsx", ".xls"))
        mapping = load_mapping_table(path)
    else:
        mapping = {}
        print_info("请逐条输入映射对，格式：原值=新值，直接回车结束。")
        while True:
            raw = ask("映射对：")
            if raw == "":
                break
            if "=" not in raw:
                print_error("格式错误，请使用 原值=新值 的格式。")
                continue
            key, value = raw.split("=", 1)
            mapping[key.strip()] = value.strip()
        if not mapping:
            raise ValueError("未输入任何映射对。")
    result = replace_by_mapping(df, column, mapping)
    _commit(state, result, "枚举值替换", f"字段 '{column}' 替换 {len(mapping)} 条映射")


def number_format_action(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.working_df
    column = choose_column(df, "请选择需要格式化的数值字段：", numeric_only=True)
    places = ask_int("请输入小数位数（回车默认 2）：", default=2, min_value=0, max_value=15)
    number_format = ask_choice("请选择数值格式：", NUMBER_FORMAT_OPTIONS)
    result = format_numbers(df, column, places, number_format)
    _commit(state, result, "数值格式化", f"字段 '{column}' 按 {number_format} 格式化（{places} 位小数）")


def date_format_action(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.working_df
    column = choose_column(df, "请选择需要标准化的日期字段：")
    choice = ask_choice("请选择日期格式：", [
        ("iso", "ISO 8601（YYYY-MM-DD）"),
        ("custom", "自定义格式（strftime）"),
    ])
    if choice == "iso":
        pattern = "iso"
    else:
        pattern = ask_text("请输入日期格式（如 %Y/%m/%d）：")
    result = standardize_dates(df, column, pattern)
    _commit(state, result, "日期标准化", f"字段 '{column}' 日期格式化为 {pattern}")


def string_process_action(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.working_df
    column = choose_column(df, "请选择需要处理的字符串字段：")
    mode = ask_choice("请选择字符串处理方式：", STRING_MODE_OPTIONS)
    result = process_strings(df, column, mode)
    _commit(state, result, "字符串处理", f"字段 '{column}' 执行 {mode}")


def configure_formatting_rule(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.working_df
    rule = FormattingRule()
    rule.decimal_places = ask_int("请输入小数位数（回车默认 2）：", default=2, min_value=0, max_value=15)
    rule.number_format = ask_choice("请选择数值格式：", NUMBER_FORMAT_OPTIONS)
    rule.number_fields = choose_columns(df, "请选择应用数值格式的字段（可留空）：",
                                        numeric_only=True, allow_empty=True)
    rule.date_format = ask_text("请输入日期格式（输入 iso 为ISO 8601，或输入strftime格式，回车默认 iso）：",
                                allow_empty=True, default="iso")
    rule.date_fields = choose_columns(df, "请选择应用日期格式的字段（可留空）：", allow_empty=True)
    rule.string_processing_mode = "none"
    if ask_yes_no("是否配置字符串处理规则？", default=False):
        rule.string_processing_mode = ask_choice("请选择字符串处理方式：", STRING_MODE_OPTIONS)
        rule.string_fields = choose_columns(df, "请选择应用字符串处理的字段：", allow_empty=True)
    mapping_path = ask_text("请输入枚举映射表文件路径（可留空）：", allow_empty=True, default="")
    if mapping_path:
        path = os.path.abspath(mapping_path.strip().strip('"'))
        rule.mapping_entries = load_mapping_table(path)
        rule.mapping_file_path = path
        rule.mapping_field = choose_column(df, "请选择应用枚举映射的字段：")
    state.formatting_rule = rule
    print_info("格式化规则已保存，导出时可选择应用。")


def format_menu(state: AppState) -> None:
    run_submenu("二、数据格式操作", [
        ("行转列（聚合）", lambda: row_to_column_action(state)),
        ("列转行（按分隔符拆分）", lambda: column_to_row_action(state)),
        ("枚举值替换", lambda: enum_replace_action(state)),
        ("数值格式化", lambda: number_format_action(state)),
        ("日期标准化", lambda: date_format_action(state)),
        ("字符串处理", lambda: string_process_action(state)),
        ("配置格式化规则（用于导出）", lambda: configure_formatting_rule(state)),
    ])


# ---------------------------------------------------------------- 3. 数据内容清洗

def missing_stats_action(state: AppState) -> None:
    if not _require_data(state):
        return
    stats = missing_statistics(state.working_df)
    print_info("按字段统计：")
    print(stats["fields"].to_string(index=False))
    print_info(f"总记录数：{stats['total_records']}")
    print_info(f"含缺失值的记录数：{stats['records_with_missing']}（占比 {stats['record_missing_ratio']:.2%}）")
    print_info(f"缺失单元格总数：{stats['total_missing_cells']}")
    _record_only(state, "缺失值统计", stats["fields"], "缺失值统计（按字段）")


def missing_handling_action(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.working_df
    operation = ask_choice("请选择缺失值处理方式：", [
        ("delete", "删除缺失值记录"),
        ("fill", "填充缺失值"),
    ])
    if operation == "delete":
        scope = ask_choice("请选择删除范围：", [
            ("any", "删除任一字段存在缺失的记录"),
            ("column", "仅针对指定字段删除"),
        ])
        columns = None
        if scope == "column":
            columns = [choose_column(df, "请选择字段：")]
        result = delete_missing_rows(df, columns)
        _commit(state, result, "删除缺失值", f"删除 {len(df) - len(result)} 条记录")
    else:
        column = choose_column(df, "请选择需要填充的字段：")
        method_choice = ask_choice("请选择填充方式：", [
            ("mean", "均值（仅数值字段）"),
            ("median", "中位数（仅数值字段）"),
            ("mode", "众数"),
            ("custom", "自定义值"),
        ])
        if method_choice == "custom":
            value = ask_text("请输入自定义填充值：")
            method = f"custom:{value}"
        else:
            method = method_choice
        result = handle_missing_values_fill(df, column, method)
        _commit(state, result, "缺失值填充", f"字段 '{column}' 使用 {method_choice} 填充")


def iqr_detect_action(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.working_df
    column = choose_column(df, "请选择需要检测异常值的数值字段：", numeric_only=True)
    outliers = detect_outliers_iqr(df, column)
    count = len(outliers)
    ratio = count / len(df) if len(df) else 0.0
    print_info(f"IQR 检测到 {count} 个异常值（占比 {ratio:.2%}）")
    if count:
        print(outliers.head(state.preview_rows).to_string())
    _record_only(state, "IQR异常值检测", outliers if count else None,
                 f"字段 '{column}' 检测到 {count} 个异常值")


def zscore_action(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.working_df
    column = choose_column(df, "请选择需要进行Z-score标准化的数值字段：", numeric_only=True)
    threshold = ask_float("请输入Z-score异常阈值（如 3）：", min_value=0.0001)
    result = zscore_normalize(df, column, threshold)
    _commit(state, result, "Z-score标准化", f"字段 '{column}' 标准化，阈值 {threshold}")


def outlier_handling_action(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.working_df
    column = choose_column(df, "请选择需要处理异常值的数值字段：", numeric_only=True)
    method = ask_choice("请选择异常值检测方法：", [
        ("iqr", "IQR（四分位距）"),
        ("zscore", "Z-score"),
    ])
    threshold = None
    if method == "zscore":
        threshold = ask_float("请输入Z-score阈值（如 3）：", min_value=0.0001)
    mode_options = [
        ("mark", "仅标记（新增异常标记列）"),
        ("replace_median", "替换为中位数"),
        ("remove", "删除异常值记录"),
    ]
    if method == "iqr":
        mode_options.insert(2, ("cap", "截断至上下限"))
    mode = ask_choice("请选择异常值处理方式：", mode_options)
    result = handle_outliers(df, column, method, mode, threshold)
    _commit(state, result, "异常值处理", f"字段 '{column}' 使用 {method} 检测并以 {mode} 处理")


def clean_menu(state: AppState) -> None:
    run_submenu("三、数据内容清洗", [
        ("缺失值统计（按字段与记录）", lambda: missing_stats_action(state)),
        ("缺失值处理（删除/填充）", lambda: missing_handling_action(state)),
        ("IQR异常值检测", lambda: iqr_detect_action(state)),
        ("Z-score标准化", lambda: zscore_action(state)),
        ("异常值处理（标记/替换/截断/删除）", lambda: outlier_handling_action(state)),
    ])


# ---------------------------------------------------------------- 4. 统计分析

def descriptive_action(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.working_df
    columns = choose_columns(df, "请选择需要统计的字段（多个用逗号分隔，回车统计全部字段）：",
                             allow_empty=True) or list(df.columns)
    records = []
    for column in columns:
        stats = get_descriptive_stats(df, column)
        print_info(f"\n[{column}]")
        if "mean" in stats:
            items = [
                ("均值", stats["mean"]),
                ("中位数", stats["median"]),
                ("标准差", stats["std"]),
                ("极差", stats["range"]),
                ("25%分位数(Q1)", stats["quartiles"]["25%"]),
                ("75%分位数(Q3)", stats["quartiles"]["75%"]),
            ]
        else:
            items = [("唯一值数量", stats["unique_count"]), ("众数", stats["mode"])]
            for value, count in stats["counts"].items():
                items.append((f"计数 [{value}]", count))
            for value, rate in stats["frequencies"].items():
                items.append((f"频率 [{value}]", f"{rate:.2%}"))
        for label, value in items:
            print(f"  {label}: {value}")
            records.append({"字段": str(column), "指标": label, "值": value})
    table = pd.DataFrame(records, columns=["字段", "指标", "值"])
    _record_only(state, "描述性统计", table, f"描述性统计，共 {len(columns)} 个字段")


def frequency_action(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.working_df
    column = choose_column(df, "请选择需要生成频数分布的数值字段：", numeric_only=True)
    method = ask_choice("请选择分箱方式：", [
        ("width", "等宽分箱"),
        ("frequency", "等频分箱"),
    ])
    bin_count = ask_int("请输入分箱数量（回车默认 10）：", default=10, min_value=1, max_value=1000)
    bins = frequency_distribution(df, column, method, bin_count)
    table = bins_to_table(bins)
    print(table.to_string(index=False))
    _record_only(state, "频数分布", table, f"字段 '{column}' {method} 分箱 {bin_count} 组")


def correlation_action(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.working_df
    numeric_columns = [c for c in df.columns if is_numeric_series(df[c])]
    if len(numeric_columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    method = ask_choice("请选择相关系数方法：", [
        ("pearson", "Pearson（线性相关）"),
        ("spearman", "Spearman（秩相关）"),
    ])
    columns = choose_columns(df, "请选择参与计算的数值字段（至少两个，逗号分隔）：",
                             numeric_only=True, min_count=2)
    if len(columns) == 2:
        value = correlation(df, columns[0], columns[1], method)
        print_info(f"{method} 相关系数（{columns[0]} 与 {columns[1]}）：{value:.4f}")
        table = pd.DataFrame([{"字段1": str(columns[0]), "字段2": str(columns[1]),
                               "方法": method, "相关系数": value}])
        _record_only(state, "相关系数", table, f"{method} 相关系数 {value:.4f}")
    else:
        matrix = correlation_matrix(df, columns, method)
        print(matrix.round(4).to_string())
        _record_only(state, "相关系数矩阵", matrix.reset_index(), f"{method} 相关系数矩阵")


def analysis_menu(state: AppState) -> None:
    run_submenu("四、统计分析", [
        ("描述性统计", lambda: descriptive_action(state)),
        ("频数分布（等宽/等频分箱）", lambda: frequency_action(state)),
        ("相关系数（Pearson/Spearman）", lambda: correlation_action(state)),
    ])


# ---------------------------------------------------------------- 5. 数据拆分与导出

def export_action(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.working_df
    if ask_yes_no("是否按字段值拆分数据？", default=True):
        field = choose_column(df, "请选择拆分字段：")
        groups = split_by_field(df, field)
        print_info(f"按字段 '{field}' 拆分为 {len(groups)} 组。")
    else:
        groups = {"全部数据": df.copy()}
    if ask_yes_no("是否应用已配置的格式化规则？", default=False):
        groups = {key: apply_formatting_rules(value, state.formatting_rule) for key, value in groups.items()}
    mode = ask_choice("请选择导出方式：", [
        ("workbook", "输出为一个Excel文件（每个取值一个工作表）"),
        ("separate", "每个取值输出一个独立Excel文件"),
        ("csv", "批量导出CSV文件"),
    ])
    out_dir = ask_output_dir("请输入输出目录（回车使用当前目录）：", default=state.export_dir)
    state.export_dir = out_dir
    paths: List[str] = []
    if mode == "workbook":
        name = ask_text("请输入Excel文件名（回车默认 拆分结果.xlsx）：", allow_empty=True,
                        default="拆分结果.xlsx")
        if not name.lower().endswith(".xlsx"):
            name += ".xlsx"
        path = os.path.join(out_dir, name)
        name_map = export_split_workbook(groups, path)
        paths.append(path)
        for original, sheet in name_map.items():
            if original != sheet:
                print_info(f"工作表名称已调整：'{original}' -> '{sheet}'")
    elif mode == "separate":
        paths = export_split_excel_files(groups, out_dir)
    else:
        delimiter_key = ask_choice("请选择CSV分隔符：", CSV_DELIMITERS)
        encoding = ask_text("请输入CSV编码（回车默认 utf-8-sig）：", allow_empty=True, default="utf-8-sig")
        validate_encoding(encoding)
        paths = export_csv_batch(groups, out_dir, CSV_DELIMITER_CHARS[delimiter_key], encoding)
    for path in paths:
        print_info(f"已导出：{path}")
    table = pd.DataFrame({"文件路径": paths})
    _record_only(state, "数据导出", table, f"导出 {len(paths)} 个文件到 {out_dir}")


def export_menu(state: AppState) -> None:
    run_submenu("五、数据拆分与导出", [
        ("按字段拆分并导出", lambda: export_action(state)),
    ])


# ---------------------------------------------------------------- 6. 操作历史记录

def history_list_action(state: AppState) -> None:
    entries = state.history.entries()
    if not entries:
        print_info("暂无历史记录。")
        return
    rows = []
    for index, entry in enumerate(entries, 1):
        rows.append({
            "编号": index,
            "时间": entry.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            "操作类型": entry.operation_type,
            "摘要": entry.summary,
            "已保存": "是" if entry.saved else "否",
            "保存路径": entry.result_path or "",
        })
    print(pd.DataFrame(rows).to_string(index=False))


def history_detail_action(state: AppState) -> None:
    entries = state.history.entries()
    if not entries:
        print_info("暂无历史记录。")
        return
    index = ask_index_list("请输入历史记录编号：", len(entries), single=True)[0]
    entry = state.history.get(index)
    print_info(f"[{index}] {entry.operation_type}：{entry.summary}")
    if entry.result is None:
        print_info("该记录没有表格结果。")
    else:
        print(entry.result.head(state.preview_rows).to_string())


def history_save_action(state: AppState) -> None:
    entries = state.history.entries()
    if not entries:
        print_info("暂无历史记录。")
        return
    index = ask_index_list("请输入要保存的历史记录编号：", len(entries), single=True)[0]
    directory = ask_output_dir("请输入保存目录（回车默认 ./history_results）：",
                               default=os.path.join(os.getcwd(), "history_results"))
    path = state.history.save(index, directory)
    print_info(f"历史结果已保存：{path}")


def history_load_action(state: AppState) -> None:
    path = ask_existing_file("请输入要加载的历史结果文件（CSV）：", (".csv",))
    entry = state.history.load(path)
    print_info(f"已加载历史结果：{entry.summary}")
    if entry.result is not None:
        print(entry.result.head(state.preview_rows).to_string())


def history_menu(state: AppState) -> None:
    run_submenu("六、操作历史记录", [
        ("查看历史记录列表", lambda: history_list_action(state)),
        ("查看某条历史结果详情", lambda: history_detail_action(state)),
        ("保存某条历史结果", lambda: history_save_action(state)),
        ("加载历史结果文件", lambda: history_load_action(state)),
    ])


# ---------------------------------------------------------------- main loop

MAIN_MENU: List[Tuple[str, Callable[[AppState], None]]] = [
    ("数据导入", import_menu),
    ("数据格式操作", format_menu),
    ("数据内容清洗", clean_menu),
    ("统计分析", analysis_menu),
    ("数据拆分与导出", export_menu),
    ("操作历史记录", history_menu),
]


def _print_main_menu() -> None:
    print_title("命令行数据预处理与分析工具 - 主菜单")
    for index, (label, _) in enumerate(MAIN_MENU, 1):
        print(f"  {index}. {label}")
    print("  0. 退出")


def _prompt_main_menu() -> int:
    _print_main_menu()
    while True:
        raw = ask("请输入功能编号：")
        if raw.isdigit() and 0 <= int(raw) <= len(MAIN_MENU):
            return int(raw)
        print_error("无效的菜单编号，请重新输入。")


def run() -> None:
    pd.set_option("display.max_columns", 50)
    pd.set_option("display.width", 200)
    state = AppState()
    print_info("欢迎使用命令行数据预处理与分析工具。")
    print_info("提示：在任意菜单输入 m 返回主菜单；输入 @编号（如 @3）可直接跳转到其他主菜单功能。")
    pending: Optional[int] = None
    while True:
        try:
            if pending is None:
                choice = _prompt_main_menu()
            else:
                choice = pending
                pending = None
            if choice == 0:
                print_info("感谢使用，再见！")
                break
            MAIN_MENU[choice - 1][1](state)
        except BackToMainMenu:
            continue
        except JumpToMenu as jump:
            if 1 <= jump.target <= len(MAIN_MENU):
                pending = jump.target
            else:
                print_error("无效的菜单编号。")
        except SystemExit:
            raise
        except Exception as exc:
            print_error(f"操作失败：{exc}")
