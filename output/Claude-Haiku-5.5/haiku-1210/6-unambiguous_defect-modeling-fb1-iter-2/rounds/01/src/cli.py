"""交互式命令行界面：主菜单、各功能子菜单、功能流程与会话状态管理。"""
import os
from datetime import datetime

import pandas as pd

from analysis import (
    CORRELATION_METHODS,
    DISTRIBUTION_METHODS,
    OUTLIER_HANDLING_OPTIONS,
    correlation_matrix,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
    handle_outliers,
    iqr_bounds,
    zscore_normalize,
)
from data_io import get_field_metadata, get_workbook_info, read_mapping_table, read_sheet
from data_processor import (
    FILL_METHOD_OPTIONS,
    STRING_MODE_OPTIONS,
    FormattingRule,
    apply_formatting_rule,
    delete_missing_rows,
    fill_missing_with_constant,
    format_numeric,
    handle_missing_values_fill,
    missing_value_statistics,
    process_strings,
    replace_enum_values,
    standardize_dates,
    validate_date_format,
)
from history import OperationHistory
from row_column import (
    DELIMITER_OPTIONS,
    QUOTE_MODE_OPTIONS,
    column_to_row,
    describe_delimiter,
    detect_delimiter_for_series,
    row_join,
    row_to_column,
)
from splitter import (
    export_split_csv,
    export_split_excel,
    legal_sheet_name,
    safe_filename,
    split_by_field,
)
from utils import (
    OUTPUT_DIR,
    TYPE_NUMERIC,
    NavigateTo,
    detect_field_type,
    numeric_columns,
    print_dataframe,
    prompt,
    prompt_choice,
    prompt_columns,
    prompt_float,
    prompt_int,
    prompt_nonempty,
    prompt_text,
    prompt_yes_no,
    resolve_columns,
)

MAIN_MENU = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "历史记录"),
    ("0", "退出程序"),
]

CSV_SEPARATOR_OPTIONS = [(",", "逗号"), (";", "分号"), ("\t", "制表符")]
CSV_ENCODING_OPTIONS = [
    ("utf-8-sig", "UTF-8（带 BOM，Excel 可直接打开）"),
    ("gbk", "GBK（中文 Windows 旧版 Excel）"),
]


class AppState:
    """会话状态：已导入的数据集、当前数据集、预览设置与操作历史。"""

    def __init__(self):
        self.workbook = None
        self.datasets = {}
        self.current_name = None
        self.preview_rows = 5
        self.rule = None
        self.started_at = datetime.now()
        self.history = OperationHistory(os.path.join(OUTPUT_DIR, "history"), max_entries=50)

    def current(self):
        if self.current_name is None:
            return None, None
        return self.current_name, self.datasets[self.current_name]


# ---------------------------------------------------------------- 通用辅助

def require_dataset(state):
    name, df = state.current()
    if df is None:
        raise ValueError("尚未导入数据，请先在「数据导入」中导入工作簿。")
    return name, df


def pick_numeric_column(df, message="请选择数值字段"):
    columns = numeric_columns(df)
    if not columns:
        raise ValueError("当前数据集中没有数值型字段。")
    return prompt_columns(message, columns)


def commit_result(state, name, operation, result):
    """展示处理结果，询问是否替换当前数据集，并将结果保存到历史记录。"""
    print(f"处理完成：结果共 {len(result)} 行、{len(result.columns)} 列。")
    print_dataframe(result.head(state.preview_rows), "结果预览")
    if prompt_yes_no("是否用处理结果替换当前数据集？", default=True):
        state.datasets[name] = result
        state.current_name = name
        print("已替换当前数据集。")
    entry = state.history.record(operation, name, result)
    print(f"结果已保存至历史记录：{entry['saved_result_path']}")


def make_export_dir(name, kind):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(OUTPUT_DIR, "exports", f"{safe_filename(name)}_{kind}_{stamp}")


def _fmt(value):
    return "N/A" if value is None else f"{value:.4f}"


def run_submenu(title, options):
    """通用子菜单循环。options: [(编号, 标签, 动作函数)]；输入 0 返回主菜单。"""
    while True:
        print(f"\n===== {title} =====")
        for key, label, _ in options:
            print(f"  {key}. {label}")
        print("  0. 返回主菜单")
        print("  提示：输入 @编号 可直接切换到其他功能（@0 返回主菜单）")
        choice = prompt("请输入功能编号: ")
        if choice == "0":
            return
        action = None
        for key, _, func in options:
            if key == choice:
                action = func
                break
        if action is None:
            print("输入错误：请输入菜单中列出的编号。")
            continue
        try:
            action()
        except (NavigateTo, EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:
            print(f"【错误】{exc}")


# ---------------------------------------------------------------- 1. 数据导入

def menu_import(state):
    run_submenu("数据导入", [
        ("1", "导入 Excel 工作簿", lambda: do_import_workbook(state)),
        ("2", "查看当前数据元信息", lambda: do_show_metadata(state)),
        ("3", "数据预览", lambda: do_preview(state)),
        ("4", "切换当前数据集", lambda: do_switch_dataset(state)),
    ])


def do_import_workbook(state):
    path = prompt_nonempty("请输入 Excel 文件路径（.xlsx/.xls）").strip('"').strip("'")
    info = get_workbook_info(path)
    print(f"文件格式：{info['file_format']}，工作表数量：{info['sheet_count']}")
    print("工作表：" + "、".join(info["sheet_names"]))
    if info["sheet_count"] == 0:
        raise ValueError("该工作簿中没有任何工作表。")
    mode = prompt_choice("请选择导入方式", ["导入单个工作表", "批量导入全部工作表"])
    if mode == 0:
        index = prompt_choice("请选择工作表", info["sheet_names"])
        sheets = [info["sheet_names"][index]]
    else:
        sheets = info["sheet_names"]
    base = os.path.splitext(os.path.basename(info["file_path"]))[0]
    imported = []
    for sheet in sheets:
        df = read_sheet(info["file_path"], sheet)
        dataset_name = f"{base}-{sheet}"
        state.datasets[dataset_name] = df
        imported.append(dataset_name)
        print(f"已导入「{dataset_name}」：{len(df)} 行，{len(df.columns)} 列")
    state.workbook = info
    state.current_name = imported[0]
    print(f"当前数据集：{state.current_name}")


def do_show_metadata(state):
    name, df = require_dataset(state)
    metadata = get_field_metadata(df)
    table = pd.DataFrame([
        {
            "字段名": m["name"],
            "数据类型": m["data_type"],
            "缺失比例": f"{m['missing_ratio']:.2%}",
        }
        for m in metadata
    ])
    print(f"数据集「{name}」：{len(df)} 行，{len(df.columns)} 列")
    print_dataframe(table, "字段元信息")


def do_preview(state):
    name, df = require_dataset(state)
    rows = prompt_int("请输入预览行数", default=state.preview_rows, min_value=1, max_value=1000)
    state.preview_rows = rows
    print_dataframe(df.head(rows), f"数据集「{name}」前 {rows} 行预览")


def do_switch_dataset(state):
    if not state.datasets:
        raise ValueError("尚无已导入的数据集。")
    names = list(state.datasets)
    index = prompt_choice("请选择要使用的数据集", names)
    state.current_name = names[index]
    print(f"当前数据集已切换为：{state.current_name}")


# ---------------------------------------------------------------- 2. 数据格式操作

def menu_format(state):
    run_submenu("数据格式操作", [
        ("1", "行转列（按聚合键展开为多列）", lambda: do_row_to_column(state)),
        ("2", "列转行（按分隔符拆分为多行）", lambda: do_column_to_row(state)),
        ("3", "逐行合并为文本（可配置分隔符与引号）", lambda: do_row_join(state)),
        ("4", "枚举值替换（映射表）", lambda: do_replace_enum(state)),
        ("5", "数值格式化（小数位/百分比/科学计数法）", lambda: do_format_numeric(state)),
        ("6", "日期标准化（ISO 8601 / 自定义格式）", lambda: do_standardize_date(state)),
        ("7", "字符串处理（大小写/空格/特殊字符）", lambda: do_string_process(state)),
    ])


def do_row_to_column(state):
    name, df = require_dataset(state)
    columns = list(df.columns)
    key = prompt_columns("请选择聚合键字段（编号或名称）", columns)
    value = prompt_columns("请选择值字段", columns)
    connector = prompt_text("请输入连接符", default="_")
    prefix = prompt_text("请输入列名前缀（可留空）")
    suffix = prompt_text("请输入列名后缀（可留空）")
    result = row_to_column(df, key, value, connector, prefix, suffix)
    commit_result(state, name, "行转列", result)


def do_column_to_row(state):
    name, df = require_dataset(state)
    column = prompt_columns("请选择要拆分的字段", list(df.columns))
    index = prompt_choice(
        "请选择分隔符模式",
        ["自动识别"] + [label for _, label in DELIMITER_OPTIONS],
    )
    delimiter = None if index == 0 else DELIMITER_OPTIONS[index - 1][0]
    detected = delimiter or detect_delimiter_for_series(df[column])
    print(f"使用分隔符：{describe_delimiter(detected)}")
    result = column_to_row(df, column, delimiter)
    commit_result(state, name, "列转行(拆分)", result)


def do_row_join(state):
    name, df = require_dataset(state)
    columns = prompt_columns("请选择要合并的字段（多个用逗号分隔）", list(df.columns), multiple=True)
    index = prompt_choice("请选择分隔符", [label for _, label in DELIMITER_OPTIONS])
    delimiter = DELIMITER_OPTIONS[index][0]
    connector = prompt_text("请输入中间连接符（可留空）")
    prefix = prompt_text("请输入前缀（可留空）")
    suffix = prompt_text("请输入后缀（可留空）")
    quote_index = prompt_choice("请选择文本标记（引号）模式", [label for _, label in QUOTE_MODE_OPTIONS])
    quote_mode = QUOTE_MODE_OPTIONS[quote_index][0]
    output_column = prompt_text("请输入输出字段名", default="合并结果")
    result = row_join(df, columns, delimiter, connector, prefix, suffix, quote_mode, output_column)
    commit_result(state, name, "逐行合并为文本", result)


def do_replace_enum(state):
    name, df = require_dataset(state)
    path = prompt_nonempty("请输入映射表文件路径（.csv/.xlsx/.xls，第一列原值、第二列新值）").strip('"').strip("'")
    mapping = read_mapping_table(path)
    print(f"映射表共 {len(mapping)} 条有效映射。")
    column = prompt_columns("请选择要替换枚举值的字段", list(df.columns))
    result = replace_enum_values(df, column, mapping)
    commit_result(state, name, f"枚举值替换({column})", result)


def do_format_numeric(state):
    name, df = require_dataset(state)
    column = pick_numeric_column(df)
    decimal_places = prompt_int("请输入小数位数", default=2, min_value=0, max_value=15)
    percentage = prompt_yes_no("是否以百分比显示（数值视为小数比例，如 0.25 显示为 25.00%）", default=False)
    scientific = prompt_yes_no("是否以科学计数法显示", default=False)
    result = format_numeric(df, column, decimal_places, percentage, scientific)
    commit_result(state, name, f"数值格式化({column})", result)


def do_standardize_date(state):
    name, df = require_dataset(state)
    column = prompt_columns("请选择日期字段", list(df.columns))
    index = prompt_choice("请选择日期格式", ["ISO 8601（YYYY-MM-DD）", "自定义格式"])
    if index == 0:
        date_format = "ISO"
    else:
        date_format = validate_date_format(
            prompt_nonempty("请输入自定义格式（如 %Y/%m/%d、%d-%b-%Y）")
        )
    result = standardize_dates(df, column, date_format)
    commit_result(state, name, f"日期标准化({column})", result)


def do_string_process(state):
    name, df = require_dataset(state)
    column = prompt_columns("请选择字符串字段", list(df.columns))
    index = prompt_choice("请选择字符串处理模式", [label for _, label in STRING_MODE_OPTIONS])
    mode = STRING_MODE_OPTIONS[index][0]
    result = process_strings(df, column, mode)
    commit_result(state, name, f"字符串处理({column})", result)


# ---------------------------------------------------------------- 3. 数据内容清洗

def menu_cleaning(state):
    run_submenu("数据内容清洗", [
        ("1", "缺失值统计", lambda: do_missing_statistics(state)),
        ("2", "删除缺失值记录", lambda: do_delete_missing(state)),
        ("3", "填充缺失值", lambda: do_fill_missing(state)),
        ("4", "IQR 异常值检测", lambda: do_detect_outliers(state)),
        ("5", "异常值处理（标记/删除/替换）", lambda: do_handle_outliers(state)),
        ("6", "Z-score 标准化", lambda: do_zscore(state)),
    ])


def do_missing_statistics(state):
    name, df = require_dataset(state)
    stats = missing_value_statistics(df)
    print(f"数据集整体缺失率：{stats['dataset_missing_ratio']:.2%}")
    print(f"含缺失值的记录数：{stats['affected_record_count']}")
    print_dataframe(stats["field_summary"], "字段缺失统计")


def do_delete_missing(state):
    name, df = require_dataset(state)
    columns = None
    if not prompt_yes_no("是否对全部字段检查缺失值", default=True):
        columns = prompt_columns("请选择检查缺失值的字段（多个用逗号分隔）", list(df.columns), multiple=True)
    result = delete_missing_rows(df, columns)
    print(f"删除前 {len(df)} 行，删除后 {len(result)} 行。")
    commit_result(state, name, "删除缺失值记录", result)


def do_fill_missing(state):
    name, df = require_dataset(state)
    column = prompt_columns("请选择要填充的字段", list(df.columns))
    index = prompt_choice("请选择填充方法", [label for _, label in FILL_METHOD_OPTIONS])
    method = FILL_METHOD_OPTIONS[index][0]
    if method == "constant":
        value = prompt_nonempty("请输入填充常量")
        result = fill_missing_with_constant(df, column, value)
    else:
        result = handle_missing_values_fill(df, column, method)
    commit_result(state, name, f"填充缺失值({column}-{method})", result)


def do_detect_outliers(state):
    name, df = require_dataset(state)
    column = pick_numeric_column(df)
    outliers = detect_outliers_iqr(df, column)
    numeric = pd.to_numeric(df[column], errors="coerce").dropna()
    lower, upper, q1, q3 = iqr_bounds(numeric)
    ratio = len(outliers) / len(df) if len(df) else 0.0
    print(f"字段「{column}」IQR 统计：Q1={q1:.4f}，Q3={q3:.4f}，下界={lower:.4f}，上界={upper:.4f}")
    print(f"异常值数量：{len(outliers)}（占比 {ratio:.2%}）")
    if len(outliers):
        print_dataframe(outliers.head(state.preview_rows), "异常记录预览")
    else:
        print("未发现异常值。")


def do_handle_outliers(state):
    name, df = require_dataset(state)
    column = pick_numeric_column(df)
    method_index = prompt_choice("请选择异常值检测方法", ["IQR（四分位距）", "Z-score"])
    method = "iqr" if method_index == 0 else "zscore"
    threshold = None
    if method == "zscore":
        threshold = prompt_float("请输入 Z-score 阈值", default=3.0, min_value=0.1)
    handling_index = prompt_choice("请选择异常值处理方式", [label for _, label in OUTLIER_HANDLING_OPTIONS])
    handling = OUTLIER_HANDLING_OPTIONS[handling_index][0]
    result = handle_outliers(df, column, method, handling, threshold)
    commit_result(state, name, f"异常值处理({column}-{method}-{handling})", result)


def do_zscore(state):
    name, df = require_dataset(state)
    column = pick_numeric_column(df)
    result = zscore_normalize(df, column)
    print(f"已新增标准化字段：{column}_zscore")
    commit_result(state, name, f"Z-score标准化({column})", result)


# ---------------------------------------------------------------- 4. 统计分析

def menu_analysis(state):
    run_submenu("统计分析", [
        ("1", "描述性统计", lambda: do_descriptive_statistics(state)),
        ("2", "频数分布（等宽/等频分箱）", lambda: do_frequency_distribution(state)),
        ("3", "相关系数（Pearson/Spearman）", lambda: do_correlation(state)),
    ])


def do_descriptive_statistics(state):
    name, df = require_dataset(state)
    column = prompt_columns("请选择要统计的字段", list(df.columns))
    stats = get_descriptive_stats(df, column)
    if "mean" in stats:
        quartiles = stats["quartiles"]
        table = pd.DataFrame([
            {"指标": "均值", "数值": _fmt(stats["mean"])},
            {"指标": "中位数", "数值": _fmt(stats["median"])},
            {"指标": "标准差（样本）", "数值": _fmt(stats["std"])},
            {"指标": "极差", "数值": _fmt(stats["range"])},
            {"指标": "Q1（25%）", "数值": _fmt(quartiles["25%"])},
            {"指标": "Q3（75%）", "数值": _fmt(quartiles["75%"])},
        ])
        print_dataframe(table, f"数值型字段「{column}」描述性统计")
    else:
        counts = stats["counts"]
        table = pd.DataFrame([
            {"取值": key, "频数": value, "频率": f"{stats['frequencies'][key]:.2%}"}
            for key, value in counts.items()
        ], columns=["取值", "频数", "频率"])
        print_dataframe(table, f"分类型字段「{column}」频数统计")
        print(f"众数：{'、'.join(stats['mode']) or 'N/A'}")
        print(f"唯一值个数：{stats['unique_count']}")


def do_frequency_distribution(state):
    name, df = require_dataset(state)
    column = pick_numeric_column(df)
    index = prompt_choice("请选择分箱方法", ["等宽分箱", "等频分箱"])
    method = DISTRIBUTION_METHODS[index]
    bins = prompt_int("请输入分箱数量", default=10, min_value=1, max_value=1000)
    table = frequency_distribution(df, column, method, bins)
    print_dataframe(table.round(4), f"字段「{column}」频数分布")


def do_correlation(state):
    name, df = require_dataset(state)
    columns = prompt_columns(
        "请选择至少两个数值字段（多个用逗号分隔）", numeric_columns(df), multiple=True
    )
    index = prompt_choice("请选择相关系数方法", ["Pearson（线性相关）", "Spearman（秩相关）"])
    method = CORRELATION_METHODS[index]
    matrix = correlation_matrix(df, columns, method)
    table = matrix.round(4).reset_index().rename(columns={"index": "字段"})
    print_dataframe(table, f"相关系数矩阵（{method}）")


# ---------------------------------------------------------------- 5. 数据拆分与导出

def menu_split_export(state):
    run_submenu("数据拆分与导出", [
        ("1", "按字段拆分预览", lambda: do_split_preview(state)),
        ("2", "导出为 Excel（每个字段值一个文件）", lambda: do_export_excel(state)),
        ("3", "批量导出为 CSV", lambda: do_export_csv(state)),
    ])


def do_split_preview(state):
    name, df = require_dataset(state)
    field = prompt_columns("请选择拆分字段", list(df.columns))
    partitions = split_by_field(df, field)
    rows = [
        {"字段值": key, "工作表名": legal_sheet_name(key), "记录数": len(part)}
        for key, part in partitions.items()
    ]
    print_dataframe(pd.DataFrame(rows), f"按「{field}」拆分结果（共 {len(partitions)} 个分区）")


def ask_export_formatter(state, df):
    """可选地配置格式化规则，返回用于导出前处理的函数（或 None）。"""
    if not prompt_yes_no("导出前是否应用格式化规则", default=False):
        return None
    columns = list(df.columns)
    decimal_places = prompt_int("数值小数位数", default=2, min_value=0, max_value=15)
    percentage = prompt_yes_no("数值是否以百分比显示", default=False)
    scientific = prompt_yes_no("数值是否以科学计数法显示", default=False)
    index = prompt_choice("日期格式", ["ISO 8601（YYYY-MM-DD）", "自定义格式"])
    if index == 0:
        date_format = "ISO"
    else:
        date_format = validate_date_format(prompt_nonempty("请输入自定义日期格式"))
    index = prompt_choice(
        "字符串处理模式",
        ["不处理"] + [label for _, label in STRING_MODE_OPTIONS],
    )
    string_mode = "none" if index == 0 else STRING_MODE_OPTIONS[index - 1][0]
    mapping, mapping_column = {}, None
    if prompt_yes_no("是否使用映射表进行枚举值替换", default=False):
        mapping = read_mapping_table(prompt_nonempty("请输入映射表路径").strip('"').strip("'"))
        mapping_column = prompt_columns("请选择应用映射的字段", columns)
    raw_targets = prompt_text("请输入应用格式化的字段（多个用逗号分隔，回车表示全部）")
    targets = resolve_columns(raw_targets, columns, multiple=True) if raw_targets else None
    if targets and mapping_column and mapping_column not in targets:
        targets.append(mapping_column)
    rule = FormattingRule(
        decimal_places=decimal_places,
        percentage=percentage,
        scientific_notation=scientific,
        date_format=date_format,
        string_processing_mode=string_mode,
        mapping=mapping,
        mapping_column=mapping_column,
    )
    state.rule = rule
    print("格式化规则已配置，将在导出前应用。")
    return lambda part: apply_formatting_rule(part, rule, targets)


def do_export_excel(state):
    name, df = require_dataset(state)
    field = prompt_columns("请选择拆分字段", list(df.columns))
    partitions = split_by_field(df, field)
    formatter = ask_export_formatter(state, df)
    out_dir = make_export_dir(name, "excel")
    paths = export_split_excel(partitions, out_dir, name, formatter)
    print(f"已导出 {len(paths)} 个 Excel 文件到：{out_dir}")
    state.history.record(f"拆分导出Excel({field})", name, None)


def do_export_csv(state):
    name, df = require_dataset(state)
    field = prompt_columns("请选择拆分字段", list(df.columns))
    partitions = split_by_field(df, field)
    sep_index = prompt_choice("请选择 CSV 分隔符", [label for _, label in CSV_SEPARATOR_OPTIONS])
    sep = CSV_SEPARATOR_OPTIONS[sep_index][0]
    enc_index = prompt_choice("请选择文件编码", [label for _, label in CSV_ENCODING_OPTIONS])
    encoding = CSV_ENCODING_OPTIONS[enc_index][0]
    formatter = ask_export_formatter(state, df)
    out_dir = make_export_dir(name, "csv")
    paths = export_split_csv(partitions, out_dir, name, sep=sep, encoding=encoding, formatter=formatter)
    print(f"已导出 {len(paths)} 个 CSV 文件到：{out_dir}")
    state.history.record(f"拆分导出CSV({field})", name, None)


# ---------------------------------------------------------------- 6. 历史记录

def menu_history(state):
    run_submenu("历史记录", [
        ("1", "查看历史记录", lambda: state.history.display()),
        ("2", "加载历史结果", lambda: do_load_history(state)),
        ("3", "保存当前数据集到历史", lambda: do_save_current(state)),
    ])


def do_load_history(state):
    index = prompt_int("请输入历史记录序号", min_value=1)
    result = state.history.load_result(index)
    print_dataframe(result.head(state.preview_rows), f"历史结果 #{index} 预览")
    if prompt_yes_no("是否将该结果加载为当前数据集", default=False):
        dataset_name = f"历史结果-{index}"
        state.datasets[dataset_name] = result
        state.current_name = dataset_name
        print(f"当前数据集已切换为：{dataset_name}")


def do_save_current(state):
    name, df = require_dataset(state)
    entry = state.history.record("手动保存", name, df)
    print(f"已保存至历史记录：{entry['saved_result_path']}")


# ---------------------------------------------------------------- 主菜单与主循环

HANDLERS = {
    "1": menu_import,
    "2": menu_format,
    "3": menu_cleaning,
    "4": menu_analysis,
    "5": menu_split_export,
    "6": menu_history,
}


def prompt_main_menu():
    print("\n==========================================")
    print("          数据预处理与分析工具")
    print("==========================================")
    for key, label in MAIN_MENU:
        print(f"  {key}. {label}")
    print("提示：在任意菜单输入 @编号 可直接切换功能")
    valid = {key for key, _ in MAIN_MENU}
    while True:
        choice = prompt("请输入功能编号: ")
        if choice in valid:
            return choice
        print("输入错误：请输入主菜单中列出的编号。")


def run():
    state = AppState()
    print("欢迎使用数据预处理与分析工具。")
    target = None
    while True:
        try:
            if target is None:
                choice = prompt_main_menu()
                if choice == "0":
                    print("感谢使用，再见！")
                    return
                target = choice
            HANDLERS[target](state)
            target = None
        except NavigateTo as nav:
            target = None if nav.target == "main" else nav.target
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            return
        except Exception as exc:
            print(f"【错误】{exc}")
            target = None
