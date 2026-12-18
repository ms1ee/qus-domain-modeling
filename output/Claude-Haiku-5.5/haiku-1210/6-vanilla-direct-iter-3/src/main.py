"""命令行数据预处理与分析工具：交互式菜单入口。"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd  # noqa: E402

from analysis import (  # noqa: E402
    correlation_matrix,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
    is_numeric_column,
    iqr_bounds,
)
from data_io import (  # noqa: E402
    get_metadata,
    is_supported_file,
    list_sheet_names,
    load_sheets,
    preview_data,
)
from data_processor import (  # noqa: E402
    DATE_FORMATS,
    DELIMITER_NAMES,
    NUMBER_MODE_NAMES,
    STRING_MODE_NAMES,
    STRING_MODES,
    apply_format_rules,
    column_to_row,
    detect_delimiter,
    format_numeric,
    handle_missing_values_fill,
    handle_outliers,
    load_mapping,
    missing_statistics,
    row_to_column,
    zscore_transform,
)
from exporter import (  # noqa: E402
    export_csv_batch,
    export_split_files,
    export_split_workbook,
    split_by_column,
)
from state import HistoryManager  # noqa: E402
from utils import (  # noqa: E402
    JumpTo,
    ask_choice,
    ask_float,
    ask_int,
    ask_menu,
    ask_multi_select,
    ask_text,
    ask_yes_no,
    print_frame,
    print_mapping,
)

MAIN_OPTIONS = [
    "数据导入",
    "数据格式操作",
    "数据内容清洗",
    "统计分析",
    "数据拆分与导出",
    "历史记录",
]
DEFAULT_EXPORT_DIR = os.path.join("outputs", "exports")
DEFAULT_CSV_DIR = os.path.join("outputs", "csv")


class AppState:
    """应用程序状态：已导入的工作表、当前工作表、格式化规则与历史记录。"""

    def __init__(self):
        self.source_path = None
        self.sheet_names = []
        self.workbooks = {}
        self.current = None
        self.format_rules = []
        self.apply_rules_on_export = True
        self.history = HistoryManager()

    @property
    def df(self):
        if self.current is None:
            return None
        return self.workbooks.get(self.current)

    def require_data(self):
        if self.df is None:
            print("尚未导入数据，请先在【数据导入】中选择Excel文件。")
            return False
        return True

    def unique_name(self, base):
        name = base
        index = 2
        while name in self.workbooks:
            name = f"{base}_{index}"
            index += 1
        return name

    def set_current_df(self, df):
        self.workbooks[self.current] = df

    def add_derived(self, df, operation):
        name = self.unique_name(f"{self.current}_{operation}")
        self.workbooks[name] = df
        self.current = name
        return name

    def record(self, operation, summary, df=None):
        record = self.history.add_record(operation, summary, df)
        print(f"（已记录历史，编号 {record['id']}）")


# ---------------------------------------------------------------------------
# 通用辅助
# ---------------------------------------------------------------------------

def run_menu(title, entries, state, back_label="返回上级菜单"):
    """运行子菜单循环。entries 为 (标签或标签函数, 动作函数) 列表。"""
    while True:
        labels = [label(state) if callable(label) else label for label, _ in entries]
        choice = ask_menu(title, labels, back_label)
        if choice == 0:
            return
        action = entries[choice - 1][1]
        try:
            action(state)
        except JumpTo:
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")


def with_data(function):
    """装饰需要当前数据的动作：未导入数据时给出提示。"""
    def wrapper(state):
        if not state.require_data():
            return None
        return function(state)
    wrapper.__name__ = function.__name__
    return wrapper


def pick_column(df, title, numeric=False):
    columns = [column for column in df.columns if not numeric or is_numeric_column(df, column)]
    if not columns:
        raise ValueError("没有符合条件的字段")
    return ask_choice(title, columns)


def describe_rule(rule):
    operation = rule["op"]
    column = rule["column"]
    if operation == "enum":
        return f"枚举替换  字段={column}  映射数={len(rule['mapping'])}"
    if operation == "number":
        return (f"数值格式化  字段={column}  小数位={rule['decimals']}  "
                f"方式={NUMBER_MODE_NAMES[rule['mode']]}")
    if operation == "date":
        return f"日期标准化  字段={column}  格式={rule['date_format']}"
    if operation == "string":
        return f"字符串处理  字段={column}  方式={STRING_MODE_NAMES[rule['mode']]}"
    return f"未知规则  字段={column}"


def add_format_rule(state, rule, description):
    """预览格式化规则效果，并选择仅加入导出规则或直接应用到当前数据。"""
    preview = apply_format_rules(state.df, [rule])
    print("规则效果预览（前10行）：")
    print_frame(preview[[rule["column"]]], 10)
    if ask_yes_no("是否同时将该规则直接应用到当前工作表数据？", default=False):
        state.set_current_df(preview)
        state.record("格式化", description, None)
    else:
        state.format_rules.append(rule)
        state.record("格式化规则", f"{description}（已加入导出规则）", None)
        print("规则已加入格式化规则列表，导出时可生效。")


def _export_transform(state):
    if state.apply_rules_on_export and state.format_rules:
        rules = list(state.format_rules)
        return lambda frame: apply_format_rules(frame, rules)
    return None


# ---------------------------------------------------------------------------
# 数据导入
# ---------------------------------------------------------------------------

def do_select_file(state):
    while True:
        raw = ask_text("请输入Excel文件路径（直接回车取消）", allow_empty=True)
        if raw == "":
            return
        path = raw.strip('"').strip("'")
        if is_supported_file(path):
            break
        print("文件不存在或格式不是 .xlsx/.xls，请重新输入。")
    sheets = list_sheet_names(path)
    print(f"识别到 {len(sheets)} 个工作表：{', '.join(sheets)}")
    selected = ask_multi_select("请选择要导入的工作表", sheets, allow_all=True)
    state.workbooks = load_sheets(path, selected)
    state.current = selected[0]
    state.source_path = path
    state.sheet_names = sheets
    print(f"已导入 {len(selected)} 个工作表，当前工作表：{state.current}")
    state.record("数据导入", f"{path}: {', '.join(selected)}")


def do_choose_sheets(state):
    if not state.source_path:
        raise ValueError("请先选择Excel文件")
    sheets = list_sheet_names(state.source_path)
    selected = ask_multi_select("请选择要加载的工作表", sheets, allow_all=True)
    to_load = [name for name in selected if name not in state.workbooks]
    if to_load:
        state.workbooks.update(load_sheets(state.source_path, to_load))
    state.current = selected[0]
    print(f"当前工作表：{state.current}")


def do_metadata(state):
    df = state.df
    print(f"当前工作表：{state.current}  行数：{len(df)}  列数：{len(df.columns)}")
    print_frame(get_metadata(df), max_rows=500)


def do_preview(state):
    n = ask_int("请输入预览行数", default=10, min_value=1, max_value=10000)
    print_frame(preview_data(state.df, n), max_rows=n)


def do_switch_sheet(state):
    names = list(state.workbooks.keys())
    if len(names) < 2:
        print("当前仅有一个可用工作表。")
        return
    state.current = ask_choice("请选择要切换到的工作表", names)
    print(f"已切换到：{state.current}")


def do_status(state):
    print(f"源文件：{state.source_path or '（无）'}")
    print(f"已加载的工作表：{', '.join(state.workbooks.keys()) or '（无）'}")
    print(f"当前工作表：{state.current or '（无）'}")
    if state.df is not None:
        print(f"当前数据规模：{len(state.df)} 行 × {len(state.df.columns)} 列")
    print(f"已配置的格式化规则数：{len(state.format_rules)}")


def menu_import(state):
    run_menu("数据导入", [
        ("选择Excel文件", do_select_file),
        ("选择工作表（单个或批量）", do_choose_sheets),
        ("查看数据元数据", with_data(do_metadata)),
        ("数据预览", with_data(do_preview)),
        ("切换当前工作表", with_data(do_switch_sheet)),
        ("查看当前状态", do_status),
    ], state)


# ---------------------------------------------------------------------------
# 数据格式操作
# ---------------------------------------------------------------------------

def do_row_to_column(state):
    df = state.df
    key = pick_column(df, "请选择聚合关键字段（分组依据）")
    value_candidates = [column for column in df.columns if column != key]
    if not value_candidates:
        raise ValueError("没有可用的值字段")
    value = ask_choice("请选择需要合并的值字段", value_candidates)
    connector = ask_text("请输入中间连接符", default=",")
    prefix = ask_text("请输入前缀文本（可留空）", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可留空）", allow_empty=True)
    result = row_to_column(df, key, value, connector, prefix, suffix)
    state.add_derived(result, "行转列")
    print_frame(result, 20)
    state.record("行转列", f"关键字段={key}, 值字段={value}, 连接符={connector}, 结果行数={len(result)}", result)


def do_column_to_row(state):
    df = state.df
    column = pick_column(df, "请选择需要拆分的字段")
    detected = detect_delimiter(df[column])
    print(f"自动识别的分隔符：{DELIMITER_NAMES[detected]}")
    index = ask_int("请选择分隔符：1.自动识别 2.逗号 3.分号 4.空格 5.制表符", default=1, min_value=1, max_value=5)
    delimiter = [detected, ",", ";", " ", "\t"][index - 1]
    quote_index = ask_int("请选择文本标记：1.不标记 2.单引号 3.双引号", default=1, min_value=1, max_value=3)
    quote = ["none", "single", "double"][quote_index - 1]
    connector = None
    if ask_yes_no("是否将拆分后的内容以连接符合并回同一单元格（否则逐行展开）", default=False):
        connector = ask_text("请输入连接符", default=",")
    prefix = ask_text("请输入前缀文本（可留空）", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可留空）", allow_empty=True)
    result = column_to_row(df, column, delimiter, quote, prefix, suffix, connector)
    state.add_derived(result, "列转行")
    print_frame(result, 20)
    state.record("列转行", f"字段={column}, 分隔符={DELIMITER_NAMES[delimiter]}, 标记={quote}, 结果行数={len(result)}", result)


def do_enum_replace(state):
    df = state.df
    column = pick_column(df, "请选择需要替换枚举值的字段")
    path = ask_text("请输入映射文件路径（xlsx/xls/csv，第一列原值，第二列替换值）")
    mapping = load_mapping(path.strip('"'))
    rule = {"op": "enum", "column": column, "mapping": mapping}
    add_format_rule(state, rule, f"枚举替换 字段={column}")


def do_number_format(state):
    df = state.df
    column = pick_column(df, "请选择需要格式化的数值字段", numeric=True)
    decimals = ask_int("请输入小数位数", default=2, min_value=0, max_value=15)
    index = ask_int("请选择数值格式：1.固定小数位 2.百分比 3.科学计数法", default=1, min_value=1, max_value=3)
    mode = ["fixed", "percent", "scientific"][index - 1]
    format_numeric(df.head(1), column, decimals, mode)  # 校验参数有效性
    rule = {"op": "number", "column": column, "decimals": decimals, "mode": mode}
    add_format_rule(state, rule, f"数值格式化 字段={column} 小数位={decimals} 方式={NUMBER_MODE_NAMES[mode]}")


def do_date_standardize(state):
    df = state.df
    column = pick_column(df, "请选择需要标准化的日期字段")
    index = ask_int("请选择日期格式：1.ISO 8601日期(YYYY-MM-DD) 2.ISO 8601日期时间 3.自定义格式", default=1, min_value=1, max_value=3)
    if index == 1:
        date_format = "iso"
    elif index == 2:
        date_format = "iso_datetime"
    else:
        date_format = ask_text("请输入自定义格式（如 %Y/%m/%d）")
        try:
            datetime.datetime(2000, 1, 2, 3, 4, 5).strftime(date_format)
        except ValueError:
            raise ValueError("自定义日期格式不合法")
    rule = {"op": "date", "column": column, "date_format": date_format}
    add_format_rule(state, rule, f"日期标准化 字段={column} 格式={DATE_FORMATS.get(date_format, date_format)}")


def do_string_process(state):
    df = state.df
    column = pick_column(df, "请选择需要处理的字符串字段")
    labels = [STRING_MODE_NAMES[mode] for mode in STRING_MODES]
    index = ask_int("请选择字符串处理方式：\n" + "\n".join(f"  {i}. {label}" for i, label in enumerate(labels, 1)),
                    default=1, min_value=1, max_value=len(STRING_MODES))
    mode = STRING_MODES[index - 1]
    rule = {"op": "string", "column": column, "mode": mode}
    add_format_rule(state, rule, f"字符串处理 字段={column} 方式={STRING_MODE_NAMES[mode]}")


def do_manage_rules(state):
    if not state.format_rules:
        print("当前没有已配置的格式化规则。")
        return
    for index, rule in enumerate(state.format_rules, 1):
        print(f"  {index}. {describe_rule(rule)}")
    if ask_yes_no("是否清空所有格式化规则？", default=False):
        state.format_rules = []
        print("已清空格式化规则。")


def menu_format(state):
    run_menu("数据格式操作", [
        ("行转列（聚合）", with_data(do_row_to_column)),
        ("列转行（逐行展开/连接）", with_data(do_column_to_row)),
        ("枚举值替换（映射表）", with_data(do_enum_replace)),
        ("数值格式化规则", with_data(do_number_format)),
        ("日期标准化规则", with_data(do_date_standardize)),
        ("字符串处理规则", with_data(do_string_process)),
        ("查看/清空已配置的格式化规则", do_manage_rules),
    ], state)


# ---------------------------------------------------------------------------
# 数据内容清洗
# ---------------------------------------------------------------------------

def do_missing_stats(state):
    field_df, record_df = missing_statistics(state.df)
    print("按字段统计：")
    print_frame(field_df, 500)
    print("\n按记录统计（缺失字段数分布）：")
    print_frame(record_df, 500)


def do_missing_handle(state):
    df = state.df
    column = pick_column(df, "请选择需要处理缺失值的字段")
    options = [
        ("删除含缺失值的记录", "drop"),
        ("均值填充", "mean"),
        ("中位数填充", "median"),
        ("众数填充", "mode"),
        ("自定义值填充", None),
    ]
    index = ask_menu("请选择缺失值处理方式", [label for label, _ in options], back_label="取消")
    if index == 0:
        return
    _, method = options[index - 1]
    if method is None:
        method = ask_text("请输入自定义填充值")
    before = int(df[column].isna().sum())
    result = handle_missing_values_fill(df, column, method)
    state.set_current_df(result)
    print(f"字段 {column} 原缺失 {before} 个，处理后数据共 {len(result)} 行。")
    state.record("缺失值处理", f"字段={column}, 方式={method}, 原缺失数={before}", None)


def do_outlier_detect(state):
    df = state.df
    column = pick_column(df, "请选择需要检测异常值的数值字段", numeric=True)
    lower, upper = iqr_bounds(df[column])
    outliers = detect_outliers_iqr(df, column)
    print(f"IQR 正常范围：[{lower:.4f}, {upper:.4f}]")
    print(f"检测到异常值 {len(outliers)} 条（占比 {len(outliers) / len(df) * 100 if len(df) else 0:.2f}%）")
    print_frame(outliers, 20)
    state.record("异常值检测", f"字段={column}, 异常值数量={len(outliers)}", None)


def do_outlier_handle(state):
    df = state.df
    column = pick_column(df, "请选择需要处理异常值的数值字段", numeric=True)
    index = ask_menu("请选择异常值处理方式", ["标记异常值（新增标记列）", "替换异常值为非异常中位数"], back_label="取消")
    if index == 0:
        return
    action = "mark" if index == 1 else "replace"
    result = handle_outliers(df, column, action)
    state.set_current_df(result)
    print("异常值处理完成。")
    print_frame(result, 10)
    state.record("异常值处理", f"字段={column}, 方式={'标记' if action == 'mark' else '替换'}", None)


def do_zscore(state):
    df = state.df
    column = pick_column(df, "请选择需要进行 Z-score 转换的数值字段", numeric=True)
    threshold = ask_float("请输入 Z-score 异常阈值（大于0）", default=3.0, min_value=0.0)
    if threshold <= 0:
        raise ValueError("阈值必须大于 0")
    result = zscore_transform(df, column, threshold)
    state.set_current_df(result)
    print("Z-score 转换完成，已新增 Z 分数列与 Z 异常标记列。")
    print_frame(result, 10)
    state.record("Z-score转换", f"字段={column}, 阈值={threshold}", None)


def menu_cleaning(state):
    run_menu("数据内容清洗", [
        ("缺失值统计", with_data(do_missing_stats)),
        ("缺失值处理（删除/填充）", with_data(do_missing_handle)),
        ("异常值检测（IQR）", with_data(do_outlier_detect)),
        ("异常值处理（标记/替换）", with_data(do_outlier_handle)),
        ("Z-score 标准化转换", with_data(do_zscore)),
    ], state)


# ---------------------------------------------------------------------------
# 统计分析
# ---------------------------------------------------------------------------

def do_descriptive(state):
    df = state.df
    column = pick_column(df, "请选择需要统计的字段")
    stats = get_descriptive_stats(df, column)
    if "mean" in stats:
        print(f"字段 {column} 的描述统计（数值型）：")
        print_mapping(stats)
    else:
        print(f"字段 {column} 的统计（分类型）：")
        print(f"  唯一值数量: {stats['unique_count']}")
        print(f"  众数: {stats['mode']}")
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率(%)": [round(stats["frequencies"][key] * 100, 2) for key in stats["counts"]],
        })
        print_frame(table, 200)
    state.record("描述统计", f"字段={column}", None)


def do_frequency(state):
    df = state.df
    column = pick_column(df, "请选择需要分箱的数值字段", numeric=True)
    index = ask_int("请选择分箱方式：1.等宽分箱 2.等频分箱", default=1, min_value=1, max_value=2)
    method = "width" if index == 1 else "freq"
    bins = ask_int("请输入分箱数", default=10, min_value=2, max_value=100)
    result = frequency_distribution(df, column, bins, method)
    print_frame(result, 200)
    state.record("频数分布", f"字段={column}, 方式={method}, 分箱数={bins}", result)


def do_correlation(state):
    df = state.df
    numeric_columns = [column for column in df.columns if is_numeric_column(df, column)]
    if len(numeric_columns) < 2:
        raise ValueError("数值字段不足两个，无法计算相关系数")
    selected = ask_multi_select("请选择参与相关分析的数值字段（至少两个）", numeric_columns, allow_all=True)
    if len(selected) < 2:
        raise ValueError("请至少选择两个数值字段")
    index = ask_int("请选择相关系数方法：1.Pearson 2.Spearman", default=1, min_value=1, max_value=2)
    method = "pearson" if index == 1 else "spearman"
    result = correlation_matrix(df, selected, method)
    result_frame = result.reset_index().rename(columns={"index": "字段"})
    print_frame(result_frame, 200)
    state.record("相关系数", f"方法={method}, 字段={', '.join(selected)}", result_frame)


def menu_stats(state):
    run_menu("统计分析", [
        ("描述性统计（单字段）", with_data(do_descriptive)),
        ("频数分布（分箱）", with_data(do_frequency)),
        ("相关系数矩阵", with_data(do_correlation)),
    ], state)


# ---------------------------------------------------------------------------
# 数据拆分与导出
# ---------------------------------------------------------------------------

def do_split_preview(state):
    df = state.df
    column = pick_column(df, "请选择拆分字段")
    groups = split_by_column(df, column)
    table = pd.DataFrame({
        "字段值": list(groups.keys()),
        "记录数": [len(subset) for subset in groups.values()],
    })
    print_frame(table, 500)
    state.record("拆分预览", f"字段={column}, 分组数={len(groups)}", None)


def do_export_workbook(state):
    df = state.df
    column = pick_column(df, "请选择拆分字段")
    groups = split_by_column(df, column)
    default_path = os.path.join(DEFAULT_EXPORT_DIR, f"split_{sanitize_for_name(column)}.xlsx")
    path = ask_text("请输入导出Excel文件路径", default=default_path)
    mapping = export_split_workbook(groups, path, _export_transform(state))
    print(f"已导出到：{path}")
    for original, sheet in mapping:
        print(f"  字段值 {original} -> 工作表 {sheet}")
    state.record("导出多工作表Excel", f"字段={column}, 文件={path}, 工作表数={len(mapping)}", None)


def do_export_files(state):
    df = state.df
    column = pick_column(df, "请选择拆分字段")
    groups = split_by_column(df, column)
    default_folder = os.path.join(DEFAULT_EXPORT_DIR, f"files_{sanitize_for_name(column)}")
    folder = ask_text("请输入导出目录", default=default_folder)
    paths = export_split_files(groups, folder, _export_transform(state))
    for path in paths:
        print(f"  已生成：{path}")
    state.record("导出独立Excel文件", f"字段={column}, 目录={folder}, 文件数={len(paths)}", None)


def do_export_csv(state):
    df = state.df
    column = pick_column(df, "请选择拆分字段")
    groups = split_by_column(df, column)
    index = ask_int("请选择CSV分隔符：1.逗号 2.分号 3.制表符", default=1, min_value=1, max_value=3)
    delimiter = [",", ";", "\t"][index - 1]
    encoding = ask_text("请输入文件编码", default="utf-8-sig")
    default_folder = os.path.join(DEFAULT_CSV_DIR, f"csv_{sanitize_for_name(column)}")
    folder = ask_text("请输入导出目录", default=default_folder)
    paths = export_csv_batch(groups, folder, delimiter, encoding, _export_transform(state))
    for path in paths:
        print(f"  已生成：{path}")
    state.record("批量导出CSV", f"字段={column}, 目录={folder}, 编码={encoding}, 文件数={len(paths)}", None)


def do_toggle_rules_on_export(state):
    state.apply_rules_on_export = not state.apply_rules_on_export
    status = "是" if state.apply_rules_on_export else "否"
    print(f"导出时应用格式化规则：{status}")


def sanitize_for_name(text):
    return "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in str(text))[:40] or "data"


def menu_export(state):
    run_menu("数据拆分与导出", [
        ("按字段拆分预览", with_data(do_split_preview)),
        ("导出为多工作表Excel", with_data(do_export_workbook)),
        ("导出为独立Excel文件（每个字段值一个文件）", with_data(do_export_files)),
        ("批量导出CSV", with_data(do_export_csv)),
        (lambda st: f"导出时应用格式化规则（当前：{'是' if st.apply_rules_on_export else '否'}）", do_toggle_rules_on_export),
    ], state)


# ---------------------------------------------------------------------------
# 历史记录
# ---------------------------------------------------------------------------

def do_show_history(state):
    records = state.history.records
    if not records:
        print("暂无历史记录。")
        return
    table = pd.DataFrame([
        {
            "编号": record["id"],
            "时间": record["time"],
            "操作": record["operation"],
            "摘要": record["summary"],
            "结果文件": record["result_path"] or "",
        }
        for record in records
    ])
    print_frame(table, 500)


def do_save_current_result(state):
    if not state.require_data():
        return
    summary = ask_text("请输入结果描述", default=f"{state.current} 当前数据")
    state.history.add_record("手动保存结果", summary, df=state.df)
    print("当前数据已保存为历史结果。")


def do_load_history_result(state):
    record_id = ask_int("请输入要加载的历史记录编号", min_value=1)
    frame = state.history.load_result(record_id)
    name = state.unique_name(f"历史结果_{record_id}")
    state.workbooks[name] = frame
    state.current = name
    print(f"已加载为工作表：{name}")
    print_frame(frame, 10)


def do_view_history_result(state):
    record_id = ask_int("请输入要查看的历史记录编号", min_value=1)
    frame = state.history.load_result(record_id)
    rows = ask_int("请输入显示行数", default=10, min_value=1, max_value=10000)
    print_frame(frame, rows)


def do_save_history_file(state):
    default_path = os.path.join("outputs", "history.json")
    path = ask_text("请输入保存路径", default=default_path)
    saved = state.history.save_history(path)
    print(f"历史记录已保存到：{saved}")


def do_load_history_file(state):
    path = ask_text("请输入历史记录文件路径（JSON）")
    count = state.history.load_history(path.strip('"'))
    print(f"已加载 {count} 条历史记录。")


def menu_history(state):
    run_menu("历史记录", [
        ("查看历史操作记录", do_show_history),
        ("将当前数据保存为历史结果", with_data(do_save_current_result)),
        ("加载历史结果为工作表", do_load_history_result),
        ("查看历史结果数据", do_view_history_result),
        ("保存历史记录到文件", do_save_history_file),
        ("从文件加载历史记录", do_load_history_file),
    ], state)


# ---------------------------------------------------------------------------
# 主程序
# ---------------------------------------------------------------------------

HANDLERS = {
    1: menu_import,
    2: menu_format,
    3: menu_cleaning,
    4: menu_stats,
    5: menu_export,
    6: menu_history,
}


def main():
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具。")
    pending = None
    while True:
        if pending is None:
            try:
                choice = ask_menu("主菜单", MAIN_OPTIONS, back_label="退出程序")
            except JumpTo as jump:
                choice = jump.target
            if choice == 0:
                break
        else:
            choice, pending = pending, None
        handler = HANDLERS.get(choice)
        if handler is None:
            print("无效的功能编号，请重新输入。")
            continue
        try:
            handler(state)
        except JumpTo as jump:
            pending = jump.target
        except Exception as exc:
            print(f"操作失败：{exc}")
    print("感谢使用，再见！")


if __name__ == "__main__":
    main()
