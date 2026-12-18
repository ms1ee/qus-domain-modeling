"""命令行交互界面：菜单系统、输入校验以及各功能模块的交互流程。"""
import math
import os
import re

import pandas as pd

import analysis
import data_loader
import data_processor as dp
import exporter
from history import OperationHistory

TYPE_LABELS = data_loader.TYPE_LABELS
MODULE_NAMES = ["数据导入", "数据格式操作", "数据内容清洗", "统计分析", "数据拆分与导出", "操作历史"]
DEFAULT_PREVIEW_ROWS = 10
PREVIEW_ROWS_LIMIT = 1000
OUTPUT_ROOT = os.path.join(os.getcwd(), "output")

NUMBER_LABELS = [("定点小数", "fixed"), ("百分比", "percent"), ("科学计数法", "scientific")]
STRING_LABELS = [
    ("转大写", "upper"),
    ("转小写", "lower"),
    ("首字母大写", "title"),
    ("去除首尾空格", "strip"),
    ("去除所有空格", "remove_spaces"),
    ("过滤特殊字符（保留字母、数字、汉字）", "filter_special"),
]
DATE_LABELS = [
    ("ISO 8601 日期 (YYYY-MM-DD)", "%Y-%m-%d"),
    ("ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)", "%Y-%m-%dT%H:%M:%S"),
    ("斜杠格式 (YYYY/MM/DD)", "%Y/%m/%d"),
    ("中文格式 (YYYY年MM月DD日)", "%Y年%m月%d日"),
    ("自定义格式", "custom"),
]
FILL_LABELS = [
    ("均值填充（数值字段）", "mean"),
    ("中位数填充（数值字段）", "median"),
    ("众数填充", "mode"),
    ("填充为0", "zero"),
    ("前向填充", "ffill"),
    ("后向填充", "bfill"),
]
SEP_LABELS = [("逗号 ,", ","), ("分号 ;", ";"), ("Tab 制表符", "\t")]
ENCODING_LABELS = [("UTF-8（带BOM，便于Excel打开）", "utf-8-sig"), ("GBK", "gbk")]
QUOTING_LABELS = [("按需加引号", "minimal"), ("全部加引号", "all"), ("不加引号", "none")]


class BackToMain(Exception):
    """返回主菜单。"""


class SwitchModule(Exception):
    """直接切换到指定编号的功能模块。"""

    def __init__(self, index):
        super().__init__(index)
        self.index = index


class Session:
    """会话状态：导入的文件、工作表数据、当前工作数据与操作历史。"""

    def __init__(self, output_root):
        self.output_root = output_root
        self.export_dir = os.path.join(output_root, "exports")
        self.data_file = None
        self.worksheets = {}
        self.current_name = None
        self.current_df = None
        self.history = OperationHistory(output_root)
        self.history.load()

    def require_data(self):
        if self.current_df is None:
            raise ValueError("请先在“数据导入”中选择工作表")
        return self.current_df

    def require_file(self):
        if self.data_file is None:
            raise ValueError("请先在“数据导入”中导入Excel文件")
        return self.data_file


# ---------------- 输入校验工具 ----------------

def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        print()
        raise SystemExit(0)


def ask_int(prompt, min_value, max_value, default=None):
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = ask(f"{prompt}{hint}: ")
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value <= value <= max_value:
            return value
        print(f"输入无效：请输入 {min_value} 至 {max_value} 之间的整数。")


def ask_float(prompt, min_value, max_value, default=None):
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = ask(f"{prompt}{hint}: ")
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入无效：请输入有限的数字。")
            continue
        if min_value <= value <= max_value:
            return value
        print(f"输入无效：请输入 {min_value} 至 {max_value} 之间的数字。")


def ask_text(prompt, default=None, required=True):
    hint = f"（默认 {default}）" if default else ""
    while True:
        raw = ask(f"{prompt}{hint}: ")
        if raw == "" and default is not None:
            return default
        if raw or not required:
            return raw
        print("输入不能为空，请重新输入。")


def ask_yes_no(prompt, default=False):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def choose_option(prompt, options, default=None):
    for i, (label, _) in enumerate(options, 1):
        print(f"  {i}. {label}")
    index = ask_int(prompt, 1, len(options), default=default)
    return options[index - 1][1]


def ask_index_list(prompt, count):
    while True:
        raw = ask(prompt).lower()
        if raw in ("all", "全部"):
            return list(range(1, count + 1))
        parts = [p for p in re.split(r"[,，\s]+", raw) if p]
        if not parts:
            print("输入不能为空，请重新输入。")
            continue
        try:
            numbers = [int(p) for p in parts]
        except ValueError:
            print("输入无效：请输入以逗号分隔的编号。")
            continue
        if any(n < 1 or n > count for n in numbers):
            print(f"输入无效：编号应在 1 至 {count} 之间。")
            continue
        result = []
        for n in numbers:
            if n not in result:
                result.append(n)
        return result


def list_columns(df, columns):
    for i, col in enumerate(columns, 1):
        label = TYPE_LABELS[data_loader.infer_field_type(df[col])]
        print(f"  {i}. {col}（{label}）")


def columns_of_type(df, data_type):
    return [c for c in df.columns if data_loader.infer_field_type(df[c]) == data_type]


def choose_column(df, prompt, columns=None):
    columns = list(df.columns) if columns is None else list(columns)
    if not columns:
        raise ValueError("没有符合条件的字段可供选择")
    list_columns(df, columns)
    return columns[ask_int(prompt, 1, len(columns)) - 1]


def choose_columns(df, prompt, columns=None):
    columns = list(df.columns) if columns is None else list(columns)
    if not columns:
        raise ValueError("没有符合条件的字段可供选择")
    list_columns(df, columns)
    indices = ask_index_list(prompt, len(columns))
    return [columns[i - 1] for i in indices]


def choose_numeric_column(df, prompt):
    cols = columns_of_type(df, "numerical")
    if not cols:
        raise ValueError("当前数据中没有数值型字段")
    return choose_column(df, prompt, cols)


def choose_date_format():
    fmt = choose_option("请选择日期格式", DATE_LABELS, default=1)
    if fmt == "custom":
        while True:
            fmt = ask_text("请输入自定义日期格式（如 %Y.%m.%d）")
            try:
                pd.Timestamp(2024, 1, 2).strftime(fmt)
                return fmt
            except ValueError:
                print("输入无效：日期格式不合法，请重新输入。")
    return fmt


def show_frame(df, rows=5):
    print(df.head(rows).to_string())


def apply_result(session, result, operation):
    session.current_df = result
    print(f"操作完成：当前数据共 {len(result)} 行 × {result.shape[1]} 列。预览前5行：")
    show_frame(result, 5)
    session.history.record(operation)


def offer_save(session, df, label):
    if ask_yes_no("是否将该结果保存到历史记录？", default=False):
        path = session.history.save_result(df, label)
        print(f"结果已保存：{path}")


def run_menu(title, options, session):
    """通用子菜单循环。options 为 [(标签, 无参回调)]。"""
    while True:
        print(f"\n===== {title} =====")
        for i, (label, _) in enumerate(options, 1):
            print(f"  {i}. {label}")
        print("  0. 返回主菜单    h. 查看操作历史    s<编号>. 直接切换模块（如 s3）")
        raw = ask("请选择操作: ").lower()
        if raw == "0":
            raise BackToMain()
        if raw == "h":
            show_history(session)
            continue
        if raw.startswith("s") and raw[1:].isdigit():
            number = int(raw[1:])
            if 1 <= number <= len(MODULE_NAMES):
                raise SwitchModule(number)
            print(f"输入无效：模块编号应在 1 至 {len(MODULE_NAMES)} 之间。")
            continue
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            try:
                options[int(raw) - 1][1]()
            except (BackToMain, SwitchModule):
                raise
            except Exception as exc:
                print(f"操作失败：{exc}")
            continue
        print("输入无效：请输入菜单中的编号。")


# ---------------- 数据导入 ----------------

def list_sheets(data_file):
    print(f"文件：{data_file.filePath}")
    print(f"共 {data_file.worksheetCount} 个工作表：")
    for i, name in enumerate(data_file.sheetNames, 1):
        print(f"  {i}. {name}")


def import_file_flow(session):
    path = ask_text("请输入Excel文件路径（.xlsx/.xls）")
    data_file = data_loader.open_excel_file(path)
    session.data_file = data_file
    session.worksheets = {}
    session.current_name = None
    session.current_df = None
    print("文件读取成功。")
    list_sheets(data_file)
    session.history.record("导入文件")
    if ask_yes_no("是否立即选择工作表？", default=True):
        select_sheet_flow(session)


def select_sheet_flow(session):
    data_file = session.require_file()
    list_sheets(data_file)
    index = ask_int("请选择工作表编号", 1, len(data_file.sheetNames))
    name = data_file.sheetNames[index - 1]
    if name not in session.worksheets:
        session.worksheets.update(data_loader.read_worksheets(data_file, [name]))
    session.current_name = name
    session.current_df = session.worksheets[name].copy()
    df = session.current_df
    print(f"已选择工作表“{name}”：{len(df)} 行 × {df.shape[1]} 列")
    session.history.record("选择工作表")


def batch_import_flow(session):
    data_file = session.require_file()
    list_sheets(data_file)
    indices = ask_index_list("请输入要导入的工作表编号（逗号分隔，或输入 all 全部导入）: ",
                             len(data_file.sheetNames))
    names = [data_file.sheetNames[i - 1] for i in indices]
    frames = data_loader.read_worksheets(data_file, names)
    session.worksheets.update(frames)
    session.current_name = names[0]
    session.current_df = frames[names[0]].copy()
    for name in names:
        df = frames[name]
        print(f"  已导入 {name}：{len(df)} 行 × {df.shape[1]} 列")
    session.history.record("批量导入工作表")


def metadata_flow(session):
    df = session.require_data()
    print(f"工作表：{session.current_name}    行数：{len(df)}    列数：{df.shape[1]}")
    rows = []
    for meta in data_loader.field_metadata(df):
        rows.append({
            "字段名": meta["name"],
            "数据类型": TYPE_LABELS[meta["dataType"]],
            "缺失比例": f"{meta['missingProportion']:.2%}",
        })
    print(pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失比例"]).to_string(index=False))


def preview_flow(session):
    df = session.require_data()
    n = ask_int("请输入预览行数", 1, PREVIEW_ROWS_LIMIT, default=DEFAULT_PREVIEW_ROWS)
    print(df.head(n).to_string())


def reset_flow(session):
    if session.current_name is None or session.current_name not in session.worksheets:
        raise ValueError("请先选择工作表")
    session.current_df = session.worksheets[session.current_name].copy()
    print("已将当前数据重置为原始工作表数据。")
    session.history.record("重置数据")


def import_menu(session):
    options = [
        ("导入Excel文件", lambda: import_file_flow(session)),
        ("选择单个工作表", lambda: select_sheet_flow(session)),
        ("批量导入多个工作表", lambda: batch_import_flow(session)),
        ("查看数据元数据", lambda: metadata_flow(session)),
        ("数据预览", lambda: preview_flow(session)),
        ("重置为原始工作表数据", lambda: reset_flow(session)),
    ]
    run_menu("数据导入", options, session)


# ---------------- 数据格式操作 ----------------

def row_to_column_flow(session):
    df = session.require_data()
    print("请选择聚合键字段：")
    key = choose_column(df, "请输入聚合键字段编号")
    print("请选择值字段：")
    value = choose_column(df, "请输入值字段编号")
    connector = ask_text("请输入连接符（\\n 表示换行）", default=",", required=False)
    connector = connector.replace("\\n", "\n").replace("\\t", "\t")
    prefix = ask_text("请输入每个值的前缀（可留空）", default="", required=False)
    suffix = ask_text("请输入每个值的后缀（可留空）", default="", required=False)
    result = dp.row_to_column(df, key, value, connector, prefix, suffix)
    apply_result(session, result, "行转列")


def column_to_row_flow(session):
    df = session.require_data()
    column = choose_column(df, "请选择需要拆分的字段编号")
    delimiter_options = [
        ("自动识别", None),
        ("逗号 ,", ","),
        ("分号 ;", ";"),
        ("空格", " "),
        ("Tab 制表符", "\t"),
    ]
    delimiter = choose_option("请选择分隔符", delimiter_options, default=1)
    if delimiter is None:
        delimiter = dp.detect_delimiter(df[column])
        shown = {",": "逗号", ";": "分号", " ": "空格", "\t": "Tab"}.get(delimiter, delimiter)
        print(f"自动识别的分隔符为：{shown}")
    marking = choose_option("请选择文本标记模式", [
        ("不标记", "none"),
        ("全部加引号", "all"),
        ("按需加引号（含特殊字符时）", "minimal"),
    ], default=1)
    quote = '"'
    if marking != "none":
        quote = choose_option("请选择引号类型", [('双引号 "', '"'), ("单引号 '", "'")], default=1)
    prefix = ask_text("请输入前缀（可留空）", default="", required=False)
    suffix = ask_text("请输入后缀（可留空）", default="", required=False)
    result = dp.column_to_row(df, column, delimiter, marking, quote, prefix, suffix)
    apply_result(session, result, "列转行")


def enum_replace_flow(session):
    df = session.require_data()
    column = choose_column(df, "请选择需要替换枚举值的字段编号")
    path = ask_text("请输入映射表文件路径（.xlsx/.xls/.csv，首行为表头，第一列原值，第二列新值）")
    mapping = dp.load_mapping_table(path)
    print(f"已读取映射关系 {len(mapping)} 条")
    result = dp.replace_enum_values(df, column, mapping)
    apply_result(session, result, "枚举值替换")


def number_format_flow(session):
    df = session.require_data()
    column = choose_numeric_column(df, "请选择数值字段编号")
    places = ask_int("请输入小数位数", 0, 10, default=2)
    number_format = choose_option("请选择数值格式", NUMBER_LABELS, default=1)
    result = dp.format_numeric(df, column, places, number_format)
    apply_result(session, result, "数值格式化")


def date_format_flow(session):
    df = session.require_data()
    cols = columns_of_type(df, "date") or None
    column = choose_column(df, "请选择日期字段编号", cols)
    date_format = choose_date_format()
    result = dp.standardize_dates(df, column, date_format)
    apply_result(session, result, "日期标准化")


def string_flow(session):
    df = session.require_data()
    column = choose_column(df, "请选择字符串字段编号")
    mode = choose_option("请选择字符串处理方式", STRING_LABELS, default=1)
    result = dp.process_strings(df, column, mode)
    apply_result(session, result, "字符串处理")


def format_menu(session):
    options = [
        ("行转列（按键聚合）", lambda: row_to_column_flow(session)),
        ("列转行（逐行拆分）", lambda: column_to_row_flow(session)),
        ("枚举值替换（映射表）", lambda: enum_replace_flow(session)),
        ("数值格式化", lambda: number_format_flow(session)),
        ("日期标准化", lambda: date_format_flow(session)),
        ("字符串处理", lambda: string_flow(session)),
    ]
    run_menu("数据格式操作", options, session)


# ---------------- 数据内容清洗 ----------------

def missing_stats_flow(session):
    df = session.require_data()
    stats = dp.missing_field_statistics(df)
    display = stats.copy()
    display["missing_proportion"] = display["missing_proportion"].map(lambda v: f"{v:.2%}")
    print("字段维度缺失统计：")
    print(display.to_string())
    record = dp.missing_record_statistics(df)
    print("\n记录维度缺失统计：")
    print(f"  总记录数：{record['total_records']}")
    print(f"  含缺失值的记录数：{record['missing_records']}")
    print(f"  完整记录数：{record['complete_records']}")
    print(f"  含缺失记录比例：{record['missing_record_proportion']:.2%}")


def delete_missing_flow(session):
    df = session.require_data()
    scope = choose_option("请选择删除范围", [
        ("任一字段存在缺失即删除整行", "all"),
        ("仅针对指定字段", "subset"),
    ], default=1)
    columns = None
    if scope == "subset":
        columns = choose_columns(df, "请输入字段编号（逗号分隔，或输入 all）: ")
    result = dp.delete_missing_values(df, columns)
    print(f"共删除 {len(df) - len(result)} 行，剩余 {len(result)} 行")
    apply_result(session, result, "删除缺失值")


def fill_missing_flow(session):
    df = session.require_data()
    column = choose_column(df, "请选择需要填充的字段编号")
    print(f"该字段缺失数量：{int(df[column].isna().sum())}")
    method = choose_option("请选择填充方式", FILL_LABELS, default=1)
    result = dp.handle_missing_values_fill(df, column, method)
    apply_result(session, result, "缺失值填充")


def iqr_flow(session):
    df = session.require_data()
    column = choose_numeric_column(df, "请选择数值字段编号")
    series = analysis.numeric_series(df, column).dropna()
    lower, upper = analysis.iqr_bounds(series)
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"IQR 边界：下界 {lower:.4f}，上界 {upper:.4f}")
    print(f"检测到异常值 {len(outliers)} 条")
    if not outliers.empty:
        print(outliers.head(20).to_string())
        offer_save(session, outliers, f"IQR异常值_{column}")
    session.history.record("IQR异常值检测")


def zscore_flow(session):
    df = session.require_data()
    column = choose_numeric_column(df, "请选择数值字段编号")
    result = dp.zscore_normalize(df, column)
    apply_result(session, result, "Z-score转换")


def outlier_handle_flow(session):
    df = session.require_data()
    column = choose_numeric_column(df, "请选择数值字段编号")
    detection = choose_option("请选择检测方法", [
        ("IQR（四分位距）", "iqr"),
        ("Z-score", "zscore"),
    ], default=1)
    threshold = 3.0
    if detection == "zscore":
        threshold = ask_float("请输入Z-score阈值", 0.1, 10.0, default=3.0)
        mask = analysis.zscore_outlier_mask(df, column, threshold)
    else:
        mask = analysis.iqr_outlier_mask(df, column)
    print(f"检测到异常值 {int(mask.sum())} 条")
    handling = choose_option("请选择处理方式", [
        ("标记异常值（新增标记列）", "mark"),
        ("删除异常值所在行", "remove"),
        ("用中位数替换异常值", "median"),
        ("截断到边界值", "cap"),
    ], default=1)
    result = dp.handle_outliers(df, column, detection, handling, threshold)
    apply_result(session, result, "异常值处理")


def cleaning_menu(session):
    options = [
        ("缺失值统计", lambda: missing_stats_flow(session)),
        ("删除缺失值", lambda: delete_missing_flow(session)),
        ("填充缺失值", lambda: fill_missing_flow(session)),
        ("IQR异常值检测", lambda: iqr_flow(session)),
        ("Z-score标准化转换", lambda: zscore_flow(session)),
        ("异常值标记或处理", lambda: outlier_handle_flow(session)),
    ]
    run_menu("数据内容清洗", options, session)


# ---------------- 统计分析 ----------------

def descriptive_flow(session):
    df = session.require_data()
    column = choose_column(df, "请选择需要统计的字段编号")
    stats = analysis.get_descriptive_stats(df, column)
    if "mean" in stats:
        table = pd.DataFrame({
            "指标": ["均值", "中位数", "标准差（样本）", "极差", "25%分位数(Q1)", "75%分位数(Q3)"],
            "数值": [stats["mean"], stats["median"], stats["std"], stats["range"],
                     stats["quartiles"]["25%"], stats["quartiles"]["75%"]],
        })
        print(table.to_string(index=False))
        result_df = table
    else:
        keys = list(stats["counts"].keys())
        result_df = pd.DataFrame({
            "取值": keys,
            "频数": [stats["counts"][k] for k in keys],
            "频率": [stats["frequencies"][k] for k in keys],
        })
        print(f"唯一值个数：{stats['unique_count']}")
        print(f"众数：{'、'.join(stats['mode']) or '无'}")
        display = result_df.head(50).copy()
        display["频率"] = display["频率"].map(lambda v: f"{v:.2%}")
        print(display.to_string(index=False))
        if len(result_df) > 50:
            print(f"（仅显示前50个取值，共 {len(result_df)} 个）")
    offer_save(session, result_df, f"描述统计_{column}")
    session.history.record("描述性统计")


def frequency_flow(session):
    df = session.require_data()
    column = choose_numeric_column(df, "请选择数值字段编号")
    method = choose_option("请选择分箱方法", [
        ("等宽分箱", "equal_width"),
        ("等频分箱", "equal_frequency"),
    ], default=1)
    bins = ask_int("请输入分箱数量", 2, 100, default=10)
    table = analysis.frequency_distribution(df, column, method, bins)
    print(table.to_string(index=False))
    offer_save(session, table, f"频数分布_{column}")
    session.history.record("频数分布")


def correlation_flow(session):
    df = session.require_data()
    numeric_cols = columns_of_type(df, "numerical")
    if len(numeric_cols) < 2:
        raise ValueError("相关系数分析至少需要两个数值型字段")
    selected = choose_columns(df, "请输入至少两个数值字段编号（逗号分隔）: ", numeric_cols)
    if len(selected) < 2:
        raise ValueError("请至少选择两个字段")
    method = choose_option("请选择相关系数方法", [
        ("Pearson", "pearson"),
        ("Spearman", "spearman"),
    ], default=1)
    matrix = analysis.correlation_matrix(df, selected, method)
    print(matrix.round(4).to_string())
    offer_save(session, matrix.reset_index(), f"相关系数_{method}")
    session.history.record("相关系数分析")


def analysis_menu(session):
    options = [
        ("描述性统计（数值/分类字段）", lambda: descriptive_flow(session)),
        ("频数分布（等宽/等频分箱）", lambda: frequency_flow(session)),
        ("字段相关系数", lambda: correlation_flow(session)),
    ]
    run_menu("统计分析", options, session)


# ---------------- 数据拆分与导出 ----------------

def build_formatting_rule():
    places = ask_int("请输入数值小数位数", 0, 10, default=2)
    number_format = choose_option("请选择数值格式", NUMBER_LABELS, default=1)
    date_format = None
    if ask_yes_no("是否统一日期格式？", default=False):
        date_format = choose_date_format()
    string_mode = None
    if ask_yes_no("是否统一字符串处理方式？", default=False):
        string_mode = choose_option("请选择字符串处理方式", STRING_LABELS, default=1)
    return dp.FormattingRule(places, number_format, date_format, string_mode)


def split_export_flow(session):
    df = session.require_data()
    field = choose_column(df, "请选择拆分字段编号", columns_of_type(df, "categorical") or None)
    out_dir = ask_text("请输入导出目录", default=session.export_dir)
    formatter = None
    if ask_yes_no("是否在导出时应用格式化规则？", default=False):
        rule = build_formatting_rule()
        formatter = lambda sub: dp.apply_formatting_rule(sub, rule)
    results = exporter.export_split_excel(df, field, out_dir, formatter)
    print(f"共导出 {len(results)} 个Excel文件：")
    notice = False
    for item in results:
        print(f"  文件：{item['fileName']}    工作表：{item['sheetName']}")
        if not exporter.is_legal_sheet_name(item["originalValue"]):
            notice = True
    if notice:
        print("提示：部分取值不是合法工作表名，已自动替换非法字符或截断为31个字符。")
    session.history.record("数据拆分导出Excel")


def batch_csv_flow(session):
    source = choose_option("请选择导出数据来源", [
        ("当前工作数据", "current"),
        ("已导入的全部原始工作表", "all"),
    ], default=1)
    if source == "current":
        frames = {session.current_name or "数据": session.require_data()}
    else:
        if not session.worksheets:
            raise ValueError("没有已导入的工作表，请先在“数据导入”中导入")
        frames = dict(session.worksheets)

    if ask_yes_no("是否按字段取值拆分后导出？", default=False):
        sample = next(iter(frames.values()))
        field = choose_column(sample, "请选择拆分字段编号")
        expanded = {}
        for name, frame in frames.items():
            if field not in frame.columns:
                continue
            for value, sub in exporter.split_by_field(frame, field).items():
                expanded[f"{name}_{value}"] = sub
        if not expanded:
            raise ValueError("拆分字段在所有数据中均不存在")
        frames = expanded

    sep = choose_option("请选择分隔符", SEP_LABELS, default=1)
    encoding = choose_option("请选择文件编码", ENCODING_LABELS, default=1)
    quoting = choose_option("请选择引号模式", QUOTING_LABELS, default=1)
    out_dir = ask_text("请输入导出目录", default=session.export_dir)
    results = exporter.export_csv_files(frames, out_dir, sep, encoding, quoting)
    print(f"共导出 {len(results)} 个CSV文件：")
    for item in results:
        print(f"  {item['fileName']}")
    session.history.record("批量导出CSV")


def single_excel_flow(session):
    df = session.require_data()
    out_dir = ask_text("请输入导出目录", default=session.export_dir)
    base = ask_text("请输入文件名（不含扩展名）", default=session.current_name or "数据")
    path = exporter.export_excel_file(df, out_dir, base, session.current_name or "Sheet1")
    print(f"已导出：{path}")
    session.history.record("导出Excel文件")


def export_menu(session):
    options = [
        ("按字段拆分导出Excel（每个取值一个文件）", lambda: split_export_flow(session)),
        ("批量导出CSV", lambda: batch_csv_flow(session)),
        ("导出当前数据为Excel文件", lambda: single_excel_flow(session)),
    ]
    run_menu("数据拆分与导出", options, session)


# ---------------- 操作历史 ----------------

def show_history(session):
    entries = session.history.entries
    if not entries:
        print("暂无操作历史记录。")
        return
    print(f"{'序号':<6}{'时间':<22}{'操作类型':<18}结果文件")
    for i, entry in enumerate(entries, 1):
        print(f"{i:<6}{entry.timestamp:<22}{entry.operationType:<18}{entry.savedResultPath or '-'}")


def save_current_result_flow(session):
    df = session.require_data()
    label = ask_text("请输入结果标签", default=session.current_name or "结果")
    path = session.history.save_result(df, label)
    print(f"当前数据已保存：{path}")


def load_history_result_flow(session):
    saved = [e for e in session.history.entries if e.savedResultPath]
    if not saved:
        raise ValueError("暂无已保存的历史结果")
    for i, entry in enumerate(saved, 1):
        print(f"  {i}. [{entry.timestamp}] {entry.operationType}  {entry.savedResultPath}")
    index = ask_int("请选择要加载的结果编号", 1, len(saved))
    entry = saved[index - 1]
    df = session.history.load_result(entry.savedResultPath)
    session.current_name = "历史结果"
    session.current_df = df
    print(f"已加载历史结果：{len(df)} 行 × {df.shape[1]} 列")
    session.history.record("加载历史结果")


def history_menu(session):
    options = [
        ("查看操作历史", lambda: show_history(session)),
        ("保存当前数据为历史结果", lambda: save_current_result_flow(session)),
        ("加载历史结果为当前数据", lambda: load_history_result_flow(session)),
    ]
    run_menu("操作历史", options, session)


# ---------------- 主菜单 ----------------

MODULE_HANDLERS = [import_menu, format_menu, cleaning_menu, analysis_menu, export_menu, history_menu]


def dispatch(session, index):
    """执行模块，支持在模块之间直接切换。"""
    while index is not None:
        handler = MODULE_HANDLERS[index - 1]
        try:
            handler(session)
            index = None
        except SwitchModule as exc:
            index = exc.index
        except BackToMain:
            index = None


def main_menu_loop(session):
    while True:
        print("\n===== 主菜单 =====")
        for i, name in enumerate(MODULE_NAMES, 1):
            print(f"  {i}. {name}")
        print("  0. 退出程序")
        raw = ask("请选择功能: ").lower()
        if raw == "0":
            print("再见。")
            return
        if raw.isdigit() and 1 <= int(raw) <= len(MODULE_NAMES):
            dispatch(session, int(raw))
        else:
            print(f"输入无效：请输入 0 至 {len(MODULE_NAMES)} 之间的编号。")


def run():
    session = Session(OUTPUT_ROOT)
    try:
        main_menu_loop(session)
    except KeyboardInterrupt:
        print("\n程序已中断，再见。")
