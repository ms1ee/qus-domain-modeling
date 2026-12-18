"""命令行交互界面模块：菜单系统、输入校验与各功能调度。"""
import codecs
import os
import re
from datetime import datetime

import pandas as pd

from src import analysis
from src import data_processor as dp
from src import exporter
from src import history as history_mod
from src import io_handler
from src import transformer

MAIN_CODES = ("1", "2", "3", "4", "5", "6")
DEFAULT_OUTPUT_DIR = "output"
DEFAULT_HISTORY_FILE = os.path.join(DEFAULT_OUTPUT_DIR, "history.json")
DEFAULT_RESULT_FILE = os.path.join(DEFAULT_OUTPUT_DIR, "result.xlsx")


class NavigateSignal(Exception):
    """用户输入 #编号 时抛出，用于在任意子菜单中直接切换功能。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class Session:
    """保存命令行会话状态。"""

    def __init__(self):
        self.workbook = None
        self.sheets = {}
        self.active_name = None
        self.df = None
        self.preview_rows = 10
        self.history = history_mod.OperationHistory()
        self.format_rule = {}
        self.mapping = None
        self.mapping_path = None

    def set_active(self, name):
        self.active_name = name
        self.df = self.sheets[name].copy()

    def require_data(self):
        if self.df is None:
            raise ValueError("请先在【数据导入】中打开文件并加载工作表。")

    def record(self, operation_type, summary):
        self.history.add(operation_type, summary)


# ---------------------------------------------------------------------------
# 输入工具函数
# ---------------------------------------------------------------------------

def read_text(prompt, allow_empty=False, keep_spaces=False):
    """读取文本输入。输入 #编号 可直接切换到对应的主功能。"""
    while True:
        raw = input(prompt)
        stripped = raw.strip()
        if stripped.startswith("#"):
            code = stripped[1:].strip()
            if code in MAIN_CODES:
                raise NavigateSignal(code)
            print("【提示】直接切换功能请输入 #1 至 #6。")
            continue
        value = raw if keep_spaces else stripped
        if value == "" and not allow_empty:
            print("【提示】输入不能为空，请重新输入。")
            continue
        return value


def read_int(prompt, min_value=None, max_value=None, default=None):
    while True:
        raw = read_text(prompt, allow_empty=default is not None)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("【错误】请输入有效的整数。")
            continue
        if (min_value is not None and value < min_value) or (
            max_value is not None and value > max_value
        ):
            print(f"【错误】请输入 {min_value} 到 {max_value} 之间的整数。")
            continue
        return value


def read_float(prompt, min_value=None, default=None):
    while True:
        raw = read_text(prompt, allow_empty=default is not None)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("【错误】请输入有效的数值。")
            continue
        if min_value is not None and value <= min_value:
            print(f"【错误】数值必须大于 {min_value}。")
            continue
        return value


def read_choice(prompt, options):
    """options: [(value, label), ...]，返回所选 value。"""
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}. {label}")
    n = read_int(prompt, 1, len(options))
    return options[n - 1][0]


def read_yes_no(prompt, default=False):
    hint = "Y/n" if default else "y/N"
    while True:
        raw = read_text(f"{prompt} ({hint}): ", allow_empty=True).lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("【错误】请输入 y 或 n。")


def read_encoding(prompt, default="utf-8-sig"):
    while True:
        raw = read_text(prompt, allow_empty=True) or default
        try:
            codecs.lookup(raw)
            return raw
        except LookupError:
            print(f"【错误】不支持的编码: {raw}，请重新输入（如 utf-8、gbk）。")


def parse_index_list(raw, count):
    """解析 '1,3,5' 形式的编号列表，返回去重后的 0 基索引列表。"""
    parts = [p for p in re.split(r"[,，\s]+", raw.strip()) if p]
    if not parts:
        raise ValueError("请输入至少一个编号。")
    indices = []
    for part in parts:
        if not part.isdigit():
            raise ValueError(f"编号 '{part}' 不是有效的数字。")
        n = int(part)
        if n < 1 or n > count:
            raise ValueError(f"编号 {n} 超出范围（1-{count}）。")
        if n - 1 not in indices:
            indices.append(n - 1)
    return indices


def select_columns(prompt, columns, multiple=False):
    if not columns:
        raise ValueError("没有可选的字段。")
    print("可选字段:")
    for i, c in enumerate(columns, 1):
        print(f"  {i}. {c}")
    while True:
        raw = read_text(prompt)
        try:
            indices = parse_index_list(raw, len(columns))
        except ValueError as e:
            print(f"【错误】{e}")
            continue
        if not multiple and len(indices) != 1:
            print("【错误】本操作只能选择一个字段。")
            continue
        return [columns[i] for i in indices]


def numeric_columns(df):
    return [
        c for c in df.columns
        if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
    ]


def print_title(title):
    print(f"\n===== {title} =====")


def print_df(df, max_rows=None):
    with pd.option_context("display.max_columns", None, "display.width", 240):
        print(df.to_string(index=False, max_rows=max_rows))


def apply_result(session, result, op_name):
    """展示结果并询问是否替换当前工作数据，同时记录历史。"""
    print(f"\n【{op_name}结果】共 {len(result)} 行, {result.shape[1]} 列，预览如下：")
    print_df(result.head(session.preview_rows))
    if read_yes_no("是否将该结果设为当前工作数据?", default=True):
        session.df = result
        print("已更新当前工作数据。")
    session.record(op_name, f"{op_name}: {len(result)}行 x {result.shape[1]}列")


# ---------------------------------------------------------------------------
# 菜单框架
# ---------------------------------------------------------------------------

def run_menu(title, items):
    """items: [(label, callable), ...]；输入 0 返回上级（主菜单）。"""
    while True:
        print_title(title)
        for i, (label, _) in enumerate(items, 1):
            print(f"{i}. {label}")
        print("0. 返回主菜单")
        choice = read_text("请选择操作编号(输入 #编号 可直接切换功能): ")
        if choice == "0":
            return
        if not choice.isdigit() or not (1 <= int(choice) <= len(items)):
            print("【错误】无效的操作编号，请重新选择。")
            continue
        try:
            items[int(choice) - 1][1]()
        except NavigateSignal:
            raise
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as e:  # 捕获业务错误并给出中文提示，保持程序运行
            print(f"【错误】{e}")


# ---------------------------------------------------------------------------
# 数据导入
# ---------------------------------------------------------------------------

def op_open_file(session):
    path = read_text("请输入 Excel 文件路径 (.xlsx/.xls): ").strip('"').strip("'")
    wb = io_handler.open_workbook(path)
    session.workbook = wb
    session.sheets = {}
    session.df = None
    session.active_name = None
    print(f"文件名: {wb.file_name}")
    print(f"文件格式: {wb.format}")
    print(f"工作表数量: {wb.sheet_count}")
    for i, name in enumerate(wb.sheet_names, 1):
        print(f"  {i}. {name}")
    session.record("打开文件", f"{wb.file_name}, 工作表数量 {wb.sheet_count}")


def op_select_sheets(session):
    if session.workbook is None:
        raise ValueError("请先打开工作簿文件。")
    names = session.workbook.sheet_names
    print("工作表列表:")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    mode = read_choice("请选择导入方式:", [("single", "选择单个工作表"), ("batch", "批量导入多个工作表")])
    if mode == "single":
        idx = read_int(f"请输入工作表编号 (1-{len(names)}): ", 1, len(names))
        selected = [names[idx - 1]]
    else:
        raw = read_text("请输入要导入的工作表编号(逗号分隔，如 1,3): ")
        selected = [names[i] for i in parse_index_list(raw, len(names))]
    for name in selected:
        session.sheets[name] = io_handler.load_worksheet(session.workbook, name)
        info = io_handler.get_worksheet_info(name, session.sheets[name])
        print(f"已加载工作表 '{name}': {info.row_count} 行, {info.column_count} 列")
    if len(selected) == 1:
        active = selected[0]
    else:
        print("请选择作为当前工作数据的工作表:")
        for i, name in enumerate(selected, 1):
            print(f"  {i}. {name}")
        active = selected[read_int("请输入编号: ", 1, len(selected)) - 1]
    session.set_active(active)
    print(f"当前工作表: {active}")
    session.record("选择工作表", f"已导入 {', '.join(selected)}")


def op_metadata(session):
    session.require_data()
    df = session.df
    fields = io_handler.describe_fields(df)
    table = pd.DataFrame({
        "字段": [f.name for f in fields],
        "数据类型": [f.data_type for f in fields],
        "缺失率(%)": [round(f.missing_rate * 100, 2) for f in fields],
    })
    print(f"工作表 '{session.active_name}' 元数据（{len(df)} 行 x {df.shape[1]} 列）:")
    print_df(table)
    session.record("元数据解析", f"{session.active_name}: {df.shape[1]}个字段")


def op_preview(session):
    session.require_data()
    n = read_int(f"请输入预览行数 (默认 {session.preview_rows}): ", 1, 100000,
                 default=session.preview_rows)
    print_df(io_handler.preview_data(session.df, n))
    session.record("数据预览", f"预览前{n}行")


def op_set_preview_rows(session):
    session.preview_rows = read_int(
        f"请输入默认预览行数 (当前 {session.preview_rows}): ", 1, 100000,
        default=session.preview_rows)
    print(f"默认预览行数已设置为 {session.preview_rows}。")


def menu_import(session):
    run_menu("数据导入与元数据解析", [
        ("打开工作簿文件", lambda: op_open_file(session)),
        ("选择工作表（单个/批量）", lambda: op_select_sheets(session)),
        ("查看数据元数据", lambda: op_metadata(session)),
        ("数据预览", lambda: op_preview(session)),
        ("设置默认预览行数", lambda: op_set_preview_rows(session)),
    ])


# ---------------------------------------------------------------------------
# 数据格式操作
# ---------------------------------------------------------------------------

def op_row_to_column(session):
    session.require_data()
    df = session.df
    key = select_columns("请选择聚合关键字段编号: ", list(df.columns))[0]
    value_candidates = [c for c in df.columns if c != key]
    values = select_columns("请选择需要转换的值字段编号(多个用逗号分隔): ", value_candidates, multiple=True)
    connector = read_text("请输入中间连接符(无则直接回车): ", allow_empty=True, keep_spaces=True)
    prefix = read_text("请输入前缀文本(无则直接回车): ", allow_empty=True, keep_spaces=True)
    suffix = read_text("请输入后缀文本(无则直接回车): ", allow_empty=True, keep_spaces=True)
    result = transformer.row_to_column(df, key, values, connector, prefix, suffix)
    apply_result(session, result, "行转列")


def op_column_to_row(session):
    session.require_data()
    df = session.df
    column = select_columns("请选择需要按行拆分的字段编号: ", list(df.columns))[0]
    delimiter = read_choice("请选择分隔符:", [
        ("auto", "自动识别（逗号/分号/空格/Tab）"),
        ("comma", "逗号 ,"),
        ("semicolon", "分号 ;"),
        ("space", "空格"),
        ("tab", "Tab 制表符"),
    ])
    connector = read_text("请输入中间连接符(无则直接回车): ", allow_empty=True, keep_spaces=True)
    prefix = read_text("请输入前缀文本(无则直接回车): ", allow_empty=True, keep_spaces=True)
    suffix = read_text("请输入后缀文本(无则直接回车): ", allow_empty=True, keep_spaces=True)
    mark = read_choice("请选择文本标记方式:", [
        ("none", "不加标记"),
        ("single", "单引号 '"),
        ("double", "双引号 \""),
    ])
    result = transformer.column_to_row(df, column, delimiter, connector, prefix, suffix, mark)
    apply_result(session, result, "列转行")


def op_enum_replace(session):
    session.require_data()
    path = read_text("请输入映射表文件路径 (.xlsx/.xls/.csv，第一列原值，第二列新值): ").strip('"')
    mapping = dp.load_mapping_table(path)
    session.mapping = mapping
    session.mapping_path = path
    print(f"映射表已加载，共 {len(mapping)} 条记录。")
    column = select_columns("请选择需要替换的字段编号: ", list(session.df.columns))[0]
    result = dp.replace_enum_values(session.df, column, mapping)
    apply_result(session, result, "枚举值替换")


def op_number_format(session):
    session.require_data()
    cols = numeric_columns(session.df)
    if not cols:
        raise ValueError("当前数据中没有可格式化的数值字段。")
    targets = select_columns("请选择数值字段编号(多个用逗号分隔): ", cols, multiple=True)
    places = read_int("请输入小数位数 (0-10, 默认2): ", 0, 10, default=2)
    nf = read_choice("请选择数值格式:", [
        ("decimal", "小数位数格式化"),
        ("percent", "百分比格式"),
        ("scientific", "科学计数法"),
    ])
    result = session.df.copy()
    for c in targets:
        result = dp.format_numbers(result, c, places, nf)
    apply_result(session, result, "数值格式化")


def op_date_standardize(session):
    session.require_data()
    column = select_columns("请选择日期字段编号: ", list(session.df.columns))[0]
    choice = read_choice("请选择日期格式:", [
        ("ISO", "ISO 8601 标准格式 (YYYY-MM-DD)"),
        ("custom", "自定义格式"),
    ])
    fmt = choice
    if choice == "custom":
        fmt = read_text("请输入日期格式 (如 %Y/%m/%d, %d.%m.%Y): ")
    result, invalid = dp.standardize_dates(session.df, column, fmt)
    print(f"无法解析的日期数量: {invalid}（已保留原值）")
    apply_result(session, result, "日期标准化")


def op_string_process(session):
    session.require_data()
    targets = select_columns("请选择字符串字段编号(多个用逗号分隔): ",
                             list(session.df.columns), multiple=True)
    mode = read_choice("请选择字符串处理方式:", [
        ("upper", "转为大写"),
        ("lower", "转为小写"),
        ("title", "首字母大写"),
        ("trim", "去除首尾空格"),
        ("remove_spaces", "去除所有空白字符"),
        ("remove_special", "过滤特殊字符（保留字母、数字、汉字、下划线）"),
    ])
    result = session.df.copy()
    for c in targets:
        result = dp.process_strings(result, c, mode)
    apply_result(session, result, "字符串处理")


def op_config_rule(session):
    print("配置的格式化规则将在【数据拆分与导出】中可选择应用。")
    rule = {}
    places = read_int("请输入小数位数 (0-10, 直接回车跳过): ", 0, 10, default=-1)
    if places >= 0:
        rule["decimal_places"] = places
        nf = read_choice("请选择数值格式:", [
            ("decimal", "小数位数格式化"),
            ("percent", "百分比格式"),
            ("scientific", "科学计数法"),
        ])
        rule["number_format"] = nf
    if read_yes_no("是否配置日期格式?", default=False):
        dchoice = read_choice("请选择日期格式:", [("ISO", "ISO 8601 (YYYY-MM-DD)"), ("custom", "自定义格式")])
        rule["date_format"] = dchoice if dchoice == "ISO" else read_text("请输入日期格式: ")
    if read_yes_no("是否配置字符串处理方式?", default=False):
        rule["string_mode"] = read_choice("请选择字符串处理方式:", [
            ("upper", "转为大写"), ("lower", "转为小写"), ("title", "首字母大写"),
            ("trim", "去除首尾空格"), ("remove_spaces", "去除所有空白字符"),
            ("remove_special", "过滤特殊字符"),
        ])
    session.format_rule = rule
    print(f"格式化规则已保存: {rule if rule else '（空）'}")
    session.record("配置格式化规则", str(rule))


def menu_format(session):
    run_menu("数据格式操作", [
        ("行转列", lambda: op_row_to_column(session)),
        ("列转行（按行拆分）", lambda: op_column_to_row(session)),
        ("枚举值替换", lambda: op_enum_replace(session)),
        ("数值格式化", lambda: op_number_format(session)),
        ("日期标准化", lambda: op_date_standardize(session)),
        ("字符串处理", lambda: op_string_process(session)),
        ("配置格式化规则（用于导出）", lambda: op_config_rule(session)),
    ])


# ---------------------------------------------------------------------------
# 数据内容清洗
# ---------------------------------------------------------------------------

def op_missing_stats(session):
    session.require_data()
    field_stats, summary = dp.missing_statistics(session.df)
    print_df(field_stats.assign(**{"缺失率(%)": (field_stats["缺失率"] * 100).round(2)})
             .drop(columns=["缺失率"]))
    print("记录维度统计:")
    for k, v in summary.items():
        print(f"  {k}: {v:.4f}" if isinstance(v, float) else f"  {k}: {v}")
    session.record("缺失值统计", f"含缺失记录 {summary['含缺失值记录数']} 条")


def op_missing_fill(session):
    session.require_data()
    df = session.df
    column = select_columns("请选择字段编号: ", list(df.columns))[0]
    method = read_choice("请选择缺失值处理方式:", [
        ("delete", "删除含缺失值的记录"),
        ("mean", "均值填充（数值字段）"),
        ("median", "中位数填充（数值字段）"),
        ("mode", "众数填充"),
        ("custom", "自定义值填充"),
    ])
    if method == "custom":
        value = read_text("请输入自定义填充值: ", keep_spaces=True)
        result = dp.fill_missing_custom(df, column, value)
    else:
        result = dp.handle_missing_values_fill(df, column, method)
    apply_result(session, result, "缺失值处理")


def op_iqr_detect(session):
    session.require_data()
    cols = numeric_columns(session.df)
    if not cols:
        raise ValueError("当前数据没有数值字段。")
    column = select_columns("请选择数值字段编号: ", cols)[0]
    lower, upper = analysis.iqr_bounds(session.df[column])
    outliers = analysis.detect_outliers_iqr(session.df, column)
    print(f"IQR 异常值边界: 下界={lower:.4f}, 上界={upper:.4f}")
    print(f"异常值数量: {len(outliers)}")
    if len(outliers):
        print_df(outliers.head(session.preview_rows))
    session.record("IQR异常值检测", f"{column}: 异常值 {len(outliers)} 条")


def op_outlier_handle(session):
    session.require_data()
    cols = numeric_columns(session.df)
    if not cols:
        raise ValueError("当前数据没有数值字段。")
    column = select_columns("请选择数值字段编号: ", cols)[0]
    mode = read_choice("请选择异常值处理方式:", [
        ("mark", "标记异常值（新增标记列）"),
        ("replace", "替换为上下界（截断）"),
        ("delete", "删除异常值记录"),
    ])
    result = dp.handle_outliers_iqr(session.df, column, mode)
    apply_result(session, result, "异常值处理")


def op_zscore(session):
    session.require_data()
    cols = numeric_columns(session.df)
    if not cols:
        raise ValueError("当前数据没有数值字段。")
    column = select_columns("请选择数值字段编号: ", cols)[0]
    threshold = read_float("请输入 Z-score 阈值 (默认 3.0): ", min_value=0, default=3.0)
    result = dp.normalize_zscore(session.df, column, threshold)
    apply_result(session, result, "Z-score标准化")


def menu_clean(session):
    run_menu("数据内容清洗", [
        ("缺失值统计", lambda: op_missing_stats(session)),
        ("缺失值处理", lambda: op_missing_fill(session)),
        ("IQR异常值检测", lambda: op_iqr_detect(session)),
        ("异常值处理（标记/替换/删除）", lambda: op_outlier_handle(session)),
        ("Z-score标准化与阈值标记", lambda: op_zscore(session)),
    ])


# ---------------------------------------------------------------------------
# 统计分析
# ---------------------------------------------------------------------------

def op_descriptive(session):
    session.require_data()
    column = select_columns("请选择字段编号: ", list(session.df.columns))[0]
    stats = analysis.get_descriptive_stats(session.df, column)
    print_title(f"字段 '{column}' 描述性统计")
    if "mean" in stats:
        print(f"均值:       {stats['mean']:.6f}")
        print(f"中位数:     {stats['median']:.6f}")
        print(f"标准差:     {stats['std']:.6f}")
        print(f"极差:       {stats['range']:.6f}")
        print(f"25%分位数:  {stats['quartiles']['25%']:.6f}")
        print(f"75%分位数:  {stats['quartiles']['75%']:.6f}")
    else:
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率(%)": [round(stats["frequencies"][k] * 100, 2) for k in stats["counts"]],
        })
        print_df(table)
        print(f"众数: {stats['mode']}")
        print(f"唯一值数量: {stats['unique_count']}")
    session.record("描述性统计", f"{column}")


def op_frequency(session):
    session.require_data()
    cols = numeric_columns(session.df)
    if not cols:
        raise ValueError("当前数据没有数值字段。")
    column = select_columns("请选择数值字段编号: ", cols)[0]
    method = read_choice("请选择分箱方式:", [
        ("equal_width", "等宽分箱"),
        ("equal_frequency", "等频分箱"),
    ])
    bins = read_int("请输入分箱数量 (1-100, 默认10): ", 1, 100, default=10)
    table = analysis.frequency_distribution(session.df, column, method, bins)
    print_df(table)
    session.record("频率分布", f"{column}: {method}, {bins}箱")


def op_correlation(session):
    session.require_data()
    cols = numeric_columns(session.df)
    if len(cols) < 2:
        raise ValueError("相关性分析至少需要两个数值字段。")
    selected = select_columns("请选择两个及以上数值字段编号(逗号分隔): ", cols, multiple=True)
    if len(selected) < 2:
        raise ValueError("请至少选择两个字段。")
    method = read_choice("请选择相关系数方法:", [
        ("pearson", "Pearson 相关系数"),
        ("spearman", "Spearman 秩相关系数"),
    ])
    matrix = analysis.correlation_matrix(session.df, selected, method)
    print_title(f"{method} 相关系数矩阵")
    print_df(matrix.reset_index().rename(columns={"index": "字段"}))
    if len(selected) == 2:
        res = analysis.correlation_coefficient(session.df, selected[0], selected[1], method)
        print(f"{selected[0]} 与 {selected[1]} 的相关系数: {res['coefficient']:.6f}")
    session.record("相关性分析", f"{method}: {', '.join(selected)}")


def menu_analysis(session):
    run_menu("统计分析", [
        ("描述性统计（数值/分类）", lambda: op_descriptive(session)),
        ("数值字段频率分布", lambda: op_frequency(session)),
        ("字段相关系数分析", lambda: op_correlation(session)),
    ])


# ---------------------------------------------------------------------------
# 数据拆分与导出
# ---------------------------------------------------------------------------

def op_split_excel(session):
    session.require_data()
    field = select_columns("请选择拆分依据的分类字段编号: ", list(session.df.columns))[0]
    out_dir = read_text(f"请输入输出目录 (默认 {DEFAULT_OUTPUT_DIR}): ", allow_empty=True) or DEFAULT_OUTPUT_DIR
    rule = None
    if session.format_rule and read_yes_no("是否应用已配置的格式化规则?", default=True):
        rule = session.format_rule
    files = exporter.export_split_excel(session.df, field, out_dir, rule)
    print(f"已导出 {len(files)} 个 Excel 文件:")
    for f in files:
        print(f"  {f.file_path}  (工作表: {f.sheet_name})")
    session.record("拆分导出Excel", f"字段 {field}, 导出 {len(files)} 个文件")


def op_csv_batch(session):
    source = read_choice("请选择导出数据来源:", [
        ("split", "按分类字段拆分当前数据"),
        ("current", "导出当前工作数据为单个文件"),
        ("sheets", "批量导出已导入的全部工作表"),
    ])
    if source == "split":
        session.require_data()
        field = select_columns("请选择拆分依据的分类字段编号: ", list(session.df.columns))[0]
        frames = exporter.split_by_field(session.df, field)
    elif source == "current":
        session.require_data()
        frames = {"当前数据": session.df}
    else:
        if not session.sheets:
            raise ValueError("尚未导入任何工作表。")
        frames = {k: v for k, v in session.sheets.items()}
    delimiter = read_choice("请选择 CSV 分隔符:", [
        (",", "逗号 ,"),
        (";", "分号 ;"),
        ("\t", "Tab 制表符"),
        ("|", "竖线 |"),
    ])
    encoding = read_encoding("请输入文件编码 (默认 utf-8-sig): ")
    out_dir = read_text(f"请输入输出目录 (默认 {DEFAULT_OUTPUT_DIR}): ", allow_empty=True) or DEFAULT_OUTPUT_DIR
    rule = None
    if session.format_rule and read_yes_no("是否应用已配置的格式化规则?", default=True):
        rule = session.format_rule
    paths = exporter.export_csv_batch(frames, out_dir, delimiter, encoding, rule)
    print(f"已导出 {len(paths)} 个 CSV 文件:")
    for p in paths:
        print(f"  {p}")
    session.record("批量导出CSV", f"导出 {len(paths)} 个文件")


def menu_export(session):
    run_menu("数据拆分与导出", [
        ("按字段拆分并导出 Excel（独立文件，工作表名为字段值）", lambda: op_split_excel(session)),
        ("批量导出 CSV", lambda: op_csv_batch(session)),
    ])


# ---------------------------------------------------------------------------
# 历史记录与结果管理
# ---------------------------------------------------------------------------

def op_view_history(session):
    entries = session.history.entries
    if not entries:
        print("暂无历史记录。")
        return
    table = pd.DataFrame({
        "序号": range(1, len(entries) + 1),
        "时间": [e.timestamp.strftime(history_mod.TIME_FORMAT) for e in entries],
        "操作类型": [e.operation_type for e in entries],
        "结果摘要": [e.result_data[:60] for e in entries],
    })
    print_df(table)
    if read_yes_no("是否查看某条记录的完整结果?", default=False):
        idx = read_int(f"请输入序号 (1-{len(entries)}): ", 1, len(entries))
        print(entries[idx - 1].result_data)


def op_save_history(session):
    path = read_text(f"请输入保存路径 (默认 {DEFAULT_HISTORY_FILE}): ", allow_empty=True) or DEFAULT_HISTORY_FILE
    session.history.save(path)
    print(f"历史记录已保存到: {path}")


def op_load_history(session):
    path = read_text(f"请输入历史记录文件路径 (默认 {DEFAULT_HISTORY_FILE}): ", allow_empty=True) or DEFAULT_HISTORY_FILE
    count = session.history.load(path)
    print(f"已从文件加载 {count} 条历史记录。")


def op_save_result(session):
    session.require_data()
    path = read_text(f"请输入结果文件路径 (.xlsx/.csv, 默认 {DEFAULT_RESULT_FILE}): ",
                     allow_empty=True) or DEFAULT_RESULT_FILE
    exporter.save_dataframe(session.df, path)
    print(f"结果已保存到: {path}")
    session.record("保存结果", f"{path} ({len(session.df)}行)")


def op_load_result(session):
    path = read_text("请输入结果文件路径 (.xlsx/.csv): ").strip('"')
    df = exporter.load_dataframe(path)
    print(f"结果文件共 {len(df)} 行, {df.shape[1]} 列，预览如下:")
    print_df(df.head(session.preview_rows))
    session.record("加载结果", f"{path}")


def menu_history(session):
    run_menu("历史记录与结果管理", [
        ("查看历史记录", lambda: op_view_history(session)),
        ("保存历史记录到文件", lambda: op_save_history(session)),
        ("从文件加载历史记录", lambda: op_load_history(session)),
        ("保存当前数据为结果文件", lambda: op_save_result(session)),
        ("加载并查看结果文件", lambda: op_load_result(session)),
    ])


# ---------------------------------------------------------------------------
# 主循环
# ---------------------------------------------------------------------------

MAIN_MENU_LABELS = [
    ("数据导入", menu_import),
    ("数据格式操作", menu_format),
    ("数据内容清洗", menu_clean),
    ("统计分析", menu_analysis),
    ("数据拆分与导出", menu_export),
    ("历史记录与结果管理", menu_history),
]


def show_main_menu():
    print("\n==============================")
    print("  数据预处理与分析工具 - 主菜单")
    print("==============================")
    for i, (label, _) in enumerate(MAIN_MENU_LABELS, 1):
        print(f"{i}. {label}")
    print("0. 退出程序")
    print("提示: 在任意菜单输入 #编号 (如 #3) 可直接切换功能。")


def run():
    session = Session()
    pending = None
    while True:
        try:
            if pending is None:
                show_main_menu()
                choice = read_text("请输入功能编号: ")
            else:
                choice, pending = pending, None
            if choice == "0":
                if read_yes_no("确认退出程序吗?", default=False):
                    print("再见！")
                    return
                continue
            if choice.isdigit() and 1 <= int(choice) <= len(MAIN_MENU_LABELS):
                MAIN_MENU_LABELS[int(choice) - 1][1](session)
            else:
                print("【错误】无效的功能编号，请重新输入。")
        except NavigateSignal as sig:
            pending = sig.target
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            return
