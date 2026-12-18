"""命令行交互界面：菜单系统与各功能的交互流程。"""
from __future__ import annotations

import pandas as pd

from analysis import (
    correlation_matrix,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
    handle_outliers,
    iqr_bounds,
    zscore_normalize,
)
from data_io import Workbook, get_fields, load_workbook
from data_processor import (
    DataFormattingRule,
    apply_formatting_rule,
    delete_missing_records,
    format_numeric,
    handle_missing_values_fill,
    is_date_like,
    is_numeric_column,
    is_text_column,
    missing_statistics,
    process_strings,
    replace_enum_values,
    standardize_dates,
)
from exporter import export_split_csv, export_split_excel, split_by_field
from history import OperationHistory
from transform import column_to_row, row_to_column
from utils import (
    NavigationRequest,
    parse_key_value,
    prompt_float,
    prompt_int,
    prompt_text,
    prompt_yes_no,
    read_input,
)

DEFAULT_OUTPUT_DIR = "output"

DELIMITER_OPTIONS = [("逗号 ,", ","), ("分号 ;", ";"), ("空格", " "), ("竖线 |", "|"), ("制表符", "\t")]
ENCODING_OPTIONS = [("UTF-8", "utf-8"), ("UTF-8（带 BOM）", "utf-8-sig"), ("GBK", "gbk")]
TEXT_MARK_OPTIONS = [("无标记", "none"), ("单引号 '", "single"), ("双引号 \"", "double")]
DATE_FORMAT_OPTIONS = [("ISO 8601 日期 YYYY-MM-DD", "date"), ("ISO 8601 日期时间 YYYY-MM-DDTHH:MM:SS", "datetime")]
STRING_MODE_OPTIONS = [
    ("转大写", "upper"), ("转小写", "lower"), ("首字母大写", "title"),
    ("去除所有空格", "strip"), ("过滤特殊字符", "filter"),
]
FILL_OPTIONS = [("均值", "mean"), ("中位数", "median"), ("众数", "mode"), ("自定义数值", "custom")]
OUTLIER_MODE_OPTIONS = [("标记异常值（新增标记列）", "mark"), ("替换为缺失值", "nan"), ("截断至 IQR 边界", "clip")]
BINNING_OPTIONS = [("等宽分箱", "equal_width"), ("等频分箱", "equal_frequency")]
CORRELATION_OPTIONS = [("Pearson", "pearson"), ("Spearman", "spearman")]
STRING_RULE_OPTIONS = [("不处理", "none")] + STRING_MODE_OPTIONS


class AppState:
    """应用全局状态：工作簿、当前工作数据、格式化规则、操作历史等。"""

    def __init__(self):
        self.workbook: Workbook | None = None
        self.df: pd.DataFrame | None = None
        self.source_name = ""
        self.preview_rows = 10
        self.formatting_rule: DataFormattingRule | None = None
        self.history = OperationHistory()
        self.output_dir = DEFAULT_OUTPUT_DIR


# ---------------- 通用辅助函数 ----------------

def _need_data(state: AppState) -> pd.DataFrame:
    if state.df is None:
        raise ValueError("尚未导入数据，请先在“数据导入”中导入文件。")
    return state.df


def _candidate_columns(df: pd.DataFrame, numeric_only: bool = False) -> list:
    columns = [str(c) for c in df.columns]
    if numeric_only:
        columns = [c for c in columns if is_numeric_column(df[c])]
    if not columns:
        raise ValueError("当前数据中没有符合条件的字段。")
    return columns


def _show_options(items) -> None:
    for i, item in enumerate(items, 1):
        print(f"  {i}. {item}")


def _choose_column(df: pd.DataFrame, prompt: str = "请选择字段（输入编号或字段名）: ",
                   numeric_only: bool = False) -> str:
    columns = _candidate_columns(df, numeric_only)
    _show_options(columns)
    while True:
        raw = prompt_text(prompt)
        if raw in columns:
            return raw
        if raw.isdigit() and 1 <= int(raw) <= len(columns):
            return columns[int(raw) - 1]
        print("输入无效：请输入列表中的编号或字段名。")


def _choose_columns(df: pd.DataFrame, prompt: str, numeric_only: bool = False) -> list:
    columns = _candidate_columns(df, numeric_only)
    _show_options(columns)
    while True:
        raw = prompt_text(prompt)
        selected = []
        valid = True
        for token in [t.strip() for t in raw.split(",") if t.strip()]:
            if token in columns:
                selected.append(token)
            elif token.isdigit() and 1 <= int(token) <= len(columns):
                selected.append(columns[int(token) - 1])
            else:
                valid = False
                break
        if valid and selected:
            return list(dict.fromkeys(selected))
        print("输入无效：请输入列表中的字段编号或名称，多个用逗号分隔。")


def _pick(title: str, options: list):
    """从选项列表中选择一项，返回对应的值。回车使用第一项作为默认值。"""
    print(title)
    _show_options([label for label, _ in options])
    while True:
        raw = read_input("请输入编号（回车使用默认项）: ")
        if raw == "":
            return options[0][1]
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][1]
        print("输入无效：请输入列表中的编号。")


def _show_result(state: AppState, operation: str, df: pd.DataFrame) -> None:
    state.history.add(operation, df)
    rows = state.preview_rows
    print(f"【{operation}】结果（共 {len(df)} 行，显示前 {min(len(df), rows)} 行）：")
    print(df.head(rows).to_string(index=False))
    print("结果已记录到操作历史。")


def _offer_replace(state: AppState, operation: str, df: pd.DataFrame, default: bool = True) -> None:
    _show_result(state, operation, df)
    if prompt_yes_no("是否将该结果设为当前工作数据？", default=default):
        state.df = df
        print("当前工作数据已更新。")
    else:
        print("当前工作数据未改变。")


def run_submenu(title: str, actions: list) -> None:
    """通用子菜单循环。actions 为 (标签, 处理函数) 列表。"""
    while True:
        print(f"\n========== {title} ==========")
        for i, (label, _) in enumerate(actions, 1):
            print(f"{i}. {label}")
        print("0. 返回主菜单")
        print("提示：输入 m 返回主菜单，输入 @编号 直接切换功能（例如 @3）")
        choice = read_input("请选择操作编号: ")
        if choice == "0":
            return
        if not choice.isdigit() or not (1 <= int(choice) <= len(actions)):
            print("输入无效：请输入菜单中的编号。")
            continue
        try:
            actions[int(choice) - 1][1]()
        except NavigationRequest:
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")


# ---------------- 数据导入 ----------------

def _resolve_sheet_selection(workbook: Workbook, raw: str) -> list:
    names = workbook.sheet_names()
    if raw.lower() == "all":
        return names
    result = []
    for token in [t.strip() for t in raw.split(",") if t.strip()]:
        if token in names:
            name = token
        elif token.isdigit() and 1 <= int(token) <= len(names):
            name = names[int(token) - 1]
        else:
            raise ValueError(f"工作表不存在：{token}")
        if name not in result:
            result.append(name)
    if not result:
        raise ValueError("未选择任何工作表。")
    return result


def _apply_sheet_selection(state: AppState, names: list) -> None:
    workbook = state.workbook
    for worksheet in workbook.worksheets.values():
        worksheet.selected = worksheet.name in names
    if len(names) == 1:
        state.df = workbook.worksheets[names[0]].df.copy()
        state.source_name = names[0]
    else:
        frames = []
        for name in names:
            part = workbook.worksheets[name].df.copy()
            part.insert(0, "工作表", name)
            frames.append(part)
        state.df = pd.concat(frames, ignore_index=True)
        state.source_name = "、".join(names)
    print(f"已选择工作表：{state.source_name}，当前数据 {state.df.shape[0]} 行 × {state.df.shape[1]} 列。")


def _prompt_sheet_selection(state: AppState) -> None:
    if state.workbook is None:
        raise ValueError("请先导入 Excel 文件。")
    _show_sheets(state)
    raw = prompt_text("请输入工作表编号或名称（多个用逗号分隔，输入 all 批量导入全部）: ")
    names = _resolve_sheet_selection(state.workbook, raw)
    _apply_sheet_selection(state, names)


def import_file(state: AppState) -> None:
    path = prompt_text("请输入 Excel 文件路径（.xlsx/.xls）: ").strip().strip('"').strip("'")
    workbook = load_workbook(path)
    state.workbook = workbook
    print(f"文件读取成功，共 {workbook.sheet_count} 个工作表。")
    _show_sheets(state)
    if workbook.sheet_count == 1:
        _apply_sheet_selection(state, workbook.sheet_names())
    else:
        raw = prompt_text("请输入工作表编号或名称（多个用逗号分隔，输入 all 批量导入全部）: ")
        _apply_sheet_selection(state, _resolve_sheet_selection(workbook, raw))


def _show_sheets(state: AppState) -> None:
    if state.workbook is None:
        raise ValueError("请先导入 Excel 文件。")
    print(f"文件：{state.workbook.file_path}（格式：{state.workbook.format}，工作表数量：{state.workbook.sheet_count}）")
    for i, name in enumerate(state.workbook.sheet_names(), 1):
        ws = state.workbook.worksheets[name]
        flag = "（已选择）" if ws.selected else ""
        print(f"  {i}. {name}：{ws.row_count} 行 × {ws.column_count} 列{flag}")


def select_sheets(state: AppState) -> None:
    _prompt_sheet_selection(state)


def show_metadata(state: AppState) -> None:
    df = _need_data(state)
    rows = []
    for info in get_fields(df):
        rows.append({
            "字段名": info.name,
            "数据类型": info.data_type,
            "唯一值数量": info.distinct_count,
            "缺失比例": f"{info.missing_ratio:.2%}",
            "是否分类字段": "是" if info.is_categorical else "否",
        })
    print(f"数据来源：{state.source_name}，共 {len(df)} 条记录")
    print(pd.DataFrame(rows).to_string(index=False))


def preview_data(state: AppState) -> None:
    df = _need_data(state)
    n = prompt_int("请输入预览行数（默认 10）: ", default=10, minimum=1, maximum=10000)
    state.preview_rows = n
    print(df.head(n).to_string(index=False))


def import_menu(state: AppState) -> None:
    run_submenu("数据导入", [
        ("导入 Excel 文件", lambda: import_file(state)),
        ("查看工作表列表", lambda: _show_sheets(state)),
        ("选择工作表（单个或批量）", lambda: _prompt_sheet_selection(state)),
        ("查看数据元信息", lambda: show_metadata(state)),
        ("数据预览", lambda: preview_data(state)),
    ])


# ---------------- 数据格式操作 ----------------

def row_to_column_action(state: AppState) -> None:
    df = _need_data(state)
    key = _choose_column(df, "请选择聚合键字段（分组依据）: ")
    value = _choose_column(df, "请选择需要聚合的值字段: ")
    delimiter = _pick("请选择分隔符:", DELIMITER_OPTIONS)
    connector = prompt_text("请输入连接符（插入在分隔符之后，可留空）: ", allow_empty=True)
    prefix = prompt_text("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = prompt_text("请输入后缀文本（可留空）: ", allow_empty=True)
    result = row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    _offer_replace(state, "行转列", result, default=False)


def column_to_row_action(state: AppState) -> None:
    df = _need_data(state)
    columns = _choose_columns(df, "请选择需要合并的字段（多个用逗号分隔）: ")
    print("注：列转行模式固定使用逗号作为分隔符。")
    connector = prompt_text("请输入连接符（插入在逗号之后，可留空）: ", allow_empty=True)
    prefix = prompt_text("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = prompt_text("请输入后缀文本（可留空）: ", allow_empty=True)
    text_mark = _pick("请选择文本标记方式:", TEXT_MARK_OPTIONS)
    result = column_to_row(df, columns, connector, prefix, suffix, text_mark)
    _offer_replace(state, "列转行", result, default=False)


def enum_replace_action(state: AppState) -> None:
    df = _need_data(state)
    column = _choose_column(df, "请选择需要替换枚举值的字段: ")
    print("请输入映射关系，格式 key=value，每行一条，输入空行结束：")
    mapping = {}
    while True:
        raw = read_input("映射 > ")
        if raw == "":
            break
        try:
            key, value = parse_key_value(raw)
        except ValueError as exc:
            print(f"输入无效：{exc}")
            continue
        mapping[key] = value
    result = replace_enum_values(df, column, mapping)
    _offer_replace(state, "枚举值替换", result, default=True)


def numeric_format_action(state: AppState) -> None:
    df = _need_data(state)
    numeric_columns = _candidate_columns(df, numeric_only=True)
    decimal_places = prompt_int("请输入小数位数（默认 2）: ", default=2, minimum=0, maximum=10)
    percentage = prompt_yes_no("是否转换为百分比格式？", default=False)
    scientific = prompt_yes_no("是否转换为科学计数法？", default=False)
    result = format_numeric(df, numeric_columns, decimal_places, percentage, scientific)
    _offer_replace(state, "数值格式化", result, default=True)


def date_standardize_action(state: AppState) -> None:
    df = _need_data(state)
    date_columns = [c for c in df.columns if is_date_like(df[c])]
    if not date_columns:
        raise ValueError("未识别到日期型字段。")
    print("识别到的日期字段：" + "、".join(date_columns))
    date_format = _pick("请选择 ISO 8601 日期格式:", DATE_FORMAT_OPTIONS)
    result = standardize_dates(df, date_columns, date_format)
    _offer_replace(state, "日期标准化", result, default=True)


def string_process_action(state: AppState) -> None:
    df = _need_data(state)
    text_columns = [c for c in df.columns if is_text_column(df[c])]
    if not text_columns:
        raise ValueError("未识别到文本型字段。")
    print("文本字段：" + "、".join(text_columns))
    mode = _pick("请选择字符串处理方式:", STRING_MODE_OPTIONS)
    result = process_strings(df, text_columns, mode)
    _offer_replace(state, "字符串处理", result, default=True)


def set_formatting_rule_action(state: AppState) -> None:
    decimal_places = prompt_int("请输入小数位数（默认 2）: ", default=2, minimum=0, maximum=10)
    percentage = prompt_yes_no("数值是否按百分比格式导出？", default=False)
    scientific = prompt_yes_no("数值是否按科学计数法导出？", default=False)
    date_format = _pick("请选择日期格式:", DATE_FORMAT_OPTIONS)
    string_mode = _pick("请选择字符串处理模式（导出时应用）:", STRING_RULE_OPTIONS)
    rule = DataFormattingRule(
        decimal_places=decimal_places,
        percentage=percentage,
        scientific_notation=scientific,
        date_format=date_format,
        string_processing_mode=string_mode,
    )
    rule.validate()
    state.formatting_rule = rule
    print("格式化规则已保存，可在数据拆分导出时应用。")


def format_menu(state: AppState) -> None:
    run_submenu("数据格式操作", [
        ("行转列", lambda: row_to_column_action(state)),
        ("列转行（逐行模式）", lambda: column_to_row_action(state)),
        ("枚举值替换", lambda: enum_replace_action(state)),
        ("数值格式化", lambda: numeric_format_action(state)),
        ("日期标准化（ISO 8601）", lambda: date_standardize_action(state)),
        ("字符串处理", lambda: string_process_action(state)),
        ("设置导出用格式化规则", lambda: set_formatting_rule_action(state)),
    ])


# ---------------- 数据内容清洗 ----------------

def missing_stats_action(state: AppState) -> None:
    df = _need_data(state)
    stats = missing_statistics(df)
    print(f"总记录数：{stats['total_records']}")
    print(f"含缺失值的记录数：{stats['missing_records']}")
    print(f"缺失记录比例：{stats['missing_ratio']:.2%}")


def delete_missing_action(state: AppState) -> None:
    df = _need_data(state)
    stats = missing_statistics(df)
    print(f"将删除 {stats['missing_records']} 条含缺失值的记录。")
    if not prompt_yes_no("确认删除？", default=False):
        print("已取消。")
        return
    result = delete_missing_records(df)
    _offer_replace(state, "删除缺失记录", result, default=True)


def fill_missing_action(state: AppState) -> None:
    df = _need_data(state)
    column = _choose_column(df, "请选择需要填充的数值字段: ", numeric_only=True)
    method = _pick("请选择填充方式（仅适用于数值字段）:", FILL_OPTIONS)
    if method == "custom":
        method = prompt_text("请输入自定义填充数值: ")
    result = handle_missing_values_fill(df, column, method)
    _offer_replace(state, "缺失值填充", result, default=True)


def iqr_detect_action(state: AppState) -> None:
    df = _need_data(state)
    column = _choose_column(df, "请选择需要进行 IQR 异常检测的数值字段: ", numeric_only=True)
    lower, upper = iqr_bounds(df, column)
    outliers = detect_outliers_iqr(df, column)
    print(f"IQR 边界：下界 {lower:.4f}，上界 {upper:.4f}")
    print(f"检测到异常值记录 {len(outliers)} 条。")
    if len(outliers):
        _show_result(state, "IQR异常检测", outliers)


def outlier_handle_action(state: AppState) -> None:
    df = _need_data(state)
    column = _choose_column(df, "请选择需要处理异常值的数值字段: ", numeric_only=True)
    mode = _pick("请选择异常值处理方式:", OUTLIER_MODE_OPTIONS)
    result = handle_outliers(df, column, mode)
    _offer_replace(state, "异常值处理", result, default=True)


def zscore_action(state: AppState) -> None:
    df = _need_data(state)
    column = _choose_column(df, "请选择需要进行 Z-score 标准化的数值字段: ", numeric_only=True)
    threshold = prompt_float("请输入 Z-score 阈值（大于 0，例如 3）: ", minimum=0, strict=True)
    result = zscore_normalize(df, column, threshold)
    _offer_replace(state, "Z-score标准化", result, default=True)


def clean_menu(state: AppState) -> None:
    run_submenu("数据内容清洗", [
        ("缺失值统计（按记录）", lambda: missing_stats_action(state)),
        ("删除缺失记录", lambda: delete_missing_action(state)),
        ("缺失值填充（数值字段）", lambda: fill_missing_action(state)),
        ("IQR 异常值检测", lambda: iqr_detect_action(state)),
        ("异常值处理（标记/替换）", lambda: outlier_handle_action(state)),
        ("Z-score 标准化", lambda: zscore_action(state)),
    ])


# ---------------- 统计分析 ----------------

def _print_descriptive(column: str, stats: dict) -> None:
    if "mean" in stats:
        print(f"字段：{column}（数值型）")
        print(f"  均值：{stats['mean']:.4f}")
        print(f"  中位数：{stats['median']:.4f}")
        print(f"  标准差：{stats['std']:.4f}")
        print(f"  极差：{stats['range']:.4f}")
        print(f"  25% 分位数（Q1）：{stats['quartiles']['25%']:.4f}")
        print(f"  75% 分位数（Q3）：{stats['quartiles']['75%']:.4f}")
    else:
        print(f"字段：{column}（分类型）")
        rows = [
            {"取值": k, "频数": stats["counts"][k], "频率": f"{stats['frequencies'][k]:.2%}"}
            for k in stats["counts"]
        ]
        if rows:
            print(pd.DataFrame(rows).to_string(index=False))
        else:
            print("  无有效数据")
        print(f"  众数：{stats['mode']}")
        print(f"  唯一值数量：{stats['unique_count']}")


def descriptive_action(state: AppState) -> None:
    df = _need_data(state)
    column = _choose_column(df, "请选择需要统计的字段: ")
    _print_descriptive(column, get_descriptive_stats(df, column))


def distribution_action(state: AppState) -> None:
    df = _need_data(state)
    column = _choose_column(df, "请选择需要分布分析的数值字段: ", numeric_only=True)
    method = _pick("请选择分箱方式:", BINNING_OPTIONS)
    bins = prompt_int("请输入分箱数（2-50，默认 10）: ", default=10, minimum=2, maximum=50)
    table = frequency_distribution(df, column, method, bins)
    _show_result(state, "频数分布", table)


def correlation_action(state: AppState) -> None:
    df = _need_data(state)
    method = _pick("请选择相关系数方法:", CORRELATION_OPTIONS)
    matrix = correlation_matrix(df, method)
    print(matrix.round(4).to_string())
    _show_result(state, "相关系数", matrix.reset_index().rename(columns={"index": "字段"}))


def stats_menu(state: AppState) -> None:
    run_submenu("统计分析", [
        ("描述性统计", lambda: descriptive_action(state)),
        ("数据分布分析（频数分布）", lambda: distribution_action(state)),
        ("相关系数计算", lambda: correlation_action(state)),
    ])


# ---------------- 数据拆分与导出 ----------------

def _choose_output_dir(state: AppState) -> str:
    raw = prompt_text(f"请输入导出目录（回车使用 {state.output_dir}）: ", allow_empty=True)
    if raw:
        state.output_dir = raw
    return state.output_dir


def _export_rule(state: AppState):
    if state.formatting_rule is None:
        print("尚未配置格式化规则，将按原始数据导出。")
        return None
    if prompt_yes_no("是否应用已配置的格式化规则？", default=True):
        return state.formatting_rule
    return None


def split_excel_action(state: AppState) -> None:
    df = _need_data(state)
    field_name = _choose_column(df, "请选择拆分字段（分类字段取值）: ")
    groups = split_by_field(df, field_name)
    print(f"按“{field_name}”共拆分为 {len(groups)} 组：" + "、".join(groups.keys()))
    output_dir = _choose_output_dir(state)
    files = export_split_excel(groups, output_dir, _export_rule(state))
    print("导出完成：")
    for f in files:
        print(f"  {f.file_name}（{f.format}）-> {f.path}")


def split_csv_action(state: AppState) -> None:
    df = _need_data(state)
    field_name = _choose_column(df, "请选择拆分字段（分类字段取值）: ")
    groups = split_by_field(df, field_name)
    print(f"按“{field_name}”共拆分为 {len(groups)} 组。")
    delimiter = _pick("请选择 CSV 分隔符:", DELIMITER_OPTIONS)
    encoding = _pick("请选择文件编码:", ENCODING_OPTIONS)
    output_dir = _choose_output_dir(state)
    files = export_split_csv(groups, output_dir, delimiter, encoding, _export_rule(state))
    print("批量导出完成：")
    for f in files:
        print(f"  {f.file_name} -> {f.path}")


def set_output_dir_action(state: AppState) -> None:
    state.output_dir = prompt_text(f"请输入默认导出目录（当前：{state.output_dir}）: ")
    print(f"默认导出目录已设置为：{state.output_dir}")


def export_menu(state: AppState) -> None:
    run_submenu("数据拆分与导出", [
        ("按字段拆分并导出为独立 Excel 文件", lambda: split_excel_action(state)),
        ("按字段拆分并批量导出 CSV", lambda: split_csv_action(state)),
        ("设置默认导出目录", lambda: set_output_dir_action(state)),
    ])


# ---------------- 操作历史 ----------------

def _choose_history(state: AppState) -> int:
    count = len(state.history)
    if count == 0:
        raise ValueError("暂无历史记录。")
    for line in state.history.describe():
        print(line)
    index = prompt_int(f"请输入历史记录编号（1-{count}）: ", minimum=1, maximum=count)
    return index - 1


def list_history_action(state: AppState) -> None:
    if len(state.history) == 0:
        print("暂无历史记录。")
        return
    for line in state.history.describe():
        print(line)


def show_history_action(state: AppState) -> None:
    index = _choose_history(state)
    df = state.history.load_result(index)
    print(f"历史结果（共 {len(df)} 行，显示前 {min(len(df), state.preview_rows)} 行）：")
    print(df.head(state.preview_rows).to_string(index=False))


def save_history_action(state: AppState) -> None:
    index = _choose_history(state)
    path = state.history.save_result(index, state.output_dir)
    print(f"历史结果已保存到：{path}")


def load_history_action(state: AppState) -> None:
    index = _choose_history(state)
    df = state.history.load_result(index)
    print(f"已加载历史结果（共 {len(df)} 行，显示前 {min(len(df), state.preview_rows)} 行）：")
    print(df.head(state.preview_rows).to_string(index=False))
    if prompt_yes_no("是否将加载的结果设为当前工作数据？", default=False):
        state.df = df
        state.source_name = f"历史记录 {index + 1}"
        print("当前工作数据已更新。")


def history_menu(state: AppState) -> None:
    run_submenu("操作历史", [
        ("查看操作历史", lambda: list_history_action(state)),
        ("查看历史结果", lambda: show_history_action(state)),
        ("保存历史结果", lambda: save_history_action(state)),
        ("加载历史结果", lambda: load_history_action(state)),
    ])


# ---------------- 主菜单与程序入口 ----------------

MAIN_MENU = [
    ("数据导入", import_menu),
    ("数据格式操作", format_menu),
    ("数据内容清洗", clean_menu),
    ("统计分析", stats_menu),
    ("数据拆分与导出", export_menu),
    ("操作历史", history_menu),
]


def _print_main_menu() -> None:
    print("\n==================== 主菜单 ====================")
    for i, (label, _) in enumerate(MAIN_MENU, 1):
        print(f"{i}. {label}")
    print("0. 退出程序")
    print("提示：可在任意输入处输入 @编号 直接切换功能（例如 @4）")


def run() -> None:
    state = AppState()
    pending = None
    print("欢迎使用命令行数据预处理与分析工具。")
    while True:
        try:
            if pending is None:
                _print_main_menu()
                choice = read_input("请选择功能编号: ")
                if choice == "0":
                    break
                if not choice.isdigit() or not (1 <= int(choice) <= len(MAIN_MENU)):
                    print("输入无效：请输入主菜单中的编号。")
                    continue
                index = int(choice)
            else:
                index = pending
                pending = None
                if not (1 <= index <= len(MAIN_MENU)):
                    print("输入无效：请输入主菜单中的编号。")
                    continue
            MAIN_MENU[index - 1][1](state)
        except NavigationRequest as nav:
            pending = nav.target
        except (KeyboardInterrupt, EOFError):
            print("\n已退出。")
            break
    print("感谢使用，再见！")
