"""Interactive command menu of the data preprocessing and analysis tool."""

import codecs
import pprint

import pandas as pd
from pandas.api import types as ptypes

import analysis
import cli_utils as cu
import data_io
import data_processor as dp
import exporter
from history import History

DEFAULT_PREVIEW_ROWS = 10
DEFAULT_OUTPUT_DIR = "output"
DEFAULT_HISTORY_FILE = "history.json"

DELIMITER_CHOICES = {"逗号": ",", "分号": ";", "空格": " ", "竖线": "|", "换行": "\n"}
CSV_DELIMITER_CHOICES = {"逗号": ",", "分号": ";", "制表符": "\t"}
MARK_CHOICES = {"不加标记": "none", "单引号": "single", "双引号": "double"}
DATE_INPUT_CHOICES = {
    "自动识别": None,
    "YYYY-MM-DD": "%Y-%m-%d",
    "YYYY/MM/DD": "%Y/%m/%d",
    "DD/MM/YYYY": "%d/%m/%Y",
    "MM/DD/YYYY": "%m/%d/%Y",
}
STRING_CHOICES = {
    "转大写": "upper",
    "转小写": "lower",
    "首字母大写": "title",
    "去除首尾空格": "trim",
    "去除全部空格": "remove_spaces",
    "过滤特殊字符": "filter_special",
}
NUMERIC_CHOICES = {"固定小数位": "fixed", "百分比": "percent", "科学计数法": "scientific"}
EXPORT_CHOICES = [
    "Excel多工作表（单文件，每个取值一个工作表）",
    "Excel独立文件（每个取值一个文件）",
    "CSV批量导出",
]
MAIN_MENU = [
    ("1", "数据导入"),
    ("2", "元数据与数据预览"),
    ("3", "数据格式操作（行列转换 / 数据格式化）"),
    ("4", "数据内容清洗（缺失值 / 异常值）"),
    ("5", "统计分析（描述统计 / 频数分布 / 相关系数）"),
    ("6", "数据拆分与导出"),
    ("7", "查看操作历史"),
    ("8", "保存历史结果"),
    ("9", "加载历史结果"),
    ("0", "退出程序"),
]


class AppState:
    """Holds the session state: imported sheets, active dataset and history."""

    def __init__(self):
        self.source_path = None
        self.sheets = {}
        self.active_name = None
        self.df = None
        self.preview_rows = DEFAULT_PREVIEW_ROWS
        self.history = History()
        self.format_config = {}


def require_data(state):
    if state.df is None:
        print("尚未导入数据，请先执行『数据导入』。")
        return False
    return True


def numeric_choices(df):
    columns = analysis.numeric_columns(df)
    if not columns:
        raise ValueError("当前数据集中没有数值字段。")
    return columns


def record_result(state, operation, result, replace_current=False):
    """Record an operation result in history; optionally make it the active dataset."""
    index = state.history.add(operation, result)
    print(f"已记录到操作历史（编号 {index}）。")
    if replace_current and isinstance(result, pd.DataFrame):
        if cu.ask_yes_no("是否将该结果设为当前数据集", default=False):
            state.df = result.reset_index(drop=True)
            print("当前数据集已更新。")


def show_table(df, rows):
    print(df.head(rows).to_string())
    if len(df) > rows:
        print(f"（共 {len(df)} 行，仅显示前 {rows} 行）")


def print_main_menu(state):
    print("\n==================== 主菜单 ====================")
    if state.df is not None:
        print(f"当前工作表: {state.active_name}  行数: {len(state.df)}  列数: {state.df.shape[1]}")
    else:
        print("当前未导入数据")
    for key, label in MAIN_MENU:
        print(f"  {key}. {label}")


# ---------------------------------------------------------------------------
# 1. Data import
# ---------------------------------------------------------------------------

def handle_import(state):
    raw_path = cu.ask("请输入 Excel 文件路径（.xlsx / .xls）")
    path = data_io.validate_excel_path(raw_path)
    names = data_io.list_sheet_names(path)
    print(f"共发现 {len(names)} 个工作表：")
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    mode = cu.ask_choice("导入方式", ["单个工作表", "批量导入全部工作表"], default="1")
    if mode == "批量导入全部工作表":
        selected = list(names)
    else:
        selected = [cu.ask_choice("请选择工作表", names)]
    sheets = data_io.load_sheets(path, selected)

    state.source_path = path
    state.sheets = sheets
    state.active_name = selected[0]
    if len(selected) > 1:
        state.active_name = cu.ask_choice("请选择当前活动工作表", selected)
    state.df = sheets[state.active_name]
    print("导入完成：")
    for name in selected:
        print(f"  {name}: {len(sheets[name])} 行 × {sheets[name].shape[1]} 列")
    print(f"当前活动工作表: {state.active_name}")


# ---------------------------------------------------------------------------
# 2. Metadata and preview
# ---------------------------------------------------------------------------

def handle_metadata(state):
    if not require_data(state):
        return
    if len(state.sheets) > 1 and cu.ask_yes_no("是否切换活动工作表", default=False):
        state.active_name = cu.ask_choice("请选择工作表", list(state.sheets))
        state.df = state.sheets[state.active_name]
    df = state.df
    print(f"\n工作表: {state.active_name}  行数: {len(df)}  列数: {df.shape[1]}")
    print(data_io.get_metadata(df).to_string(index=False))
    state.preview_rows = cu.ask_int("预览行数", default=state.preview_rows, min_value=1)
    print(data_io.preview(df, state.preview_rows).to_string())


# ---------------------------------------------------------------------------
# 3. Data format operations
# ---------------------------------------------------------------------------

def handle_format(state):
    if not require_data(state):
        return
    choice = cu.ask_choice("数据格式操作", ["行列转换", "数据格式化"])
    if choice == "行列转换":
        _row_column_transform(state)
    else:
        _data_formatting(state)


def _row_column_transform(state):
    df = state.df
    mode = cu.ask_choice("转换方式", ["行转列（按键字段聚合）", "列转行（逐行生成）"])
    if mode.startswith("行转列"):
        key = cu.ask_choice("请选择聚合键字段", list(df.columns))
        value_options = [c for c in df.columns if c != key]
        value = cu.ask_choice("请选择值字段", value_options)
        delimiter_label = cu.ask_choice("分隔符", list(DELIMITER_CHOICES))
        delimiter = DELIMITER_CHOICES[delimiter_label]
        connector = cu.ask("中间连接符（直接回车表示无，首尾空白会被去除）", default="")
        prefix = cu.ask("前缀文本（可留空）", default="")
        suffix = cu.ask("后缀文本（可留空）", default="")
        result = dp.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
        record_result(state, "行转列", result)
    else:
        columns = cu.ask_multi_choice("请选择要合并输出的字段（分隔符固定为逗号）", list(df.columns))
        connector = cu.ask("中间连接符（直接回车表示无，首尾空白会被去除）", default="")
        prefix = cu.ask("前缀文本（可留空）", default="")
        suffix = cu.ask("后缀文本（可留空）", default="")
        mark_label = cu.ask_choice("文本标记方式", list(MARK_CHOICES), default="1")
        result = dp.column_to_row(df, columns, connector, prefix, suffix, MARK_CHOICES[mark_label])
        record_result(state, "列转行", result)


def _save_rule(state, kind, column, payload):
    state.format_config.setdefault(kind, {})[column] = payload
    print(f"已将规则加入导出格式配置（{kind}: {column}）。导出时可选择应用。")


def _data_formatting(state):
    df = state.df
    op = cu.ask_choice("格式化类型", ["枚举值替换", "数值格式化", "日期标准化", "字符串处理"])
    if op == "枚举值替换":
        column = cu.ask_choice("请选择字段", list(df.columns))
        while True:
            text = cu.ask("请输入映射，格式 key=value，多个用逗号分隔（如 男=M,女=F）")
            try:
                mapping = dp.parse_mapping_text(text)
                break
            except ValueError as exc:
                print(f"输入无效：{exc}")
        result = dp.replace_enum_values(df, column, mapping)
        rule = (("enum", column, mapping))
    elif op == "数值格式化":
        column = cu.ask_choice("请选择数值字段", numeric_choices(df))
        decimals = cu.ask_int("小数位数", default=2, min_value=0, max_value=15)
        mode_label = cu.ask_choice("格式化方式", list(NUMERIC_CHOICES))
        mode = NUMERIC_CHOICES[mode_label]
        result = dp.format_numeric(df, column, decimals, mode)
        rule = ("numeric", column, {"decimals": decimals, "mode": mode})
    elif op == "日期标准化":
        column = cu.ask_choice("请选择日期字段", list(df.columns))
        input_label = cu.ask_choice("输入日期格式", list(DATE_INPUT_CHOICES), default="1")
        input_format = DATE_INPUT_CHOICES[input_label]
        result = dp.standardize_dates(df, column, input_format)
        rule = ("date", column, input_format)
    else:
        column = cu.ask_choice("请选择文本字段", list(df.columns))
        mode_label = cu.ask_choice("字符串处理方式", list(STRING_CHOICES))
        mode = STRING_CHOICES[mode_label]
        result = dp.process_strings(df, column, mode)
        rule = ("string", column, mode)

    print("格式化结果预览：")
    show_table(result, state.preview_rows)
    record_result(state, f"数据格式化-{op}", result)
    if cu.ask_yes_no("是否将此规则保存到导出格式配置（导出时应用）", default=False):
        _save_rule(state, *rule)


# ---------------------------------------------------------------------------
# 4. Data content cleaning
# ---------------------------------------------------------------------------

def handle_cleaning(state):
    if not require_data(state):
        return
    op = cu.ask_choice("数据内容清洗", ["缺失值统计", "缺失值处理", "异常值检测与处理"])
    if op == "缺失值统计":
        _missing_stats(state)
    elif op == "缺失值处理":
        _missing_handling(state)
    else:
        _outlier_handling(state)


def _missing_stats(state):
    stats = dp.missing_record_stats(state.df)
    print("\n记录维度缺失值统计：")
    print(f"  总记录数: {stats['total_records']}")
    print(f"  含缺失值的记录数: {stats['records_with_missing']}")
    print(f"  完整记录数: {stats['complete_records']}")
    print(f"  缺失记录比例: {stats['missing_record_ratio']:.2%}")
    record_result(state, "缺失值统计", pd.DataFrame([stats]))


def _missing_handling(state):
    df = state.df
    action = cu.ask_choice("缺失值处理方式", ["删除含缺失值的记录", "填充数值字段缺失值"])
    if action == "删除含缺失值的记录":
        result = dp.delete_missing_rows(df)
        print(f"删除后记录数: {len(result)}（原始 {len(df)}）")
        record_result(state, "删除缺失值记录", result, replace_current=True)
        return
    column = cu.ask_choice("请选择数值字段", numeric_choices(df))
    method_label = cu.ask_choice("填充方式", ["均值", "中位数", "众数", "自定义值"])
    if method_label == "自定义值":
        value = cu.ask("请输入自定义填充值（数值）")
        method = f"custom:{value}"
    else:
        method = {"均值": "mean", "中位数": "median", "众数": "mode"}[method_label]
    result = dp.handle_missing_values_fill(df, column, method)
    record_result(state, f"缺失值填充-{column}", result, replace_current=True)


def _outlier_handling(state):
    df = state.df
    method = cu.ask_choice("异常值检测方法", ["IQR算法", "Z-score标准化"])
    column = cu.ask_choice("请选择数值字段", numeric_choices(df))
    if method == "IQR算法":
        outliers = analysis.detect_outliers_iqr(df, column)
        print(f"IQR 检测到异常记录 {len(outliers)} 条。")
        if len(outliers):
            show_table(outliers, state.preview_rows)
        action = cu.ask_choice("处理方式", ["仅查看异常记录", "标记异常值", "替换异常值（中位数）"])
        if action == "仅查看异常记录":
            record_result(state, f"IQR异常值-{column}", outliers)
        elif action == "标记异常值":
            result = dp.handle_iqr_outliers(df, column, "mark")
            record_result(state, f"IQR异常标记-{column}", result, replace_current=True)
        else:
            result = dp.handle_iqr_outliers(df, column, "replace")
            record_result(state, f"IQR异常替换-{column}", result, replace_current=True)
    else:
        threshold = cu.ask_float("请输入 Z-score 阈值（大于 0，常用 3）", default=3.0, min_value=0)
        action = cu.ask_choice("处理方式", ["标记异常值", "替换异常值（中位数）"])
        mode = "mark" if action == "标记异常值" else "replace"
        result = dp.zscore_transform(df, column, threshold, mode)
        outlier_count = int(result[f"{column}_zscore"].abs().gt(threshold).sum())
        print(f"|Z| > {threshold} 的记录数: {outlier_count}")
        record_result(state, f"Z-score处理-{column}", result, replace_current=True)


# ---------------------------------------------------------------------------
# 5. Statistical analysis
# ---------------------------------------------------------------------------

def print_stats(column, stats):
    print(f"\n字段：{column}")
    if "quartiles" in stats:
        print(
            f"  均值: {stats['mean']:.4f}  中位数: {stats['median']:.4f}  "
            f"标准差: {stats['std']:.4f}  极差: {stats['range']:.4f}"
        )
        print(
            f"  25% 分位数: {stats['quartiles']['25%']:.4f}  "
            f"75% 分位数: {stats['quartiles']['75%']:.4f}"
        )
    elif "counts" in stats:
        print(f"  唯一值数量: {stats['unique_count']}  众数: {stats['mode']}")
        table = pd.DataFrame({"频数": stats["counts"], "频率": stats["frequencies"]})
        print(table.to_string())
    else:
        print(
            f"  字段类型: {stats['field_type']}  非空记录数: {stats['non_null_count']}  "
            f"唯一值数量: {stats['unique_count']}  众数: {stats['mode']}"
        )


def handle_stats(state):
    if not require_data(state):
        return
    df = state.df
    op = cu.ask_choice("统计分析", ["描述性统计", "频数分布", "相关系数"])
    if op == "描述性统计":
        scope = cu.ask_choice("统计范围", ["单个字段", "全部字段"])
        columns = [cu.ask_choice("请选择字段", list(df.columns))] if scope == "单个字段" else list(df.columns)
        for column in columns:
            try:
                stats = analysis.get_descriptive_stats(df, column)
            except ValueError as exc:
                print(f"字段 {column} 跳过：{exc}")
                continue
            print_stats(column, stats)
            record_result(state, f"描述性统计-{column}", pprint.pformat(stats))
    elif op == "频数分布":
        column = cu.ask_choice("请选择数值字段", numeric_choices(df))
        bins = cu.ask_int("分箱数量", default=10, min_value=1, max_value=1000)
        method_label = cu.ask_choice("分箱方式", ["等宽分箱", "等频分箱"])
        method = "width" if method_label == "等宽分箱" else "frequency"
        table = analysis.frequency_distribution(df, column, bins, method)
        show_table(table, state.preview_rows)
        record_result(state, f"频数分布-{column}", table)
    else:
        choices = numeric_choices(df)
        if len(choices) < 2:
            print("相关系数计算至少需要两个数值字段。")
            return
        scope = cu.ask_choice("字段范围", ["全部数值字段", "自选字段"])
        columns = None if scope == "全部数值字段" else cu.ask_multi_choice("请选择数值字段", choices)
        method_label = cu.ask_choice("相关系数方法", ["Pearson", "Spearman"])
        matrix = analysis.correlation_matrix(df, columns, method_label.lower())
        print(matrix.round(4).to_string())
        record_result(state, f"相关系数-{method_label}", matrix)


# ---------------------------------------------------------------------------
# 6. Splitting and export
# ---------------------------------------------------------------------------

def handle_export(state):
    if not require_data(state):
        return
    df = state.df
    field = cu.ask_choice("请选择拆分字段（按其取值拆分）", list(df.columns))
    fmt = cu.ask_choice("导出方式", EXPORT_CHOICES)
    output_dir = cu.ask("输出目录", default=DEFAULT_OUTPUT_DIR)
    config = None
    if state.format_config and cu.ask_yes_no("是否应用已配置的格式化规则", default=True):
        config = state.format_config

    if fmt != "CSV批量导出":
        paths, sheet_names = exporter.export_split_to_excel(
            df, field, output_dir, config, separate_files=(fmt == EXPORT_CHOICES[1])
        )
        changed = {k: v for k, v in sheet_names.items() if k != v}
        if changed:
            print("以下字段值因不符合工作表命名规则已自动调整：")
            for original, sheet in changed.items():
                print(f"  {original} -> {sheet}")
    else:
        delimiter_label = cu.ask_choice("CSV 分隔符", list(CSV_DELIMITER_CHOICES))
        delimiter = CSV_DELIMITER_CHOICES[delimiter_label]
        while True:
            encoding = cu.ask("编码格式", default="utf-8-sig")
            try:
                codecs.lookup(encoding)
                break
            except LookupError:
                print("输入无效：不支持的编码格式。")
        paths = exporter.export_split_to_csv(df, field, output_dir, delimiter, encoding, config)

    print("导出完成，生成文件：")
    for path in paths:
        print(f"  {path}")
    record_result(state, "数据拆分导出", pd.DataFrame({"输出文件": paths}))


# ---------------------------------------------------------------------------
# 7-9. History
# ---------------------------------------------------------------------------

def handle_history_view(state):
    entries = state.history.entries()
    if not entries:
        print("暂无操作历史。")
        return
    print("\n操作历史：")
    for entry in entries:
        print(f"  {entry['index']:>3}  {entry['time']}  {entry['operation']}")
    index = cu.ask_int("输入编号查看详情（0 返回）", default=0, min_value=0, max_value=len(entries))
    if index == 0:
        return
    entry = state.history.get(index)
    print(f"\n[{entry['index']}] {entry['time']} {entry['operation']}")
    result = entry["result"]
    if isinstance(result, pd.DataFrame):
        show_table(result, state.preview_rows)
    elif isinstance(result, dict):
        pprint.pprint(result)
    elif result is None:
        print("（无结果内容）")
    else:
        print(result)


def handle_save_history(state):
    if not len(state.history):
        print("暂无可保存的历史记录。")
        return
    path = cu.ask("保存文件路径", default=DEFAULT_HISTORY_FILE)
    state.history.save(path)
    print(f"已保存 {len(state.history)} 条历史记录到：{path}")


def handle_load_history(state):
    path = cu.ask("加载文件路径", default=DEFAULT_HISTORY_FILE)
    loaded = History()
    count = loaded.load(path)
    state.history = loaded
    print(f"已加载 {count} 条历史记录。")


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

HANDLERS = {
    "1": handle_import,
    "2": handle_metadata,
    "3": handle_format,
    "4": handle_cleaning,
    "5": handle_stats,
    "6": handle_export,
    "7": handle_history_view,
    "8": handle_save_history,
    "9": handle_load_history,
}


def run():
    """Run the interactive program. Every function is reachable from the main menu at any time."""
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具。")
    while True:
        try:
            print_main_menu(state)
            choice = cu.ask("请选择功能编号")
            if choice == "0":
                print("程序已退出。")
                break
            handler = HANDLERS.get(choice)
            if handler is None:
                print("输入无效：请输入主菜单中的功能编号。")
                continue
            handler(state)
        except (KeyboardInterrupt, EOFError):
            print("\n程序已退出。")
            break
        except Exception as exc:  # keep the session alive on recoverable errors
            print(f"操作失败：{exc}")
