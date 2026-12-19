"""命令行数据预处理与分析工具：程序入口与交互式菜单。"""
import os
import re

import pandas as pd

from analysis import (
    calculate_correlation,
    correlation_matrix,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
    get_iqr_bounds,
    mark_outliers_iqr,
    zscore_normalize,
)
from cli_utils import (
    BackToMain,
    QuitProgram,
    SwitchFunction,
    ask,
    ask_choice,
    ask_float,
    ask_int,
    ask_optional_int,
    ask_text,
    ask_yes_no,
    print_table,
)
from data_io import (
    build_field_metadata,
    classify_field,
    fields_of_kind,
    get_sheet_names,
    load_sheets,
    open_data_file,
    preview_rows,
    sheet_summary,
)
from data_processor import (
    apply_formatting_rule,
    apply_value_mapping,
    column_to_row,
    delete_missing_records,
    fill_custom_value,
    format_numeric_column,
    handle_missing_values_fill,
    missing_value_report,
    parse_mapping_text,
    process_string_column,
    row_to_column,
    standardize_dates,
)
from exporter import (
    export_split_csv,
    export_split_excel,
    split_by_field,
    validate_delimiter,
    validate_encoding,
)
from history import (
    OperationHistory,
    list_saved_results,
    load_history_file,
    load_result_table,
    save_history_file,
    save_result_table,
)
from models import FormattingRule

OUTPUT_DIR = os.path.join(os.getcwd(), "output")
HISTORY_FILE = os.path.join(OUTPUT_DIR, "history.json")

MAIN_MENU_ITEMS = [
    "数据导入",
    "数据格式操作",
    "数据内容清洗",
    "统计分析",
    "数据拆分与导出",
    "操作历史",
]

DATE_CHOICES = [
    ("date", "ISO 8601 日期格式 (YYYY-MM-DD)"),
    ("datetime", "ISO 8601 日期时间格式 (YYYY-MM-DDTHH:MM:SS)"),
]
STRING_CHOICES = [
    ("upper", "转换为大写"),
    ("lower", "转换为小写"),
    ("title", "首字母大写"),
    ("space", "去除所有空格"),
    ("special", "过滤特殊字符"),
]


class AppState:
    """程序运行期间的全局状态。"""

    def __init__(self):
        self.data_file = None
        self.sheet_names = []
        self.selected = []
        self.datasets = {}
        self.active_sheet = None
        self.preview_rows = 10
        self.formatting_rule = FormattingRule()
        self.history = OperationHistory()
        self.last_result = None

    def has_data(self) -> bool:
        return self.active_sheet is not None and self.active_sheet in self.datasets

    def active_df(self) -> pd.DataFrame:
        return self.datasets[self.active_sheet]

    def set_active_df(self, df: pd.DataFrame) -> None:
        self.datasets[self.active_sheet] = df


# ---------------------------------------------------------------- 通用辅助

def require_data(state: AppState) -> bool:
    if not state.has_data():
        print("提示：请先在“数据导入”中导入Excel文件并选择工作表。")
        return False
    return True


def print_section(title: str) -> None:
    print(f"\n--- {title} ---")


def choose_columns(columns, prompt: str, multiple: bool = False):
    """选择字段：支持编号或字段名，多选时使用逗号分隔。"""
    columns = list(columns)
    if not columns:
        raise ValueError("没有可选择的字段。")
    print("可选字段：")
    for index, column in enumerate(columns, 1):
        print(f"  {index}. {column}")
    while True:
        raw = ask(prompt)
        tokens = [token.strip() for token in re.split(r"[,，]", raw) if token.strip()]
        if not tokens:
            print("输入无效：请至少选择一个字段。")
            continue
        if not multiple and len(tokens) > 1:
            print("输入无效：只能选择一个字段。")
            continue
        selected = []
        error = None
        for token in tokens:
            if token.isdigit() and 1 <= int(token) <= len(columns):
                column = columns[int(token) - 1]
            else:
                matches = [item for item in columns if str(item) == token]
                if not matches:
                    error = f"输入无效：'{token}' 不是有效的字段编号或名称。"
                    break
                column = matches[0]
            if column not in selected:
                selected.append(column)
        if error:
            print(error)
            continue
        return selected if multiple else selected[0]


def parse_index_selection(raw: str, names: list) -> list:
    """解析工作表编号输入，支持 all。"""
    if raw.lower() == "all":
        return list(names)
    tokens = [token for token in re.split(r"[,，\s]+", raw) if token]
    if not tokens:
        raise ValueError("请输入工作表编号。")
    chosen = []
    for token in tokens:
        if not token.isdigit() or not (1 <= int(token) <= len(names)):
            raise ValueError(f"工作表编号 '{token}' 无效，请输入 1-{len(names)} 之间的编号。")
        name = names[int(token) - 1]
        if name not in chosen:
            chosen.append(name)
    return chosen


def commit_result(state: AppState, result: pd.DataFrame, operation: str) -> None:
    """统一处理处理结果：预览、替换当前数据、可选保存、记录历史。"""
    print("\n结果预览（前10行）：")
    print_table(result.head(10))
    state.last_result = result
    if ask_yes_no("是否用该结果替换当前工作表数据？[Y/n]: ", default=True):
        state.set_active_df(result)
        print("已替换当前工作表数据。")
    path = ""
    if ask_yes_no("是否将结果保存为Excel文件？[y/N]: ", default=False):
        path = save_result_table(result, OUTPUT_DIR, operation)
        print(f"结果已保存：{path}")
    state.history.add(operation, path)


def run_action(func) -> None:
    """执行子菜单动作；业务错误以中文提示，控制指令继续向上传递。"""
    try:
        func()
    except (BackToMain, QuitProgram, SwitchFunction, EOFError):
        raise
    except Exception as exc:
        print(f"操作失败：{exc}")


def run_submenu(title: str, actions: list) -> None:
    """通用子菜单循环。actions 为 [(说明, 无参函数), ...]。"""
    while True:
        print(f"\n===== {title} =====")
        for index, (label, _) in enumerate(actions, 1):
            print(f"  {index}. {label}")
        print("  0. 返回主菜单")
        print("（提示：输入 b 返回主菜单；输入 #编号 直接切换功能；输入 q 退出程序）")
        choice = ask_int("请选择操作编号：", minimum=0, maximum=len(actions))
        if choice == 0:
            return
        run_action(actions[choice - 1][1])


# ---------------------------------------------------------------- 1. 数据导入

def action_open_file(state: AppState) -> None:
    raw = ask_text("请输入Excel文件路径(.xlsx/.xls)：")
    path = raw.strip().strip('"').strip("'")
    data_file = open_data_file(path)
    names = get_sheet_names(data_file.file_path)
    state.data_file = data_file
    state.sheet_names = names
    state.datasets = {}
    state.selected = []
    state.active_sheet = None
    print(f"文件导入成功：{data_file.file_name}，共 {len(names)} 个工作表。")
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    state.history.add("数据导入", data_file.file_path)


def action_select_sheets(state: AppState) -> None:
    if state.data_file is None:
        print("提示：请先选择Excel文件。")
        return
    names = state.sheet_names
    print("工作表列表：")
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    raw = ask_text("请输入要导入的工作表编号（多个用逗号分隔，输入 all 表示全部）：")
    chosen = parse_index_selection(raw, names)
    datasets = load_sheets(state.data_file.file_path, chosen)
    state.datasets = datasets
    state.selected = chosen
    state.active_sheet = chosen[0]
    for name in chosen:
        summary = sheet_summary(name, datasets[name])
        print(f"已导入工作表 '{name}'：{summary['rowCount']} 行 × {summary['columnCount']} 列")
    print(f"当前工作表：{state.active_sheet}")
    state.history.add("工作表导入", state.data_file.file_path)


def action_switch_sheet(state: AppState) -> None:
    if len(state.selected) <= 1:
        print("提示：当前仅导入了一个工作表，无需切换。")
        return
    choices = [(name, name) for name in state.selected]
    print("已导入的工作表：")
    state.active_sheet = ask_choice("请选择当前工作表：", choices, default=state.active_sheet)
    print(f"当前工作表：{state.active_sheet}")


def action_metadata(state: AppState) -> None:
    if not require_data(state):
        return
    for name in state.selected:
        summary = sheet_summary(name, state.datasets[name])
        print(f"工作表 '{name}'：{summary['rowCount']} 行 × {summary['columnCount']} 列")
    print_section(f"工作表 [{state.active_sheet}] 字段元信息")
    print_table(build_field_metadata(state.active_df()))


def action_preview(state: AppState) -> None:
    if not require_data(state):
        return
    n = ask_int(f"请输入预览行数（直接回车默认 {state.preview_rows}）：",
                default=state.preview_rows, minimum=1)
    state.preview_rows = n
    print_table(preview_rows(state.active_df(), n))


def import_menu(state: AppState) -> None:
    run_submenu("数据导入", [
        ("选择Excel文件", lambda: action_open_file(state)),
        ("选择/批量导入工作表", lambda: action_select_sheets(state)),
        ("切换当前工作表", lambda: action_switch_sheet(state)),
        ("查看数据元信息", lambda: action_metadata(state)),
        ("数据预览", lambda: action_preview(state)),
    ])


# ---------------------------------------------------------------- 2. 数据格式操作

def action_row_to_column(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.active_df()
    key = choose_columns(df.columns, "请选择聚合键字段（编号或名称）：")
    value = choose_columns(df.columns, "请选择值字段（编号或名称）：")
    delimiter = ask_text("请输入分隔符（直接回车使用逗号）：", allow_empty=True, strip=False) or ","
    validate_delimiter(delimiter)
    connector = ask_text("请输入中间连接符（可留空）：", allow_empty=True, strip=False)
    prefix = ask_text("请输入前缀文本（可留空）：", allow_empty=True, strip=False)
    suffix = ask_text("请输入后缀文本（可留空）：", allow_empty=True, strip=False)
    result = row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    commit_result(state, result, "行转列")


def action_column_to_row(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.active_df()
    columns = choose_columns(df.columns, "请选择要转换的字段（多个用逗号分隔）：", multiple=True)
    marking = ask_choice("请选择文本标记方式：", [
        ("single", "单引号标记"),
        ("double", "双引号标记"),
        ("none", "不加标记"),
    ])
    connector = ask_text("请输入中间连接符（可留空，分隔符固定为逗号）：", allow_empty=True, strip=False)
    prefix = ask_text("请输入前缀文本（可留空）：", allow_empty=True, strip=False)
    suffix = ask_text("请输入后缀文本（可留空）：", allow_empty=True, strip=False)
    result = column_to_row(df, columns, connector, prefix, suffix, marking)
    commit_result(state, result, "列转行")


def action_value_mapping(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.active_df()
    column = choose_columns(df.columns, "请选择要映射的字段（编号或名称）：")
    raw = ask_text("请输入映射关系（格式：原值=新值，多组用分号或逗号分隔）：")
    mapping = parse_mapping_text(raw)
    result = apply_value_mapping(df, column, mapping)
    commit_result(state, result, "枚举值替换")


def action_numeric_format(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.active_df()
    numeric_fields = fields_of_kind(df, "numerical")
    if not numeric_fields:
        print("提示：当前工作表没有数值型字段。")
        return
    column = choose_columns(numeric_fields, "请选择要格式化的数值字段：")
    decimal_places = ask_optional_int("请输入小数位数(0-10，直接回车不设置)：", 0, 10)
    percentage = ask_yes_no("是否转换为百分比格式？[y/N]: ", default=False)
    scientific = ask_yes_no("是否使用科学计数法？[y/N]: ", default=False)
    result = format_numeric_column(df, column, decimal_places, percentage, scientific)
    commit_result(state, result, "数值格式化")


def action_date_standardize(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.active_df()
    date_fields = fields_of_kind(df, "date")
    if not date_fields:
        print("提示：当前工作表没有日期型字段。")
        return
    column = choose_columns(date_fields, "请选择要标准化的日期字段：")
    date_format = ask_choice("请选择日期输出格式：", DATE_CHOICES)
    result = standardize_dates(df, column, date_format)
    commit_result(state, result, "日期标准化")


def action_string_process(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.active_df()
    text_fields = [column for column in df.columns if classify_field(df[column]) == "text"]
    if not text_fields:
        print("提示：当前工作表没有文本型字段。")
        return
    column = choose_columns(text_fields, "请选择要处理的文本字段：")
    mode = ask_choice("请选择字符串处理方式：", STRING_CHOICES)
    result = process_string_column(df, column, mode)
    commit_result(state, result, "字符串处理")


def format_menu(state: AppState) -> None:
    run_submenu("数据格式操作", [
        ("行转列", lambda: action_row_to_column(state)),
        ("列转行（逗号分隔，可选文本标记）", lambda: action_column_to_row(state)),
        ("枚举值替换", lambda: action_value_mapping(state)),
        ("数值格式化", lambda: action_numeric_format(state)),
        ("日期标准化（ISO 8601）", lambda: action_date_standardize(state)),
        ("字符串处理", lambda: action_string_process(state)),
    ])


# ---------------------------------------------------------------- 3. 数据内容清洗

def action_missing_stats(state: AppState) -> None:
    if not require_data(state):
        return
    report = missing_value_report(state.active_df())
    print_section("缺失值统计（按记录维度）")
    print(f"总记录数：{report['totalRecords']}")
    print(f"含缺失值的记录数：{report['missingRecordCount']}")
    print(f"缺失记录比例：{report['missingRatio']:.2%}")


def action_missing_handle(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.active_df()
    method = ask_choice("请选择缺失值处理方式：", [
        ("delete", "删除含缺失值的记录"),
        ("mean", "均值填充（仅数值字段）"),
        ("median", "中位数填充（仅数值字段）"),
        ("mode", "众数填充（仅数值字段）"),
        ("custom", "自定义值填充（仅数值字段）"),
    ])
    if method == "delete":
        result = delete_missing_records(df)
    else:
        numeric_fields = fields_of_kind(df, "numerical")
        if not numeric_fields:
            print("提示：当前工作表没有数值型字段，无法进行填充。")
            return
        column = choose_columns(numeric_fields, "请选择要填充的数值字段：")
        if method == "custom":
            value = ask_text("请输入自定义填充值（数值）：")
            result = fill_custom_value(df, column, value)
        else:
            result = handle_missing_values_fill(df, column, method)
    commit_result(state, result, "缺失值处理")


def action_outlier_detect(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.active_df()
    numeric_fields = fields_of_kind(df, "numerical")
    if not numeric_fields:
        print("提示：当前工作表没有数值型字段。")
        return
    column = choose_columns(numeric_fields, "请选择要检测异常值的数值字段：")
    lower, upper = get_iqr_bounds(df, column)
    outliers = detect_outliers_iqr(df, column)
    print_section("IQR 异常值检测")
    print(f"下界：{lower:.4f}    上界：{upper:.4f}")
    print(f"异常记录数：{len(outliers)}")
    if len(outliers) > 0:
        print_table(outliers.head(state.preview_rows))


def action_outlier_handle(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.active_df()
    numeric_fields = fields_of_kind(df, "numerical")
    if not numeric_fields:
        print("提示：当前工作表没有数值型字段。")
        return
    column = choose_columns(numeric_fields, "请选择要处理异常值的数值字段：")
    action = ask_choice("请选择异常值处理方式：", [
        ("mark", "标记异常值（新增标记列）"),
        ("replace", "替换为IQR边界值"),
    ])
    result = mark_outliers_iqr(df, column, action)
    commit_result(state, result, "异常值处理")


def action_zscore(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.active_df()
    numeric_fields = fields_of_kind(df, "numerical")
    if not numeric_fields:
        print("提示：当前工作表没有数值型字段。")
        return
    column = choose_columns(numeric_fields, "请选择要标准化的数值字段：")
    threshold = ask_float("请输入Z-score异常阈值（大于0，例如 3）：", minimum=0, strict=True)
    result = zscore_normalize(df, column, threshold)
    commit_result(state, result, "Z-score标准化")


def cleaning_menu(state: AppState) -> None:
    run_submenu("数据内容清洗", [
        ("缺失值统计", lambda: action_missing_stats(state)),
        ("缺失值处理", lambda: action_missing_handle(state)),
        ("IQR异常值检测", lambda: action_outlier_detect(state)),
        ("异常值标记/替换", lambda: action_outlier_handle(state)),
        ("Z-score标准化与阈值标记", lambda: action_zscore(state)),
    ])


# ---------------------------------------------------------------- 4. 统计分析

def action_descriptive(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.active_df()
    column = choose_columns(df.columns, "请选择要统计的字段：")
    stats = get_descriptive_stats(df, column)
    print_section(f"字段 [{column}] 描述性统计")
    if "mean" in stats:
        print(f"均值：{stats['mean']:.4f}")
        print(f"中位数：{stats['median']:.4f}")
        print(f"标准差：{stats['std']:.4f}")
        print(f"极差：{stats['range']:.4f}")
        print(f"25% 分位数（Q1）：{stats['quartiles']['25%']:.4f}")
        print(f"75% 分位数（Q3）：{stats['quartiles']['75%']:.4f}")
    else:
        print(f"唯一值数量：{stats['unique_count']}")
        print(f"众数：{stats['mode']}")
        keys = list(stats["counts"].keys())
        table = pd.DataFrame({
            "取值": keys,
            "频数": [stats["counts"][key] for key in keys],
            "频率": [f"{stats['frequencies'][key]:.2%}" for key in keys],
        })
        print_table(table)


def action_frequency(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.active_df()
    numeric_fields = fields_of_kind(df, "numerical")
    if not numeric_fields:
        print("提示：当前工作表没有数值型字段。")
        return
    column = choose_columns(numeric_fields, "请选择数值字段：")
    method = ask_choice("请选择分箱方式：", [
        ("equalWidth", "等宽分箱"),
        ("equalFrequency", "等频分箱"),
    ])
    bin_count = ask_int("请输入分箱数（2-50，直接回车默认 5）：", default=5, minimum=2, maximum=50)
    distribution = frequency_distribution(df, column, method, bin_count)
    print_section(f"字段 [{column}] 频数分布")
    print_table(distribution)
    if ask_yes_no("是否保存该频数分布结果？[y/N]: ", default=False):
        path = save_result_table(distribution, OUTPUT_DIR, f"频数分布_{column}")
        print(f"结果已保存：{path}")
        state.history.add("频数分布", path)
    else:
        state.history.add("频数分布")


def action_correlation(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.active_df()
    numeric_fields = fields_of_kind(df, "numerical")
    if len(numeric_fields) < 2:
        print("提示：至少需要两个数值型字段才能进行相关性分析。")
        return
    columns = choose_columns(numeric_fields, "请选择至少两个数值字段（多个用逗号分隔）：", multiple=True)
    if len(columns) < 2:
        print("提示：请至少选择两个字段。")
        return
    method = ask_choice("请选择相关系数方法：", [
        ("pearson", "Pearson 相关系数"),
        ("spearman", "Spearman 秩相关系数"),
    ])
    print_section(f"相关性分析（{method}）")
    if len(columns) == 2:
        value = calculate_correlation(df, columns[0], columns[1], method)
        print(f"{columns[0]} 与 {columns[1]} 的相关系数：{value:.4f}")
    else:
        matrix = correlation_matrix(df, columns, method).round(4)
        matrix.insert(0, "字段", matrix.index)
        print_table(matrix.reset_index(drop=True))
    state.history.add("相关性分析")


def stats_menu(state: AppState) -> None:
    run_submenu("统计分析", [
        ("描述性统计", lambda: action_descriptive(state)),
        ("数值字段频数分布（等宽/等频分箱）", lambda: action_frequency(state)),
        ("字段相关性分析（Pearson/Spearman）", lambda: action_correlation(state)),
    ])


# ---------------------------------------------------------------- 5. 数据拆分与导出

def action_configure_rule(state: AppState) -> None:
    rule = state.formatting_rule
    print_section("当前格式化规则")
    print(f"小数位数：{rule.decimal_places}  百分比：{rule.percentage}  科学计数法：{rule.scientific_notation}")
    print(f"日期格式：{rule.date_format}  字符串处理：{rule.string_mode}  映射字段：{list(rule.value_mappings)}")
    decimal_places = ask_optional_int("请输入小数位数(0-10，直接回车不设置)：", 0, 10)
    percentage = ask_yes_no("是否启用百分比格式？[y/N]: ", default=False)
    scientific = ask_yes_no("是否启用科学计数法？[y/N]: ", default=False)
    date_format = ask_choice("请选择日期标准化格式：",
                             [("", "不处理")] + DATE_CHOICES, default="")
    string_mode = ask_choice("请选择字符串处理方式：",
                             [("", "不处理")] + STRING_CHOICES, default="")
    mappings = dict(rule.value_mappings)
    if require_data_silent(state) and ask_yes_no("是否配置字段值映射？[y/N]: ", default=False):
        while True:
            column = choose_columns(state.active_df().columns, "请选择要映射的字段：")
            text = ask_text("请输入映射关系（原值=新值，多组用分号或逗号分隔）：")
            mappings[str(column)] = parse_mapping_text(text)
            if not ask_yes_no("继续添加映射？[y/N]: ", default=False):
                break
    state.formatting_rule = FormattingRule(
        decimal_places=decimal_places,
        percentage=percentage,
        scientific_notation=scientific,
        date_format=date_format or None,
        string_mode=string_mode or None,
        value_mappings=mappings,
    )
    print("格式化规则已更新。")


def require_data_silent(state: AppState) -> bool:
    return state.has_data()


def action_split_export(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.active_df()
    field = choose_columns(df.columns, "请选择拆分字段（编号或名称）：")
    splits = split_by_field(df, field)
    names = list(splits.keys())
    print(f"共拆分为 {len(splits)} 个分组：{', '.join(names[:20])}{' ...' if len(names) > 20 else ''}")
    export_format = ask_choice("请选择导出格式：", [
        ("xlsx", "Excel 文件（每个分组一个 .xlsx 文件）"),
        ("csv", "CSV 文件（批量导出）"),
    ])
    apply_rule = ask_yes_no("导出时是否应用已配置的格式化规则？[y/N]: ", default=False)
    rule = state.formatting_rule if apply_rule else None
    output_dir = ask_text(f"请输入导出目录（直接回车使用 {OUTPUT_DIR}）：",
                          allow_empty=True) or OUTPUT_DIR
    base_name = ask_text(f"请输入文件名前缀（直接回车使用 {state.active_sheet}）：",
                         allow_empty=True) or str(state.active_sheet)
    if export_format == "xlsx":
        paths = export_split_excel(splits, output_dir, base_name, rule)
    else:
        delimiter = ask_text("请输入CSV分隔符（直接回车使用逗号）：",
                             allow_empty=True, strip=False) or ","
        validate_delimiter(delimiter)
        encoding = ask_text("请输入文件编码（直接回车使用 utf-8-sig）：",
                            allow_empty=True) or "utf-8-sig"
        validate_encoding(encoding)
        paths = export_split_csv(splits, output_dir, base_name, delimiter, encoding, rule)
    print(f"导出完成，共 {len(paths)} 个文件：")
    for path in paths:
        print(f"  {path}")
        state.history.add("数据拆分与导出", path)


def export_menu(state: AppState) -> None:
    run_submenu("数据拆分与导出", [
        ("配置格式化规则", lambda: action_configure_rule(state)),
        ("按字段拆分并导出", lambda: action_split_export(state)),
    ])


# ---------------------------------------------------------------- 6. 操作历史

def action_view_history(state: AppState) -> None:
    entries = state.history.entries
    if not entries:
        print("暂无操作历史记录。")
        return
    table = pd.DataFrame({
        "序号": list(range(1, len(entries) + 1)),
        "操作类型": [entry.operation_type for entry in entries],
        "时间": [entry.timestamp.strftime("%Y-%m-%d %H:%M:%S") for entry in entries],
        "结果路径": [entry.result_path for entry in entries],
    })
    print_table(table)


def action_save_history(state: AppState) -> None:
    raw = ask_text(f"请输入保存路径（直接回车使用 {HISTORY_FILE}）：", allow_empty=True)
    path = raw or HISTORY_FILE
    save_history_file(state.history.entries, path)
    print(f"操作历史已保存：{path}")


def action_load_history(state: AppState) -> None:
    raw = ask_text(f"请输入历史文件路径（直接回车使用 {HISTORY_FILE}）：", allow_empty=True)
    path = raw or HISTORY_FILE
    entries = load_history_file(path)
    state.history.replace_entries(entries)
    print(f"已加载 {len(entries)} 条操作历史。")


def action_show_saved_result(state: AppState) -> None:
    files = list_saved_results(OUTPUT_DIR)
    if not files:
        print("提示：输出目录中没有已保存的结果文件。")
        return
    choices = [(path, os.path.basename(path)) for path in files]
    selected = ask_choice("请选择要查看的历史结果：", choices)
    result = load_result_table(selected)
    state.last_result = result
    print_section(f"历史结果：{os.path.basename(selected)}")
    print_table(result.head(state.preview_rows))


def history_menu(state: AppState) -> None:
    run_submenu("操作历史", [
        ("查看操作历史", lambda: action_view_history(state)),
        ("保存操作历史", lambda: action_save_history(state)),
        ("加载操作历史", lambda: action_load_history(state)),
        ("查看已保存的历史结果", lambda: action_show_saved_result(state)),
    ])


# ---------------------------------------------------------------- 主菜单与程序入口

MAIN_HANDLERS = {
    1: import_menu,
    2: format_menu,
    3: cleaning_menu,
    4: stats_menu,
    5: export_menu,
    6: history_menu,
}


def read_main_choice() -> int:
    print("\n========== 主菜单 ==========")
    for index, label in enumerate(MAIN_MENU_ITEMS, 1):
        print(f"  {index}. {label}")
    print("  0. 退出程序")
    return ask_int("请选择功能编号：", minimum=0, maximum=len(MAIN_MENU_ITEMS))


def main() -> None:
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具。")
    pending = None
    while True:
        try:
            if pending is not None:
                choice, pending = pending, None
            else:
                choice = read_main_choice()
            if choice == 0:
                break
            MAIN_HANDLERS[choice](state)
        except BackToMain:
            pending = None
            print("已返回主菜单。")
        except SwitchFunction as switch:
            pending = switch.target
        except (QuitProgram, EOFError, KeyboardInterrupt):
            break
        except Exception as exc:
            print(f"操作失败：{exc}")
    print("感谢使用，再见！")


if __name__ == "__main__":
    main()
