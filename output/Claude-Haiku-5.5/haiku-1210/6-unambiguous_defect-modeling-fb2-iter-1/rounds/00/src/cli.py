"""Interactive command-line interface: menus, input validation and workflow control."""
import math
import os
import re

import pandas as pd
from pandas.api import types as ptypes

from src import analysis, data_processor, exporter, io_handler
from src.history import OperationHistory

OUTPUT_DIR = "output"
HISTORY_FILE_NAME = "history.json"
MAX_PREVIEW_ROWS = 1000

TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}

DELIMITER_CHOICES = {
    "1": ("自动识别（逗号/分号/空格/Tab）", "auto"),
    "2": ("逗号", "comma"),
    "3": ("分号", "semicolon"),
    "4": ("空格", "space"),
    "5": ("Tab 制表符", "tab"),
}
QUALIFIER_CHOICES = {
    "1": ("不加文本标识符", "none"),
    "2": ("全部加双引号", "all"),
    "3": ("非数值内容加双引号", "non_numeric"),
    "4": ("含分隔符或引号时加双引号", "minimal"),
}
NUMBER_CHOICES = {
    "1": ("普通小数", "decimal"),
    "2": ("百分比", "percent"),
    "3": ("科学计数法", "scientific"),
}
STRING_CHOICES = {
    "1": ("转大写", "upper"),
    "2": ("转小写", "lower"),
    "3": ("首字母大写", "title"),
    "4": ("去除首尾空格", "trim"),
    "5": ("去除所有空格", "remove_spaces"),
    "6": ("过滤特殊字符", "filter_special"),
}
CSV_SEP_CHOICES = {
    "1": ("逗号 ,", ","),
    "2": ("分号 ;", ";"),
    "3": ("Tab 制表符", "\t"),
}
ENCODING_CHOICES = {
    "1": ("UTF-8（带 BOM，Excel 兼容）", "utf-8-sig"),
    "2": ("GBK", "gbk"),
}


class BackToMain(Exception):
    """Raised when the user types 'm' to return to the main menu."""


class ExitProgram(Exception):
    """Raised when the user types 'q' to quit."""


class Session:
    """Runtime state: loaded workbook, datasets, active data and operation history."""

    def __init__(self):
        self.file_path = None
        self.sheet_names = []
        self.datasets = {}
        self.active_sheet = None
        self.df = None
        self.current_menu = "主菜单"
        self.output_dir = os.path.abspath(OUTPUT_DIR)
        self.preview_rows = io_handler.DEFAULT_PREVIEW_ROWS
        self.history = OperationHistory(
            storage_path=os.path.join(self.output_dir, HISTORY_FILE_NAME)
        )

    def require_data(self):
        if self.df is None:
            raise ValueError("请先在【数据导入】中导入数据。")
        return self.df

    def set_data(self, df, operation, parameters):
        self.df = df
        if self.active_sheet is not None and self.active_sheet in self.datasets:
            self.datasets[self.active_sheet] = df
        self.history.add(operation, parameters)
        print(f"操作完成，当前数据共 {len(df)} 行、{df.shape[1]} 列。")


# ---------------------------------------------------------------------------
# Input helpers with validation
# ---------------------------------------------------------------------------

def ask(prompt):
    """Read a stripped input line; 'm' returns to main menu, 'q' quits."""
    value = input(prompt).strip()
    if value.lower() == "m":
        raise BackToMain()
    if value.lower() == "q":
        raise ExitProgram()
    return value


def ask_nonempty(prompt):
    while True:
        value = ask(prompt)
        if value:
            return value
        print("输入不能为空，请重新输入。")


def ask_int(prompt, minimum=None, maximum=None, default=None):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入无效：必须大于或等于 {minimum}。")
            continue
        if maximum is not None and value > maximum:
            print(f"输入无效：必须小于或等于 {maximum}。")
            continue
        return value


def ask_float(prompt, minimum=None, default=None):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入无效：请输入有限的数字。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入无效：必须大于或等于 {minimum}。")
            continue
        return value


def ask_option(prompt, choices):
    """choices: dict key -> (label, value). Returns the selected value."""
    for key, (label, _) in choices.items():
        print(f"  {key}. {label}")
    while True:
        raw = ask(prompt)
        if raw in choices:
            return choices[raw][1]
        print("输入无效，请输入上方列出的编号。")


def ask_yes_no(prompt):
    while True:
        raw = ask(f"{prompt}（y/n）：").lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y 或 n。")


def _candidate_columns(df, numeric_only):
    columns = list(df.columns)
    if numeric_only:
        columns = [c for c in columns
                   if ptypes.is_numeric_dtype(df[c]) and not ptypes.is_bool_dtype(df[c])]
    return columns


def _print_candidates(columns):
    for index, column in enumerate(columns, 1):
        print(f"  {index}. {column}")


def resolve_column(df, token, numeric_only=False):
    """Resolve a column by 1-based index (as listed) or by name."""
    token = str(token).strip()
    candidates = _candidate_columns(df, numeric_only)
    if token.isdigit():
        index = int(token)
        if 1 <= index <= len(candidates):
            return candidates[index - 1]
        raise ValueError(f"编号 {index} 超出范围（1~{len(candidates)}）。")
    for column in candidates:
        if str(column) == token:
            return column
    hint = "（需要数值型字段）" if numeric_only else ""
    raise ValueError(f"字段 '{token}' 不存在{hint}。")


def ask_column(df, prompt, numeric_only=False, allow_empty=False):
    candidates = _candidate_columns(df, numeric_only)
    if not candidates:
        raise ValueError("没有可用的数值型字段。" if numeric_only else "数据中没有字段。")
    print("可选字段：")
    _print_candidates(candidates)
    while True:
        raw = ask(prompt)
        if raw == "" and allow_empty:
            return None
        try:
            return resolve_column(df, raw, numeric_only)
        except ValueError as exc:
            print(f"输入无效：{exc}")


def ask_column_list(df, prompt, numeric_only=False):
    candidates = _candidate_columns(df, numeric_only)
    if not candidates:
        raise ValueError("没有可用的数值型字段。" if numeric_only else "数据中没有字段。")
    print("可选字段：")
    _print_candidates(candidates)
    while True:
        raw = ask(prompt)
        tokens = [t for t in re.split(r"[,，]", raw) if t.strip()]
        try:
            columns = []
            for token in tokens:
                column = resolve_column(df, token, numeric_only)
                if column not in columns:
                    columns.append(column)
            if not columns:
                raise ValueError("请至少输入一个字段。")
            return columns
        except ValueError as exc:
            print(f"输入无效：{exc}")


def ask_output_dir():
    raw = ask("请输入输出目录（直接回车默认为 output）：")
    return os.path.abspath(raw or OUTPUT_DIR)


def _date_columns(df):
    return [c for c in df.columns if io_handler.infer_data_type(df[c]) == "date"]


def ask_formatting_rule(df):
    """Ask whether to apply formatting rules; returns a FormattingRule or None."""
    if not ask_yes_no("是否应用已配置的格式化规则（数值小数位、日期格式）？"):
        return None
    decimal_places = ask_int("请输入数值小数位数（0~10，默认2）：", 0, 10, default=2)
    raw = ask("请输入日期输出格式（直接回车为 ISO 8601，如 %Y/%m/%d）：")
    date_format = raw or "ISO"
    if date_format.upper() != "ISO":
        try:
            data_processor.validate_date_format(date_format)
        except ValueError as exc:
            print(f"输入无效：{exc}，已使用 ISO 8601 格式。")
            date_format = "ISO"
    return data_processor.FormattingRule(decimal_places=decimal_places, date_format=date_format)


def _apply_rule_to_groups(df, groups, rule):
    date_cols = _date_columns(df)
    return {k: data_processor.apply_formatting_rule(g, rule, date_columns=date_cols)
            for k, g in groups.items()}


def _print_export_results(results):
    print("导出完成：")
    for item in results:
        sheet = f"（工作表：{item['sheetName']}）" if item.get("sheetName") else ""
        print(f"  {item['filePath']} {sheet}")


# ---------------------------------------------------------------------------
# Data import
# ---------------------------------------------------------------------------

def import_file(session):
    raw = ask_nonempty("请输入 Excel 文件路径（.xlsx/.xls）：").strip('"').strip("'")
    path = io_handler.validate_file_path(raw)
    sheets = io_handler.list_sheets(path)
    print(f"识别到 {len(sheets)} 个工作表：")
    for index, name in enumerate(sheets, 1):
        print(f"  {index}. {name}")
    mode = ask_option("请选择导入方式：", {
        "1": ("导入单个工作表", "single"),
        "2": ("批量导入全部工作表", "batch"),
    })
    if mode == "single":
        index = ask_int("请输入工作表编号：", 1, len(sheets))
        selected = [sheets[index - 1]]
    else:
        selected = list(sheets)
    datasets = io_handler.load_sheets(path, selected)
    session.file_path = path
    session.sheet_names = sheets
    session.datasets = datasets
    session.active_sheet = selected[0]
    session.df = datasets[selected[0]]
    session.history.add("数据导入", f"file={path};sheets={','.join(selected)}")
    print(f"导入成功，当前激活工作表：{session.active_sheet}"
          f"（{len(session.df)} 行，{session.df.shape[1]} 列）")


def switch_sheet(session):
    if not session.datasets:
        raise ValueError("请先导入数据文件。")
    names = list(session.datasets)
    print("已导入的工作表：")
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    index = ask_int("请输入要激活的工作表编号：", 1, len(names))
    session.active_sheet = names[index - 1]
    session.df = session.datasets[session.active_sheet]
    print(f"已切换到工作表：{session.active_sheet}")


def show_metadata(session):
    df = session.require_data()
    print(f"工作表：{session.active_sheet}  行数：{len(df)}  字段数：{df.shape[1]}")
    print(f"{'序号':<6}{'字段名':<24}{'数据类型':<10}{'缺失率':<10}")
    for index, meta in enumerate(io_handler.field_metadata(df), 1):
        label = TYPE_LABELS.get(meta["dataType"], meta["dataType"])
        print(f"{index:<6}{meta['name']:<24}{label:<10}{meta['missingValueRatio']:.2%}")


def preview_data(session):
    df = session.require_data()
    rows = ask_int(f"请输入预览行数（1~{MAX_PREVIEW_ROWS}，默认{session.preview_rows}）：",
                   1, MAX_PREVIEW_ROWS, default=session.preview_rows)
    session.preview_rows = rows
    print(io_handler.preview_data(df, rows).to_string(index=False))


# ---------------------------------------------------------------------------
# Data format operations
# ---------------------------------------------------------------------------

def row_to_column(session):
    df = session.require_data()
    key = ask_column(df, "请选择聚合键字段（编号或名称）：")
    value = ask_column(df, "请选择需要聚合的值字段（编号或名称）：")
    connector = ask("请输入中间连接符（直接回车默认为逗号）：") or ","
    prefix = ask("请输入每个值的前缀文本（可留空）：")
    suffix = ask("请输入每个值的后缀文本（可留空）：")
    result = data_processor.row_to_column(df, key, value, connector, prefix, suffix)
    session.set_data(result, "行转列",
                     f"key={key};value={value};connector={connector};prefix={prefix};suffix={suffix}")


def column_to_row(session):
    df = session.require_data()
    column = ask_column(df, "请选择需要拆分的字段（编号或名称）：")
    delimiter = ask_option("请选择分隔符：", DELIMITER_CHOICES)
    qualifier = ask_option("请选择文本标识模式：", QUALIFIER_CHOICES)
    prefix = ask("请输入前缀文本（可留空）：")
    suffix = ask("请输入后缀文本（可留空）：")
    result = data_processor.column_to_row(df, column, delimiter, qualifier, prefix, suffix)
    session.set_data(result, "列转行",
                     f"column={column};delimiter={delimiter};qualifier={qualifier};"
                     f"prefix={prefix};suffix={suffix}")


def enum_replace(session):
    df = session.require_data()
    path = ask_nonempty("请输入映射表文件路径（csv/xlsx，第一列原值，第二列新值）：").strip('"').strip("'")
    mapping = data_processor.load_mapping_table(path)
    column = ask_column(df, "请选择需要替换的字段（编号或名称）：")
    result = data_processor.replace_enum_values(df, column, mapping)
    session.set_data(result, "枚举值替换", f"column={column};mapping={path}")


def number_format(session):
    df = session.require_data()
    column = ask_column(df, "请选择数值字段（编号或名称）：", numeric_only=True)
    mode = ask_option("请选择数值格式：", NUMBER_CHOICES)
    decimal_places = ask_int("请输入小数位数（0~10，默认2）：", 0, 10, default=2)
    result = data_processor.format_numeric(df, column, decimal_places, mode)
    session.set_data(result, "数值格式化",
                     f"column={column};mode={mode};decimalPlaces={decimal_places}")


def date_format(session):
    df = session.require_data()
    column = ask_column(df, "请选择日期字段（编号或名称）：")
    choice = ask_option("请选择日期格式：", {
        "1": ("ISO 8601（YYYY-MM-DD）", "ISO"),
        "2": ("自定义格式（strftime 格式）", "custom"),
    })
    if choice == "ISO":
        fmt = "ISO"
    else:
        fmt = ask_nonempty("请输入日期格式（如 %Y/%m/%d）：")
        data_processor.validate_date_format(fmt)
    result = data_processor.standardize_dates(df, column, fmt)
    session.set_data(result, "日期标准化", f"column={column};format={fmt}")


def string_process(session):
    df = session.require_data()
    column = ask_column(df, "请选择需要处理的字段（编号或名称）：")
    mode = ask_option("请选择字符串处理模式：", STRING_CHOICES)
    result = data_processor.process_strings(df, column, mode)
    session.set_data(result, "字符串处理", f"column={column};mode={mode}")


# ---------------------------------------------------------------------------
# Data content cleaning
# ---------------------------------------------------------------------------

def missing_stats(session):
    df = session.require_data()
    by_field, by_record = data_processor.missing_value_summary(df)
    print("按字段统计：")
    print(by_field.to_string(index=False))
    print("\n按记录统计（每条记录的缺失字段数量分布）：")
    distribution = by_record.value_counts().sort_index()
    for missing_count, record_count in distribution.items():
        print(f"  缺失字段数 {missing_count}：{record_count} 条记录")


def delete_missing(session):
    df = session.require_data()
    column = ask_column(df, "请选择参与判断的字段（直接回车表示全部字段）：", allow_empty=True)
    how = ask_option("请选择删除规则：", {
        "1": ("任一参与字段缺失即删除该记录", "any"),
        "2": ("全部参与字段缺失才删除该记录", "all"),
    })
    columns = [column] if column is not None else None
    result = data_processor.delete_missing_records(df, columns, how)
    session.set_data(result, "删除缺失记录",
                     f"column={column if column is not None else 'ALL'};how={how}")


def fill_missing(session):
    df = session.require_data()
    column = ask_column(df, "请选择需要填充的字段（编号或名称）：")
    choice = ask_option("请选择填充方式：", {
        "1": ("均值（数值型）", "mean"),
        "2": ("中位数（数值型）", "median"),
        "3": ("众数", "mode"),
        "4": ("前向填充", "ffill"),
        "5": ("后向填充", "bfill"),
        "6": ("自定义常量", "constant"),
    })
    if choice == "constant":
        value = ask_nonempty("请输入填充常量：")
        method = f"constant:{value}"
    else:
        method = choice
    result = data_processor.handle_missing_values_fill(df, column, method)
    session.set_data(result, "缺失值填充", f"column={column};method={method}")


def iqr_detect(session):
    df = session.require_data()
    column = ask_column(df, "请选择数值字段（编号或名称）：", numeric_only=True)
    low, high = analysis.iqr_bounds(df, column)
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"IQR 边界：下界 {low:.4f}，上界 {high:.4f}")
    print(f"检测到 {len(outliers)} 条异常记录（共 {len(df)} 行）")
    if len(outliers) > 0:
        print(outliers.head(20).to_string())


def zscore_detect(session):
    df = session.require_data()
    column = ask_column(df, "请选择数值字段（编号或名称）：", numeric_only=True)
    threshold = ask_float("请输入 Z-score 阈值（默认3.0）：", minimum=0.0001, default=3.0)
    outliers = analysis.detect_outliers_zscore(df, column, threshold)
    print(f"检测到 {len(outliers)} 条异常记录（|Z| > {threshold}，共 {len(df)} 行）")
    if len(outliers) > 0:
        print(outliers.head(20).to_string())


def handle_outliers_menu(session):
    df = session.require_data()
    column = ask_column(df, "请选择数值字段（编号或名称）：", numeric_only=True)
    method = ask_option("请选择检测方法：", {"1": ("IQR（四分位距）", "iqr"), "2": ("Z-score", "zscore")})
    threshold = analysis.DEFAULT_ZSCORE_THRESHOLD
    if method == "zscore":
        threshold = ask_float("请输入 Z-score 阈值（默认3.0）：", minimum=0.0001, default=3.0)
    handling = ask_option("请选择异常值处理方式：", {
        "1": ("标记（新增异常标记列）", "mark"),
        "2": ("替换（截断为边界值）", "replace"),
    })
    result = analysis.handle_outliers(df, column, method, handling, threshold)
    session.set_data(result, "异常值处理",
                     f"column={column};method={method};handling={handling};threshold={threshold}")


def zscore_transform(session):
    df = session.require_data()
    column = ask_column(df, "请选择数值字段（编号或名称）：", numeric_only=True)
    result = analysis.add_zscore_column(df, column)
    session.set_data(result, "Z-score标准化转换", f"column={column}")


# ---------------------------------------------------------------------------
# Statistical analysis
# ---------------------------------------------------------------------------

def descriptive(session):
    df = session.require_data()
    column = ask_column(df, "请选择需要统计的字段（编号或名称）：")
    stats = analysis.get_descriptive_stats(df, column)
    print(f"\n字段 '{column}' 描述性统计：")
    if "mean" in stats:
        print(f"  均值：{stats['mean']:.4f}")
        print(f"  中位数：{stats['median']:.4f}")
        print(f"  标准差（样本）：{stats['std']:.4f}")
        print(f"  极差：{stats['range']:.4f}")
        print(f"  下四分位数（25%）：{stats['quartiles']['25%']:.4f}")
        print(f"  上四分位数（75%）：{stats['quartiles']['75%']:.4f}")
    else:
        print(f"  唯一值数量：{stats['unique_count']}")
        print(f"  众数：{', '.join(stats['mode'])}")
        print("  取值频数与频率：")
        for value, count in stats["counts"].items():
            print(f"    {value}: {count} 次（{stats['frequencies'][value]:.2%}）")


def distribution(session):
    df = session.require_data()
    column = ask_column(df, "请选择数值字段（编号或名称）：", numeric_only=True)
    method = ask_option("请选择分箱方式：", {
        "1": ("等宽分箱", "width"),
        "2": ("等频分箱", "frequency"),
    })
    bins = ask_int("请输入分箱数（1~100，默认10）：", 1, 100, default=10)
    table = analysis.frequency_distribution(df, column, method, bins)
    print(table.to_string(index=False))


def correlation(session):
    df = session.require_data()
    columns = ask_column_list(df, "请输入至少两个数值字段（编号或名称，用逗号分隔）：", numeric_only=True)
    if len(columns) < 2:
        raise ValueError("相关系数计算至少需要两个数值字段。")
    method = ask_option("请选择相关系数方法：", {
        "1": ("Pearson", "pearson"),
        "2": ("Spearman", "spearman"),
    })
    matrix = analysis.correlation_matrix(df, columns, method)
    print(matrix.round(4).to_string())


# ---------------------------------------------------------------------------
# Data splitting and export
# ---------------------------------------------------------------------------

def split_export_excel(session):
    df = session.require_data()
    column = ask_column(df, "请选择用于拆分的分类字段（编号或名称）：")
    groups = exporter.split_by_field(df, column)
    rule = ask_formatting_rule(df)
    if rule is not None:
        groups = _apply_rule_to_groups(df, groups, rule)
    out_dir = ask_output_dir()
    results = exporter.export_split_excel(groups, out_dir)
    _print_export_results(results)
    session.history.add("按字段拆分导出Excel",
                        f"column={column};groups={len(groups)};dir={out_dir}")


def split_export_csv(session):
    df = session.require_data()
    column = ask_column(df, "请选择用于拆分的分类字段（编号或名称）：")
    groups = exporter.split_by_field(df, column)
    rule = ask_formatting_rule(df)
    if rule is not None:
        groups = _apply_rule_to_groups(df, groups, rule)
    separator = ask_option("请选择 CSV 分隔符：", CSV_SEP_CHOICES)
    encoding = ask_option("请选择文件编码：", ENCODING_CHOICES)
    out_dir = ask_output_dir()
    results = exporter.export_split_csv(groups, out_dir, separator, encoding)
    _print_export_results(results)
    session.history.add("按字段拆分批量导出CSV",
                        f"column={column};groups={len(groups)};dir={out_dir}")


def export_current(session):
    df = session.require_data()
    fmt = ask_option("请选择导出格式：", {"1": ("Excel (.xlsx)", "xlsx"), "2": ("CSV (.csv)", "csv")})
    raw_name = ask("请输入输出文件名（不含扩展名，直接回车默认为 result）：") or "result"
    name = exporter.sanitize_file_name(raw_name)
    out_dir = ask_output_dir()
    rule = ask_formatting_rule(df)
    if rule is not None:
        df = data_processor.apply_formatting_rule(df, rule, date_columns=_date_columns(df))
    path = os.path.join(out_dir, f"{name}.{fmt}")
    if fmt == "xlsx":
        exporter.export_excel(df, path, sheet_name=exporter.sanitize_sheet_name(name))
    else:
        exporter.export_csv(df, path, ",", "utf-8-sig")
    print(f"已导出：{os.path.abspath(path)}")
    session.history.add("导出当前数据", f"format={fmt};path={os.path.abspath(path)}")


# ---------------------------------------------------------------------------
# Operation history
# ---------------------------------------------------------------------------

def history_view(session):
    records = session.history.records
    if not records:
        print("暂无操作历史记录。")
        return
    for index, record in enumerate(records, 1):
        line = f"{index}. [{record['timestamp']}] {record['operationType']} | {record['parameters']}"
        if record.get("snapshot"):
            line += f" | 快照：{record['snapshot']}"
        print(line)


def save_snapshot_menu(session):
    df = session.require_data()
    label = ask("请输入快照名称（直接回车默认为 result）：") or "result"
    path = session.history.save_snapshot(df, label, session.output_dir)
    print(f"快照已保存：{path}")


def load_snapshot_menu(session):
    raw = ask_nonempty("请输入快照文件路径（.csv/.xlsx）：").strip('"').strip("'")
    df = OperationHistory.load_snapshot(raw)
    session.set_data(df, "加载快照", f"file={os.path.abspath(raw)}")


# ---------------------------------------------------------------------------
# Menu system
# ---------------------------------------------------------------------------

MAIN_MENU = [
    ("数据导入", [
        ("导入 Excel 文件（单个/批量）", import_file),
        ("切换激活工作表", switch_sheet),
        ("查看数据元数据", show_metadata),
        ("数据预览", preview_data),
    ]),
    ("数据格式操作", [
        ("行转列", row_to_column),
        ("列转行（分隔符识别与文本标识）", column_to_row),
        ("枚举值替换（映射表）", enum_replace),
        ("数值格式化", number_format),
        ("日期标准化", date_format),
        ("字符串处理", string_process),
    ]),
    ("数据内容清洗", [
        ("缺失值统计", missing_stats),
        ("删除缺失记录", delete_missing),
        ("缺失值填充", fill_missing),
        ("IQR 异常值检测", iqr_detect),
        ("Z-score 异常值检测", zscore_detect),
        ("异常值处理（标记/替换）", handle_outliers_menu),
        ("Z-score 标准化转换", zscore_transform),
    ]),
    ("统计分析", [
        ("描述性统计", descriptive),
        ("频数分布表", distribution),
        ("相关系数矩阵", correlation),
    ]),
    ("数据拆分与导出", [
        ("按字段拆分并导出 Excel", split_export_excel),
        ("按字段拆分并批量导出 CSV", split_export_csv),
        ("导出当前数据", export_current),
    ]),
    ("操作历史", [
        ("查看操作历史", history_view),
        ("保存当前结果快照", save_snapshot_menu),
        ("加载历史快照", load_snapshot_menu),
    ]),
]


def run_submenu(session, title, items):
    """Run a function menu. Returns to the main menu on '0'; 'm' jumps back immediately."""
    session.current_menu = title
    while True:
        print(f"\n===== {title} =====")
        for index, (label, _) in enumerate(items, 1):
            print(f"{index}. {label}")
        print("0. 返回主菜单（输入 m 也可返回主菜单，输入 q 退出程序）")
        raw = ask("请选择功能编号：")
        if raw == "0":
            return
        if not (raw.isdigit() and 1 <= int(raw) <= len(items)):
            print("无效的选项，请输入菜单中的编号。")
            continue
        func = items[int(raw) - 1][1]
        try:
            func(session)
        except (BackToMain, ExitProgram):
            raise
        except Exception as exc:
            print(f"错误：{exc}")


def run():
    """Program main loop."""
    session = Session()
    print("=" * 50)
    print("欢迎使用命令行数据预处理与分析工具")
    print("=" * 50)
    while True:
        try:
            print("\n===== 主菜单 =====")
            for index, (label, _) in enumerate(MAIN_MENU, 1):
                print(f"{index}. {label}")
            print("0. 退出程序")
            raw = ask("请选择功能编号：")
            if raw == "0":
                print("感谢使用，再见！")
                return
            if raw.isdigit() and 1 <= int(raw) <= len(MAIN_MENU):
                label, items = MAIN_MENU[int(raw) - 1]
                run_submenu(session, label, items)
            else:
                print("无效的选项，请输入菜单中的编号。")
        except BackToMain:
            continue
        except ExitProgram:
            print("感谢使用，再见！")
            return
        except (EOFError, KeyboardInterrupt):
            print("\n程序已中断。")
            return
