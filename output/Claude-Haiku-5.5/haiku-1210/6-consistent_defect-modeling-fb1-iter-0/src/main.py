"""Command-line entry point of the data preprocessing and analysis tool.

Run with:  python src/main.py
"""

import datetime
import math
import os
import re
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from analysis import (  # noqa: E402
    correlation_matrix,
    detect_outliers_iqr,
    determine_data_type,
    frequency_distribution,
    get_descriptive_stats,
    get_field_metadata,
    iqr_bounds,
    numeric_columns,
)
from data_processor import (  # noqa: E402
    delete_missing_records,
    get_missing_record_summary,
    handle_missing_values_fill,
    handle_outliers,
    zscore_normalize,
)
from excel_io import (  # noqa: E402
    ExcelImportError,
    get_worksheet_info,
    list_worksheets,
    normalize_path,
    preview_data,
    read_worksheets,
    validate_excel_path,
)
from export import export_csv, export_split_excel  # noqa: E402
from formatting import (  # noqa: E402
    FormattingRule,
    format_numeric,
    parse_mapping_text,
    process_strings,
    replace_enumerated_values,
    standardize_dates,
)
from history import OperationHistory  # noqa: E402
from transform import column_to_row, row_to_column  # noqa: E402

TYPE_LABELS = {"numerical": "数值型", "text": "文本型", "date": "日期型"}
DELIMITER_OPTIONS = [("逗号 ( , )", ","), ("分号 ( ; )", ";"), ("制表符 (Tab)", "\t"),
                     ("空格", " "), ("竖线 ( | )", "|")]
MARKING_OPTIONS = [("不加标记", "none"), ("单引号 ( ' )", "single"), ("双引号 ( \" )", "double")]
NUMBER_FORMAT_OPTIONS = [("普通小数", "fixed"), ("百分比", "percent"), ("科学计数法", "scientific")]
STRING_MODE_OPTIONS = [("不处理", "none"), ("转大写", "upper"), ("转小写", "lower"),
                       ("首字母大写", "title"), ("去除首尾空格", "trim"),
                       ("去除所有空格", "remove_spaces"), ("过滤特殊字符", "filter_special")]
FILL_OPTIONS = [("均值", "mean"), ("中位数", "median"), ("众数", "mode"), ("自定义值", "custom")]
OUTLIER_OPTIONS = [("仅显示异常记录", "show"), ("标记异常值", "mark"), ("替换为边界值", "replace")]
CORR_OPTIONS = [("Pearson", "pearson"), ("Spearman", "spearman")]
BIN_OPTIONS = [("等宽分箱", "equal_width"), ("等频分箱", "equal_frequency")]
ROW_COL_OPTIONS = [("行转列（按关键字段聚合为一个单元格）", "row"),
                   ("列转行（逐行合并选定字段，逗号分隔）", "column")]

SWITCH_PATTERN = re.compile(r"^/([1-6])$")
ERRORS = (ValueError, TypeError, KeyError, IndexError, OSError, ExcelImportError)


class BackToMain(Exception):
    """User requested to return to the main menu (/m)."""


class QuitProgram(Exception):
    """User requested to quit (/q)."""


class SwitchTo(Exception):
    """User requested to jump to a top-level function (/1 ... /6)."""

    def __init__(self, index):
        super().__init__(index)
        self.index = index


# ---------------------------------------------------------------- input helpers

def ask(prompt):
    """Read a stripped input line, handling global navigation commands."""
    try:
        raw = input(prompt).strip()
    except EOFError:
        raise QuitProgram()
    lowered = raw.lower()
    if lowered == "/m":
        raise BackToMain()
    if lowered == "/q":
        raise QuitProgram()
    match = SWITCH_PATTERN.match(lowered)
    if match:
        raise SwitchTo(int(match.group(1)))
    return raw


def ask_int(prompt, default=None, minimum=None, maximum=None):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入错误：请输入不小于 {minimum} 的整数。")
            continue
        if maximum is not None and value > maximum:
            print(f"输入错误：请输入不大于 {maximum} 的整数。")
            continue
        return value


def ask_float(prompt, positive=False):
    while True:
        raw = ask(prompt)
        try:
            value = float(raw)
        except ValueError:
            print("输入错误：请输入数值。")
            continue
        if not math.isfinite(value):
            print("输入错误：请输入有限的数值。")
            continue
        if positive and value <= 0:
            print("输入错误：必须为正数。")
            continue
        return value


def ask_yes_no(prompt):
    while True:
        raw = ask(prompt).lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入错误：请输入 y 或 n。")


def choose(options, prompt="请选择编号: "):
    """Show numbered options (label, value) and return the chosen value."""
    for i, (label, _) in enumerate(options, 1):
        print(f"  {i}. {label}")
    idx = ask_int(prompt, minimum=1, maximum=len(options))
    return options[idx - 1][1]


def ask_column(df, prompt, columns=None):
    options = list(columns) if columns is not None else list(df.columns)
    if not options:
        print("没有可供选择的字段。")
        return None
    for i, name in enumerate(options, 1):
        print(f"  {i}. {name}")
    idx = ask_int(f"{prompt}: ", minimum=1, maximum=len(options))
    return options[idx - 1]


def ask_columns(df, prompt, columns=None):
    options = list(columns) if columns is not None else list(df.columns)
    if not options:
        print("没有可供选择的字段。")
        return None
    for i, name in enumerate(options, 1):
        print(f"  {i}. {name}")
    raw = ask(f"{prompt}: ")
    parts = [p.strip() for p in re.split(r"[,，]", raw) if p.strip()]
    if not parts:
        print("输入错误：请至少选择一个字段。")
        return None
    selected = []
    for part in parts:
        if not part.isdigit() or not 1 <= int(part) <= len(options):
            print(f"输入错误：字段编号 '{part}' 无效。")
            return None
        name = options[int(part) - 1]
        if name not in selected:
            selected.append(name)
    return selected


def _snapshot(df):
    return df.head(500).to_csv(index=False)


def _format_stats(stats):
    def fmt(v):
        return f"{v:.4f}" if isinstance(v, float) else str(v)

    lines = []
    for key, value in stats.items():
        if isinstance(value, dict):
            lines.append(f"{key}:")
            for sub_key, sub_value in value.items():
                lines.append(f"    {sub_key}: {fmt(sub_value)}")
        else:
            lines.append(f"{key}: {fmt(value)}")
    return "\n".join(lines)


# ---------------------------------------------------------------- session

class Session:
    """Holds the state of one interactive session."""

    def __init__(self):
        self.started_at = datetime.datetime.now()
        self.history = OperationHistory()
        self.excel_path = None
        self.sheets = {}          # worksheet name -> working DataFrame
        self.current = None       # name of the current working worksheet
        self.preview_rows = 10
        self.rule = FormattingRule()
        self.last_result = None   # most recent result DataFrame

    def require_data(self):
        if self.current is None or self.current not in self.sheets:
            print("提示：请先在【数据导入】中导入 Excel 数据。")
            return None
        return self.sheets[self.current]

    def base_name(self):
        if not self.excel_path:
            return "data"
        return os.path.splitext(os.path.basename(self.excel_path))[0] or "data"


def commit(session, operation, new_df, summary):
    """Replace the current working worksheet with new_df and log the operation."""
    session.sheets[session.current] = new_df
    session.last_result = new_df
    session.history.add(operation, f"{summary}\n{_snapshot(new_df)}")
    print("操作完成，当前工作表数据已更新。")
    print(new_df.head(session.preview_rows).to_string())


def run_menu(session, title, items):
    """Generic numbered menu; items is a list of (label, handler(session))."""
    while True:
        print(f"\n===== {title} =====")
        for i, (label, _) in enumerate(items, 1):
            print(f"  {i}. {label}")
        print("  0. 返回上一级")
        raw = ask("请选择功能编号: ")
        if raw == "0":
            return
        if not (raw.isdigit() and 1 <= int(raw) <= len(items)):
            print("输入错误：请输入菜单中列出的有效编号。")
            continue
        try:
            items[int(raw) - 1][1](session)
        except ERRORS as exc:
            print(f"操作失败：{exc}")


# ---------------------------------------------------------------- 2.1 data import

def import_file(session, batch):
    raw = ask("请输入 Excel 文件路径（.xlsx/.xls）: ")
    try:
        path = validate_excel_path(normalize_path(raw))
        names = list_worksheets(path)
    except ExcelImportError as exc:
        print(f"导入失败：{exc}")
        return
    if not names:
        print("导入失败：文件中没有工作表。")
        return
    print(f"共发现 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    if batch:
        selected = names
    else:
        idx = ask_int("请输入要导入的工作表编号: ", minimum=1, maximum=len(names))
        selected = [names[idx - 1]]
    try:
        data = read_worksheets(path, selected)
    except ExcelImportError as exc:
        print(f"导入失败：{exc}")
        return
    session.excel_path = path
    session.sheets = data
    session.current = selected[0]
    session.last_result = None
    print("导入完成：")
    for name in selected:
        info = get_worksheet_info(name, data[name], True)
        print(f"  工作表 [{info['name']}]：{info['rowCount']} 行 × {info['columnCount']} 列")
    session.history.add("数据导入", f"文件: {path}; 工作表: {', '.join(selected)}")


def show_metadata(session):
    df = session.require_data()
    if df is None:
        return
    rows = []
    for m in get_field_metadata(df):
        rows.append({
            "字段名": m["name"],
            "数据类型": TYPE_LABELS.get(m["dataType"], m["dataType"]),
            "是否分类字段": "是" if m["isCategorical"] else "否",
            "唯一值数": m["distinctValueCount"],
            "缺失比例": f"{m['missingProportion'] * 100:.2f}%",
        })
    table = pd.DataFrame(rows).to_string(index=False)
    print(f"工作表 [{session.current}]：{len(df)} 行 × {len(df.columns)} 列")
    print(table)
    session.history.add("元信息查看", table)


def do_preview(session):
    df = session.require_data()
    if df is None:
        return
    n = ask_int("请输入预览行数（默认 10）: ", default=10, minimum=1)
    session.preview_rows = n
    text = preview_data(df, n).to_string()
    print(text)
    session.history.add("数据预览", text)


def do_switch_sheet(session):
    if not session.sheets:
        print("提示：请先导入数据。")
        return
    names = list(session.sheets.keys())
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    idx = ask_int("请选择工作表编号: ", minimum=1, maximum=len(names))
    session.current = names[idx - 1]
    print(f"当前工作表已切换为 [{session.current}]")


def menu_import(session):
    run_menu(session, "数据导入", [
        ("导入 Excel 文件（选择单个工作表）", lambda s: import_file(s, False)),
        ("批量导入全部工作表", lambda s: import_file(s, True)),
        ("查看数据元信息", show_metadata),
        ("数据预览", do_preview),
        ("切换当前工作表", do_switch_sheet),
    ])


# ---------------------------------------------------------------- 2.2 format operations

def do_row_column(session):
    df = session.require_data()
    if df is None:
        return
    mode = choose(ROW_COL_OPTIONS, "请选择转换方式编号: ")
    connector = ask("请输入中间连接符（可留空）: ")
    prefix = ask("请输入前缀文本（可留空）: ")
    suffix = ask("请输入后缀文本（可留空）: ")
    if mode == "row":
        key = ask_column(df, "请选择聚合关键字段编号")
        if key is None:
            return
        value = ask_column(df, "请选择值字段编号")
        if value is None:
            return
        if key == value:
            print("输入错误：聚合关键字段与值字段不能相同。")
            return
        delimiter = choose(DELIMITER_OPTIONS, "请选择分隔符编号: ")
        result = row_to_column(df, key, value, delimiter, connector, prefix, suffix)
        operation = "行转列"
    else:
        print("注意：列转行模式固定使用逗号作为分隔符。")
        cols = ask_columns(df, "请选择要合并的字段编号（多个用逗号分隔）")
        if not cols:
            return
        marking = choose(MARKING_OPTIONS, "请选择文本标记方式编号: ")
        result = column_to_row(df, cols, connector, prefix, suffix, marking)
        operation = "列转行"
    session.last_result = result
    print("转换结果：")
    print(result.head(session.preview_rows).to_string())
    session.history.add(operation, _snapshot(result))
    if ask_yes_no("是否用转换结果替换当前工作表数据? (y/n): "):
        commit(session, operation, result, "转换结果替换工作表")


def do_mapping(session):
    df = session.require_data()
    if df is None:
        return
    col = ask_column(df, "请选择要替换的字段编号")
    if col is None:
        return
    print("请输入枚举值映射，格式为 原值=新值，多个映射以英文逗号分隔，例如：男=M,女=F")
    mapping = parse_mapping_text(ask("映射内容: "))
    new_df = replace_enumerated_values(df, col, mapping)
    commit(session, "枚举值替换", new_df, f"字段 {col} 映射: {mapping}")


def do_number_format(session):
    df = session.require_data()
    if df is None:
        return
    cols = numeric_columns(df)
    if not cols:
        print("当前工作表没有数值型字段。")
        return
    col = ask_column(df, "请选择数值字段编号", columns=cols)
    if col is None:
        return
    dp = ask_int("请输入小数位数（默认 2）: ", default=2, minimum=0, maximum=15)
    fmt = choose(NUMBER_FORMAT_OPTIONS, "请选择数值格式编号: ")
    new_df = format_numeric(df, col, dp, fmt)
    commit(session, "数值格式化", new_df, f"字段 {col}: {dp} 位小数, 格式 {fmt}")


def do_date_standard(session):
    df = session.require_data()
    if df is None:
        return
    cols = [c for c in df.columns if determine_data_type(df[c]) == "date"]
    if not cols:
        print("当前工作表没有可识别的日期型字段。")
        return
    print("日期格式仅支持 ISO 8601（YYYY-MM-DD）。")
    col = ask_column(df, "请选择日期字段编号", columns=cols)
    if col is None:
        return
    new_df = standardize_dates(df, col)
    commit(session, "日期标准化", new_df, f"字段 {col} 已转换为 ISO 8601")


def do_string_process(session):
    df = session.require_data()
    if df is None:
        return
    cols = [c for c in df.columns if determine_data_type(df[c]) == "text"]
    if not cols:
        print("当前工作表没有文本型字段。")
        return
    col = ask_column(df, "请选择文本字段编号", columns=cols)
    if col is None:
        return
    mode = choose(STRING_MODE_OPTIONS, "请选择字符串处理模式编号: ")
    new_df = process_strings(df, col, mode)
    commit(session, "字符串处理", new_df, f"字段 {col} 模式 {mode}")


def _rule_decimal(session):
    session.rule.decimal_places = ask_int(
        f"请输入小数位数（当前 {session.rule.decimal_places}）: ",
        default=session.rule.decimal_places, minimum=0, maximum=15)
    print("已更新小数位数。")


def _rule_number(session):
    session.rule.number_format = choose(NUMBER_FORMAT_OPTIONS, "请选择数值格式编号: ")
    print("已更新数值格式。")


def _rule_string(session):
    session.rule.string_processing_mode = choose(STRING_MODE_OPTIONS, "请选择字符串处理模式编号: ")
    print("已更新字符串处理模式。")


def _rule_date(session):
    session.rule.date_format = "ISO"
    print("日期格式固定为 ISO 8601（YYYY-MM-DD）。")


def _rule_add_mapping(session):
    df = session.require_data()
    if df is None:
        return
    col = ask_column(df, "请选择字段编号")
    if col is None:
        return
    mapping = parse_mapping_text(ask("映射内容（原值=新值，逗号分隔）: "))
    session.rule.mappings[str(col)] = mapping
    print(f"已为字段 {col} 添加映射规则。")


def _rule_clear_mapping(session):
    session.rule.mappings.clear()
    print("已清空枚举映射规则。")


def do_set_rule(session):
    rule = session.rule
    print(f"当前规则：小数位数={rule.decimal_places}，数值格式={rule.number_format}，"
          f"日期格式={rule.date_format}（ISO 8601），字符串处理={rule.string_processing_mode}，"
          f"映射字段={list(rule.mappings.keys())}")
    run_menu(session, "格式化规则设置", [
        ("设置小数位数", _rule_decimal),
        ("设置数值格式", _rule_number),
        ("设置字符串处理模式", _rule_string),
        ("日期格式（仅支持 ISO 8601）", _rule_date),
        ("添加枚举映射规则", _rule_add_mapping),
        ("清空枚举映射规则", _rule_clear_mapping),
    ])


def menu_format(session):
    run_menu(session, "数据格式操作", [
        ("行列转换", do_row_column),
        ("枚举值替换", do_mapping),
        ("数值格式化", do_number_format),
        ("日期标准化", do_date_standard),
        ("字符串处理", do_string_process),
        ("设置导出格式化规则", do_set_rule),
    ])


# ---------------------------------------------------------------- 2.3 cleaning

def do_missing_stats(session):
    df = session.require_data()
    if df is None:
        return
    s = get_missing_record_summary(df)
    text = (f"总记录数: {s['total_records']}\n"
            f"含缺失值的记录数: {s['records_with_missing']}\n"
            f"完整记录数: {s['complete_records']}\n"
            f"含缺失值记录占比: {s['missing_record_proportion'] * 100:.2f}%")
    print(text)
    session.history.add("缺失值统计", text)


def do_delete_missing(session):
    df = session.require_data()
    if df is None:
        return
    scope = choose([("任意字段含缺失值即删除", "all"), ("仅针对指定字段", "subset")],
                   "请选择删除范围编号: ")
    subset = None
    if scope == "subset":
        subset = ask_columns(df, "请选择字段编号（多个用逗号分隔）")
        if not subset:
            return
    new_df = delete_missing_records(df, subset)
    removed = len(df) - len(new_df)
    commit(session, "删除缺失值记录", new_df, f"删除 {removed} 条含缺失值的记录")


def do_fill_missing(session):
    df = session.require_data()
    if df is None:
        return
    cols = numeric_columns(df)
    if not cols:
        print("当前工作表没有数值型字段，无法填充。")
        return
    col = ask_column(df, "请选择数值字段编号", columns=cols)
    if col is None:
        return
    method = choose(FILL_OPTIONS, "请选择填充方式编号: ")
    if method == "custom":
        value = ask_float("请输入自定义填充数值: ")
        method = f"custom:{value}"
    before = int(df[col].isna().sum())
    new_df = handle_missing_values_fill(df, col, method)
    commit(session, "缺失值填充", new_df, f"字段 {col} 使用 {method} 填充 {before} 个缺失值")


def do_iqr_outliers(session):
    df = session.require_data()
    if df is None:
        return
    cols = numeric_columns(df)
    if not cols:
        print("当前工作表没有数值型字段。")
        return
    col = ask_column(df, "请选择数值字段编号", columns=cols)
    if col is None:
        return
    lower, upper = iqr_bounds(df[col])
    outliers = detect_outliers_iqr(df, col)
    print(f"IQR 边界：[{lower:.4f}, {upper:.4f}]")
    print(f"检测到异常记录 {len(outliers)} 条（共 {len(df)} 条）")
    if len(outliers):
        print(outliers.head(session.preview_rows).to_string())
    mode = choose(OUTLIER_OPTIONS, "请选择异常值处理方式编号: ")
    if mode == "show":
        session.history.add("异常值检测", f"字段 {col}: 异常记录 {len(outliers)} 条")
        return
    new_df = handle_outliers(df, col, mode)
    commit(session, "异常值处理", new_df, f"字段 {col} IQR 异常值处理({mode})，异常 {len(outliers)} 条")


def do_zscore(session):
    df = session.require_data()
    if df is None:
        return
    cols = numeric_columns(df)
    if not cols:
        print("当前工作表没有数值型字段。")
        return
    col = ask_column(df, "请选择数值字段编号", columns=cols)
    if col is None:
        return
    threshold = ask_float("请输入 Z-score 阈值（如 3）: ", positive=True)
    new_df = zscore_normalize(df, col, threshold)
    count = int(new_df[f"{col}_zscore_outlier"].sum())
    commit(session, "Z-score 标准化", new_df,
           f"字段 {col} Z-score 标准化，阈值 {threshold}，异常 {count} 条")


def menu_clean(session):
    run_menu(session, "数据内容清洗", [
        ("缺失值统计（按记录维度）", do_missing_stats),
        ("删除含缺失值的记录", do_delete_missing),
        ("缺失值填充（仅数值型字段）", do_fill_missing),
        ("IQR 异常值检测与处理", do_iqr_outliers),
        ("Z-score 标准化与异常标记", do_zscore),
    ])


# ---------------------------------------------------------------- 2.4 statistics

def do_descriptive(session):
    df = session.require_data()
    if df is None:
        return
    col = ask_column(df, "请选择字段编号")
    if col is None:
        return
    stats = get_descriptive_stats(df, col)
    text = _format_stats(stats)
    print(f"字段 [{col}] 描述性统计：")
    print(text)
    session.history.add("描述性统计", f"字段 {col}\n{text}")


def do_frequency(session):
    df = session.require_data()
    if df is None:
        return
    cols = numeric_columns(df)
    if not cols:
        print("当前工作表没有数值型字段。")
        return
    col = ask_column(df, "请选择数值字段编号", columns=cols)
    if col is None:
        return
    method = choose(BIN_OPTIONS, "请选择分箱方式编号: ")
    bins = ask_int("请输入分箱数量（默认 10）: ", default=10, minimum=1, maximum=100)
    result = frequency_distribution(df, col, method, bins)
    text = result.to_string(index=False)
    print(text)
    session.last_result = result
    session.history.add("频数分布", f"字段 {col} {method} {bins} 箱\n{result.to_csv(index=False)}")


def do_correlation(session):
    df = session.require_data()
    if df is None:
        return
    cols = numeric_columns(df)
    if len(cols) < 2:
        print("至少需要两个数值型字段才能计算相关系数。")
        return
    selected = ask_columns(df, "请选择至少两个数值字段编号（逗号分隔）", columns=cols)
    if not selected or len(selected) < 2:
        print("输入错误：请至少选择两个字段。")
        return
    method = choose(CORR_OPTIONS, "请选择相关系数方法编号: ")
    matrix = correlation_matrix(df, selected, method)
    text = matrix.round(4).to_string()
    print(text)
    session.last_result = matrix.reset_index()
    session.history.add("相关系数", f"方法 {method}\n{text}")


def menu_stats(session):
    run_menu(session, "统计分析", [
        ("描述性统计", do_descriptive),
        ("数据分布（频数分布）", do_frequency),
        ("相关系数计算", do_correlation),
    ])


# ---------------------------------------------------------------- 2.5 split & export

def do_split_export(session):
    df = session.require_data()
    if df is None:
        return
    col = ask_column(df, "请选择拆分字段编号")
    if col is None:
        return
    distinct = int(df[col].nunique(dropna=True))
    if distinct > 100 and not ask_yes_no(f"该字段有 {distinct} 个唯一值，将生成大量文件，是否继续? (y/n): "):
        return
    output_dir = ask("请输入输出目录（默认 output，可留空）: ") or "output"
    use_rule = ask_yes_no("导出时是否应用已配置的格式化规则? (y/n): ")
    results = export_split_excel(df, col, output_dir, session.base_name(),
                                 session.rule if use_rule else None)
    for r in results:
        note = "，工作表名称已调整为合法名称" if r["adjusted"] else ""
        print(f"已生成: {r['filePath']}（工作表: {r['sheetName']}{note}）")
    session.history.add("数据拆分导出", "\n".join(r["filePath"] for r in results))


def do_csv_export(session):
    df = session.require_data()
    if df is None:
        return
    scope = choose([("当前工作表", "current"), ("所有已导入工作表（批量）", "all")],
                   "请选择导出范围编号: ")
    if scope == "current":
        targets = {session.current: df}
    else:
        targets = dict(session.sheets)
    delimiter = choose(DELIMITER_OPTIONS, "请选择分隔符编号: ")
    encoding = ask("请输入文件编码（默认 utf-8-sig）: ") or "utf-8-sig"
    output_dir = ask("请输入输出目录（默认 output，可留空）: ") or "output"
    use_rule = ask_yes_no("导出时是否应用已配置的格式化规则? (y/n): ")
    results = export_csv(targets, output_dir, delimiter, encoding, session.base_name(),
                         session.rule if use_rule else None)
    for r in results:
        print(f"已导出: {r['filePath']}")
    session.history.add("CSV 批量导出", "\n".join(r["filePath"] for r in results))


def menu_export(session):
    run_menu(session, "数据拆分与导出", [
        ("按分类字段拆分并导出 Excel", do_split_export),
        ("批量导出 CSV", do_csv_export),
    ])


# ---------------------------------------------------------------- operation history

def do_history_list(session):
    records = session.history.records()
    if not records:
        print("暂无历史记录。")
        return
    for i, r in enumerate(records, 1):
        print(f"{i}. [{r['timestamp']}] {r['operationType']}")


def do_history_detail(session):
    if len(session.history) == 0:
        print("暂无历史记录。")
        return
    idx = ask_int("请输入历史记录编号: ", minimum=1, maximum=len(session.history))
    r = session.history.get(idx - 1)
    print(f"时间: {r['timestamp']}\n操作类型: {r['operationType']}\n结果:\n{r['resultData']}")


def do_history_save(session):
    path = ask("请输入保存路径（.json）: ")
    count = session.history.save(path)
    print(f"已保存 {count} 条历史记录到: {path}")


def do_history_load(session):
    path = normalize_path(ask("请输入历史记录文件路径（.json）: "))
    count = session.history.load(path)
    print(f"已加载 {count} 条历史记录。")


def do_save_last_result(session):
    if session.last_result is None:
        print("暂无可保存的结果。")
        return
    path = normalize_path(ask("请输入保存路径（.csv）: "))
    if not path:
        raise ValueError("保存路径不能为空。")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    session.last_result.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"最近一次结果已保存到: {path}")
    session.history.add("保存结果", f"文件: {path}")


def menu_history(session):
    run_menu(session, "操作历史", [
        ("查看历史记录列表", do_history_list),
        ("查看某条历史记录详情", do_history_detail),
        ("保存历史记录到 JSON 文件", do_history_save),
        ("加载历史记录文件", do_history_load),
        ("保存最近一次结果为 CSV", do_save_last_result),
    ])


# ---------------------------------------------------------------- main loop

def main():
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", None)
    session = Session()
    menu = [
        ("数据导入", menu_import),
        ("数据格式操作", menu_format),
        ("数据内容清洗", menu_clean),
        ("统计分析", menu_stats),
        ("数据拆分与导出", menu_export),
        ("操作历史", menu_history),
    ]
    print("欢迎使用命令行数据预处理与分析工具")
    print(f"会话开始时间：{session.started_at:%Y-%m-%d %H:%M:%S}")
    print("提示：任意输入处可输入 /m 返回主菜单，/1 ~ /6 直接切换功能，/q 退出程序。")

    pending = None
    while True:
        try:
            if pending is None:
                print("\n===== 主菜单 =====")
                for i, (label, _) in enumerate(menu, 1):
                    print(f"  {i}. {label}")
                print("  0. 退出程序")
                raw = ask("请选择功能编号: ")
                if raw == "0":
                    break
                if not (raw.isdigit() and 1 <= int(raw) <= len(menu)):
                    print("输入错误：请输入菜单中列出的有效编号。")
                    continue
                index = int(raw)
            else:
                index = pending
                pending = None
            menu[index - 1][1](session)
        except SwitchTo as exc:
            pending = exc.index
        except BackToMain:
            pending = None
        except QuitProgram:
            break
        except KeyboardInterrupt:
            break
        except ERRORS as exc:
            pending = None
            print(f"操作失败：{exc}")
    print("程序已退出。")


if __name__ == "__main__":
    main()
