"""Interactive command-line interface and menu system."""
import functools
import os

import pandas as pd

import analysis
import data_io
import data_processor as dp
import exporter
from history import OperationHistory
from utils import (
    BackToMain,
    SwitchTo,
    ask_column,
    ask_columns,
    ask_float,
    ask_int,
    ask_text,
    ask_yes_no,
    print_dataframe,
)
from utils import read_raw  # noqa: F401  (re-exported for clarity)

DEFAULT_PREVIEW_ROWS = 10
CATEGORY_NAMES = ["数据导入", "数据格式操作", "数据内容清洗", "统计分析",
                  "数据拆分与导出", "操作历史"]
ERROR_TYPES = (ValueError, KeyError, FileNotFoundError, ImportError, OSError,
               TypeError, ZeroDivisionError)


class AppState:
    """Session state: loaded worksheets, current sheet, format rules and history."""

    def __init__(self):
        self.file_path = None
        self.sheets = {}
        self.current_sheet = None
        self.preview_rows = DEFAULT_PREVIEW_ROWS
        self.rules = []
        self.history = OperationHistory()

    def has_data(self):
        return self.current_sheet is not None and self.current_sheet in self.sheets

    def require_data(self):
        if not self.has_data():
            print("提示：请先在【数据导入】中导入数据。")
            return False
        return True

    @property
    def df(self):
        return self.sheets[self.current_sheet]

    def set_source(self, path, sheets, current):
        self.file_path = path
        self.sheets = dict(sheets)
        self.current_sheet = current
        self.rules = []

    def add_sheet(self, name, df):
        self.sheets[name] = df
        self.current_sheet = name

    def update_df(self, new_df, operation):
        self.sheets[self.current_sheet] = new_df
        self.history.add(operation, new_df)

    def add_rule(self, rule):
        self.rules.append(rule)


def guarded(func):
    """Catch expected errors and print them as Chinese messages."""
    @functools.wraps(func)
    def wrapper(state):
        try:
            return func(state)
        except ERROR_TYPES as exc:
            print(f"操作失败：{exc}")
    return wrapper


def choose_option(title, options):
    """Show numbered options and return the 0-based index of the choice."""
    print(title)
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    return ask_int("请选择编号: ", 1, len(options)) - 1


def choose_delimiter(allow_auto=True):
    keys = (["auto"] if allow_auto else []) + list(DELIMITER_ORDER_KEYS)
    labels = (["自动识别"] if allow_auto else []) + [dp.DELIMITER_LABELS[k] for k in DELIMITER_ORDER_KEYS]
    idx = choose_option("请选择分隔符:", labels)
    key = keys[idx]
    return None if key == "auto" else key


DELIMITER_ORDER_KEYS = ["comma", "semicolon", "space", "tab"]


def choose_quote_mode():
    keys = list(dp.QUOTE_MODES)
    idx = choose_option("请选择文本标记方式:", [dp.QUOTE_LABELS[k] for k in keys])
    return keys[idx]


def show_df(df, limit=20):
    print_dataframe(df, limit)


def print_main_menu():
    print("\n============ 数据预处理与分析工具 ===========")
    for i, name in enumerate(CATEGORY_NAMES, 1):
        print(f"  {i}. {name}")
    print("  0. 退出程序")
    print("提示：输入 /m 返回主菜单；输入 /编号 直接切换功能（例如 /3）。")


def run_submenu(title, items, state):
    """Generic submenu loop. items: list of (label, handler)."""
    while True:
        print(f"\n---------- {title} ----------")
        for i, (label, _) in enumerate(items, 1):
            print(f"  {i}. {label}")
        print("  0. 返回主菜单")
        choice = ask_int("请选择操作编号: ", 0, len(items))
        if choice == 0:
            return
        items[choice - 1][1](state)


# ---------------------------------------------------------------- data import

@guarded
def import_single(state):
    path = data_io.validate_excel_path(ask_text("请输入 Excel 文件路径（.xlsx/.xls）: "))
    names = data_io.list_worksheets(path)
    idx = choose_option(f"文件共包含 {len(names)} 个工作表:", names)
    df = data_io.load_worksheet(path, names[idx])
    state.set_source(path, {names[idx]: df}, names[idx])
    state.history.add("导入单个工作表", df)
    print(f"已导入工作表“{names[idx]}”：{df.shape[0]} 行 × {df.shape[1]} 列")


@guarded
def import_batch(state):
    path = data_io.validate_excel_path(ask_text("请输入 Excel 文件路径（.xlsx/.xls）: "))
    names = data_io.list_worksheets(path)
    sheets = data_io.load_worksheets(path, names)
    state.set_source(path, sheets, names[0])
    state.history.add("批量导入工作表", sheets[names[0]])
    print(f"已批量导入 {len(names)} 个工作表，当前工作表为“{names[0]}”：")
    for name, df in sheets.items():
        print(f"  - {name}: {df.shape[0]} 行 × {df.shape[1]} 列")


@guarded
def switch_sheet(state):
    if not state.has_data() and not state.sheets:
        print("提示：请先导入数据。")
        return
    names = list(state.sheets.keys())
    idx = choose_option("请选择当前工作表:", names)
    state.current_sheet = names[idx]
    print(f"当前工作表已切换为“{names[idx]}”。")


@guarded
def show_metadata(state):
    if not state.require_data():
        return
    df = state.df
    print(f"工作表：{state.current_sheet}  行数：{len(df)}  字段数：{df.shape[1]}")
    print(data_io.build_metadata(df).to_string(index=False))
    total_missing = float(df.isna().mean().mean()) if len(df) and df.shape[1] else 0.0
    print(f"整体缺失率：{total_missing * 100:.2f}%")


@guarded
def preview_data(state):
    if not state.require_data():
        return
    n = ask_int(f"请输入预览行数 (1-1000，回车使用默认 {state.preview_rows}): ",
                1, 1000, default=state.preview_rows)
    state.preview_rows = n
    show_df(state.df, n)


def import_menu(state):
    run_submenu("数据导入", [
        ("单工作表导入", import_single),
        ("批量导入全部工作表", import_batch),
        ("切换当前工作表", switch_sheet),
        ("查看数据元数据", show_metadata),
        ("数据预览", preview_data),
    ], state)


# ---------------------------------------------------------- format operations

@guarded
def row_column_transform(state):
    if not state.require_data():
        return
    df = state.df
    idx = choose_option("请选择行列转换模式:", [
        "行转列（按聚合键分组展开为多列）",
        "列转行（按分隔符拆分为多行）",
        "逐行合并（多列按分隔符合并为一列）",
    ])
    if idx == 0:
        key = ask_column(df, "请选择聚合键字段: ")
        values = ask_columns(df, "请选择值字段（多个用逗号分隔）: ")
        connector = ask_text("请输入中间连接符（回车默认 _）: ", allow_empty=True, default="_")
        prefix = ask_text("请输入前缀文本（可留空）: ", allow_empty=True)
        suffix = ask_text("请输入后缀文本（可留空）: ", allow_empty=True)
        result = dp.row_to_column(df, key, values, connector, prefix, suffix)
        state.update_df(result, "行转列")
    elif idx == 1:
        column = ask_column(df, "请选择需要拆分的字段: ")
        delimiter = choose_delimiter(allow_auto=True)
        quote = choose_quote_mode()
        prefix = ask_text("请输入前缀文本（可留空）: ", allow_empty=True)
        suffix = ask_text("请输入后缀文本（可留空）: ", allow_empty=True)
        result = dp.column_to_row(df, column, delimiter, prefix, suffix, quote)
        state.update_df(result, "列转行")
    else:
        columns = ask_columns(df, "请选择需要合并的字段（多个用逗号分隔）: ", min_count=2)
        delimiter = choose_delimiter(allow_auto=False)
        connector = ask_text("请输入中间连接符（可留空）: ", allow_empty=True)
        prefix = ask_text("请输入前缀文本（可留空）: ", allow_empty=True)
        suffix = ask_text("请输入后缀文本（可留空）: ", allow_empty=True)
        quote = choose_quote_mode()
        result = dp.join_columns_row_by_row(df, columns, delimiter, connector,
                                            prefix, suffix, quote)
        state.update_df(result, "逐行合并")
    print("行列转换完成，结果如下：")
    show_df(state.df)


@guarded
def enum_mapping(state):
    if not state.require_data():
        return
    df = state.df
    column = ask_column(df, "请选择需要替换的枚举字段: ")
    idx = choose_option("映射来源:", ["从映射文件读取（csv/xlsx，首列原值、次列新值）",
                                      "手动输入（格式：旧值=新值;旧值=新值）"])
    if idx == 0:
        mapping = dp.load_mapping_table(ask_text("请输入映射文件路径: "))
    else:
        mapping = dp.parse_mapping_text(ask_text("请输入映射关系: "))
    result = dp.replace_enum_values(df, column, mapping)
    state.add_rule({"type": "enumMapping", "field": column, "mapping": mapping})
    state.update_df(result, "枚举值替换")
    print(f"已完成枚举替换，共 {len(mapping)} 条映射。")


@guarded
def number_format(state):
    if not state.require_data():
        return
    column = ask_column(state.df, "请选择需要格式化的数值字段: ")
    places = ask_int("请输入小数位数 (0-10，回车默认 2): ", 0, 10, default=2)
    idx = choose_option("请选择数值格式样式:", ["普通小数", "百分比", "科学计数法"])
    style = dp.NUMERIC_STYLES[idx]
    rule = {"type": "numberFormat", "field": column, "decimal_places": places, "style": style}
    result = dp.format_numbers(state.df, column, places, style)
    state.add_rule(rule)
    state.update_df(result, "数值格式化")
    show_df(result)


@guarded
def date_format(state):
    if not state.require_data():
        return
    column = ask_column(state.df, "请选择日期字段: ")
    idx = choose_option("请选择日期格式:", [
        "ISO 8601 日期（YYYY-MM-DD）",
        "ISO 8601 日期时间（YYYY-MM-DDTHH:MM:SS）",
        "自定义格式（如 %Y/%m/%d）",
    ])
    if idx == 0:
        pattern = dp.ISO_DATE_PATTERN
    elif idx == 1:
        pattern = dp.ISO_DATETIME_PATTERN
    else:
        pattern = ask_text("请输入自定义 strftime 格式: ")
    rule = {"type": "dateFormat", "field": column, "pattern": pattern}
    result = dp.format_dates(state.df, column, pattern)
    state.add_rule(rule)
    state.update_df(result, "日期标准化")
    show_df(result)


@guarded
def string_processing(state):
    if not state.require_data():
        return
    column = ask_column(state.df, "请选择字符串字段: ")
    idx = choose_option("请选择大小写转换方式:", ["不转换", "全部大写", "全部小写", "首字母大写"])
    case = dp.CASE_MODES[idx] if idx < 3 else "title"
    remove_spaces = ask_yes_no("是否去除空格? (y/n): ", default=False)
    filter_special = ask_yes_no("是否过滤特殊字符? (y/n): ", default=False)
    rule = {"type": "stringProcessing", "field": column, "case": case,
            "remove_spaces": remove_spaces, "filter_special": filter_special}
    result = dp.process_strings(state.df, column, case, remove_spaces, filter_special)
    state.add_rule(rule)
    state.update_df(result, "字符串处理")
    show_df(result)


@guarded
def show_rules(state):
    if not state.rules:
        print("当前没有已配置的格式规则。")
        return
    for i, rule in enumerate(state.rules, 1):
        print(f"  {i}. {dp.describe_rule(rule)}")


def format_menu(state):
    run_submenu("数据格式操作", [
        ("行列转换（行转列/列转行/逐行合并）", row_column_transform),
        ("枚举值替换", enum_mapping),
        ("数值格式化", number_format),
        ("日期标准化", date_format),
        ("字符串处理", string_processing),
        ("查看已配置的格式规则", show_rules),
    ], state)


# ---------------------------------------------------------- data cleaning

@guarded
def missing_statistics(state):
    if not state.require_data():
        return
    by_field, by_record = dp.compute_missing_statistics(state.df)
    table = pd.DataFrame({"字段": list(by_field.keys()),
                          "缺失率(%)": [round(v * 100, 2) for v in by_field.values()]})
    print("按字段统计：")
    print(table.to_string(index=False))
    missing_records = sum(1 for v in by_record.values() if v > 0)
    print(f"存在缺失值的记录数：{missing_records} / {len(by_record)}")
    if missing_records:
        ranked = sorted(by_record.items(), key=lambda kv: kv[1], reverse=True)[:10]
        print("缺失率最高的记录（前 10 条，行号从 0 开始）：")
        for pos, ratio in ranked:
            if ratio > 0:
                print(f"  行 {pos}: {ratio * 100:.2f}%")


@guarded
def missing_handling(state):
    if not state.require_data():
        return
    df = state.df
    idx = choose_option("请选择缺失值处理方式:", ["删除含缺失值的记录", "填充缺失值"])
    if idx == 0:
        scoped = ask_yes_no("是否仅针对指定字段判断缺失? (y/n): ", default=False)
        columns = ask_columns(df, "请输入字段（逗号分隔）: ") if scoped else None
        result = dp.delete_missing_rows(df, columns)
        print(f"已删除 {len(df) - len(result)} 条记录。")
        state.update_df(result, "删除缺失值")
    else:
        column = ask_column(df, "请选择需要填充的字段: ")
        options = ["平均值(mean)", "中位数(median)", "众数(mode)", "前向填充(ffill)",
                   "后向填充(bfill)", "零值(zero)", "自定义常量"]
        keys = ["mean", "median", "mode", "ffill", "bfill", "zero", None]
        k = keys[choose_option("请选择填充方式:", options)]
        method = k if k is not None else ask_text("请输入填充常量: ")
        result = dp.handle_missing_values_fill(df, column, method)
        state.update_df(result, "缺失值填充")
        print(f"字段 {column} 缺失值已填充，剩余缺失 {int(result[column].isna().sum())} 个。")


@guarded
def iqr_detection(state):
    if not state.require_data():
        return
    column = ask_column(state.df, "请选择数值字段: ")
    lower, upper = analysis.iqr_bounds(state.df, column)
    outliers = analysis.detect_outliers_iqr(state.df, column)
    print(f"IQR 下界：{lower:.4f}  上界：{upper:.4f}")
    print(f"异常值数量：{len(outliers)}")
    show_df(outliers)


@guarded
def zscore_normalization(state):
    if not state.require_data():
        return
    column = ask_column(state.df, "请选择数值字段: ")
    threshold = ask_float("请输入 Z-score 阈值（回车默认 3.0）: ", default=3.0)
    result = analysis.zscore_normalize(state.df, column, threshold)
    flag = f"{column}_zscore_outlier"
    print(f"|z| > {threshold} 的异常值数量：{int(result[flag].sum())}")
    state.update_df(result, "Z-score标准化")
    show_df(result)


@guarded
def outlier_handling(state):
    if not state.require_data():
        return
    column = ask_column(state.df, "请选择数值字段: ")
    idx = choose_option("请选择异常值处理方式:", ["标记异常值（新增标记列）", "替换异常值"])
    if idx == 0:
        result = analysis.handle_outliers(state.df, column, "mark")
    else:
        replacement = ask_float("请输入替换值（回车使用正常值中位数）: ", allow_empty=True)
        result = analysis.handle_outliers(state.df, column, "replace", replacement)
    state.update_df(result, "异常值处理")
    show_df(result)


def cleaning_menu(state):
    run_submenu("数据内容清洗", [
        ("缺失值统计", missing_statistics),
        ("缺失值处理（删除/填充）", missing_handling),
        ("IQR 异常值检测", iqr_detection),
        ("Z-score 标准化", zscore_normalization),
        ("异常值处理（标记/替换）", outlier_handling),
    ], state)


# ---------------------------------------------------------- statistics

@guarded
def descriptive_statistics(state):
    if not state.require_data():
        return
    column = ask_column(state.df, "请选择需要统计的字段: ")
    stats = analysis.get_descriptive_stats(state.df, column)
    print(f"字段“{column}”的描述性统计：")
    if "counts" in stats:
        print(f"  唯一值数量：{stats['unique_count']}")
        print(f"  众数：{', '.join(stats['mode'])}")
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率(%)": [round(stats["frequencies"][k] * 100, 2) for k in stats["counts"]],
        })
        print(table.to_string(index=False))
    else:
        print(f"  均值：{stats['mean']:.4f}")
        print(f"  中位数：{stats['median']:.4f}")
        print(f"  标准差（样本）：{stats['std']:.4f}")
        print(f"  极差：{stats['range']:.4f}")
        print(f"  下四分位数(25%)：{stats['quartiles']['25%']:.4f}")
        print(f"  上四分位数(75%)：{stats['quartiles']['75%']:.4f}")


@guarded
def frequency_distribution(state):
    if not state.require_data():
        return
    column = ask_column(state.df, "请选择数值字段: ")
    idx = choose_option("请选择分箱方式:", ["等宽分箱", "等频分箱"])
    method = analysis.BINNING_METHODS[idx]
    bins = ask_int("请输入分箱数 (2-100，回车默认 10): ", 2, 100, default=10)
    table = analysis.frequency_distribution(state.df, column, method, bins)
    table["rate"] = (table["rate"] * 100).round(2)
    table = table.rename(columns={"rate": "rate(%)"})
    print(table.to_string(index=False))


@guarded
def correlation_analysis(state):
    if not state.require_data():
        return
    columns = ask_columns(state.df, "请选择至少两个数值字段（逗号分隔）: ", min_count=2)
    idx = choose_option("请选择相关系数方法:", ["Pearson", "Spearman"])
    method = analysis.CORRELATION_METHODS[idx]
    matrix = analysis.correlation_matrix(state.df, columns, method)
    print(matrix.round(4).to_string())


def statistics_menu(state):
    run_submenu("统计分析", [
        ("描述性统计", descriptive_statistics),
        ("频数分布（等宽/等频分箱）", frequency_distribution),
        ("相关系数分析", correlation_analysis),
    ], state)


# ---------------------------------------------------------- split & export

def _default_output(state, name):
    base = os.path.dirname(state.file_path) if state.file_path else os.getcwd()
    return os.path.join(base, name)


def _ask_apply_rules(state):
    if not state.rules:
        return None
    if ask_yes_no("是否应用已配置的格式规则? (y/n，默认 y): ", default=True):
        return list(state.rules)
    return None


@guarded
def split_export_excel(state):
    if not state.require_data():
        return
    field = ask_column(state.df, "请选择拆分字段（分类字段）: ")
    groups = exporter.split_by_field(state.df, field)
    print(f"按“{field}”共拆分为 {len(groups)} 个工作表。")
    rules = _ask_apply_rules(state)
    default = _default_output(state, f"拆分结果_{field}.xlsx")
    path = ask_text(f"请输入输出 Excel 路径（回车默认 {default}）: ", allow_empty=True, default=default)
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    mapping = exporter.export_split_excel(groups, path, rules)
    print(f"已导出到：{path}")
    for original, sheet in mapping.items():
        print(f"  {original} -> 工作表“{sheet}”")


@guarded
def batch_export_csv(state):
    if not state.require_data():
        return
    idx = choose_option("请选择 CSV 导出方式:", ["按字段拆分后批量导出多个 CSV", "导出当前数据为单个 CSV"])
    sep_idx = choose_option("请选择 CSV 分隔符:", ["逗号(,)", "分号(;)", "制表符(Tab)"])
    sep = [",", ";", "\t"][sep_idx]
    enc_idx = choose_option("请选择文件编码:", ["UTF-8（带BOM，便于Excel打开）", "GBK"])
    encoding = ["utf-8-sig", "gbk"][enc_idx]
    rules = _ask_apply_rules(state)
    if idx == 0:
        field = ask_column(state.df, "请选择拆分字段: ")
        groups = exporter.split_by_field(state.df, field)
        default = _default_output(state, "csv_output")
        out_dir = ask_text(f"请输入输出目录（回车默认 {default}）: ", allow_empty=True, default=default)
        paths = exporter.export_split_csv(groups, out_dir, sep, encoding, rules)
        print(f"已导出 {len(paths)} 个 CSV 文件到：{out_dir}")
    else:
        default = _default_output(state, f"{state.current_sheet}.csv")
        path = ask_text(f"请输入输出 CSV 路径（回车默认 {default}）: ", allow_empty=True, default=default)
        df = state.df
        if rules:
            from data_processor import apply_formatting_rules
            df = apply_formatting_rules(df, rules)
        out = exporter.export_dataframe(df, path, "csv", sep, encoding)
        print(f"已导出到：{out}")


@guarded
def export_current(state):
    if not state.require_data():
        return
    idx = choose_option("请选择导出格式:", ["Excel (.xlsx)", "CSV (.csv)"])
    fmt = ["xlsx", "csv"][idx]
    rules = _ask_apply_rules(state)
    df = state.df
    if rules:
        from data_processor import apply_formatting_rules
        df = apply_formatting_rules(df, rules)
    default = _default_output(state, f"{state.current_sheet}.{fmt}")
    path = ask_text(f"请输入输出路径（回车默认 {default}）: ", allow_empty=True, default=default)
    out = exporter.export_dataframe(df, path, fmt)
    print(f"已导出到：{out}")


def export_menu(state):
    run_submenu("数据拆分与导出", [
        ("按字段拆分并导出 Excel（多工作表）", split_export_excel),
        ("批量导出 CSV", batch_export_csv),
        ("导出当前数据", export_current),
    ], state)


# ---------------------------------------------------------- history

@guarded
def show_history(state):
    state.history.show()


@guarded
def save_history_result(state):
    if not state.history.records:
        print("暂无操作历史。")
        return
    state.history.show()
    index = ask_int(f"请输入要保存的记录序号 (1-{len(state.history.records)}): ",
                    1, len(state.history.records))
    default = _default_output(state, f"history_result_{index}.csv")
    path = ask_text(f"请输入保存路径（回车默认 {default}）: ", allow_empty=True, default=default)
    saved = state.history.save_result(index, path)
    print(f"结果已保存到：{saved}")


@guarded
def load_history_result(state):
    path = ask_text("请输入要加载的结果 CSV 路径: ")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    try:
        df = pd.read_csv(path, encoding="utf-8-sig")
    except UnicodeDecodeError:
        df = pd.read_csv(path, encoding="gbk")
    name = f"加载结果_{os.path.basename(path)}"
    state.add_sheet(name, df)
    state.history.add("加载历史结果", df)
    print(f"已加载结果，并设为当前数据（{df.shape[0]} 行 × {df.shape[1]} 列）。")
    show_df(df)


@guarded
def save_history_log(state):
    default = _default_output(state, "history_log.json")
    path = ask_text(f"请输入历史日志保存路径（回车默认 {default}）: ", allow_empty=True, default=default)
    out = state.history.export_log(path)
    print(f"历史日志已保存到：{out}")


@guarded
def load_history_log(state):
    path = ask_text("请输入历史日志 JSON 路径: ")
    records = OperationHistory.load_log(path)
    OperationHistory.show_log_records(records)


def history_menu(state):
    run_submenu("操作历史", [
        ("查看本次操作历史", show_history),
        ("保存某条历史结果为 CSV", save_history_result),
        ("加载历史结果 CSV", load_history_result),
        ("保存历史日志（JSON）", save_history_log),
        ("加载并查看历史日志", load_history_log),
    ], state)


# ---------------------------------------------------------- main loop

HANDLERS = {
    1: import_menu,
    2: format_menu,
    3: cleaning_menu,
    4: statistics_menu,
    5: export_menu,
    6: history_menu,
}


def run():
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具。")
    pending = None
    while True:
        try:
            if pending is None:
                print_main_menu()
                choice = ask_int("请输入功能编号: ", 0, len(CATEGORY_NAMES))
            else:
                choice = pending
                pending = None
            if choice == 0:
                print("已退出程序。")
                break
            HANDLERS[choice](state)
        except BackToMain:
            continue
        except SwitchTo as exc:
            if 1 <= exc.category <= len(CATEGORY_NAMES):
                pending = exc.category
            else:
                print("输入无效：没有该功能编号。")
