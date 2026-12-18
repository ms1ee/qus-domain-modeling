"""命令行交互主界面：菜单系统、功能调度与状态管理。"""
import os
import re

import pandas as pd

from src.utils import (
    BackToMenu,
    ask_column,
    ask_dir_path,
    ask_file_path,
    ask_float,
    ask_int,
    ask_multi_option,
    ask_option,
    ask_text,
    ask_yes_no,
    print_dataframe,
    print_error,
    print_info,
    print_success,
    print_title,
    read_line,
)
from src.data_import import (
    CATEGORICAL,
    DATE,
    DEFAULT_PREVIEW_ROWS,
    NUMERICAL,
    SUPPORTED_EXTENSIONS,
    build_field_metadata,
    get_columns_by_type,
    infer_data_type,
    open_workbook,
    preview,
    read_sheets,
)
from src.data_processor import (
    DATE_FORMAT_OPTIONS,
    DELIMITER_LABELS,
    MAPPING_EXTENSIONS,
    NUMBER_FORMATS,
    STRING_MODES,
    TEXT_MARKING_MODES,
    FormattingRule,
    column_to_row,
    drop_missing_rows,
    handle_missing_values_fill,
    load_mapping_table,
    missing_by_field,
    missing_by_record,
    row_to_column,
)
from src.analysis import (
    CORRELATION_METHODS,
    DEFAULT_ZSCORE_THRESHOLD,
    DISTRIBUTION_METHODS,
    OUTLIER_HANDLING_MODES,
    OUTLIER_METHODS,
    correlation_matrix,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
    handle_outliers,
    iqr_bounds,
    outlier_mask,
    zscore_normalize,
)
from src.exporter import split_by_field, write_csv_per_group, write_excel_per_group, write_excel_workbook, unique_path
from src.history import OperationHistory


class AppState:
    """应用运行状态：工作簿、当前数据、格式化规则与操作历史。"""

    def __init__(self):
        self.workbook = None
        self.sheet_datasets = {}
        self.current_name = None
        self.current_df = None
        self.preview_rows = DEFAULT_PREVIEW_ROWS
        self.history = OperationHistory(max_entries=50)
        self.format_rule = FormattingRule()

    def require_data(self):
        if self.current_df is None:
            raise ValueError("尚未导入数据，请先执行【1 数据导入】。")
        return self.current_df

    def set_current(self, name, df):
        self.current_name = name
        self.current_df = df
        self.sheet_datasets[name] = df

    def update_data(self, operation, df, description):
        self.current_df = df
        if self.current_name is not None:
            self.sheet_datasets[self.current_name] = df
        self.history.add(operation, description, df)
        print_success(f"{description}。当前数据：{len(df)} 行 × {df.shape[1]} 列。")

    def record(self, operation, description):
        self.history.add(operation, description, None)


def _merge(old, new):
    result = list(old)
    for item in new:
        if item not in result:
            result.append(item)
    return result


def _show_rule_preview(state):
    df = state.require_data()
    print_title("格式化规则预览（前 5 行）")
    for line in state.format_rule.describe():
        print_info(f"  - {line}")
    print_dataframe(state.format_rule.apply(df.head(5)))
    print_info("提示：格式化规则会在【5 数据拆分与导出】时可选应用。")


# ---------------------------------------------------------------------------
# 1 数据导入
# ---------------------------------------------------------------------------

def import_workbook_action(state):
    path = ask_file_path("请输入 Excel 文件路径（.xlsx/.xls）", SUPPORTED_EXTENSIONS)
    workbook = open_workbook(path)
    print_title("工作簿信息")
    print_info(f"文件：{workbook.file_path}")
    print_info(f"格式：{workbook.format}；工作表数量：{workbook.sheet_count}")
    for i, name in enumerate(workbook.sheet_names, 1):
        print_info(f"  {i}. {name}")
    mode = ask_option("请选择导入方式：", [
        ("single", "导入单个工作表"),
        ("multiple", "批量导入多个工作表"),
        ("all", "导入全部工作表"),
    ])
    if mode == "single":
        names = [ask_option("请选择工作表：", [(n, n) for n in workbook.sheet_names])]
    elif mode == "multiple":
        names = ask_multi_option("请选择要导入的工作表：", workbook.sheet_names)
    else:
        names = list(workbook.sheet_names)

    datasets = read_sheets(workbook.file_path, names)
    state.workbook = workbook
    state.sheet_datasets = dict(datasets)
    state.current_name = names[0]
    state.current_df = datasets[names[0]]
    state.format_rule = FormattingRule()
    for name in names:
        df = datasets[name]
        print_info(f"工作表【{name}】：{len(df)} 行 × {df.shape[1]} 列")
    print_success(f"已导入 {len(names)} 个工作表，当前工作表为【{names[0]}】。")
    state.record("数据导入", f"导入 {os.path.basename(path)}：{'、'.join(names)}")
    show_metadata_action(state)


def show_metadata_action(state):
    df = state.require_data()
    print_title(f"数据元信息（工作表：{state.current_name}，{len(df)} 行 × {df.shape[1]} 列）")
    table = pd.DataFrame([
        {"字段名": m["name"], "数据类型": m["dataType"], "缺失比例": f"{m['missingRatio']:.2%}"}
        for m in build_field_metadata(df)
    ])
    print_dataframe(table)


def preview_action(state):
    df = state.require_data()
    n = ask_int("请输入预览行数", default=state.preview_rows, min_value=1, max_value=1000)
    state.preview_rows = n
    print_title(f"数据预览（前 {min(n, len(df))} 行）")
    print_dataframe(preview(df, n), max_rows=n)


def switch_sheet_action(state):
    if not state.sheet_datasets:
        raise ValueError("尚未导入任何工作表。")
    names = list(state.sheet_datasets.keys())
    name = ask_option("请选择要作为当前数据的工作表：", [(n, n) for n in names])
    state.current_name = name
    state.current_df = state.sheet_datasets[name]
    print_success(f"当前工作表已切换为【{name}】。")


# ---------------------------------------------------------------------------
# 2 数据格式操作
# ---------------------------------------------------------------------------

def row_to_column_action(state):
    df = state.require_data()
    key = ask_column(list(df.columns), "请选择聚合键字段（同键记录将合并为一行）：")
    candidates = [c for c in df.columns if c != key]
    values = ask_multi_option("请选择值字段：", candidates)
    use_connector = ask_yes_no("是否用连接符将同键值合并为单列（否则展开为多列）？", default=False)
    connector = None
    prefix = ""
    suffix = ""
    if use_connector:
        connector = ask_text("请输入连接符（如 , 或 ; 或空格，可直接输入空格）", allow_empty=True)
    prefix = ask_text("请输入值的前缀文本（可为空）", allow_empty=True)
    suffix = ask_text("请输入值的后缀文本（可为空）", allow_empty=True)
    result = row_to_column(df, key, values, prefix, suffix, connector)
    state.update_data(
        "行转列", result,
        f"行转列：聚合键【{key}】，值字段 {', '.join(values)}"
        + ("，连接符合并" if use_connector else "，展开为多列"),
    )


def column_to_row_action(state):
    df = state.require_data()
    column = ask_column(list(df.columns), "请选择需要拆分的字段：")
    delimiter_options = [("auto", "自动识别")] + [(k, v) for k, v in DELIMITER_LABELS.items()]
    delimiter_choice = ask_option("请选择分隔符：", delimiter_options)
    delimiter = None if delimiter_choice == "auto" else delimiter_choice
    prefix = ask_text("请输入前缀文本（可为空）", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可为空）", allow_empty=True)
    marking = ask_option("请选择文本标记模式：", list(TEXT_MARKING_MODES.items()))
    use_connector = ask_yes_no("是否添加连接符（生成合并列）？", default=False)
    connector = ask_text("请输入连接符（可直接输入空格）", allow_empty=True) if use_connector else None
    result = column_to_row(df, column, delimiter, prefix, suffix, marking, connector)
    state.update_data(
        "列转行", result,
        f"列转行：字段【{column}】，分隔符 {'自动识别' if delimiter is None else DELIMITER_LABELS[delimiter]}，"
        f"标记 {TEXT_MARKING_MODES[marking]}",
    )


def enum_replace_action(state):
    df = state.require_data()
    path = ask_file_path("请输入映射表文件路径（第一列原值，第二列新值）", MAPPING_EXTENSIONS)
    mapping = load_mapping_table(path)
    column = ask_column(list(df.columns), "请选择需要替换枚举值的字段：")
    state.format_rule.enum_rules.append((column, mapping))
    print_info(f"已加载映射表，共 {len(mapping)} 条记录。")
    _show_rule_preview(state)
    state.record("枚举替换配置", f"字段【{column}】映射表 {os.path.basename(path)}")


def numeric_format_action(state):
    df = state.require_data()
    columns = get_columns_by_type(df, NUMERICAL)
    if not columns:
        raise ValueError("当前数据中没有数值型字段。")
    selected = ask_multi_option("请选择需要格式化的数值字段：", columns)
    decimals = ask_int("请输入保留小数位数", default=2, min_value=0, max_value=10)
    number_format = ask_option("请选择数值显示格式：", list(NUMBER_FORMATS.items()))
    rule = state.format_rule
    rule.numeric_columns = _merge(rule.numeric_columns, selected)
    rule.decimal_places = decimals
    rule.number_format = number_format
    _show_rule_preview(state)
    state.record("数值格式化配置", f"字段 {', '.join(selected)}，小数位 {decimals}，{NUMBER_FORMATS[number_format]}")


def date_format_action(state):
    df = state.require_data()
    columns = get_columns_by_type(df, DATE)
    if not columns:
        raise ValueError("当前数据中未识别到日期型字段。")
    selected = ask_multi_option("请选择需要标准化的日期字段：", columns)
    fmt = ask_option("请选择日期输出格式：", DATE_FORMAT_OPTIONS + [("custom", "自定义格式")])
    if fmt == "custom":
        while True:
            fmt = ask_text("请输入自定义日期格式（如 %Y%m%d）")
            try:
                pd.Timestamp(2000, 1, 2).strftime(fmt)
                break
            except ValueError:
                print_error("日期格式无效，请重新输入。")
    rule = state.format_rule
    rule.date_columns = _merge(rule.date_columns, selected)
    rule.date_format = fmt
    _show_rule_preview(state)
    state.record("日期标准化配置", f"字段 {', '.join(selected)}，格式 {fmt}")


def string_process_action(state):
    df = state.require_data()
    columns = get_columns_by_type(df, CATEGORICAL)
    if not columns:
        raise ValueError("当前数据中没有分类型字段可进行字符串处理。")
    selected = ask_multi_option("请选择需要字符串处理的字段：", columns)
    mode = ask_option("请选择字符串处理模式：", list(STRING_MODES.items()))
    rule = state.format_rule
    rule.string_columns = _merge(rule.string_columns, selected)
    rule.string_mode = mode
    _show_rule_preview(state)
    state.record("字符串处理配置", f"字段 {', '.join(selected)}，模式 {STRING_MODES[mode]}")


def rule_manage_action(state):
    rule = state.format_rule
    if rule.is_empty():
        print_info("当前没有已配置的格式化规则。")
        return
    print_title("已配置的格式化规则")
    for line in rule.describe():
        print_info(f"  - {line}")
    if ask_yes_no("是否清空所有格式化规则？", default=False):
        state.format_rule = FormattingRule()
        print_success("格式化规则已清空。")


# ---------------------------------------------------------------------------
# 3 数据内容清洗
# ---------------------------------------------------------------------------

def missing_stats_action(state):
    df = state.require_data()
    print_title("字段维度缺失统计")
    print_dataframe(missing_by_field(df))
    print_title("记录维度缺失统计（仅显示存在的类别）")
    print_dataframe(missing_by_record(df))


def delete_missing_action(state):
    df = state.require_data()
    scope = ask_option("请选择删除范围：", [
        ("all", "所有字段"),
        ("selected", "指定字段"),
    ])
    subset = None
    if scope == "selected":
        subset = ask_multi_option("请选择字段：", list(df.columns))
    how = ask_option("请选择删除条件：", [
        ("any", "指定字段中任一缺失即删除该记录"),
        ("all", "指定字段全部缺失才删除该记录"),
    ])
    result = drop_missing_rows(df, subset, how).reset_index(drop=True)
    removed = len(df) - len(result)
    state.update_data("删除缺失值", result, f"删除含缺失值的记录 {removed} 条")


def fill_missing_action(state):
    df = state.require_data()
    columns = [c for c in df.columns if df[c].isna().any()]
    if not columns:
        print_info("当前数据不存在缺失值，无需填充。")
        return
    column = ask_column(columns, "请选择需要填充缺失值的字段：")
    method = ask_option("请选择填充方法：", [
        ("mean", "均值（仅数值型）"),
        ("median", "中位数（仅数值型）"),
        ("mode", "众数"),
        ("ffill", "前向填充"),
        ("bfill", "后向填充"),
        ("constant", "自定义常量"),
    ])
    method_text = method
    if method == "constant":
        method_text = "constant:" + ask_text("请输入填充常量")
    before = int(df[column].isna().sum())
    result = handle_missing_values_fill(df, column, method_text)
    filled = before - int(result[column].isna().sum())
    state.update_data("填充缺失值", result, f"字段【{column}】使用 {method_text} 填充 {filled} 个缺失值")


def _numeric_column_choice(df, prompt):
    columns = get_columns_by_type(df, NUMERICAL)
    if not columns:
        raise ValueError("当前数据中没有数值型字段。")
    return ask_column(columns, prompt)


def iqr_detect_action(state):
    df = state.require_data()
    column = _numeric_column_choice(df, "请选择需要进行 IQR 异常值检测的数值字段：")
    numeric = pd.to_numeric(df[column], errors="coerce")
    q1, q3, lower, upper = iqr_bounds(numeric)
    outliers = detect_outliers_iqr(df, column)
    print_title(f"IQR 异常值检测：{column}")
    print_info(f"Q1={q1:.4f}，Q3={q3:.4f}，IQR={q3 - q1:.4f}")
    print_info(f"判定边界：下界={lower:.4f}，上界={upper:.4f}")
    print_info(f"检测到异常记录 {len(outliers)} 条（占比 {len(outliers) / max(len(df), 1):.2%}）")
    if len(outliers):
        print_dataframe(outliers.head(20))
    state.record("IQR异常值检测", f"字段【{column}】检测到 {len(outliers)} 条异常记录")


def zscore_action(state):
    df = state.require_data()
    column = _numeric_column_choice(df, "请选择需要进行 Z-score 标准化的数值字段：")
    threshold = ask_float("请输入 Z-score 异常阈值", default=DEFAULT_ZSCORE_THRESHOLD,
                          min_value=0.5, max_value=10)
    mask = outlier_mask(df, column, "zscore", threshold)
    count = int(mask.sum())
    print_info(f"|Z| > {threshold} 的异常记录共 {count} 条。")
    if ask_yes_no("是否新增 Z-score 标准化列到当前数据？", default=True):
        result = zscore_normalize(df, column)
        state.update_data("Z-score标准化", result, f"字段【{column}】Z-score标准化（阈值 {threshold}）")
    else:
        state.record("Z-score异常检测", f"字段【{column}】阈值 {threshold} 检测到 {count} 条异常记录")


def outlier_handle_action(state):
    df = state.require_data()
    column = _numeric_column_choice(df, "请选择需要处理异常值的数值字段：")
    method = ask_option("请选择异常值检测方法：", OUTLIER_METHODS)
    threshold = DEFAULT_ZSCORE_THRESHOLD
    if method == "zscore":
        threshold = ask_float("请输入 Z-score 异常阈值", default=DEFAULT_ZSCORE_THRESHOLD,
                              min_value=0.5, max_value=10)
    handling = ask_option("请选择异常值处理方式：", OUTLIER_HANDLING_MODES)
    result, count = handle_outliers(df, column, method, handling, threshold)
    labels = dict(OUTLIER_HANDLING_MODES)
    state.update_data("异常值处理", result,
                      f"字段【{column}】{method} 检测到 {count} 个异常值，处理方式：{labels[handling]}")


# ---------------------------------------------------------------------------
# 4 统计分析
# ---------------------------------------------------------------------------

def descriptive_action(state):
    df = state.require_data()
    columns = ask_multi_option("请选择需要统计的字段：", list(df.columns))
    for column in columns:
        dtype = infer_data_type(df[column])
        if dtype == NUMERICAL:
            work = df.copy()
            work[column] = pd.to_numeric(df[column], errors="coerce")
            stats = get_descriptive_stats(work, column)
            print_title(f"数值字段描述性统计：{column}")
            print_dataframe(pd.DataFrame([
                {"指标": "均值", "数值": f"{stats['mean']:.4f}"},
                {"指标": "中位数", "数值": f"{stats['median']:.4f}"},
                {"指标": "标准差（样本）", "数值": f"{stats['std']:.4f}"},
                {"指标": "极差", "数值": f"{stats['range']:.4f}"},
                {"指标": "25% 分位数（Q1）", "数值": f"{stats['quartiles']['25%']:.4f}"},
                {"指标": "75% 分位数（Q3）", "数值": f"{stats['quartiles']['75%']:.4f}"},
            ]))
        else:
            stats = get_descriptive_stats(df, column)
            print_title(f"分类字段统计：{column}（类型：{dtype}）")
            rows = [
                {"取值": k, "频数": stats["counts"][k], "频率": f"{stats['frequencies'][k]:.2%}"}
                for k in stats["counts"]
            ]
            print_dataframe(pd.DataFrame(rows, columns=["取值", "频数", "频率"]))
            print_info(f"众数：{'、'.join(stats['mode']) if stats['mode'] else '无'}")
            print_info(f"唯一值数量：{stats['unique_count']}")
    state.record("描述性统计", f"字段 {', '.join(columns)}")


def distribution_action(state):
    df = state.require_data()
    column = _numeric_column_choice(df, "请选择需要生成频数分布的数值字段：")
    method = ask_option("请选择分箱方法：", DISTRIBUTION_METHODS)
    bins = ask_int("请输入分箱数量", default=10, min_value=2, max_value=100)
    table = frequency_distribution(df, column, method, bins)
    print_title(f"频数分布：{column}")
    table_show = table.copy()
    table_show["频率"] = table_show["频率"].map(lambda v: f"{v:.2%}")
    print_dataframe(table_show)
    state.record("频数分布", f"字段【{column}】{dict(DISTRIBUTION_METHODS)[method]}，{bins} 组")


def correlation_action(state):
    df = state.require_data()
    columns = get_columns_by_type(df, NUMERICAL)
    if len(columns) < 2:
        raise ValueError("数据中数值型字段不足两个，无法计算相关系数。")
    selected = ask_multi_option("请选择至少两个数值字段：", columns)
    if len(selected) < 2:
        raise ValueError("请至少选择两个数值字段。")
    method = ask_option("请选择相关系数方法：", CORRELATION_METHODS)
    matrix = correlation_matrix(df, selected, method)
    print_title(f"相关系数矩阵（{dict(CORRELATION_METHODS)[method]}）")
    print_dataframe(matrix.round(4).reset_index().rename(columns={"index": "字段"}))
    state.record("相关系数", f"{method}：{', '.join(selected)}")


# ---------------------------------------------------------------------------
# 5 数据拆分与导出
# ---------------------------------------------------------------------------

def split_export_action(state):
    df = state.require_data()
    field_name = ask_column(list(df.columns), "请选择用于拆分的分类字段：")
    apply_rule = False
    if not state.format_rule.is_empty():
        apply_rule = ask_yes_no("是否应用已配置的格式化规则后再导出？", default=True)
    export_df = state.format_rule.apply(df) if apply_rule else df
    groups = split_by_field(export_df, field_name)
    print_title(f"按字段【{field_name}】拆分结果：共 {len(groups)} 组")
    for label, sub in groups.items():
        print_info(f"  {label}：{len(sub)} 行")
    mode = ask_option("请选择导出方式：", [
        ("workbook", "单个 Excel 文件（每组一个工作表）"),
        ("excel_files", "多个 Excel 文件（每组一个文件）"),
        ("csv_files", "多个 CSV 文件（每组一个文件）"),
    ])
    directory = ask_dir_path("请输入导出目录")
    outputs = []
    if mode == "workbook":
        base = ask_text("请输入输出文件名（不含扩展名）", default="拆分结果")
        path = unique_path(os.path.join(directory, f"{base}.xlsx"))
        outputs = write_excel_workbook(groups, path)
        for label, item in zip(groups.keys(), outputs):
            if label != item.sheet_name:
                print_info(f"  分组名【{label}】不符合工作表命名规则，已调整为【{item.sheet_name}】")
    elif mode == "excel_files":
        outputs = write_excel_per_group(groups, directory)
    else:
        outputs = write_csv_per_group(groups, directory, encoding="utf-8-sig", sep=",")
    for item in outputs:
        print_success(f"已导出：{item.file_name}" + (f"（工作表：{item.sheet_name}）" if item.sheet_name and item.format == "xlsx" else ""))
    state.record("数据拆分导出", f"字段【{field_name}】拆分为 {len(groups)} 组，导出 {len(outputs)} 个文件")


# ---------------------------------------------------------------------------
# 6 操作历史
# ---------------------------------------------------------------------------

def view_history_action(state):
    entries = state.history.entries()
    if not entries:
        print_info("暂无操作历史记录。")
        return
    rows = [{
        "编号": i,
        "时间": e.timestamp,
        "操作类型": e.operation_type,
        "描述": e.description,
        "结果数据": "有" if e.result is not None else "无",
        "已保存文件": e.saved_result or "-",
    } for i, e in enumerate(entries, 1)]
    print_title("操作历史记录")
    print_dataframe(pd.DataFrame(rows), max_rows=200)
    if ask_yes_no("是否预览某条记录的结果数据？", default=False):
        index = ask_int("请输入记录编号", min_value=1, max_value=len(entries))
        entry = state.history.get(index)
        if entry.result is None:
            print_info("该记录没有结果数据。")
        else:
            print_dataframe(entry.result.head(state.preview_rows), max_rows=state.preview_rows)


def save_history_result_action(state):
    if len(state.history) == 0:
        raise ValueError("暂无操作历史记录。")
    index = ask_int("请输入需要保存结果的记录编号", min_value=1, max_value=len(state.history))
    directory = ask_dir_path("请输入保存目录")
    path = state.history.save_result(index, directory)
    print_success(f"结果已保存至：{path}")


def load_result_action(state):
    path = ask_file_path("请输入结果文件路径（.csv/.xlsx）", (".csv", ".xlsx", ".xls"))
    df = OperationHistory.load_result(path)
    name = f"加载结果:{os.path.basename(path)}"
    state.set_current(name, df)
    state.format_rule = FormattingRule()
    state.history.add("加载结果", f"加载结果文件 {os.path.basename(path)} 为当前数据", df)
    print_success(f"已加载结果文件，共 {len(df)} 行 × {df.shape[1]} 列，并设为当前数据。")


def save_history_list_action(state):
    directory = ask_dir_path("请输入保存目录")
    file_name = ask_text("请输入历史记录文件名（.json）", default="history.json")
    if not file_name.lower().endswith(".json"):
        file_name += ".json"
    path = state.history.save_history(os.path.join(directory, file_name))
    print_success(f"历史记录清单已保存至：{path}")


def load_history_list_action(state):
    path = ask_file_path("请输入历史记录文件路径（.json）", (".json",))
    count = state.history.load_history(path)
    print_success(f"已加载 {count} 条历史记录。")


# ---------------------------------------------------------------------------
# 菜单结构与调度
# ---------------------------------------------------------------------------

MENUS = {
    "1": ("数据导入", [
        ("导入工作簿（单个/批量工作表）", import_workbook_action),
        ("查看数据元信息", show_metadata_action),
        ("数据预览", preview_action),
        ("切换当前工作表", switch_sheet_action),
    ]),
    "2": ("数据格式操作", [
        ("行转列", row_to_column_action),
        ("列转行", column_to_row_action),
        ("枚举值替换（映射表）", enum_replace_action),
        ("数值格式化", numeric_format_action),
        ("日期标准化", date_format_action),
        ("字符串处理", string_process_action),
        ("查看/清空格式化规则", rule_manage_action),
    ]),
    "3": ("数据内容清洗", [
        ("缺失值统计", missing_stats_action),
        ("删除缺失值", delete_missing_action),
        ("填充缺失值", fill_missing_action),
        ("IQR 异常值检测", iqr_detect_action),
        ("Z-score 标准化与异常检测", zscore_action),
        ("异常值处理（标记/删除/替换）", outlier_handle_action),
    ]),
    "4": ("统计分析", [
        ("描述性统计", descriptive_action),
        ("频数分布", distribution_action),
        ("相关系数", correlation_action),
    ]),
    "5": ("数据拆分与导出", [
        ("按字段拆分并导出", split_export_action),
    ]),
    "6": ("操作历史", [
        ("查看操作历史", view_history_action),
        ("保存历史结果为文件", save_history_result_action),
        ("加载结果文件为当前数据", load_result_action),
        ("保存历史记录清单（JSON）", save_history_list_action),
        ("加载历史记录清单（JSON）", load_history_list_action),
    ]),
}


def safe_call(func, state):
    """执行功能函数并统一处理错误，保证程序不因单次操作异常而退出。"""
    try:
        func(state)
    except BackToMenu:
        print_info("已取消当前操作。")
    except Exception as exc:  # noqa: BLE001 - 面向用户的统一错误提示
        print_error(str(exc) or type(exc).__name__)


def _print_main_menu():
    print_title("主菜单")
    for key, (title, _) in MENUS.items():
        print(f"  {key}. {title}")
    print("  0. 退出程序")
    print("  提示：可直接输入「编号.子编号」（如 2.3）跳转到对应功能。")


def _dispatch_command(state, raw):
    match = re.fullmatch(r"([1-6])(?:\.(\d+))?", raw)
    if not match:
        print_error("无效命令，请输入菜单中显示的编号（如 2 或 2.3）。")
        return
    key, sub = match.group(1), match.group(2)
    _, items = MENUS[key]
    if sub is None:
        run_menu(state, key)
        return
    index = int(sub)
    if not 1 <= index <= len(items):
        print_error(f"子功能编号无效，请输入 1 到 {len(items)} 之间的编号。")
        return
    safe_call(items[index - 1][1], state)


def run_menu(state, key):
    """子菜单循环：输入 q 返回主菜单；输入「编号.子编号」可直接切换功能。"""
    title, items = MENUS[key]
    while True:
        print_title(f"【{key}】{title}")
        for i, (label, _) in enumerate(items, 1):
            print(f"  {i}. {label}")
        print("  q. 返回主菜单")
        raw = read_line("请选择子功能编号: ")
        if raw in ("q", "Q", "返回"):
            return
        if re.fullmatch(r"[1-6]\.\d+", raw):
            _dispatch_command(state, raw)
            continue
        if raw.isdigit() and 1 <= int(raw) <= len(items):
            safe_call(items[int(raw) - 1][1], state)
        else:
            print_error(f"请输入 1 到 {len(items)} 之间的编号，或输入 q 返回主菜单。")


def run():
    """程序主循环。"""
    state = AppState()
    print_title("命令行数据预处理与分析工具")
    print_info("提示：输入 q 可取消当前操作并返回上一级菜单。")
    try:
        while True:
            _print_main_menu()
            raw = read_line("请选择功能编号: ")
            if raw in ("0", "q", "Q", "退出", "exit"):
                print_info("感谢使用，再见！")
                break
            if not raw:
                continue
            _dispatch_command(state, raw)
    except KeyboardInterrupt:
        print_info("\n程序已中断，退出。")
    except SystemExit as exc:
        print_info(str(exc.code) if isinstance(exc.code, str) else "程序已退出。")
