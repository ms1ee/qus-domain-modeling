"""Interactive command-line interface: menus, state management and operations."""
import os
from dataclasses import dataclass, field as dc_field
from datetime import datetime
from typing import Optional

import pandas as pd

import analysis
import data_io
import data_processor
import exporter
import formatter
import transformer
from history import HistoryManager
from models import DelimiterConfig, FormattingRule
from utils import (
    NavigationRequest,
    ask,
    ask_columns,
    ask_column,
    ask_float,
    ask_int,
    ask_path,
    ask_text,
    ask_yes_no,
    print_table,
    print_title,
)

WORKSPACE_DIR = os.path.join(os.getcwd(), "eda_workspace")
EXPORT_DIR = os.path.join(WORKSPACE_DIR, "exports")
DEFAULT_PREVIEW_ROWS = 10
DATE_OPTIONS = {
    "iso": "ISO 8601 (YYYY-MM-DD)",
    "iso_datetime": "ISO 8601 含时间 (YYYY-MM-DDTHH:MM:SS)",
    "cn": "中文格式 (YYYY年MM月DD日)",
    "slash": "斜杠格式 (YYYY/MM/DD)",
    "compact": "紧凑格式 (YYYYMMDD)",
}
DELIMITER_CHOICES = {"auto": "自动识别"}
DELIMITER_CHOICES.update(transformer.DELIMITER_OPTIONS)
CSV_ENCODINGS = {"utf-8-sig": "UTF-8（带BOM，推荐Excel打开）", "utf-8": "UTF-8", "gbk": "GBK"}
CSV_SEPARATORS = {",": "逗号(,)", ";": "分号(;)", "\t": "Tab制表符"}


@dataclass
class AppState:
    history: HistoryManager
    source_path: Optional[str] = None
    workbook: dict = dc_field(default_factory=dict)
    active_sheet: Optional[str] = None
    df: Optional[pd.DataFrame] = None
    preview_rows: int = DEFAULT_PREVIEW_ROWS
    formatting_rule: FormattingRule = dc_field(default_factory=FormattingRule)


# ---------------------------------------------------------------- helpers

def ask_option(prompt: str, options: dict) -> str:
    """Show numbered options and return the chosen key."""
    keys = list(options.keys())
    for number, key in enumerate(keys, 1):
        print(f"  {number}. {options[key]}")
    while True:
        raw = ask(prompt)
        if raw.isdigit() and 1 <= int(raw) <= len(keys):
            return keys[int(raw) - 1]
        if raw in keys:
            return raw
        print("输入错误：请输入有效的选项编号。")


def require_data(state: AppState) -> pd.DataFrame:
    if state.df is None:
        raise ValueError("尚未导入数据，请先在“数据导入”中导入Excel文件。")
    return state.df


def commit(state: AppState, df: pd.DataFrame, operation: str, description: str) -> None:
    state.df = df.reset_index(drop=True)
    if state.active_sheet is not None:
        state.workbook[state.active_sheet] = state.df
    state.history.record(operation, description)


def confirm_and_commit(state: AppState, df: pd.DataFrame, operation: str, description: str) -> None:
    print("结果预览：")
    print_table(df, max_rows=state.preview_rows)
    print(f"结果共 {len(df)} 行，{df.shape[1]} 列。")
    if ask_yes_no("是否将该结果设为当前数据？", default=True):
        commit(state, df, operation, description)
        print("已更新当前数据。")
    else:
        print("已取消，当前数据保持不变。")


def run_submenu(title: str, options: list, state: AppState) -> None:
    """Show a submenu until the user returns to the main menu."""
    while True:
        print_title(title)
        for idx, (label, _) in enumerate(options, 1):
            print(f"  {idx}. {label}")
        print("  0. 返回主菜单")
        choice = ask("请选择操作编号（m 返回主菜单，@编号 直接切换功能）: ")
        if choice == "0":
            return
        if not (choice.isdigit() and 1 <= int(choice) <= len(options)):
            print("输入错误：请输入有效的操作编号。")
            continue
        label, func = options[int(choice) - 1]
        print_title(label)
        try:
            func(state)
        except NavigationRequest:
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")


def prepare_export_frame(state: AppState, df: pd.DataFrame) -> pd.DataFrame:
    rule = state.formatting_rule
    mapping = formatter.load_mapping_table(rule.mappingFilePath) if rule.mappingFilePath else None
    return formatter.apply_formatting(df, rule, mapping)


def parse_sheet_selection(raw: str, names: list) -> list:
    if raw.strip().lower() == "all":
        return list(names)
    selected = []
    for part in raw.split(","):
        part = part.strip()
        if not part.isdigit() or not 1 <= int(part) <= len(names):
            raise ValueError(f"工作表编号“{part}”无效，请输入 1~{len(names)} 之间的编号。")
        name = names[int(part) - 1]
        if name not in selected:
            selected.append(name)
    if not selected:
        raise ValueError("未选择任何工作表。")
    return selected


def _base_name(state: AppState) -> str:
    if not state.source_path:
        return "data"
    return os.path.splitext(os.path.basename(state.source_path))[0] or "data"


# ---------------------------------------------------------------- 1. data import

def op_import_file(state: AppState) -> None:
    path = ask_path("请输入Excel文件路径（.xlsx/.xls）: ")
    data_file = data_io.open_data_file(path)
    names = data_io.list_sheet_names(path)
    print(f"文件“{data_file.fileName}”共 {data_file.sheetCount} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    raw = ask_text("请选择要导入的工作表编号（逗号分隔，输入 all 批量导入全部）: ")
    selected = parse_sheet_selection(raw, names)
    workbook = data_io.load_worksheets(path, selected)
    state.source_path = path
    state.workbook = workbook
    state.active_sheet = selected[0]
    state.df = workbook[selected[0]].reset_index(drop=True)
    for index, name in enumerate(selected, 1):
        info = data_io.build_worksheet_info(name, index, workbook[name])
        print(f"工作表“{info.name}”：{info.rowCount} 行 × {info.columnCount} 列")
    print(f"当前工作表：{state.active_sheet}")
    state.history.record("数据导入", f"导入文件 {data_file.fileName}，工作表：{', '.join(selected)}")
    op_show_metadata(state)


def op_show_metadata(state: AppState) -> None:
    df = require_data(state)
    print(f"当前工作表：{state.active_sheet}  记录数：{len(df)}  字段数：{df.shape[1]}")
    rows = [
        {
            "字段名": f.name,
            "数据类型": data_io.TYPE_LABELS[f.dataType],
            "缺失率": f"{f.missingRate:.2%}",
        }
        for f in data_io.build_field_metadata(df)
    ]
    print_table(pd.DataFrame(rows), max_rows=500)


def op_preview(state: AppState) -> None:
    df = require_data(state)
    n = ask_int(f"请输入预览行数（默认 {state.preview_rows}，1~1000）: ",
                default=state.preview_rows, minimum=1, maximum=1000)
    state.preview_rows = n
    print_table(data_io.preview(df, n), max_rows=n)


def op_switch_sheet(state: AppState) -> None:
    if not state.workbook:
        raise ValueError("尚未导入任何工作表。")
    names = list(state.workbook.keys())
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    raw = ask_text("请输入要切换到的工作表编号: ")
    selected = parse_sheet_selection(raw, names)
    if state.active_sheet is not None and state.df is not None:
        state.workbook[state.active_sheet] = state.df
    state.active_sheet = selected[0]
    state.df = state.workbook[selected[0]]
    print(f"已切换到工作表“{selected[0]}”。")


def menu_import(state: AppState) -> None:
    run_submenu("数据导入", [
        ("导入Excel文件（选择工作表）", op_import_file),
        ("查看数据元信息", op_show_metadata),
        ("数据预览", op_preview),
        ("切换当前工作表", op_switch_sheet),
    ], state)


# ---------------------------------------------------------------- 2. format operations

def op_row_to_column(state: AppState) -> None:
    df = require_data(state)
    key = ask_column(df, "请选择聚合字段（Key）编号或名称: ")
    value_cols = ask_columns(df, "请选择值字段（多个用逗号分隔）: ", exclude=(key,))
    delimiter = ask_option("请选择合并多列时使用的分隔符: ", transformer.DELIMITER_OPTIONS)
    connector = ask_text("请输入中间连接符（连接同组多个值，直接回车使用“、”）: ", default="、")
    prefix = ask_text("请输入前缀文本（直接回车表示无）: ", default="")
    suffix = ask_text("请输入后缀文本（直接回车表示无）: ", default="")
    merge = ask_yes_no("是否将多个值字段合并为一列（使用分隔符连接）?", default=False)
    config = DelimiterConfig(delimiter=delimiter, connector=connector, prefix=prefix, suffix=suffix)
    result = transformer.row_to_column(df, key, value_cols, config, merge_values=merge)
    confirm_and_commit(state, result, "行转列", f"聚合字段={key}，值字段={value_cols}")


def op_column_to_row(state: AppState) -> None:
    df = require_data(state)
    column = ask_column(df, "请选择需要逐行拆分的字段: ")
    choice = ask_option("请选择分隔符（推荐自动识别）: ", DELIMITER_CHOICES)
    if choice == "auto":
        delimiter = transformer.detect_delimiter(df[column])
        label = transformer.DELIMITER_OPTIONS.get(delimiter, delimiter)
        print(f"识别到分隔符：{label}")
    else:
        delimiter = choice
    qualifier = ask_option("请选择文本标记模式: ", transformer.QUALIFIER_MODES)
    prefix = ask_text("请输入前缀文本（直接回车表示无）: ", default="")
    suffix = ask_text("请输入后缀文本（直接回车表示无）: ", default="")
    config = DelimiterConfig(delimiter=delimiter, connector="", prefix=prefix, suffix=suffix)
    result = transformer.column_to_row(df, column, config, qualifier)
    confirm_and_commit(state, result, "列转行", f"拆分字段={column}，分隔符={repr(delimiter)}，标记={qualifier}")


def op_enum_replace(state: AppState) -> None:
    df = require_data(state)
    mapping_path = ask_path("请输入映射表路径（.csv/.xlsx，第一列原值，第二列替换值）: ")
    mapping = formatter.load_mapping_table(mapping_path)
    column = ask_column(df, "请选择需要替换的分类字段: ")
    result = formatter.replace_enum_values(df, column, mapping)
    changed = int((result[column].astype(str) != df[column].astype(str)).sum())
    print(f"共替换 {changed} 条记录。")
    confirm_and_commit(state, result, "枚举值替换", f"字段={column}，映射表={os.path.basename(mapping_path)}")


def op_number_format(state: AppState) -> None:
    df = require_data(state)
    columns = ask_columns(df, "请选择数值字段（多个逗号分隔，all 表示全部数值字段）: ",
                          numeric_only=True, allow_all=True)
    decimals = ask_int("请输入小数位数（0~10，默认2）: ", default=2, minimum=0, maximum=10)
    number_format = ask_option("请选择数值格式: ", formatter.NUMBER_FORMATS)
    result = df
    for col in columns:
        result = formatter.format_numbers(result, col, decimals, number_format)
    confirm_and_commit(state, result, "数值格式化",
                       f"字段={columns}，小数位={decimals}，格式={number_format}")


def op_date_format(state: AppState) -> None:
    df = require_data(state)
    columns = ask_columns(df, "请选择日期字段（多个逗号分隔，all 表示全部字段）: ", allow_all=True)
    options = dict(DATE_OPTIONS)
    options["custom"] = "自定义格式（strftime，如 %d/%m/%Y）"
    key = ask_option("请选择日期格式: ", options)
    if key == "custom":
        fmt = ask_text("请输入自定义日期格式: ")
        formatter.validate_date_format(fmt)
    else:
        fmt = key
    result = df
    for col in columns:
        if data_io.infer_data_type(df[col]) != data_io.DATE:
            print(f"提示：字段“{col}”不是日期型，已跳过。")
            continue
        result = formatter.standardize_dates(result, col, fmt)
    confirm_and_commit(state, result, "日期标准化", f"字段={columns}，格式={fmt}")


def op_string_process(state: AppState) -> None:
    df = require_data(state)
    columns = ask_columns(df, "请选择字符串字段（多个逗号分隔，all 表示全部字段）: ", allow_all=True)
    mode = ask_option("请选择字符串处理模式: ", formatter.STRING_MODES)
    result = df
    for col in columns:
        if data_io.infer_data_type(df[col]) == data_io.NUMERIC:
            print(f"提示：字段“{col}”为数值型，已跳过。")
            continue
        result = formatter.process_strings(result, col, mode)
    confirm_and_commit(state, result, "字符串处理", f"字段={columns}，模式={mode}")


def op_configure_rule(state: AppState) -> None:
    rule = state.formatting_rule
    decimals = ask_int(f"请输入导出时的小数位数（当前 {rule.decimalPlaces}）: ",
                       default=rule.decimalPlaces, minimum=0, maximum=10)
    number_format = ask_option("请选择数值格式: ", formatter.NUMBER_FORMATS)
    date_format = ask_option("请选择日期格式: ", DATE_OPTIONS)
    string_mode = ask_option("请选择字符串处理模式: ", formatter.STRING_MODES)
    mapping_path = None
    if ask_yes_no("是否使用映射表进行枚举替换?", default=bool(rule.mappingFilePath)):
        mapping_path = ask_path("请输入映射表路径（.csv/.xlsx）: ")
        formatter.load_mapping_table(mapping_path)
    state.formatting_rule = FormattingRule(
        decimalPlaces=decimals,
        numberFormat=number_format,
        dateFormat=date_format,
        stringProcessingMode=string_mode,
        mappingFilePath=mapping_path,
    )
    state.history.record("配置格式化规则", f"小数位={decimals}，数值格式={number_format}，"
                                          f"日期={date_format}，字符串={string_mode}")
    print("格式化规则已保存，可在数据导出时选择应用。")


def menu_format(state: AppState) -> None:
    run_submenu("数据格式操作", [
        ("行转列（聚合）", op_row_to_column),
        ("列转行（逐行拆分）", op_column_to_row),
        ("枚举值替换（映射表）", op_enum_replace),
        ("数值格式化", op_number_format),
        ("日期标准化", op_date_format),
        ("字符串处理", op_string_process),
        ("配置导出用格式化规则", op_configure_rule),
    ], state)


# ---------------------------------------------------------------- 3. cleaning

def op_missing_stats(state: AppState) -> None:
    df = require_data(state)
    stats = data_processor.missing_value_statistics(df)
    table = stats["field_table"].copy()
    table["缺失率"] = table["缺失率"].map(lambda x: f"{x:.2%}")
    print("按字段统计：")
    print_table(table, max_rows=500)
    print(f"存在缺失值的记录：{stats['records_with_missing']} / {stats['total_records']}")
    dist = stats["record_missing_distribution"]
    dist_table = pd.DataFrame({"缺失字段数": dist.index, "记录数": dist.values})
    print("按记录统计（缺失字段数分布）：")
    print_table(dist_table, max_rows=500)
    state.history.record("缺失值统计", f"记录缺失记录数={stats['records_with_missing']}")


def op_delete_missing(state: AppState) -> None:
    df = require_data(state)
    columns = ask_columns(df, "请选择参与判断的字段（多个逗号分隔，all 表示全部字段）: ", allow_all=True)
    scope = columns if len(columns) < df.shape[1] else None
    result = data_processor.delete_missing_rows(df, scope)
    print(f"删除前 {len(df)} 行，删除后 {len(result)} 行。")
    confirm_and_commit(state, result, "删除缺失值", f"判断字段={columns if scope else '全部'}")


def op_fill_missing(state: AppState) -> None:
    df = require_data(state)
    column = ask_column(df, "请选择需要填充的字段: ")
    options = {
        "mean": "均值（数值型）",
        "median": "中位数（数值型）",
        "mode": "众数",
        "zero": "0（数值型）",
        "ffill": "前向填充",
        "bfill": "后向填充",
        "constant": "自定义常量",
    }
    key = ask_option("请选择填充方式: ", options)
    method = key
    if key == "constant":
        value = ask_text("请输入填充常量: ")
        method = f"constant:{value}"
    result = data_processor.handle_missing_values_fill(df, column, method)
    filled = int(df[column].isna().sum() - result[column].isna().sum())
    print(f"共填充 {filled} 个缺失值。")
    confirm_and_commit(state, result, "缺失值填充", f"字段={column}，方式={method}")


def op_iqr(state: AppState) -> None:
    df = require_data(state)
    column = ask_column(df, "请选择数值字段: ", numeric_only=True)
    multiplier = ask_float("请输入 IQR 倍数（默认 1.5）: ", default=1.5, minimum=0.1)
    mask = analysis.iqr_outlier_mask(df, column, multiplier)
    lower, upper = analysis.iqr_bounds(analysis.numeric_series(df, column), multiplier)
    print(f"正常范围：[{lower:.4f}, {upper:.4f}]，异常值数量：{int(mask.sum())}")
    print_table(df.loc[mask], max_rows=20)
    state.history.record("IQR异常检测", f"字段={column}，倍数={multiplier}，异常数={int(mask.sum())}")


def op_zscore(state: AppState) -> None:
    df = require_data(state)
    column = ask_column(df, "请选择数值字段: ", numeric_only=True)
    threshold = ask_float("请输入 Z-score 阈值（默认 3.0）: ", default=3.0, minimum=0.1)
    mask = analysis.zscore_outlier_mask(df, column, threshold)
    print(f"Z-score 阈值 {threshold}，异常值数量：{int(mask.sum())}")
    print_table(df.loc[mask], max_rows=20)
    if ask_yes_no("是否添加 Z-score 标准化列并设为当前数据?", default=False):
        result = data_processor.add_zscore_column(df, column)
        commit(state, result, "Z-score标准化", f"字段={column}")
        print("已添加标准化列并更新当前数据。")
    else:
        state.history.record("Z-score异常检测", f"字段={column}，阈值={threshold}，异常数={int(mask.sum())}")


def op_outlier_handle(state: AppState) -> None:
    df = require_data(state)
    column = ask_column(df, "请选择数值字段: ", numeric_only=True)
    method = ask_option("请选择异常检测方法: ", {"iqr": "IQR 四分位距", "zscore": "Z-score"})
    if method == "iqr":
        multiplier = ask_float("请输入 IQR 倍数（默认 1.5）: ", default=1.5, minimum=0.1)
        mask = analysis.iqr_outlier_mask(df, column, multiplier)
        detail = f"IQR倍数={multiplier}"
    else:
        threshold = ask_float("请输入 Z-score 阈值（默认 3.0）: ", default=3.0, minimum=0.1)
        mask = analysis.zscore_outlier_mask(df, column, threshold)
        detail = f"Z阈值={threshold}"
    print(f"检测到异常值 {int(mask.sum())} 个。")
    action = ask_option("请选择异常值处理方式: ", {
        "mark": "标记（新增异常标记列）",
        "delete": "删除异常记录",
        "median": "替换为正常值中位数",
        "cap": "截断至正常值范围",
    })
    result = data_processor.handle_outliers(df, column, mask, action)
    confirm_and_commit(state, result, "异常值处理", f"字段={column}，检测={method}({detail})，处理={action}")


def menu_clean(state: AppState) -> None:
    run_submenu("数据内容清洗", [
        ("缺失值统计", op_missing_stats),
        ("删除缺失值记录", op_delete_missing),
        ("填充缺失值", op_fill_missing),
        ("IQR异常值检测", op_iqr),
        ("Z-score标准化/异常检测", op_zscore),
        ("异常值处理", op_outlier_handle),
    ], state)


# ---------------------------------------------------------------- 4. statistics

def op_descriptive(state: AppState) -> None:
    df = require_data(state)
    columns = ask_columns(df, "请选择字段（多个逗号分隔，all 表示全部字段）: ", allow_all=True)
    for col in columns:
        stats = analysis.get_descriptive_stats(df, col)
        print_title(f"字段：{col}")
        if "mean" in stats:
            rows = [
                ("均值", stats["mean"]),
                ("中位数", stats["median"]),
                ("标准差（样本）", stats["std"]),
                ("极差", stats["range"]),
                ("Q1（25%分位）", stats["quartiles"]["25%"]),
                ("Q3（75%分位）", stats["quartiles"]["75%"]),
            ]
            print_table(pd.DataFrame(rows, columns=["指标", "数值"]), max_rows=20)
        else:
            print(f"唯一值数量：{stats['unique_count']}")
            print(f"众数：{', '.join(stats['mode']) if stats['mode'] else '无'}")
            keys = list(stats["counts"].keys())
            table = pd.DataFrame({
                "取值": keys,
                "频数": [stats["counts"][k] for k in keys],
                "频率": [f"{stats['frequencies'][k]:.2%}" for k in keys],
            })
            print_table(table, max_rows=50)
    state.history.record("描述性统计", f"字段={columns}")


def op_distribution(state: AppState) -> None:
    df = require_data(state)
    column = ask_column(df, "请选择数值字段: ", numeric_only=True)
    method = ask_option("请选择分箱方式: ", {"width": "等宽分箱", "frequency": "等频分箱"})
    bins = ask_int("请输入分箱数量（2~100，默认10）: ", default=10, minimum=2, maximum=100)
    table = analysis.frequency_distribution(df, column, method, bins)
    display = table.rename(columns={"lower": "下界", "upper": "上界", "count": "频数", "rate": "频率"}).copy()
    display["频率"] = display["频率"].map(lambda x: f"{x:.2%}")
    print_table(display, max_rows=200)
    if ask_yes_no("是否将分布表保存到历史记录?", default=False):
        state.history.record("频数分布", f"字段={column}，方式={method}，分箱数={bins}", table)
        print("分布表已保存。")
    else:
        state.history.record("频数分布", f"字段={column}，方式={method}，分箱数={bins}")


def op_correlation(state: AppState) -> None:
    df = require_data(state)
    columns = ask_columns(df, "请选择至少两个数值字段（逗号分隔）: ", numeric_only=True)
    if len(columns) < 2:
        raise ValueError("相关系数分析至少需要两个数值字段。")
    method = ask_option("请选择相关系数方法: ", {"pearson": "Pearson 线性相关", "spearman": "Spearman 秩相关"})
    matrix = analysis.correlation_matrix(df, columns, method)
    print(matrix.round(4).to_string())
    state.history.record("相关系数分析", f"字段={columns}，方法={method}")


def menu_stats(state: AppState) -> None:
    run_submenu("统计分析", [
        ("描述性统计", op_descriptive),
        ("频数分布（分箱）", op_distribution),
        ("相关系数分析", op_correlation),
    ], state)


# ---------------------------------------------------------------- 5. split & export

def op_split_excel(state: AppState) -> None:
    df = require_data(state)
    field_name = ask_column(df, "请选择用于拆分的分类字段: ")
    export_df = df
    if ask_yes_no("是否应用已配置的格式化规则导出?", default=False):
        export_df = prepare_export_frame(state, df)
    out_dir = ask_text(f"请输入输出目录（默认 {EXPORT_DIR}）: ", default=EXPORT_DIR)
    parts = exporter.split_by_field(export_df, field_name)
    paths = exporter.export_split_excel(parts, out_dir, _base_name(state))
    for path in paths:
        print(f"已导出：{path}")
    description = f"拆分字段={field_name}，生成 {len(paths)} 个Excel文件，目录={out_dir}"
    if ask_yes_no("是否同时输出为单个多工作表Excel文件?", default=False):
        book = os.path.join(out_dir, f"{_base_name(state)}_{field_name}_汇总.xlsx")
        exporter.export_split_workbook(parts, book)
        print(f"已导出多工作表文件：{book}")
        description += "，并输出多工作表文件"
    state.history.record("拆分导出Excel", description)


def op_split_csv(state: AppState) -> None:
    df = require_data(state)
    field_name = ask_column(df, "请选择用于拆分的分类字段: ")
    export_df = df
    if ask_yes_no("是否应用已配置的格式化规则导出?", default=False):
        export_df = prepare_export_frame(state, df)
    encoding = ask_option("请选择CSV编码: ", CSV_ENCODINGS)
    sep = ask_option("请选择CSV分隔符: ", CSV_SEPARATORS)
    out_dir = ask_text(f"请输入输出目录（默认 {EXPORT_DIR}）: ", default=EXPORT_DIR)
    parts = exporter.split_by_field(export_df, field_name)
    paths = exporter.export_split_csv(parts, out_dir, _base_name(state), encoding, sep)
    for path in paths:
        print(f"已导出：{path}")
    state.history.record("批量导出CSV", f"拆分字段={field_name}，生成 {len(paths)} 个CSV文件，目录={out_dir}")


def menu_export(state: AppState) -> None:
    run_submenu("数据拆分与导出", [
        ("按分类字段拆分导出Excel", op_split_excel),
        ("按分类字段批量导出CSV", op_split_csv),
    ], state)


# ---------------------------------------------------------------- 6. history

def op_list_history(state: AppState) -> None:
    entries = state.history.entries
    if not entries:
        print("暂无历史记录。")
        return
    table = pd.DataFrame([
        {
            "编号": e.entryId,
            "时间": e.timestamp,
            "操作": e.operationType,
            "说明": e.description,
            "已保存结果": "是" if e.resultFile else "否",
        }
        for e in entries
    ])
    print_table(table, max_rows=200)


def op_save_result(state: AppState) -> None:
    df = require_data(state)
    description = ask_text("请输入本次结果的说明: ")
    entry = state.history.record("保存结果", description, df)
    print(f"结果已保存，编号：{entry.entryId}")


def op_load_result(state: AppState) -> None:
    entry_id = ask_text("请输入要加载的历史结果编号: ")
    df = state.history.load_result(entry_id)
    commit(state, df, "加载历史结果", f"加载结果 {entry_id}")
    print("已将历史结果设为当前数据：")
    print_table(df, max_rows=state.preview_rows)


def op_preview_result(state: AppState) -> None:
    entry_id = ask_text("请输入要预览的历史结果编号: ")
    df = state.history.load_result(entry_id)
    print_table(df, max_rows=state.preview_rows)


def menu_history(state: AppState) -> None:
    run_submenu("历史记录", [
        ("查看历史记录", op_list_history),
        ("保存当前结果", op_save_result),
        ("加载历史结果为当前数据", op_load_result),
        ("预览历史结果", op_preview_result),
    ], state)


# ---------------------------------------------------------------- main loop

MAIN_MENU = {
    "1": ("数据导入", menu_import),
    "2": ("数据格式操作", menu_format),
    "3": ("数据内容清洗", menu_clean),
    "4": ("统计分析", menu_stats),
    "5": ("数据拆分与导出", menu_export),
    "6": ("历史记录", menu_history),
}


def run() -> None:
    state = AppState(history=HistoryManager(WORKSPACE_DIR))
    print("数据预处理与分析命令行工具（输入 m 返回主菜单，@编号 直接切换功能）")
    pending = None
    while True:
        try:
            if pending is None:
                print_title("主菜单")
                for key, (label, _) in MAIN_MENU.items():
                    print(f"  {key}. {label}")
                print("  0. 退出程序")
                choice = ask("请输入功能编号: ")
            else:
                choice = pending
                pending = None
            if choice == "0":
                print("感谢使用，再见！")
                break
            if choice not in MAIN_MENU:
                print("输入错误：请输入主菜单中的有效编号。")
                continue
            MAIN_MENU[choice][1](state)
        except NavigationRequest as nav:
            pending = None if nav.target == "main" else nav.target
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            break
