"""Interactive command-line interface, menu management and session state."""

import os
import re
from datetime import datetime
from typing import Callable, Dict, Optional, Tuple

import pandas as pd

from utils import (
    NavigateTo,
    ValidationError,
    ask_choice,
    ask_float,
    ask_int,
    ask_text,
    ask_yes_no,
    print_dataframe,
    read_input,
)
from data_io import (
    field_metadata,
    list_worksheets,
    load_worksheets,
    preview_rows,
    validate_excel_path,
)
from data_processor import (
    FormattingRule,
    handle_missing_values_fill,
    missing_by_field,
    missing_by_record,
    process_strings,
    read_mapping_file,
    replace_enum_values,
    row_to_column,
    split_column_to_rows,
    format_numbers,
    standardize_dates,
)
from analysis import (
    apply_outlier_handling,
    correlation,
    detect_outliers_iqr,
    detect_outliers_zscore,
    frequency_distribution,
    get_descriptive_stats,
    iqr_bounds,
    is_numeric_column,
    zscore_normalize,
)
from exporter import export_split_csv, export_split_excel, split_by_field
from history import OperationHistory

OUTPUT_DIR = "output"

MAIN_MENU = {
    "1": "数据导入",
    "2": "数据格式操作",
    "3": "数据内容清洗",
    "4": "统计分析",
    "5": "数据拆分与导出",
    "6": "操作历史",
}


class Session:
    """Holds the currently imported workbook, its worksheets and configuration."""

    def __init__(self):
        self.workbook_path: Optional[str] = None
        self.sheets: Dict[str, pd.DataFrame] = {}
        self.current_sheet: Optional[str] = None
        self.rule = FormattingRule()
        self.history = OperationHistory(OUTPUT_DIR)

    @property
    def df(self) -> pd.DataFrame:
        if self.current_sheet is None or self.current_sheet not in self.sheets:
            raise ValidationError("尚未导入数据，请先在【数据导入】中导入Excel文件。")
        return self.sheets[self.current_sheet]

    def set_df(self, df: pd.DataFrame) -> None:
        self.sheets[self.current_sheet] = df

    def record(self, operation_type: str, result_path: Optional[str] = None) -> None:
        self.history.record(operation_type, result_path, self.workbook_path)


def guarded(func: Callable) -> Callable:
    """Convert validation/processing errors into Chinese messages without leaving the menu."""
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except (NavigateTo, EOFError):
            raise
        except ValidationError as exc:
            print(f"错误：{exc.messageCN}")
        except Exception as exc:
            print(f"操作失败：{exc}")
    wrapper.__name__ = func.__name__
    return wrapper


def ask_column(df: pd.DataFrame, prompt: str, numeric_only: bool = False,
               allow_all: bool = False) -> Optional[str]:
    columns = [str(c) for c in df.columns]
    print("可选字段：")
    for idx, name in enumerate(columns, 1):
        print(f"  {idx}. {name}")
    if allow_all:
        print("  输入 全部 表示处理所有字段")
    while True:
        raw = read_input(prompt)
        if allow_all and raw == "全部":
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(columns):
            name = columns[int(raw) - 1]
        elif raw in columns:
            name = raw
        else:
            print("输入错误：字段不存在，请输入正确的序号或字段名。")
            continue
        if numeric_only and not is_numeric_column(df[name]):
            print("输入错误：该字段不是数值类型，请重新选择。")
            continue
        return name


def choose_option(prompt: str, options: Dict[str, str], default: Optional[str] = None) -> str:
    for key, label in options.items():
        print(f"  {key}. {label}")
    return ask_choice(prompt, list(options.keys()), default)


def parse_sheet_selection(text: str, sheets) -> list:
    text = text.strip()
    if text.lower() in ("all", "全部"):
        return list(sheets)
    picks = []
    for token in re.split(r"[,，]", text):
        token = token.strip()
        if not token:
            continue
        if token.isdigit():
            idx = int(token)
            if not 1 <= idx <= len(sheets):
                raise ValidationError(f"工作表序号超出范围：{token}")
            name = sheets[idx - 1]
        elif token in sheets:
            name = token
        else:
            raise ValidationError(f"工作表不存在：{token}")
        if name not in picks:
            picks.append(name)
    if not picks:
        raise ValidationError("未选择任何工作表。")
    return picks


def store_result(session: Session, df: pd.DataFrame, label: str) -> None:
    """Store a transformation result as a new worksheet and make it current."""
    base = session.current_sheet or "结果"
    name = f"{base}_{label}"
    counter = 1
    while name in session.sheets:
        counter += 1
        name = f"{base}_{label}{counter}"
    session.sheets[name] = df
    session.current_sheet = name
    print(f"结果已保存为工作表：{name}（{df.shape[0]} 行 × {df.shape[1]} 列）")


def _output_dir(prefix: str) -> str:
    return os.path.join(OUTPUT_DIR, f"{prefix}_{datetime.now():%Y%m%d_%H%M%S}")


def _print_groups(parts: Dict[str, pd.DataFrame]) -> None:
    print(f"按字段拆分后共 {len(parts)} 组：")
    for idx, (key, part) in enumerate(parts.items(), 1):
        if idx > 20:
            print("  ...（仅显示前 20 组）")
            break
        print(f"  {key}：{len(part)} 行")


# ---------------------------------------------------------------- data import

@guarded
def op_load_workbook(session: Session) -> None:
    path = validate_excel_path(read_input("请输入Excel文件路径（.xlsx/.xls）："))
    sheets = list_worksheets(path)
    print(f"该文件共有 {len(sheets)} 个工作表：")
    for idx, name in enumerate(sheets, 1):
        print(f"  {idx}. {name}")
    print("输入示例：单个序号或名称（如 1）、多个序号（如 1,3）、all（批量导入全部）")
    chosen = parse_sheet_selection(read_input("请选择要导入的工作表："), sheets)
    loaded = load_worksheets(path, chosen)
    session.workbook_path = path
    session.sheets = loaded
    session.current_sheet = chosen[0]
    for name, df in loaded.items():
        print(f"  已导入 '{name}'：{df.shape[0]} 行 × {df.shape[1]} 列")
    print(f"当前工作表：{session.current_sheet}")
    session.record("数据导入")


@guarded
def op_metadata(session: Session) -> None:
    df = session.df
    print(f"工作表：{session.current_sheet}  行数：{df.shape[0]}  列数：{df.shape[1]}")
    print(field_metadata(df).to_string(index=False))


@guarded
def op_preview(session: Session) -> None:
    df = session.df
    n = ask_int("请输入预览行数（默认10，范围1-1000）：", default=10, min_value=1, max_value=1000)
    print_dataframe(preview_rows(df, n), max_rows=n)


@guarded
def op_switch_sheet(session: Session) -> None:
    if not session.sheets:
        raise ValidationError("尚未导入数据，请先导入Excel文件。")
    names = list(session.sheets)
    for idx, name in enumerate(names, 1):
        print(f"  {idx}. {name}")
    idx = ask_int("请输入要切换的工作表序号：", min_value=1, max_value=len(names))
    session.current_sheet = names[idx - 1]
    print(f"当前工作表：{session.current_sheet}")


# ---------------------------------------------------------------- format operations

@guarded
def op_mapping_replace(session: Session) -> None:
    df = session.df
    column = ask_column(df, "请选择要替换的字段（序号或名称）：")
    path = ask_text("请输入映射文件路径（csv/xlsx，第一列为原值，第二列为替换值）：")
    mapping = read_mapping_file(path.strip().strip('"').strip("'"))
    session.set_df(replace_enum_values(df, column, mapping))
    session.record("枚举值替换")
    print(f"已完成替换，映射条目数：{len(mapping)}")


@guarded
def op_number_format(session: Session) -> None:
    df = session.df
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    decimals = ask_int("请输入保留小数位数（0-10，默认2）：", default=2, min_value=0, max_value=10)
    key = choose_option("请选择格式类型：", {"1": "定点小数", "2": "百分比", "3": "科学计数法"}, default="1")
    mode = {"1": "fixed", "2": "percent", "3": "scientific"}[key]
    session.set_df(format_numbers(df, column, decimals, mode))
    session.rule.decimalPlaces = decimals
    session.rule.numberFormat = mode
    session.record("数值格式化")
    print("数值格式化完成，并已记录为导出格式化规则。")


@guarded
def op_date_format(session: Session) -> None:
    df = session.df
    column = ask_column(df, "请选择日期字段：")
    key = choose_option("请选择日期格式：", {"1": "ISO 8601（YYYY-MM-DD）", "2": "自定义格式（如 %Y/%m/%d）"}, default="1")
    if key == "1":
        fmt = "ISO"
        rule_fmt = "%Y-%m-%d"
    else:
        fmt = ask_text("请输入自定义日期格式（strftime 格式，如 %Y年%m月%d日）：")
        rule_fmt = fmt
    session.set_df(standardize_dates(df, column, fmt))
    session.rule.dateFormat = rule_fmt
    session.record("日期标准化")
    print("日期标准化完成（无法解析的值保持原样）。")


@guarded
def op_string_process(session: Session) -> None:
    df = session.df
    column = ask_column(df, "请选择字符串字段：")
    mode = choose_option("请选择字符串处理方式：", {
        "1": "转大写", "2": "转小写", "3": "首字母大写", "4": "去除首尾空格",
        "5": "去除所有空格", "6": "过滤特殊字符",
    })
    mode_name = {"1": "upper", "2": "lower", "3": "title", "4": "strip",
                 "5": "remove_spaces", "6": "filter_special"}[mode]
    session.set_df(process_strings(df, column, mode_name))
    session.rule.stringProcessingMode = mode_name
    session.record("字符串处理")
    print("字符串处理完成。")


@guarded
def op_row_to_column(session: Session) -> None:
    df = session.df
    key_column = ask_column(df, "请选择聚合关键字段（分组键）：")
    value_column = ask_column(df, "请选择需要转换的值字段：")
    prefix = ask_text("请输入列名前缀（可留空）：", default="", allow_empty=True)
    suffix = ask_text("请输入列名后缀（可留空）：", default="", allow_empty=True)
    connector = ask_text("请输入中间连接符（默认 _，可留空）：", default="_", allow_empty=True)
    result = row_to_column(df, key_column, value_column, prefix, suffix, connector)
    print("转换结果预览：")
    print_dataframe(result, max_rows=20)
    store_result(session, result, "行转列")
    session.record("行转列")


@guarded
def op_column_to_row(session: Session) -> None:
    df = session.df
    column = ask_column(df, "请选择需要按分隔符拆分为行的字段：")
    delim_key = choose_option("请选择分隔符：", {
        "1": "自动识别", "2": "逗号", "3": "分号", "4": "空格", "5": "制表符（Tab）",
    }, default="1")
    delimiter = {"1": "auto", "2": "comma", "3": "semicolon", "4": "space", "5": "tab"}[delim_key]
    mark_key = choose_option("请选择文本标记：", {
        "1": "单引号 '", "2": "双引号 \"", "3": "不加标记",
    }, default="3")
    text_mark = {"1": "single", "2": "double", "3": "none"}[mark_key]
    prefix = ask_text("请输入前缀文本（可留空）：", default="", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可留空）：", default="", allow_empty=True)
    connector = ask_text("请输入中间连接符（用于生成合并列，可留空）：", default="", allow_empty=True)
    result = split_column_to_rows(df, column, delimiter, text_mark, prefix, suffix, connector)
    print("转换结果预览：")
    print_dataframe(result, max_rows=20)
    store_result(session, result, "列转行")
    session.record("列转行")


# ---------------------------------------------------------------- data cleaning

@guarded
def op_missing_stats(session: Session) -> None:
    df = session.df
    print("按字段统计缺失值：")
    print(missing_by_field(df).to_string(index=False))
    records = missing_by_record(df)
    with_missing = records[records["缺失字段数"] > 0]
    print(f"\n记录总数：{len(records)}，含缺失值的记录数：{len(with_missing)}"
          f"（占比 {len(with_missing) / max(len(records), 1):.2%}）")
    if not with_missing.empty:
        print("含缺失值的记录（前20条）：")
        print(with_missing.head(20).to_string(index=False))


@guarded
def op_missing_fill(session: Session) -> None:
    df = session.df
    scope = ask_column(df, "请选择要处理的字段：", allow_all=True)
    columns = [scope] if scope else [c for c in df.columns if df[c].isna().any()]
    if not columns:
        print("没有需要处理的缺失值。")
        return
    key = choose_option("请选择处理方式：", {
        "1": "删除含缺失值的记录", "2": "均值填充（数值字段）",
        "3": "中位数填充（数值字段）", "4": "众数填充", "5": "自定义值填充",
    })
    if key == "5":
        method = "custom:" + ask_text("请输入自定义填充值：")
    else:
        method = {"1": "drop", "2": "mean", "3": "median", "4": "mode"}[key]
    result = df
    for col in columns:
        if not result[col].isna().any():
            continue
        try:
            result = handle_missing_values_fill(result, col, method)
        except ValueError as exc:
            print(f"字段 '{col}' 已跳过：{exc}")
    session.set_df(result)
    session.record("缺失值处理")
    print(f"处理完成，当前数据共 {result.shape[0]} 行。")


@guarded
def op_outlier_detect(session: Session) -> None:
    df = session.df
    method_key = choose_option("请选择检测方法：", {"1": "IQR（四分位距）", "2": "Z-score"}, default="1")
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    if method_key == "1":
        lower, upper = iqr_bounds(df, column)
        outliers = detect_outliers_iqr(df, column)
        print(f"IQR 下界：{lower:.4f}  上界：{upper:.4f}")
    else:
        threshold = ask_float("请输入Z-score阈值（大于0，默认3）：", default=3.0, min_value=0.0)
        if threshold <= 0:
            raise ValidationError("Z-score阈值必须大于0。")
        outliers = detect_outliers_zscore(df, column, threshold)
    total = len(df)
    print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / max(total, 1):.2%}）")
    print_dataframe(outliers, max_rows=20)


@guarded
def op_zscore_normalize(session: Session) -> None:
    df = session.df
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    normalized = zscore_normalize(df, column)
    result = df.copy()
    new_column = f"{column}_标准化"
    result[new_column] = normalized
    session.set_df(result)
    session.record("Z-score标准化")
    print(f"已新增标准化字段：{new_column}")


@guarded
def op_outlier_handle(session: Session) -> None:
    df = session.df
    method_key = choose_option("请选择检测方法：", {"1": "IQR（四分位距）", "2": "Z-score"}, default="1")
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    threshold = None
    if method_key == "2":
        threshold = ask_float("请输入Z-score阈值（大于0，默认3）：", default=3.0, min_value=0.0)
    handling_key = choose_option("请选择处理方式：", {
        "1": "标记异常值（新增标记列）", "2": "截断替换为边界值", "3": "替换为空值",
    }, default="1")
    handling = {"1": "mark", "2": "clip", "3": "nan"}[handling_key]
    method = "iqr" if method_key == "1" else "zscore"
    result = apply_outlier_handling(df, column, method, threshold, handling)
    session.set_df(result)
    session.record("异常值处理")
    print("异常值处理完成。")


# ---------------------------------------------------------------- statistical analysis

@guarded
def op_descriptive(session: Session) -> None:
    df = session.df
    column = ask_column(df, "请选择要统计的字段：")
    stats = get_descriptive_stats(df, column)
    print(f"\n字段 '{column}' 描述性统计：")
    if "mean" in stats:
        print(f"  均值：{stats['mean']:.4f}")
        print(f"  中位数：{stats['median']:.4f}")
        print(f"  标准差：{stats['std']:.4f}")
        print(f"  极差：{stats['range']:.4f}")
        print(f"  25%分位数（Q1）：{stats['quartiles']['25%']:.4f}")
        print(f"  75%分位数（Q3）：{stats['quartiles']['75%']:.4f}")
    else:
        keys = list(stats["counts"].keys())
        table = pd.DataFrame({
            "取值": keys,
            "频数": [stats["counts"][k] for k in keys],
            "频率": [stats["frequencies"][k] for k in keys],
        })
        print_dataframe(table, max_rows=100)
        print(f"  众数：{stats['mode']}    唯一值数量：{stats['unique_count']}")
    session.record("描述性统计")


@guarded
def op_frequency(session: Session) -> None:
    df = session.df
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    method_key = choose_option("请选择分箱方式：", {"1": "等宽分箱", "2": "等频分箱"}, default="1")
    bins = ask_int("请输入分箱数量（2-100，默认10）：", default=10, min_value=2, max_value=100)
    method = "equal_width" if method_key == "1" else "equal_frequency"
    table = frequency_distribution(df, column, method, bins)
    print(f"字段 '{column}' 频数分布表：")
    print_dataframe(table, max_rows=100)
    session.record("频数分布")


@guarded
def op_correlation(session: Session) -> None:
    df = session.df
    col_a = ask_column(df, "请选择第一个数值字段：", numeric_only=True)
    col_b = ask_column(df, "请选择第二个数值字段：", numeric_only=True)
    if col_a == col_b:
        raise ValidationError("两个字段不能相同。")
    method_key = choose_option("请选择相关系数方法：", {"1": "Pearson", "2": "Spearman"}, default="1")
    method = "pearson" if method_key == "1" else "spearman"
    result = correlation(df, col_a, col_b, method)
    print(f"{col_a} 与 {col_b} 的 {method.capitalize()} 相关系数：{result['coefficient']:.4f}")
    session.record("相关系数计算")


# ---------------------------------------------------------------- split & export

def _export_settings():
    delim_key = choose_option("请选择CSV分隔符：", {
        "1": "逗号(,)", "2": "分号(;)", "3": "制表符(Tab)", "4": "空格",
    }, default="1")
    enc_key = choose_option("请选择编码：", {
        "1": "utf-8-sig（推荐，Excel兼容）", "2": "utf-8", "3": "gbk",
    }, default="1")
    delimiter = {"1": "comma", "2": "semicolon", "3": "tab", "4": "space"}[delim_key]
    encoding = {"1": "utf-8-sig", "2": "utf-8", "3": "gbk"}[enc_key]
    return delimiter, encoding


@guarded
def op_split_excel(session: Session) -> None:
    df = session.df
    field = ask_column(df, "请选择拆分字段（分类字段）：")
    parts = split_by_field(df, field)
    _print_groups(parts)
    if len(parts) > 100 and not ask_yes_no(f"将生成 {len(parts)} 个Excel文件，是否继续？", default=False):
        print("已取消导出。")
        return
    rule = session.rule if ask_yes_no("导出时是否应用已配置的格式化规则？", default=True) else None
    out_dir = _output_dir("split_excel")
    paths = export_split_excel(parts, out_dir, rule)
    session.record("拆分导出Excel", os.path.abspath(out_dir))
    print(f"已导出 {len(paths)} 个Excel文件至：{os.path.abspath(out_dir)}")


@guarded
def op_split_csv(session: Session) -> None:
    df = session.df
    field = ask_column(df, "请选择拆分字段（分类字段）：")
    parts = split_by_field(df, field)
    _print_groups(parts)
    if len(parts) > 100 and not ask_yes_no(f"将生成 {len(parts)} 个CSV文件，是否继续？", default=False):
        print("已取消导出。")
        return
    delimiter, encoding = _export_settings()
    rule = session.rule if ask_yes_no("导出时是否应用已配置的格式化规则？", default=True) else None
    out_dir = _output_dir("split_csv")
    paths = export_split_csv(parts, out_dir, delimiter, encoding, rule)
    session.record("拆分批量导出CSV", os.path.abspath(out_dir))
    print(f"已导出 {len(paths)} 个CSV文件至：{os.path.abspath(out_dir)}")


@guarded
def op_export_current_csv(session: Session) -> None:
    df = session.df
    delimiter, encoding = _export_settings()
    rule = session.rule if ask_yes_no("导出时是否应用已配置的格式化规则？", default=True) else None
    out_dir = _output_dir("csv")
    paths = export_split_csv({str(session.current_sheet): df}, out_dir, delimiter, encoding, rule)
    session.record("导出CSV", os.path.abspath(paths[0]))
    print(f"已导出：{os.path.abspath(paths[0])}")


# ---------------------------------------------------------------- history

@guarded
def op_show_history(session: Session) -> None:
    entries = session.history.entries_frame()
    if entries.empty:
        print("暂无操作历史记录。")
        return
    print_dataframe(entries, max_rows=100)


@guarded
def op_save_result(session: Session) -> None:
    df = session.df
    name = ask_text("请输入结果名称（用于文件命名）：", default=str(session.current_sheet))
    path = session.history.save_result(df, name)
    print(f"结果已保存：{os.path.abspath(path)}")


@guarded
def op_load_result(session: Session) -> None:
    saved = session.history.list_saved_results()
    if saved:
        print("已保存的历史结果：")
        for idx, path in enumerate(saved, 1):
            print(f"  {idx}. {os.path.basename(path)}")
    raw = ask_text("请输入历史结果CSV文件路径（或输入列表中的序号）：")
    path = raw
    if raw.isdigit() and saved and 1 <= int(raw) <= len(saved):
        path = saved[int(raw) - 1]
    df = session.history.load_result(path)
    store_result(session, df, "历史结果")
    print_dataframe(df, max_rows=20)


# ---------------------------------------------------------------- menus

def run_submenu(title: str, options: Dict[str, Tuple[str, Callable]], session: Session) -> None:
    while True:
        print(f"\n----- {title} -----")
        for key, (label, _) in options.items():
            print(f"  {key}. {label}")
        print("  b. 返回主菜单")
        choice = read_input("请选择操作：").lower()
        if choice == "b":
            return
        if choice not in options:
            print("输入错误：请输入菜单中的编号或 b。")
            continue
        options[choice][1](session)


def menu_import(session: Session) -> None:
    run_submenu("数据导入", {
        "1": ("导入Excel文件（单个或批量工作表）", op_load_workbook),
        "2": ("查看数据元信息（字段名/类型/缺失率）", op_metadata),
        "3": ("数据预览", op_preview),
        "4": ("切换当前工作表", op_switch_sheet),
    }, session)


def menu_format(session: Session) -> None:
    run_submenu("数据格式操作", {
        "1": ("枚举值替换（映射表）", op_mapping_replace),
        "2": ("数值格式化", op_number_format),
        "3": ("日期标准化", op_date_format),
        "4": ("字符串处理", op_string_process),
        "5": ("行转列（聚合转换）", op_row_to_column),
        "6": ("列转行（按分隔符拆分）", op_column_to_row),
    }, session)


def menu_clean(session: Session) -> None:
    run_submenu("数据内容清洗", {
        "1": ("缺失值统计（字段/记录维度）", op_missing_stats),
        "2": ("缺失值处理（删除/填充）", op_missing_fill),
        "3": ("异常值检测（IQR / Z-score）", op_outlier_detect),
        "4": ("Z-score标准化（新增列）", op_zscore_normalize),
        "5": ("异常值处理（标记/截断/替换为空）", op_outlier_handle),
    }, session)


def menu_stats(session: Session) -> None:
    run_submenu("统计分析", {
        "1": ("描述性统计", op_descriptive),
        "2": ("频数分布（等宽/等频分箱）", op_frequency),
        "3": ("相关系数（Pearson/Spearman）", op_correlation),
    }, session)


def menu_export(session: Session) -> None:
    run_submenu("数据拆分与导出", {
        "1": ("按字段拆分并导出为独立Excel文件", op_split_excel),
        "2": ("按字段拆分并批量导出CSV", op_split_csv),
        "3": ("导出当前工作表为CSV", op_export_current_csv),
    }, session)


def menu_history(session: Session) -> None:
    run_submenu("操作历史", {
        "1": ("查看操作历史记录", op_show_history),
        "2": ("保存当前结果", op_save_result),
        "3": ("加载历史结果", op_load_result),
    }, session)


def print_main_menu(session: Session) -> None:
    print("\n========== 命令行数据预处理与分析工具 ==========")
    print(f"当前文件：{session.workbook_path or '未导入'}")
    print(f"当前工作表：{session.current_sheet or '未选择'}")
    for key, label in MAIN_MENU.items():
        print(f"  {key}. {label}")
    print("  0. 退出程序")
    print("提示：子菜单中输入 b 返回主菜单；输入 @1~@6 直接切换功能，@m 返回主菜单，@0 退出。")


def run() -> None:
    session = Session()
    actions = {
        "1": menu_import,
        "2": menu_format,
        "3": menu_clean,
        "4": menu_stats,
        "5": menu_export,
        "6": menu_history,
    }
    pending: Optional[str] = None
    print_main_menu(session)
    try:
        while True:
            try:
                if pending is not None:
                    choice, pending = pending, None
                else:
                    choice = read_input("请选择功能编号：")
                if choice == "0":
                    print("感谢使用，再见！")
                    break
                if choice == "m":
                    print_main_menu(session)
                    continue
                if choice not in actions:
                    print("输入错误：请输入主菜单中的功能编号（0-6）。")
                    continue
                actions[choice](session)
                print_main_menu(session)
            except NavigateTo as nav:
                pending = nav.target
    except (EOFError, KeyboardInterrupt):
        print("\n输入结束，程序已退出。")
