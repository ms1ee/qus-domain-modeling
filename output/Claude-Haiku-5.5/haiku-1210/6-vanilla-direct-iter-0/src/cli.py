"""Interactive command-line interface and menu system."""

import os
import re

from pandas.api import types as ptypes

from .data_io import (
    DEFAULT_PREVIEW_ROWS,
    DataImportError,
    get_metadata,
    list_sheets,
    load_sheets,
    preview,
    validate_excel_path,
)
from .data_processor import (
    DELIMITERS,
    FILL_METHODS,
    OUTLIER_STRATEGIES,
    STRING_MODES,
    NUMERIC_FORMAT_MODES,
    apply_format_rules,
    column_to_row,
    drop_missing_values,
    format_numeric,
    handle_missing_values_fill,
    handle_outliers,
    iqr_outlier_mask,
    load_mapping_file,
    missing_value_stats,
    process_strings,
    replace_enum,
    row_to_column,
    standardize_dates,
    zscore_outlier_mask,
    zscore_transform,
)
from .data_processor.transform import QUOTE_MODES
from .analysis import (
    CORR_METHODS,
    DIST_METHODS,
    correlation_matrix,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
)
from .exporter import (
    export_excel,
    export_split_csv,
    export_split_excel,
    export_split_workbook,
    split_by_field,
)
from .state import HistoryManager


class NavigateTo(BaseException):
    """Raised when the user jumps directly to a main menu function (#N)."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class BackToMain(BaseException):
    """Raised when the user returns to the main menu (m)."""


class ExitProgram(BaseException):
    """Raised when the user exits the program (q)."""


class Session:
    """Holds the state of the interactive session."""

    def __init__(self):
        self.file_path = None
        self.sheets = {}
        self.active_sheet = None
        self.df = None
        self.preview_rows = DEFAULT_PREVIEW_ROWS
        self.format_rules = []
        self.history = HistoryManager()


# ---------------------------------------------------------------- input helpers

def ask(prompt):
    """Read a raw line. Global commands: q=exit, m=main menu, #N=jump to main menu item N."""
    try:
        raw = input(prompt)
    except EOFError:
        raise ExitProgram()
    raw = raw.strip()
    low = raw.lower()
    if low in ("q", "quit", "exit"):
        raise ExitProgram()
    if low == "m":
        raise BackToMain()
    if raw.startswith("#") and raw[1:].strip().isdigit():
        raise NavigateTo(raw[1:].strip())
    return raw


def ask_text(prompt, default=None):
    label = f"{prompt}（默认：{default}）" if default else prompt
    raw = ask(label + "：")
    if raw == "" and default is not None:
        return default
    return raw


def ask_path(prompt, default=None):
    raw = ask_text(prompt, default)
    return raw.strip().strip('"').strip("'")


def ask_int(prompt, default=None, min_value=None, max_value=None):
    label = f"{prompt}" + (f"（默认：{default}）" if default is not None else "")
    while True:
        raw = ask(label + "：")
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"数值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt, default=None, min_value=None):
    label = f"{prompt}" + (f"（默认：{default}）" if default is not None else "")
    while True:
        raw = ask(label + "：")
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效，请输入数值。")
            continue
        if min_value is not None and value < min_value:
            print(f"数值不能小于 {min_value}。")
            continue
        return value


def ask_yes_no(prompt):
    while True:
        raw = ask(prompt + "（y/n）：").lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def choose_option(title, options):
    """options: list of (key, label). Returns the chosen key."""
    keys = [k for k, _ in options]
    print(f"\n----- {title} -----")
    for key, label in options:
        print(f"  {key}. {label}")
    while True:
        raw = ask("请输入选项编号：")
        if raw in keys:
            return raw
        print("输入无效，请输入列表中的编号。")


def _is_numeric_col(series):
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def choose_columns(df, prompt, numeric=False, multi=True, min_count=1, exclude=None):
    exclude = list(exclude or [])
    candidates = [
        c for c in df.columns
        if c not in exclude and (not numeric or _is_numeric_col(df[c]))
    ]
    if not candidates:
        raise ValueError("没有符合条件的字段。")
    print("可选字段：")
    for i, c in enumerate(candidates, 1):
        print(f"  {i}. {c}")
    while True:
        raw = ask(prompt)
        tokens = [t for t in re.split(r"[,，\s]+", raw) if t]
        if not tokens:
            print("请输入字段编号或名称。")
            continue
        if not multi and len(tokens) > 1:
            print("只能选择一个字段。")
            continue
        chosen = []
        valid = True
        for token in tokens:
            match = None
            if token.isdigit() and 1 <= int(token) <= len(candidates):
                match = candidates[int(token) - 1]
            else:
                for c in candidates:
                    if str(c) == token:
                        match = c
                        break
            if match is None:
                print(f"无效字段：{token}")
                valid = False
                break
            if match not in chosen:
                chosen.append(match)
        if not valid:
            continue
        if len(chosen) < min_count:
            print(f"至少需要选择 {min_count} 个字段。")
            continue
        return chosen


def choose_column(df, prompt, numeric=False, exclude=None):
    return choose_columns(df, prompt, numeric=numeric, multi=False, exclude=exclude)[0]


def run_action(session, func):
    """Run a menu action, printing Chinese error messages instead of crashing."""
    try:
        func(session)
    except Exception as exc:  # control-flow exceptions derive from BaseException
        print(f"错误：{exc}")


def run_menu(session, title, items):
    """items: list of (key, label, func). Returns when user selects 0."""
    options = [(k, label) for k, label, _ in items] + [("0", "返回主菜单")]
    while True:
        choice = choose_option(title, options)
        if choice == "0":
            return
        func = next(f for k, _, f in items if k == choice)
        run_action(session, func)


def require_data(session):
    if session.df is None:
        raise ValueError("请先在“数据导入”中导入数据。")
    return session.df


def show_df(df, n=None):
    print(preview(df, n or DEFAULT_PREVIEW_ROWS).to_string(index=False))


def prepare_export_df(session):
    df = require_data(session)
    if session.format_rules and ask_yes_no("是否应用已配置的格式规则到导出数据"):
        df = apply_format_rules(df, session.format_rules)
    return df


def _outlier_strategy():
    """Ask how to handle outliers. Returns strategy name or None (no handling)."""
    choice = choose_option("异常值处理方式", [
        ("0", "不处理"),
        ("1", "标记（新增异常标记列）"),
        ("2", "替换为非异常值中位数"),
        ("3", "截断至IQR边界"),
        ("4", "设为缺失值"),
    ])
    if choice == "0":
        return None
    return {"1": "mark", "2": "median", "3": "clip", "4": "missing"}[choice]


# ---------------------------------------------------------------- 1. data import

def import_file(session):
    path = validate_excel_path(ask_path("请输入Excel文件路径（.xlsx/.xls）"))
    names = list_sheets(path)
    print(f"共发现 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    if len(names) == 1:
        selected = list(names)
    else:
        selected = choose_sheets(names)
    session.sheets = load_sheets(path, selected)
    session.file_path = path
    session.active_sheet = selected[0]
    session.df = session.sheets[session.active_sheet]
    session.history.log("数据导入", f"{os.path.basename(path)}，工作表：{', '.join(selected)}")
    print(f"导入成功，当前工作表：{session.active_sheet}，"
          f"行数 {len(session.df)}，列数 {len(session.df.columns)}")


def choose_sheets(names):
    while True:
        raw = ask("请输入要导入的工作表编号（单个如 1，多个如 1,3，全部输入 all）")
        if raw.lower() == "all":
            return list(names)
        tokens = [t for t in re.split(r"[,，\s]+", raw) if t]
        if not tokens or not all(t.isdigit() for t in tokens):
            print("请输入有效的数字编号。")
            continue
        indexes = [int(t) for t in tokens]
        if any(i < 1 or i > len(names) for i in indexes):
            print("编号超出范围。")
            continue
        chosen = []
        for i in indexes:
            if names[i - 1] not in chosen:
                chosen.append(names[i - 1])
        return chosen


def switch_sheet(session):
    if not session.sheets:
        raise ValueError("尚未导入任何工作表。")
    names = list(session.sheets)
    if len(names) == 1:
        print("当前文件只有一个已导入的工作表。")
        return
    options = [(str(i), name) for i, name in enumerate(names, 1)]
    key = choose_option("切换工作表", options)
    if session.active_sheet in session.sheets and session.df is not None:
        session.sheets[session.active_sheet] = session.df
    session.active_sheet = names[int(key) - 1]
    session.df = session.sheets[session.active_sheet]
    print(f"当前工作表已切换为：{session.active_sheet}")


def show_metadata(session):
    df = require_data(session)
    print(get_metadata(df).to_string(index=False))


def show_preview(session):
    df = require_data(session)
    n = ask_int("请输入预览行数", default=session.preview_rows, min_value=1)
    session.preview_rows = n
    show_df(df, n)


def import_menu(session):
    run_menu(session, "数据导入与元数据解析", [
        ("1", "导入Excel文件", import_file),
        ("2", "切换工作表", switch_sheet),
        ("3", "查看数据元数据", show_metadata),
        ("4", "数据预览", show_preview),
    ])


# ---------------------------------------------------------------- 2. format operations

def action_row_to_column(session):
    df = require_data(session)
    keys = choose_columns(df, "请选择聚合键字段（多个用逗号分隔）：", multi=True)
    value_col = choose_column(df, "请选择值字段：", exclude=keys)
    connector = ask_text("请输入连接符", default=", ")
    prefix = ask_text("请输入前缀（可留空）", default="")
    suffix = ask_text("请输入后缀（可留空）", default="")
    result = row_to_column(df, keys, value_col, connector, prefix, suffix)
    session.df = result
    session.history.log("行转列", f"聚合键={keys}，值字段={value_col}，连接符={connector!r}")
    print(f"转换完成，结果共 {len(result)} 行。")
    show_df(result)


def action_column_to_row(session):
    df = require_data(session)
    column = choose_column(df, "请选择要拆分的字段：")
    names = list(DELIMITERS)
    options = [("0", "自动识别")] + [
        (str(i), f"{name} {DELIMITERS[name]!r}") for i, name in enumerate(names, 1)
    ]
    dkey = choose_option("分隔符选择", options)
    delimiter = None if dkey == "0" else DELIMITERS[names[int(dkey) - 1]]
    qkey = choose_option("文本标记", [("1", "不加标记"), ("2", "单引号 '"), ("3", "双引号 \"")])
    quote = {"1": "none", "2": "single", "3": "double"}[qkey]
    prefix = ask_text("请输入前缀（可留空）", default="")
    suffix = ask_text("请输入后缀（可留空）", default="")
    result = column_to_row(df, column, delimiter, quote, prefix, suffix)
    session.df = result
    session.history.log("列转行", f"字段={column}，分隔符={delimiter!r}，标记={quote}")
    print(f"转换完成，结果共 {len(result)} 行。")
    show_df(result)


def action_enum_mapping(session):
    df = require_data(session)
    column = choose_column(df, "请选择枚举字段：")
    path = ask_path("请输入映射文件路径（csv/xlsx，首行为表头，第一列原值，第二列新值）")
    mapping = load_mapping_file(path)
    session.df = replace_enum(df, column, mapping)
    session.format_rules.append({"type": "mapping", "column": column, "mapping": mapping})
    session.history.log("枚举值替换", f"字段={column}，映射记录数={len(mapping)}")
    print(f"替换完成，共 {len(mapping)} 条映射规则。")


def action_numeric_format(session):
    df = require_data(session)
    column = choose_column(df, "请选择数值字段：", numeric=True)
    decimals = ask_int("请输入小数位数", default=2, min_value=0, max_value=10)
    key = choose_option("数值格式", [
        ("1", "小数（保留指定位数）"),
        ("2", "百分比"),
        ("3", "科学计数法"),
    ])
    mode = {"1": "decimal", "2": "percent", "3": "scientific"}[key]
    assert mode in NUMERIC_FORMAT_MODES
    session.df = format_numeric(df, column, decimals, mode)
    session.format_rules.append({"type": "numeric", "column": column,
                                 "decimals": decimals, "mode": mode})
    session.history.log("数值格式化", f"字段={column}，位数={decimals}，模式={mode}")
    show_df(session.df)


def action_date_format(session):
    df = require_data(session)
    column = choose_column(df, "请选择日期字段：")
    key = choose_option("日期输出格式", [
        ("1", "ISO 8601 日期（%Y-%m-%d）"),
        ("2", "ISO 8601 日期时间（%Y-%m-%dT%H:%M:%S）"),
        ("3", "自定义格式（如 %Y/%m/%d）"),
    ])
    if key == "1":
        fmt = "iso"
    elif key == "2":
        fmt = "iso_datetime"
    else:
        fmt = ask("请输入自定义 strftime 格式：")
        if not fmt:
            raise ValueError("自定义日期格式不能为空。")
    session.df = standardize_dates(df, column, fmt)
    session.format_rules.append({"type": "date", "column": column, "format": fmt})
    session.history.log("日期标准化", f"字段={column}，格式={fmt}")
    show_df(session.df)


def action_string_format(session):
    df = require_data(session)
    column = choose_column(df, "请选择字符串字段：")
    labels = {
        "upper": "转大写", "lower": "转小写", "title": "首字母大写",
        "trim": "去除首尾空格并合并多余空格", "remove_spaces": "删除所有空白字符",
        "remove_special": "过滤特殊字符",
    }
    options = [(str(i), labels[m]) for i, m in enumerate(STRING_MODES, 1)]
    key = choose_option("字符串处理模式", options)
    mode = STRING_MODES[int(key) - 1]
    session.df = process_strings(df, column, mode)
    session.format_rules.append({"type": "string", "column": column, "mode": mode})
    session.history.log("字符串处理", f"字段={column}，模式={mode}")
    show_df(session.df)


def format_menu(session):
    run_menu(session, "数据格式操作", [
        ("1", "行转列（聚合）", action_row_to_column),
        ("2", "列转行（逐行拆分）", action_column_to_row),
        ("3", "枚举值替换", action_enum_mapping),
        ("4", "数值格式化", action_numeric_format),
        ("5", "日期标准化", action_date_format),
        ("6", "字符串处理", action_string_format),
    ])


# ---------------------------------------------------------------- 3. cleaning

def action_missing_stats(session):
    df = require_data(session)
    field_stats, record_stats = missing_value_stats(df)
    print(field_stats.to_string(index=False))
    print("\n按记录统计：")
    print(f"  总行数：{record_stats['total_rows']}")
    print(f"  含缺失值的行数：{record_stats['rows_with_missing']}")
    print(f"  完整行数：{record_stats['complete_rows']}")
    print(f"  含缺失值记录占比：{record_stats['record_missing_ratio']}")


def action_drop_missing(session):
    df = require_data(session)
    columns = None
    if ask_yes_no("是否只针对指定字段删除"):
        columns = choose_columns(df, "请选择字段（多个用逗号分隔）：")
    key = choose_option("删除方式", [("1", "任一指定字段缺失即删除"),
                                     ("2", "所有指定字段都缺失才删除")])
    how = "any" if key == "1" else "all"
    before = len(df)
    session.df = drop_missing_values(df, columns, how)
    session.history.log("缺失值删除", f"字段={columns or '全部'}，方式={how}")
    print(f"已删除 {before - len(session.df)} 行，剩余 {len(session.df)} 行。")


def action_fill_missing(session):
    df = require_data(session)
    column = choose_column(df, "请选择需要填充的字段：")
    key = choose_option("填充方式", [
        ("1", "均值（仅数值字段）"),
        ("2", "中位数（仅数值字段）"),
        ("3", "众数"),
        ("4", "自定义值"),
    ])
    if key == "4":
        value = ask("请输入自定义填充值：")
        method = f"custom:{value}"
    else:
        method = {"1": "mean", "2": "median", "3": "mode"}[key]
    assert method.split(":")[0] in FILL_METHODS or method.startswith("custom:")
    session.df = handle_missing_values_fill(df, column, method)
    session.history.log("缺失值填充", f"字段={column}，方式={method}")
    print("填充完成。")


def action_iqr_outliers(session):
    df = require_data(session)
    column = choose_column(df, "请选择数值字段：", numeric=True)
    outliers = detect_outliers_iqr(df, column)
    print(f"IQR 方法检测到 {len(outliers)} 个异常值。")
    if len(outliers):
        show_df(outliers, 20)
    strategy = _outlier_strategy()
    if strategy:
        mask = iqr_outlier_mask(df, column)
        session.df = handle_outliers(df, column, mask, strategy)
        session.history.log("IQR异常值处理", f"字段={column}，方式={strategy}")
        print("异常值处理完成。")


def action_zscore_transform(session):
    df = require_data(session)
    column = choose_column(df, "请选择数值字段：", numeric=True)
    new_col = ask_text("请输入新列名", default=f"{column}_zscore")
    session.df = zscore_transform(df, column, new_col)
    session.history.log("Z-score标准化", f"字段={column}，新列={new_col}")
    print("标准化完成。")
    show_df(session.df)


def action_zscore_outliers(session):
    df = require_data(session)
    column = choose_column(df, "请选择数值字段：", numeric=True)
    threshold = ask_float("请输入Z-score阈值（绝对值超过该值视为异常）", default=3.0, min_value=0.0001)
    mask = zscore_outlier_mask(df, column, threshold)
    print(f"Z-score 检测到 {int(mask.sum())} 个异常值。")
    strategy = _outlier_strategy()
    if strategy:
        session.df = handle_outliers(df, column, mask, strategy)
        session.history.log("Z-score异常值处理",
                            f"字段={column}，阈值={threshold}，方式={strategy}")
        print("异常值处理完成。")


def cleaning_menu(session):
    run_menu(session, "数据内容清洗", [
        ("1", "缺失值统计", action_missing_stats),
        ("2", "缺失值删除", action_drop_missing),
        ("3", "缺失值填充", action_fill_missing),
        ("4", "IQR异常值检测与处理", action_iqr_outliers),
        ("5", "Z-score标准化", action_zscore_transform),
        ("6", "Z-score异常值检测与处理", action_zscore_outliers),
    ])


# ---------------------------------------------------------------- 4. statistics

STAT_LABELS = {
    "mean": "均值", "median": "中位数", "std": "标准差", "range": "极差",
    "quartiles": "四分位数", "counts": "频数", "frequencies": "频率",
    "mode": "众数", "unique_count": "唯一值个数",
}


def print_stats(stats):
    for key, value in stats.items():
        label = STAT_LABELS.get(key, key)
        if isinstance(value, dict):
            print(f"{label}:")
            for k, v in value.items():
                print(f"    {k}: {v}")
        else:
            print(f"{label}: {value}")


def action_descriptive(session):
    df = require_data(session)
    column = choose_column(df, "请选择字段：")
    print_stats(get_descriptive_stats(df, column))


def action_distribution(session):
    df = require_data(session)
    column = choose_column(df, "请选择数值字段：", numeric=True)
    bins = ask_int("请输入分箱数", default=10, min_value=2)
    key = choose_option("分箱方式", [("1", "等宽分箱"), ("2", "等频分箱")])
    method = DIST_METHODS[int(key) - 1]
    table = frequency_distribution(df, column, bins, method)
    print(table.to_string(index=False))


def action_correlation(session):
    df = require_data(session)
    columns = choose_columns(df, "请选择数值字段（至少两个，逗号分隔）：", numeric=True,
                             multi=True, min_count=2)
    key = choose_option("相关系数方法", [("1", "Pearson"), ("2", "Spearman")])
    method = CORR_METHODS[int(key) - 1]
    print(correlation_matrix(df, columns, method).to_string())


def stats_menu(session):
    run_menu(session, "统计分析", [
        ("1", "描述性统计", action_descriptive),
        ("2", "数值字段频数分布", action_distribution),
        ("3", "字段相关系数", action_correlation),
    ])


# ---------------------------------------------------------------- 5. split & export

def action_split_preview(session):
    df = require_data(session)
    column = choose_column(df, "请选择拆分字段：")
    groups = split_by_field(df, column)
    print(f"按“{column}”共拆分为 {len(groups)} 组：")
    for name, sub in groups.items():
        print(f"  {name}: {len(sub)} 行")


def action_split_excel_files(session):
    df = prepare_export_df(session)
    column = choose_column(df, "请选择拆分字段：")
    out_dir = ask_path("请输入输出目录", default="output")
    groups = split_by_field(df, column)
    paths = export_split_excel(groups, out_dir)
    print("已导出文件：")
    for p in paths:
        print(f"  {p}")
    session.history.log("拆分导出Excel文件", f"字段={column}，文件数={len(paths)}")


def action_split_workbook(session):
    df = prepare_export_df(session)
    column = choose_column(df, "请选择拆分字段：")
    path = ask_path("请输入输出文件路径", default="output/split_workbook.xlsx")
    groups = split_by_field(df, column)
    saved = export_split_workbook(groups, path)
    print(f"已导出工作簿：{saved}")
    session.history.log("拆分导出工作簿", f"字段={column}，工作表数={len(groups)}")


def action_export_excel(session):
    df = prepare_export_df(session)
    path = ask_path("请输入输出Excel文件路径", default="output/result.xlsx")
    sheet = ask_text("请输入工作表名称", default="Sheet1")
    saved = export_excel(df, path, sheet)
    print(f"已导出：{saved}")
    session.history.log("导出Excel", f"路径={saved}")


def action_export_csv(session):
    df = prepare_export_df(session)
    if ask_yes_no("是否按字段拆分后批量导出"):
        column = choose_column(df, "请选择拆分字段：")
        groups = split_by_field(df, column)
    else:
        groups = {"data": df}
    dkey = choose_option("CSV分隔符", [
        ("1", "逗号 ,"), ("2", "分号 ;"), ("3", "Tab 制表符"), ("4", "自定义"),
    ])
    if dkey == "1":
        delimiter = ","
    elif dkey == "2":
        delimiter = ";"
    elif dkey == "3":
        delimiter = "\t"
    else:
        delimiter = ask("请输入自定义分隔符：")
        if not delimiter:
            raise ValueError("分隔符不能为空。")
    encoding = ask_text("请输入编码", default="utf-8-sig")
    out_dir = ask_path("请输入输出目录", default="output_csv")
    paths = export_split_csv(groups, out_dir, delimiter, encoding)
    print("已导出CSV文件：")
    for p in paths:
        print(f"  {p}")
    session.history.log("批量导出CSV", f"文件数={len(paths)}，分隔符={delimiter!r}，编码={encoding}")


def export_menu(session):
    run_menu(session, "数据拆分与导出", [
        ("1", "按字段拆分预览", action_split_preview),
        ("2", "拆分导出为独立Excel文件", action_split_excel_files),
        ("3", "拆分导出为单个工作簿（多工作表）", action_split_workbook),
        ("4", "导出当前数据为Excel", action_export_excel),
        ("5", "批量导出CSV", action_export_csv),
    ])


# ---------------------------------------------------------------- 6. history

def action_list_history(session):
    records = session.history.list_records()
    if not records:
        print("暂无操作历史。")
        return
    for r in records:
        saved = "（已保存结果）" if r.get("result_file") else ""
        print(f"[{r['id']}] {r['time']}  {r['operation']}  {r.get('summary', '')} {saved}")


def action_view_history(session):
    rid = ask_int("请输入历史记录编号", min_value=1)
    record = session.history.get_record(rid)
    for key, value in record.items():
        print(f"{key}: {value}")


def action_save_result(session):
    df = require_data(session)
    summary = ask_text("请输入结果说明", default="当前数据结果")
    record = session.history.save_result(df, "保存结果", summary)
    print(f"结果已保存，历史编号：{record['id']}")


def action_load_result(session):
    rid = ask_int("请输入要加载的历史结果编号", min_value=1)
    session.df = session.history.load_result(rid)
    session.history.log("加载历史结果", f"记录编号={rid}")
    print("已加载历史结果为当前数据。")
    show_df(session.df)


def action_preview_result(session):
    rid = ask_int("请输入历史结果编号", min_value=1)
    df = session.history.load_result(rid)
    show_df(df)


def history_menu(session):
    run_menu(session, "操作历史", [
        ("1", "查看操作历史", action_list_history),
        ("2", "查看历史记录详情", action_view_history),
        ("3", "保存当前结果", action_save_result),
        ("4", "加载历史结果为当前数据", action_load_result),
        ("5", "预览历史结果", action_preview_result),
    ])


# ---------------------------------------------------------------- main loop

MAIN_ITEMS = [
    ("1", "数据导入", import_menu),
    ("2", "数据格式操作", format_menu),
    ("3", "数据内容清洗", cleaning_menu),
    ("4", "统计分析", stats_menu),
    ("5", "数据拆分与导出", export_menu),
    ("6", "操作历史", history_menu),
]


def main_loop(session):
    handlers = {k: func for k, _, func in MAIN_ITEMS}
    options = [(k, label) for k, label, _ in MAIN_ITEMS] + [("0", "退出程序")]
    target = None
    while True:
        try:
            if target is None:
                choice = choose_option("主菜单", options)
            else:
                choice, target = target, None
                if choice not in handlers and choice != "0":
                    print("无效的功能编号。")
                    continue
            if choice == "0":
                raise ExitProgram()
            run_action(session, handlers[choice])
        except NavigateTo as nav:
            target = nav.target
        except BackToMain:
            target = None
        except ExitProgram:
            print("感谢使用，再见！")
            return
        except KeyboardInterrupt:
            print("\n感谢使用，再见！")
            return


def run():
    print("=" * 50)
    print("  数据预处理与分析命令行工具")
    print("  提示：输入 m 返回主菜单，#N 直接跳转主菜单功能N，q 退出")
    print("=" * 50)
    session = Session()
    main_loop(session)
