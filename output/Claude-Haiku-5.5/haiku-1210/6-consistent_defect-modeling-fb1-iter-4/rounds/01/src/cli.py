"""命令行交互界面：菜单导航、输入校验与各功能流程调度。"""

import math
import os
from datetime import datetime

import pandas as pd

from analysis import (
    BINNING_METHODS,
    CORRELATION_METHODS,
    DATE,
    NUMERICAL,
    TEXT,
    build_frequency_distribution,
    compute_iqr_bounds,
    correlation_matrix,
    detect_outliers_iqr,
    get_descriptive_stats,
    infer_data_type,
    numerical_columns,
)
from data_io import (
    DataImportError,
    build_metadata_table,
    list_sheet_names,
    load_sheets,
    validate_file_path,
)
from data_processor import (
    NUMBER_FORMATS,
    ZSCORE_FLAG_SUFFIX,
    OUTLIER_FLAG_SUFFIX,
    FormattingRule,
    apply_value_mapping,
    column_to_row,
    delete_missing_rows,
    format_numeric,
    handle_missing_values_fill,
    mark_outliers_iqr,
    missing_statistics,
    parse_mapping_text,
    process_strings,
    replace_outliers_iqr,
    row_to_column,
    standardize_dates,
    zscore_normalize,
)
from exporter import (
    build_sheet_name_map,
    export_csv_batch,
    export_split_excel,
    load_dataframe,
    split_by_field,
    validate_encoding,
)
from history import Session

MAIN_MENU = ["数据导入", "数据格式操作", "数据内容清洗", "统计分析", "数据拆分与导出", "操作历史"]
DEFAULT_OUTPUT_DIR = "output"
ROW_DELIMITERS = [(",", "逗号 ,"), (";", "分号 ;"), ("|", "竖线 |"), (" ", "空格"), ("\n", "换行")]
CSV_DELIMITERS = [(",", "逗号 ,"), (";", "分号 ;"), ("\t", "制表符"), ("|", "竖线 |")]
ENCODINGS = ["utf-8-sig", "utf-8", "gbk"]
NUMBER_FORMAT_LABELS = [("decimal", "小数（保留指定位数）"), ("percent", "百分比"), ("scientific", "科学计数法")]
DATE_FORMAT_LABELS = [("date", "YYYY-MM-DD（ISO 8601 日期）"), ("datetime", "YYYY-MM-DDTHH:MM:SS（ISO 8601 日期时间）")]
STRING_MODE_LABELS = [
    ("upper", "转换为大写"),
    ("lower", "转换为小写"),
    ("title", "首字母大写"),
    ("remove_spaces", "去除所有空格"),
    ("filter_special", "过滤特殊字符"),
]
TYPE_LABELS = {NUMERICAL: "数值", TEXT: "文本", DATE: "日期"}


class NavigationSignal(BaseException):
    """菜单导航信号（不会被通用异常处理捕获）。"""


class BackToMain(NavigationSignal):
    """返回主菜单。"""


class JumpTo(NavigationSignal):
    """直接切换到指定的主功能。"""

    def __init__(self, index):
        super().__init__()
        self.index = index


class AppState:
    """应用运行时状态。"""

    def __init__(self):
        self.session = Session(DEFAULT_OUTPUT_DIR)
        self.file_path = None
        self.workbook = {}
        self.current_sheet = None
        self.df = None
        self.preview_rows = 10
        self.rule = FormattingRule()


# ---------------------------------------------------------------- 输入辅助

def ask_nonempty(prompt):
    while True:
        value = input(prompt).strip()
        if value:
            return value
        print("输入不能为空，请重新输入。")


def ask_int(prompt, min_value=None, max_value=None, default=None):
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("请输入有效的整数。")
            continue
        if (min_value is not None and value < min_value) or (max_value is not None and value > max_value):
            print(f"请输入 {min_value} 到 {max_value} 之间的整数。")
            continue
        return value


def ask_float(prompt, positive=False):
    while True:
        raw = input(prompt).strip()
        try:
            value = float(raw)
        except ValueError:
            print("请输入有效的数值。")
            continue
        if not math.isfinite(value):
            print("请输入有限的数值。")
            continue
        if positive and value <= 0:
            print("请输入大于0的数值。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        raw = input(f"{prompt} {suffix}: ").strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def print_numbered(items):
    for index, item in enumerate(items, 1):
        print(f"  {index}. {item}")


def choose_index(options, prompt="请选择编号", default=None):
    print_numbered(options)
    return ask_int(f"{prompt}: ", 1, len(options), default=default)


def choose_item(items, prompt="请选择编号"):
    if not items:
        raise ValueError("没有可选的字段或项目")
    return items[choose_index(items, prompt) - 1]


def parse_index_list(raw, size):
    indices = []
    for part in raw.replace("，", ",").split(","):
        part = part.strip()
        if not part.isdigit() or not 1 <= int(part) <= size:
            raise ValueError(f"无效编号：{part or raw}")
        index = int(part)
        if index not in indices:
            indices.append(index)
    if not indices:
        raise ValueError("未输入有效编号")
    return indices


def choose_multiple(items, prompt, min_count=1):
    if not items:
        raise ValueError("没有可选的字段或项目")
    print_numbered(items)
    while True:
        raw = ask_nonempty(f"{prompt}（输入编号，逗号分隔；输入 all 选择全部）: ")
        if raw.lower() == "all":
            return list(items)
        try:
            indices = parse_index_list(raw, len(items))
        except ValueError as exc:
            print(f"输入错误：{exc}，请重新输入。")
            continue
        if len(indices) < min_count:
            print(f"至少需要选择 {min_count} 项，请重新输入。")
            continue
        return [items[index - 1] for index in indices]


def ensure_data(state):
    if state.df is None:
        print("尚未导入数据，请先在【数据导入】中导入Excel文件。")
        return False
    return True


def safe_call(action, *args):
    try:
        return action(*args)
    except Exception as exc:  # 统一转换为中文提示，保证程序不中断
        message = exc.args[0] if isinstance(exc, KeyError) and exc.args else exc
        print(f"操作失败：{message}")
        return None


def read_menu_choice(options):
    print()
    print_numbered(options)
    print("  0. 返回主菜单")
    print("  提示：输入 #编号 可直接切换功能（#1数据导入 #2数据格式操作 #3数据内容清洗 "
          "#4统计分析 #5数据拆分与导出 #6操作历史）")
    while True:
        raw = input("请选择功能编号: ").strip()
        if raw.startswith("#"):
            number = raw[1:]
            if number.isdigit() and 1 <= int(number) <= len(MAIN_MENU):
                raise JumpTo(int(number) - 1)
        elif raw.isdigit():
            value = int(raw)
            if value == 0:
                raise BackToMain()
            if 1 <= value <= len(options):
                return value
        print("输入无效，请输入菜单中的编号。")


def commit_result(state, result, operation):
    """预览转换结果，并选择是否替换当前工作数据、是否保存到文件。"""
    print("结果预览：")
    print(result.head(state.preview_rows).to_string(index=False))
    if ask_yes_no("是否将结果作为当前工作数据？", default=True):
        state.df = result
        if state.current_sheet is not None:
            state.workbook[state.current_sheet] = result
        state.session.record(operation, "")
        print("已更新当前工作数据。")
    if ask_yes_no("是否将结果保存到文件？", default=False):
        save_result_interactive(state, result, operation)


def save_result_interactive(state, df, operation):
    fmt_index = choose_index(["xlsx（Excel）", "csv"], "请选择保存格式")
    fmt = "xlsx" if fmt_index == 1 else "csv"
    path = state.session.save_result(df, operation, fmt)
    print(f"结果已保存：{os.path.abspath(path)}")


def print_history(records, title):
    print(title)
    if not records:
        print("暂无操作记录。")
        return
    rows = [
        {
            "时间": record.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            "操作类型": record.operation_type,
            "结果路径": record.result_path,
        }
        for record in records
    ]
    print(pd.DataFrame(rows).to_string(index=False))


# ---------------------------------------------------------------- 数据导入

def import_workbook(state):
    raw = ask_nonempty("请输入Excel文件路径(.xlsx/.xls): ")
    path = validate_file_path(raw)
    sheets = list_sheet_names(path)
    print(f"该文件共包含 {len(sheets)} 个工作表：")
    print_numbered(sheets)
    print("导入方式：1. 选择单个工作表  2. 选择多个工作表  3. 批量导入全部工作表")
    mode = ask_int("请选择导入方式(1-3): ", 1, 3)
    if mode == 1:
        chosen = [choose_item(sheets, "请选择工作表编号")]
    elif mode == 2:
        chosen = choose_multiple(sheets, "请选择工作表")
    else:
        chosen = list(sheets)
    workbook = load_sheets(path, chosen)
    state.file_path = path
    state.workbook = workbook
    state.current_sheet = chosen[0]
    state.df = workbook[chosen[0]]
    state.session.record("数据导入", path)
    print(f"导入成功：共 {len(workbook)} 个工作表，当前工作表为“{chosen[0]}”")
    for name, frame in workbook.items():
        print(f"  - {name}: {len(frame)} 行 × {frame.shape[1]} 列")


def show_metadata(state):
    if not ensure_data(state):
        return
    df = state.df
    print(f"当前工作表：{state.current_sheet}，{len(df)} 行 × {df.shape[1]} 列")
    print(build_metadata_table(df).to_string(index=False))


def show_preview(state):
    if not ensure_data(state):
        return
    rows = ask_int(f"请输入预览行数(1-1000，回车默认{state.preview_rows}): ", 1, 1000,
                   default=state.preview_rows)
    state.preview_rows = rows
    print(state.df.head(rows).to_string())


def switch_sheet(state):
    if not ensure_data(state):
        return
    if len(state.workbook) <= 1:
        print("当前文件只有一个工作表，无需切换。")
        return
    names = list(state.workbook.keys())
    name = choose_item(names, "请选择要切换的工作表编号")
    state.current_sheet = name
    state.df = state.workbook[name]
    print(f"已切换到工作表“{name}”。")


def menu_import(state):
    options = ["导入Excel文件（单表/多表/批量）", "查看数据元数据", "数据预览", "切换当前工作表"]
    actions = [import_workbook, show_metadata, show_preview, switch_sheet]
    while True:
        choice = read_menu_choice(options)
        safe_call(actions[choice - 1], state)


# ---------------------------------------------------------------- 数据格式操作

def row_to_column_action(state):
    if not ensure_data(state):
        return
    df = state.df
    columns = list(df.columns)
    key = choose_item(columns, "请选择聚合键字段编号")
    value = choose_item(columns, "请选择值字段编号")
    if key == value:
        print("聚合键字段与值字段不能相同。")
        return
    print("请选择分隔符：")
    delimiter = ROW_DELIMITERS[choose_index([label for _, label in ROW_DELIMITERS]) - 1][0]
    connector = input("请输入中间连接符（可留空）: ")
    prefix = input("请输入前缀文本（可留空）: ")
    suffix = input("请输入后缀文本（可留空）: ")
    result = row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    commit_result(state, result, "行转列")


def column_to_row_action(state):
    if not ensure_data(state):
        return
    df = state.df
    print("列转行（逐行模式）：每行所选字段的值将以逗号连接为一个字符串。")
    selected = choose_multiple(list(df.columns), "请选择要转换的字段")
    connector = input("请输入中间连接符（可留空，将附加在逗号之后）: ")
    prefix = input("请输入前缀文本（可留空）: ")
    suffix = input("请输入后缀文本（可留空）: ")
    print("文本标记方式：")
    mark_index = choose_index(["单引号 '", "双引号 \"", "不标记"], "请选择文本标记")
    text_mark = {1: "single", 2: "double", 3: "none"}[mark_index]
    result = column_to_row(df, selected, connector, prefix, suffix, text_mark)
    commit_result(state, result, "列转行")


def enum_mapping_action(state):
    if not ensure_data(state):
        return
    df = state.df
    column = choose_item(list(df.columns), "请选择要替换枚举值的字段编号")
    uniques = df[column].dropna().unique()[:20]
    print("该字段的部分取值：" + "、".join(str(value) for value in uniques))
    raw = ask_nonempty("请输入映射规则（格式：原值=新值，多组用逗号或分号分隔）: ")
    mapping = parse_mapping_text(raw)
    result = apply_value_mapping(df, column, mapping)
    commit_result(state, result, "枚举值替换")


def numeric_format_action(state):
    if not ensure_data(state):
        return
    df = state.df
    numeric_cols = numerical_columns(df)
    if not numeric_cols:
        print("当前工作表没有数值字段。")
        return
    column = choose_item(numeric_cols, "请选择数值字段编号")
    labels = [label for _, label in NUMBER_FORMAT_LABELS]
    number_format = NUMBER_FORMAT_LABELS[choose_index(labels, "请选择数值格式") - 1][0]
    decimals = ask_int("请输入小数位数(0-10，回车默认2): ", 0, 10, default=2)
    result = format_numeric(df, column, decimals, number_format)
    commit_result(state, result, "数值格式化")


def date_format_action(state):
    if not ensure_data(state):
        return
    df = state.df
    date_cols = [col for col in df.columns if infer_data_type(df[col]) == DATE]
    if not date_cols:
        print("未识别到日期字段，将列出全部字段供选择。")
        date_cols = list(df.columns)
    column = choose_item(date_cols, "请选择日期字段编号")
    labels = [label for _, label in DATE_FORMAT_LABELS]
    date_format = DATE_FORMAT_LABELS[choose_index(labels, "请选择日期格式") - 1][0]
    result = standardize_dates(df, column, date_format)
    commit_result(state, result, "日期标准化")


def string_process_action(state):
    if not ensure_data(state):
        return
    df = state.df
    text_cols = [col for col in df.columns if infer_data_type(df[col]) == TEXT]
    if not text_cols:
        print("未识别到文本字段，将列出全部字段供选择。")
        text_cols = list(df.columns)
    column = choose_item(text_cols, "请选择文本字段编号")
    labels = [label for _, label in STRING_MODE_LABELS]
    mode = STRING_MODE_LABELS[choose_index(labels, "请选择字符串处理方式") - 1][0]
    result = process_strings(df, column, mode)
    commit_result(state, result, "字符串处理")


def configure_rule_action(state):
    rule = state.rule
    print("配置格式化规则（用于导出时统一应用）")
    decimals = ask_int(f"小数位数(0-10，回车保持 {rule.decimal_places}): ", 0, 10,
                       default=rule.decimal_places)
    nf_labels = [label for _, label in NUMBER_FORMAT_LABELS]
    current_nf = [key for key, _ in NUMBER_FORMAT_LABELS].index(rule.number_format) + 1
    number_format = NUMBER_FORMAT_LABELS[choose_index(nf_labels, "请选择数值格式", current_nf) - 1][0]
    df_labels = [label for _, label in DATE_FORMAT_LABELS]
    current_df = [key for key, _ in DATE_FORMAT_LABELS].index(rule.date_format) + 1
    date_format = DATE_FORMAT_LABELS[choose_index(df_labels, "请选择日期格式", current_df) - 1][0]
    print("字符串处理：")
    string_labels = ["不处理"] + [label for _, label in STRING_MODE_LABELS]
    string_index = choose_index(string_labels, "请选择字符串处理方式")
    string_mode = None if string_index == 1 else STRING_MODE_LABELS[string_index - 2][0]
    mappings = {}
    if ask_yes_no("是否配置枚举值映射（应用于文本字段）？", default=False):
        mappings = parse_mapping_text(ask_nonempty("请输入映射规则（原值=新值，多组用逗号或分号分隔）: "))
    state.rule = FormattingRule(decimals, number_format, date_format, string_mode, mappings)
    print("格式化规则已更新。")
    show_rule_action(state)


def show_rule_action(state):
    rule = state.rule
    number_label = dict(NUMBER_FORMAT_LABELS).get(rule.number_format, rule.number_format)
    date_label = dict(DATE_FORMAT_LABELS).get(rule.date_format, rule.date_format)
    string_label = dict(STRING_MODE_LABELS).get(rule.string_mode, "不处理") if rule.string_mode else "不处理"
    print("当前格式化规则：")
    print(f"  小数位数：{rule.decimal_places}")
    print(f"  数值格式：{number_label}")
    print(f"  日期格式：{date_label}")
    print(f"  字符串处理：{string_label}")
    print(f"  枚举值映射：{rule.mappings if rule.mappings else '无'}")


def menu_format(state):
    options = [
        "行转列（按聚合键合并值）",
        "列转行（逐行模式，逗号分隔）",
        "枚举值替换",
        "数值格式化",
        "日期标准化（ISO 8601）",
        "字符串处理",
        "配置格式化规则（用于导出）",
        "查看当前格式化规则",
    ]
    actions = [
        row_to_column_action,
        column_to_row_action,
        enum_mapping_action,
        numeric_format_action,
        date_format_action,
        string_process_action,
        configure_rule_action,
        show_rule_action,
    ]
    while True:
        choice = read_menu_choice(options)
        safe_call(actions[choice - 1], state)


# ---------------------------------------------------------------- 数据内容清洗

def missing_stats_action(state):
    if not ensure_data(state):
        return
    stats = missing_statistics(state.df)
    print(f"总记录数：{stats['total_rows']}")
    print(f"含缺失值的记录数：{stats['missing_rows']}")
    print(f"缺失记录占比：{stats['missing_row_ratio']:.2%}")


def delete_missing_action(state):
    if not ensure_data(state):
        return
    df = state.df
    result = delete_missing_rows(df)
    print(f"共删除 {len(df) - len(result)} 条含缺失值的记录。")
    commit_result(state, result, "删除缺失记录")


def fill_missing_action(state):
    if not ensure_data(state):
        return
    df = state.df
    numeric_cols = numerical_columns(df)
    if not numeric_cols:
        print("当前工作表没有数值字段，缺失值填充仅适用于数值字段。")
        return
    column = choose_item(numeric_cols, "请选择需要填充的数值字段编号")
    print("填充方式：")
    index = choose_index(["均值", "中位数", "众数", "自定义值"], "请选择填充方式")
    if index == 4:
        method = str(ask_float("请输入自定义填充值: "))
    else:
        method = ["mean", "median", "mode"][index - 1]
    result = handle_missing_values_fill(df, column, method)
    commit_result(state, result, "缺失值填充")


def detect_outliers_action(state):
    if not ensure_data(state):
        return
    df = state.df
    numeric_cols = numerical_columns(df)
    if not numeric_cols:
        print("当前工作表没有数值字段。")
        return
    column = choose_item(numeric_cols, "请选择数值字段编号")
    _, _, lower, upper = compute_iqr_bounds(df, column)
    outliers = detect_outliers_iqr(df, column)
    print(f"IQR 异常值边界：下界 {lower:.4f}，上界 {upper:.4f}")
    print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / len(df):.2%}）" if len(df) else "无数据")
    if not outliers.empty:
        print(outliers.head(state.preview_rows).to_string())
        if ask_yes_no("是否保存异常值明细？", default=False):
            save_result_interactive(state, outliers, "异常值明细")


def handle_outliers_action(state):
    if not ensure_data(state):
        return
    df = state.df
    numeric_cols = numerical_columns(df)
    if not numeric_cols:
        print("当前工作表没有数值字段。")
        return
    column = choose_item(numeric_cols, "请选择数值字段编号")
    print("处理方式：")
    index = choose_index([
        "标记异常值（新增标记列）",
        "替换为缺失值",
        "截断到IQR边界值",
        "替换为中位数",
    ], "请选择处理方式")
    if index == 1:
        result = mark_outliers_iqr(df, column)
    else:
        mode = {2: "nan", 3: "clip", 4: "median"}[index]
        result = replace_outliers_iqr(df, column, mode)
    commit_result(state, result, "异常值处理")


def zscore_action(state):
    if not ensure_data(state):
        return
    df = state.df
    numeric_cols = numerical_columns(df)
    if not numeric_cols:
        print("当前工作表没有数值字段。")
        return
    column = choose_item(numeric_cols, "请选择数值字段编号")
    threshold = ask_float("请输入Z-score阈值（正数，常用 2 或 3）: ", positive=True)
    result = zscore_normalize(df, column, threshold)
    flagged = int(result[column + ZSCORE_FLAG_SUFFIX].sum())
    print(f"超出阈值 {threshold} 的记录数：{flagged}")
    commit_result(state, result, "Z-score标准化")


def menu_cleaning(state):
    options = [
        "缺失值统计（按记录维度）",
        "删除缺失值记录",
        "缺失值填充（仅数值字段）",
        "异常值检测（IQR）",
        "异常值处理（标记/替换）",
        "Z-score标准化与阈值标记",
    ]
    actions = [
        missing_stats_action,
        delete_missing_action,
        fill_missing_action,
        detect_outliers_action,
        handle_outliers_action,
        zscore_action,
    ]
    while True:
        choice = read_menu_choice(options)
        safe_call(actions[choice - 1], state)


# ---------------------------------------------------------------- 统计分析

def descriptive_stats_action(state):
    if not ensure_data(state):
        return
    df = state.df
    column = choose_item(list(df.columns), "请选择字段编号")
    stats = get_descriptive_stats(df, column)
    if "mean" in stats:
        print(f"字段“{column}”（数值字段）描述性统计：")
        print(f"  均值：{stats['mean']:.4f}")
        print(f"  中位数：{stats['median']:.4f}")
        print(f"  标准差：{stats['std']:.4f}")
        print(f"  极差：{stats['range']:.4f}")
        print(f"  25%分位数(Q1)：{stats['quartiles']['25%']:.4f}")
        print(f"  75%分位数(Q3)：{stats['quartiles']['75%']:.4f}")
    else:
        print(f"字段“{column}”（分类/文本字段）描述性统计：")
        rows = [
            {"取值": key, "频数": stats["counts"][key], "频率": f"{stats['frequencies'][key]:.2%}"}
            for key in stats["counts"]
        ]
        print(pd.DataFrame(rows, columns=["取值", "频数", "频率"]).to_string(index=False))
        print(f"  众数：{stats['mode']}")
        print(f"  唯一值数量：{stats['unique_count']}")


def frequency_distribution_action(state):
    if not ensure_data(state):
        return
    df = state.df
    numeric_cols = numerical_columns(df)
    if not numeric_cols:
        print("当前工作表没有数值字段。")
        return
    column = choose_item(numeric_cols, "请选择数值字段编号")
    method_index = choose_index(["等宽分箱", "等频分箱"], "请选择分箱方式")
    bin_count = ask_int("请输入分箱数量(2-100，回车默认10): ", 2, 100, default=10)
    bins = build_frequency_distribution(df, column, BINNING_METHODS[method_index - 1], bin_count)
    table = pd.DataFrame(bins).rename(columns={
        "lowerBound": "区间下限", "upperBound": "区间上限", "count": "频数"})
    print(table.to_string(index=False))
    if ask_yes_no("是否保存频数分布结果？", default=False):
        save_result_interactive(state, table, "频数分布")


def correlation_action(state):
    if not ensure_data(state):
        return
    df = state.df
    numeric_cols = numerical_columns(df)
    if len(numeric_cols) < 2:
        print("相关分析至少需要两个数值字段。")
        return
    selected = choose_multiple(numeric_cols, "请选择参与分析的数值字段", min_count=2)
    method_index = choose_index(["Pearson", "Spearman"], "请选择相关系数方法")
    method = CORRELATION_METHODS[method_index - 1]
    matrix = correlation_matrix(df, selected, method)
    print(f"{method.capitalize()} 相关系数矩阵：")
    print(matrix.round(4).to_string())
    if ask_yes_no("是否保存相关系数矩阵？", default=False):
        output = matrix.copy()
        output.insert(0, "字段", output.index)
        save_result_interactive(state, output.reset_index(drop=True), "相关系数矩阵")


def menu_analysis(state):
    options = ["描述性统计", "频数分布（等宽/等频分箱）", "相关系数分析（Pearson/Spearman）"]
    actions = [descriptive_stats_action, frequency_distribution_action, correlation_action]
    while True:
        choice = read_menu_choice(options)
        safe_call(actions[choice - 1], state)


# ---------------------------------------------------------------- 数据拆分与导出

def _select_groups(state, operation_note):
    """按字段拆分或按工作表分组，返回 {名称: DataFrame}。"""
    df = state.df
    if operation_note == "field":
        field_name = choose_item(list(df.columns), "请选择拆分字段编号")
        return split_by_field(df, field_name)
    return dict(state.workbook) if state.workbook else {"当前数据": df}


def split_export_action(state):
    if not ensure_data(state):
        return
    df = state.df
    field_name = choose_item(list(df.columns), "请选择拆分字段编号")
    groups = split_by_field(df, field_name)
    print(f"拆分得到 {len(groups)} 个分组。")
    if len(groups) > 50 and not ask_yes_no(f"将生成 {len(groups)} 个文件，是否继续？", default=False):
        return
    sheet_map = build_sheet_name_map(groups.keys())
    adjusted = [(key, sheet) for key, sheet in sheet_map.items() if sheet != key]
    if adjusted:
        print("以下取值不能直接作为工作表名，已自动调整（去除非法字符/截断/去重）：")
        for key, sheet in adjusted:
            print(f"  “{key}” -> “{sheet}”")
    else:
        print("所有取值均可直接作为合法工作表名。")
    base = input("请输入导出文件名前缀（回车默认“拆分结果”）: ").strip() or "拆分结果"
    rule = state.rule if ask_yes_no("是否应用已配置的格式化规则？", default=False) else None
    out_dir = os.path.join(state.session.output_dir, "split_excel")
    paths = export_split_excel(groups, out_dir, base, rule)
    state.session.record("按字段拆分导出Excel", os.path.abspath(out_dir))
    print(f"已导出 {len(paths)} 个Excel文件到：{os.path.abspath(out_dir)}")


def batch_csv_action(state):
    if not ensure_data(state):
        return
    df = state.df
    mode = choose_index(["按工作表批量导出（每个工作表一个CSV）", "按字段拆分导出"], "请选择导出方式")
    if mode == 1:
        groups = dict(state.workbook) if state.workbook else {"当前数据": df}
    else:
        field_name = choose_item(list(df.columns), "请选择拆分字段编号")
        groups = split_by_field(df, field_name)
    delimiter = CSV_DELIMITERS[choose_index([label for _, label in CSV_DELIMITERS], "请选择分隔符") - 1][0]
    enc_index = choose_index(ENCODINGS + ["自定义编码"], "请选择编码")
    if enc_index <= len(ENCODINGS):
        encoding = ENCODINGS[enc_index - 1]
    else:
        encoding = ask_nonempty("请输入编码名称（如 utf-8、gb2312）: ")
    validate_encoding(encoding)
    base = input("请输入导出文件名前缀（回车默认“批量导出”）: ").strip() or "批量导出"
    rule = state.rule if ask_yes_no("是否应用已配置的格式化规则？", default=False) else None
    out_dir = os.path.join(state.session.output_dir, "csv")
    paths = export_csv_batch(groups, out_dir, base, delimiter, encoding, rule)
    state.session.record("批量导出CSV", os.path.abspath(out_dir))
    print(f"已导出 {len(paths)} 个CSV文件到：{os.path.abspath(out_dir)}")


def menu_export(state):
    options = ["按字段拆分并导出Excel（独立文件，合法工作表名）", "批量导出CSV"]
    actions = [split_export_action, batch_csv_action]
    while True:
        choice = read_menu_choice(options)
        safe_call(actions[choice - 1], state)


# ---------------------------------------------------------------- 操作历史

def show_session_history(state):
    print_history(state.session.history, "本次会话操作历史：")


def save_history_action(state):
    default_path = os.path.join(state.session.output_dir, "history.json")
    raw = input(f"请输入保存路径（回车默认 {default_path}）: ").strip() or default_path
    path = state.session.save_history(raw)
    print(f"操作历史已保存：{os.path.abspath(path)}")


def load_history_action(state):
    raw = ask_nonempty("请输入历史记录JSON文件路径: ")
    records = state.session.load_history(raw)
    print_history(records, "已加载的历史记录：")


def load_result_action(state):
    raw = ask_nonempty("请输入结果文件路径(.xlsx/.csv): ")
    frame = load_dataframe(raw)
    print(f"共 {len(frame)} 行 × {frame.shape[1]} 列，预览前 {state.preview_rows} 行：")
    print(frame.head(state.preview_rows).to_string(index=False))


def menu_history(state):
    options = ["查看本次会话操作历史", "保存操作历史到JSON文件", "加载历史记录文件并显示", "加载并预览已保存的结果文件"]
    actions = [show_session_history, save_history_action, load_history_action, load_result_action]
    while True:
        choice = read_menu_choice(options)
        safe_call(actions[choice - 1], state)


MENU_HANDLERS = [menu_import, menu_format, menu_cleaning, menu_analysis, menu_export, menu_history]


def run():
    """程序主循环。返回退出码。"""
    state = AppState()
    print("=" * 56)
    print("        命令行数据预处理与分析工具")
    print("=" * 56)
    print(f"会话开始时间：{state.session.started_at.strftime('%Y-%m-%d %H:%M:%S')}")
    try:
        while True:
            print("\n========== 主菜单 ==========")
            print_numbered(MAIN_MENU)
            print("  0. 退出程序")
            raw = input("请选择功能编号: ").strip()
            if raw == "0":
                print("感谢使用，再见！")
                return 0
            if not (raw.isdigit() and 1 <= int(raw) <= len(MAIN_MENU)):
                print("输入无效，请输入主菜单中的编号。")
                continue
            target = int(raw) - 1
            while target is not None:
                try:
                    MENU_HANDLERS[target](state)
                    target = None
                except BackToMain:
                    target = None
                except JumpTo as jump:
                    target = jump.index
    except (EOFError, KeyboardInterrupt):
        print("\n程序已退出。")
        return 0
