"""Interactive command-line interface of the data preprocessing and analysis tool."""

import math
import os

import analysis
import data_processor as dp
import file_io
from analysis import BINNING_METHODS, CORRELATION_METHODS, DATE, NUMERICAL, TEXT, TYPE_LABELS, infer_data_type
from history import OperationHistory

OUTPUT_DIR = "output"
EXPORT_DIR = os.path.join(OUTPUT_DIR, "exports")
EXIT_CODE = -1

FEATURE_NAMES = {
    1: "数据导入",
    2: "数据格式操作",
    3: "数据内容清洗",
    4: "统计分析",
    5: "数据拆分与导出",
    6: "操作历史",
}

DELIMITER_OPTIONS = {
    1: (",", "逗号(,)"),
    2: (";", "分号(;)"),
    3: ("|", "竖线(|)"),
    4: ("\t", "制表符(Tab)"),
    5: (" ", "空格"),
}
TEXT_MARKING_OPTIONS = {1: ("none", "不加引号"), 2: ("single", "单引号"), 3: ("double", "双引号")}
NUMERIC_FORMAT_OPTIONS = {1: ("decimal", "小数位数格式"), 2: ("percent", "百分比"), 3: ("scientific", "科学计数法")}
STRING_MODE_OPTIONS = {
    1: ("upper", "转大写"),
    2: ("lower", "转小写"),
    3: ("title", "首字母大写"),
    4: ("trim", "去除首尾空格"),
    5: ("remove_spaces", "去除所有空格"),
    6: ("filter_special", "过滤特殊字符"),
}
FILL_OPTIONS = {1: ("mean", "均值"), 2: ("median", "中位数"), 3: ("mode", "众数"), 4: ("custom", "自定义值")}
OUTLIER_OPTIONS = {1: ("mark", "标记异常值"), 2: ("replace", "替换为正常值中位数"), 3: ("clip", "截断到 IQR 边界")}
BINNING_OPTIONS = {1: ("equal_width", "等宽分箱"), 2: ("equal_frequency", "等频分箱")}
CORRELATION_OPTIONS = {1: ("pearson", "Pearson"), 2: ("spearman", "Spearman")}
ROW_COLUMN_OPTIONS = {1: ("row_to_column", "行转列（按聚合键合并值）"), 2: ("column_to_row", "列转行（逐行转换，逗号分隔）")}


class Navigate(Exception):
    """Raised by a global command (m / f<n> / q) to switch the current function."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class Session:
    def __init__(self):
        self.workbook = None
        self.sheets = {}
        self.dataset = None
        self.dataset_name = ""
        self.preview_rows = 10
        self.history = OperationHistory(OUTPUT_DIR)

    def require_dataset(self):
        if self.dataset is None:
            raise ValueError("请先在“数据导入”中导入数据。")
        return self.dataset


# ---------------------------------------------------------------------------
# Input helpers
# ---------------------------------------------------------------------------

def print_nav_hint():
    print("提示：输入 m 返回主菜单，输入 f1~f6 直接切换功能，输入 q 退出程序。")


def ask_command(prompt, valid_numbers):
    """Read a menu choice. Global commands m / q / f<n> are handled here."""
    while True:
        raw = input(prompt).strip().lower()
        if raw == "m":
            raise Navigate(0)
        if raw == "q":
            raise Navigate(EXIT_CODE)
        if raw.startswith("f") and raw[1:].isdigit() and int(raw[1:]) in FEATURE_NAMES:
            raise Navigate(int(raw[1:]))
        if raw.isdigit() and int(raw) in valid_numbers:
            return int(raw)
        print("输入无效，请输入菜单中列出的编号。")


def ask_text(prompt, allow_empty=False, default=None):
    while True:
        raw = input(prompt).strip()
        if raw:
            return raw
        if default is not None:
            return default
        if allow_empty:
            return ""
        print("输入不能为空，请重新输入。")


def ask_int(prompt, default=None, minimum=None, maximum=None):
    while True:
        raw = input(prompt).strip()
        if not raw and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("请输入整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"请输入不小于 {minimum} 的整数。")
            continue
        if maximum is not None and value > maximum:
            print(f"请输入不大于 {maximum} 的整数。")
            continue
        return value


def ask_float(prompt, default=None, minimum=None, strict=False):
    while True:
        raw = input(prompt).strip()
        if not raw and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("请输入有效数字。")
            continue
        if not math.isfinite(value):
            print("请输入有限的数字。")
            continue
        if minimum is not None and (value < minimum or (strict and value == minimum)):
            print(f"请输入{'大于' if strict else '不小于'} {minimum} 的数字。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    while True:
        raw = input(prompt).strip().lower()
        if not raw:
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def pick_option(title, options):
    """Show numbered options and return the chosen option value."""
    print(title)
    for number, (_, label) in options.items():
        print(f"  {number}. {label}")
    index = ask_int("请输入编号: ", minimum=min(options), maximum=max(options))
    return options[index][0]


def is_numeric_field(df, column):
    return infer_data_type(df[column]) == NUMERICAL


def is_text_field(df, column):
    return infer_data_type(df[column]) == TEXT


def is_date_field(df, column):
    return infer_data_type(df[column]) == DATE


def is_splittable_field(df, column):
    if infer_data_type(df[column]) == NUMERICAL:
        return int(df[column].dropna().nunique()) <= analysis.CATEGORICAL_DISTINCT_LIMIT
    return True


def ask_field(df, prompt, predicate=None, label="字段"):
    columns = list(df.columns)
    usable = [c for c in columns if predicate is None or predicate(df, c)]
    if not usable:
        raise ValueError(f"当前数据集中没有可用的{label}。")
    print("字段列表：")
    for index, column in enumerate(columns, 1):
        type_text = TYPE_LABELS[infer_data_type(df[column])]
        flag = "" if predicate is None or predicate(df, column) else "（不可用）"
        print(f"  {index}. {column} [{type_text}]{flag}")
    while True:
        index = ask_int(prompt, minimum=1, maximum=len(columns))
        column = columns[index - 1]
        if predicate is None or predicate(df, column):
            return column
        print(f"字段“{column}”不符合要求，请选择可用的{label}。")


def parse_mapping(text):
    mapping = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射格式错误：“{part}”，应为 key=value。")
        key, value = part.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError("映射的原始值不能为空。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("未输入任何有效映射。")
    return mapping


def finalize_result(session, result, operation, default_replace=True):
    """Preview a result, optionally replace the current dataset, and save/record it."""
    print(f"\n【{operation}】结果预览（共 {len(result)} 条记录）")
    print(result.head(session.preview_rows).to_string())
    hint = "y" if default_replace else "n"
    if ask_yes_no(f"是否用该结果替换当前数据集? (y/n，默认 {hint}): ", default=default_replace):
        session.dataset = result
        print("当前数据集已更新。")
    if ask_yes_no("是否保存结果为 Excel 文件并记录历史? (y/n，默认 y): ", default=True):
        record = session.history.save_result(result, operation)
        print(f"结果已保存：{record.result_path}")
    else:
        session.history.add_record(operation)
        print("已记录到操作历史。")


def ask_formatting_rule(df):
    """Ask the user for formatting rules to apply during export (or None)."""
    if not ask_yes_no("是否应用格式化规则? (y/n，默认 n): ", default=False):
        return None
    rule = dp.FormattingRule()
    types = [infer_data_type(df[c]) for c in df.columns]
    if NUMERICAL in types and ask_yes_no("是否统一数值小数位数? (y/n，默认 n): "):
        rule.decimal_places = ask_int("请输入小数位数(0-10，默认 2): ", default=2, minimum=0, maximum=10)
        rule.numeric_mode = "decimal"
    if DATE in types and ask_yes_no("是否将日期标准化为 ISO 8601? (y/n，默认 n): "):
        include_time = ask_yes_no("是否包含时分秒? (y/n，默认 n): ")
        rule.date_format = "datetime" if include_time else "date"
    if TEXT in types and ask_yes_no("是否统一文本处理? (y/n，默认 n): "):
        rule.string_mode = pick_option("请选择文本处理方式:", STRING_MODE_OPTIONS)
    return rule


def print_table(df, rows):
    print(df.head(rows).to_string())


# ---------------------------------------------------------------------------
# Feature 1: data import
# ---------------------------------------------------------------------------

def import_workbook(session):
    path = ask_text("请输入 Excel 文件路径(.xlsx/.xls): ").strip('"')
    workbook = file_io.load_workbook(path)
    session.workbook = workbook
    session.sheets = {}
    session.dataset = None
    session.dataset_name = ""
    print(f"文件格式：{workbook.format}，工作表数量：{workbook.sheet_count}")
    for index, name in enumerate(workbook.sheet_names, 1):
        print(f"  {index}. {name}")


def _require_workbook(session):
    if session.workbook is None:
        raise ValueError("请先选择 Excel 文件。")
    return session.workbook


def select_sheet(session):
    workbook = _require_workbook(session)
    for index, name in enumerate(workbook.sheet_names, 1):
        print(f"  {index}. {name}")
    index = ask_int("请输入工作表编号: ", minimum=1, maximum=len(workbook.sheet_names))
    name = workbook.sheet_names[index - 1]
    df = file_io.read_worksheet(workbook, name)
    session.sheets[name] = df
    session.dataset = df
    session.dataset_name = name
    print(f"已加载工作表“{name}”：{len(df)} 条记录，{len(df.columns)} 个字段。")


def batch_import(session):
    workbook = _require_workbook(session)
    session.sheets = {}
    for name in workbook.sheet_names:
        session.sheets[name] = file_io.read_worksheet(workbook, name)
    first = workbook.sheet_names[0]
    session.dataset = session.sheets[first]
    session.dataset_name = first
    for name, df in session.sheets.items():
        print(f"  {name}: {len(df)} 条记录，{len(df.columns)} 个字段")
    print(f"已批量导入 {len(session.sheets)} 个工作表，当前数据集为“{first}”。")


def show_metadata(session):
    df = session.require_dataset()
    print(f"数据集“{session.dataset_name}”：{len(df)} 条记录，{len(df.columns)} 个字段")
    print(f"{'序号':<6}{'字段名':<20}{'数据类型':<8}{'不同取值数':<12}{'分类字段':<8}{'缺失比例':<10}")
    for index, profile in enumerate(analysis.profile_fields(df), 1):
        categorical = "是" if profile["is_categorical"] else "否"
        print(
            f"{index:<6}{profile['name']:<20}{TYPE_LABELS[profile['data_type']]:<8}"
            f"{profile['distinct_count']:<12}{categorical:<8}{profile['missing_proportion']:.2%}"
        )


def preview_data(session):
    df = session.require_dataset()
    session.preview_rows = ask_int(
        f"请输入预览行数(默认 {session.preview_rows}): ",
        default=session.preview_rows, minimum=1, maximum=100000,
    )
    print_table(df, session.preview_rows)


def feature_import(session):
    run_feature_menu(session, "数据导入", [
        ("选择 Excel 文件并识别工作表", import_workbook),
        ("选择单个工作表作为当前数据集", select_sheet),
        ("批量导入全部工作表", batch_import),
        ("查看字段元数据", show_metadata),
        ("数据预览", preview_data),
    ])


# ---------------------------------------------------------------------------
# Feature 2: data format operations
# ---------------------------------------------------------------------------

def format_row_column(session):
    df = session.require_dataset()
    mode = pick_option("请选择转换方式:", ROW_COLUMN_OPTIONS)
    if mode == "row_to_column":
        key = ask_field(df, "请选择聚合键字段编号: ")
        value = ask_field(df, "请选择值字段编号: ")
        delimiter = pick_option("请选择值之间的分隔符:", DELIMITER_OPTIONS)
        connector = ask_text("请输入中间连接符(可留空): ", allow_empty=True)
        prefix = ask_text("请输入前缀文本(可留空): ", allow_empty=True)
        suffix = ask_text("请输入后缀文本(可留空): ", allow_empty=True)
        result = dp.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
        finalize_result(session, result, "行转列", default_replace=False)
    else:
        key = None
        if ask_yes_no("是否将某个字段作为行标识(键)放在结果前部? (y/n，默认 n): "):
            key = ask_field(df, "请选择行标识字段编号: ")
        marking = pick_option("请选择文本标记方式:", TEXT_MARKING_OPTIONS)
        connector = ask_text("请输入中间连接符(可留空，仅在使用行标识时生效): ", allow_empty=True)
        prefix = ask_text("请输入前缀文本(可留空): ", allow_empty=True)
        suffix = ask_text("请输入后缀文本(可留空): ", allow_empty=True)
        result = dp.column_to_row(df, marking, connector, prefix, suffix, key)
        finalize_result(session, result, "列转行", default_replace=False)


def format_value_mapping(session):
    df = session.require_dataset()
    column = ask_field(df, "请选择要替换的字段编号: ")
    text = ask_text("请输入映射关系(格式 key=value，多组用英文逗号分隔): ")
    mapping = parse_mapping(text)
    result = dp.apply_value_mapping(df, column, mapping)
    finalize_result(session, result, "枚举值替换")


def format_numeric(session):
    df = session.require_dataset()
    column = ask_field(df, "请选择数值字段编号: ", is_numeric_field, "数值字段")
    mode = pick_option("请选择数值格式:", NUMERIC_FORMAT_OPTIONS)
    places = ask_int("请输入小数位数(0-10，默认 2): ", default=2, minimum=0, maximum=10)
    result = dp.format_numeric(df, column, mode, places)
    finalize_result(session, result, "数值格式化")


def format_dates(session):
    df = session.require_dataset()
    column = ask_field(df, "请选择日期字段编号: ", is_date_field, "日期字段")
    include_time = ask_yes_no("是否输出时分秒(ISO 8601 完整格式)? (y/n，默认 n): ")
    result = dp.standardize_dates(df, column, include_time)
    finalize_result(session, result, "日期标准化")


def format_strings(session):
    df = session.require_dataset()
    column = ask_field(df, "请选择文本字段编号: ", is_text_field, "文本字段")
    mode = pick_option("请选择字符串处理方式:", STRING_MODE_OPTIONS)
    result = dp.process_strings(df, column, mode)
    finalize_result(session, result, "字符串处理")


def feature_format(session):
    run_feature_menu(session, "数据格式操作", [
        ("行列转换（行转列 / 列转行）", format_row_column),
        ("枚举值替换（key=value 映射）", format_value_mapping),
        ("数值格式化（小数位/百分比/科学计数法）", format_numeric),
        ("日期标准化（ISO 8601）", format_dates),
        ("字符串处理（大小写/空格/特殊字符）", format_strings),
    ])


# ---------------------------------------------------------------------------
# Feature 3: data content cleaning
# ---------------------------------------------------------------------------

def clean_missing_stats(session):
    df = session.require_dataset()
    stats = analysis.record_missing_statistic(df)
    print(f"总记录数：{stats['total_records']}")
    print(f"含缺失值的记录数：{stats['missing_record_count']}")
    print(f"记录缺失比例：{stats['missing_proportion']:.2%}")


def clean_delete_missing(session):
    df = session.require_dataset()
    result = dp.drop_missing_records(df)
    print(f"已删除 {len(df) - len(result)} 条含缺失值的记录。")
    finalize_result(session, result, "删除缺失值记录")


def clean_fill_missing(session):
    df = session.require_dataset()
    column = ask_field(df, "请选择要填充的数值字段编号: ", is_numeric_field, "数值字段")
    method = pick_option("请选择填充方式:", FILL_OPTIONS)
    if method == "custom":
        raw = ask_text("请输入自定义数值: ")
        method = f"custom:{raw}"
    before = int(df[column].isna().sum())
    result = dp.handle_missing_values_fill(df, column, method)
    print(f"字段“{column}”共填充 {before - int(result[column].isna().sum())} 个缺失值。")
    finalize_result(session, result, "缺失值填充")


def clean_iqr_outliers(session):
    df = session.require_dataset()
    column = ask_field(df, "请选择数值字段编号: ", is_numeric_field, "数值字段")
    numbers = analysis.get_numeric_series(df, column)
    q1, q3, lower, upper = analysis.compute_iqr_bounds(numbers)
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"Q1={q1:.4f}  Q3={q3:.4f}  下界={lower:.4f}  上界={upper:.4f}")
    print(f"检测到异常值记录：{len(outliers)} 条")
    if len(outliers):
        print(outliers.head(session.preview_rows).to_string())
        mode = pick_option("请选择异常值处理方式:", OUTLIER_OPTIONS)
        result = dp.handle_outliers(df, column, mode)
        finalize_result(session, result, "异常值处理")


def clean_zscore(session):
    df = session.require_dataset()
    column = ask_field(df, "请选择数值字段编号: ", is_numeric_field, "数值字段")
    threshold = ask_float("请输入 Z-score 阈值(大于 0，默认 3): ", default=3.0, minimum=0, strict=True)
    result = dp.zscore_normalize(df, column, threshold)
    flagged = int((result[f"{column}_Z异常"] == "是").sum())
    print(f"|Z| > {threshold} 的记录数：{flagged}")
    finalize_result(session, result, "Z-score 标准化转换")


def feature_clean(session):
    run_feature_menu(session, "数据内容清洗", [
        ("缺失值统计（按记录）", clean_missing_stats),
        ("删除含缺失值的记录", clean_delete_missing),
        ("缺失值填充（仅数值字段）", clean_fill_missing),
        ("IQR 异常值检测与处理", clean_iqr_outliers),
        ("Z-score 标准化转换", clean_zscore),
    ])


# ---------------------------------------------------------------------------
# Feature 4: statistical analysis
# ---------------------------------------------------------------------------

def stats_descriptive(session):
    df = session.require_dataset()
    column = ask_field(df, "请选择要统计的字段编号: ")
    stats = analysis.get_descriptive_stats(df, column)
    print(f"字段“{column}”描述性统计：")
    if "mean" in stats:
        print(f"  均值：{stats['mean']:.4f}")
        print(f"  中位数：{stats['median']:.4f}")
        print(f"  标准差：{stats['std']:.4f}")
        print(f"  极差：{stats['range']:.4f}")
        print(f"  25% 分位数(Q1)：{stats['quartiles']['25%']:.4f}")
        print(f"  75% 分位数(Q3)：{stats['quartiles']['75%']:.4f}")
    else:
        print(f"  唯一值数量：{stats['unique_count']}")
        print(f"  众数：{stats['mode']}")
        print(f"  {'取值':<20}{'频数':<10}{'频率':<10}")
        for value, count in stats["counts"].items():
            print(f"  {value:<20}{count:<10}{stats['frequencies'][value]:.2%}")


def stats_distribution(session):
    df = session.require_dataset()
    column = ask_field(df, "请选择数值字段编号: ", is_numeric_field, "数值字段")
    method = pick_option("请选择分箱方式:", BINNING_OPTIONS)
    bins = ask_int("请输入分箱数量(默认 5): ", default=5, minimum=1, maximum=100)
    table = analysis.frequency_distribution(df, column, method, bins)
    print(table.to_string(index=False))
    finalize_result(session, table, "频数分布", default_replace=False)


def stats_correlation(session):
    df = session.require_dataset()
    col_a = ask_field(df, "请选择第一个数值字段编号: ", is_numeric_field, "数值字段")
    col_b = ask_field(df, "请选择第二个数值字段编号: ", is_numeric_field, "数值字段")
    if col_a == col_b:
        raise ValueError("请选择两个不同的字段。")
    method = pick_option("请选择相关系数方法:", CORRELATION_OPTIONS)
    coefficient = analysis.correlation(df, col_a, col_b, method)
    strength = abs(coefficient)
    if strength >= 0.7:
        level = "强相关"
    elif strength >= 0.4:
        level = "中等相关"
    elif strength >= 0.2:
        level = "弱相关"
    else:
        level = "极弱或无相关"
    print(f"{method} 相关系数：{coefficient:.4f}（{level}）")
    session.history.add_record(f"相关系数分析({method})")


def feature_stats(session):
    run_feature_menu(session, "统计分析", [
        ("描述性统计", stats_descriptive),
        ("数据分布分析（频数分布表）", stats_distribution),
        ("字段相关系数（Pearson / Spearman）", stats_correlation),
    ])


# ---------------------------------------------------------------------------
# Feature 5: data splitting and export
# ---------------------------------------------------------------------------

def export_split_excel(session):
    df = session.require_dataset()
    field_name = ask_field(df, "请选择拆分字段编号: ", is_splittable_field, "分类字段")
    groups = dp.split_by_field(df, field_name)
    print(f"按“{field_name}”共拆分为 {len(groups)} 个数据集。")
    rule = ask_formatting_rule(df)
    if rule is not None:
        groups = {k: dp.apply_formatting_rule(v, rule) for k, v in groups.items()}
    default_path = os.path.join(EXPORT_DIR, f"{session.dataset_name or '数据'}_按{field_name}拆分.xlsx")
    path = ask_text(f"请输入导出文件路径(默认 {default_path}): ", default=default_path).strip('"')
    mapping = file_io.export_excel(groups, path)
    for original, sheet in mapping.items():
        if original != sheet:
            print(f"提示：取值“{original}”不能直接作为工作表名，已修正为“{sheet}”。")
    print(f"已导出 Excel 文件：{os.path.abspath(path)}")
    session.history.add_record("数据拆分导出Excel", os.path.abspath(path))


def export_split_csv(session):
    df = session.require_dataset()
    field_name = ask_field(df, "请选择拆分字段编号: ", is_splittable_field, "分类字段")
    groups = dp.split_by_field(df, field_name)
    print(f"按“{field_name}”共拆分为 {len(groups)} 个数据集。")
    rule = ask_formatting_rule(df)
    if rule is not None:
        groups = {k: dp.apply_formatting_rule(v, rule) for k, v in groups.items()}
    delimiter = pick_option("请选择 CSV 分隔符:", DELIMITER_OPTIONS)
    encoding = ask_text("请输入编码(默认 utf-8-sig): ", default="utf-8-sig")
    if not file_io.validate_encoding(encoding):
        raise ValueError(f"不支持的编码：{encoding}")
    directory = ask_text(f"请输入导出目录(默认 {os.path.join(EXPORT_DIR, 'csv')}): ",
                         default=os.path.join(EXPORT_DIR, "csv")).strip('"')
    paths = file_io.export_csv_batch(groups, directory, delimiter, encoding)
    for path in paths:
        print(f"已导出：{os.path.abspath(path)}")
    session.history.add_record("数据拆分批量导出CSV", os.path.abspath(directory))


def feature_export(session):
    run_feature_menu(session, "数据拆分与导出", [
        ("按分类字段拆分并导出 Excel（每个取值一个工作表）", export_split_excel),
        ("按分类字段拆分并批量导出 CSV", export_split_csv),
    ])


# ---------------------------------------------------------------------------
# Feature 6: operation history
# ---------------------------------------------------------------------------

def history_view(session):
    if not session.history.records:
        print("暂无操作历史。")
        return
    for line in session.history.format_records():
        print(line)


def history_load_result(session):
    if not session.history.records:
        raise ValueError("暂无历史记录。")
    history_view(session)
    index = ask_int("请输入要加载的历史记录编号: ", minimum=1, maximum=len(session.history.records))
    df = session.history.load_result(index - 1)
    print_table(df, session.preview_rows)
    if ask_yes_no("是否将该结果加载为当前数据集? (y/n，默认 n): ", default=False):
        session.dataset = df
        session.dataset_name = f"历史结果{index}"
        print("当前数据集已更新。")


def history_save_file(session):
    path = session.history.save_to_file()
    print(f"历史记录已保存：{os.path.abspath(path)}")


def history_load_file(session):
    count = session.history.load_from_file()
    print(f"已加载 {count} 条历史记录。")


def feature_history(session):
    run_feature_menu(session, "操作历史", [
        ("查看操作历史", history_view),
        ("加载历史结果", history_load_result),
        ("保存历史记录到文件", history_save_file),
        ("加载历史记录文件", history_load_file),
    ])


# ---------------------------------------------------------------------------
# Menus
# ---------------------------------------------------------------------------

def run_feature_menu(session, title, operations):
    """Generic sub-menu loop. operations: list of (label, callable(session))."""
    while True:
        print(f"\n===== {title} =====")
        for index, (label, _) in enumerate(operations, 1):
            print(f"{index}. {label}")
        print("0. 返回主菜单")
        print_nav_hint()
        choice = ask_command("请选择操作编号: ", set(range(len(operations) + 1)))
        if choice == 0:
            return
        try:
            operations[choice - 1][1](session)
        except Navigate:
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")


def show_main_menu():
    print("\n==================================")
    print("  数据预处理与分析工具 - 主菜单")
    print("==================================")
    for number, name in FEATURE_NAMES.items():
        print(f"{number}. {name}")
    print("0. 退出程序")
    print_nav_hint()
    return ask_command("请选择功能编号: ", set(FEATURE_NAMES) | {0})


FEATURES = {
    1: feature_import,
    2: feature_format,
    3: feature_clean,
    4: feature_stats,
    5: feature_export,
    6: feature_history,
}


def main():
    session = Session()
    print("欢迎使用数据预处理与分析工具。")
    target = 0
    try:
        while True:
            try:
                if target == 0:
                    choice = show_main_menu()
                    if choice == 0:
                        break
                    target = choice
                FEATURES[target](session)
                target = 0
            except Navigate as nav:
                if nav.target == EXIT_CODE:
                    break
                target = nav.target
    except (EOFError, KeyboardInterrupt):
        print("\n输入结束，程序退出。")
    print("再见。")
