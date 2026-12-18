"""Interactive command-line interface (Chinese prompts)."""
from __future__ import annotations

import math
import os
import re

import pandas as pd

import analysis
import data_io
import data_processor as dp
import exporter
from data_io import DataImportError
from field_utils import DATA_NUMERICAL, infer_data_type
from history import OperationHistory

MAIN_MENU_ITEMS = ["数据导入", "数据格式操作", "数据内容清洗", "统计分析", "数据拆分与导出", "历史记录"]
TYPE_LABELS = {"numerical": "数值", "text": "文本", "date": "日期"}
HANDLING_OPTIONS = {"1": "仅标记异常值", "2": "截断为边界值", "3": "替换为中位数", "4": "删除异常记录"}
HANDLING_MAP = {"1": "mark", "2": "clip", "3": "median", "4": "remove"}
DELIMITERS = {"1": (",", "逗号 ,"), "2": (";", "分号 ;"), "3": ("\t", "制表符"),
              "4": ("|", "竖线 |"), "5": (" ", "空格")}


class SwitchRequest(Exception):
    """Raised when the user types g<number> to jump directly to another function."""

    def __init__(self, target: int):
        super().__init__(target)
        self.target = target


class AppState:
    def __init__(self):
        self.data_file = None
        self.sheets: dict = {}
        self.current_sheet = None
        self.formatting_rule = dp.FormattingRule()
        self.history = OperationHistory()

    @property
    def df(self):
        if self.current_sheet is None:
            return None
        return self.sheets.get(self.current_sheet)

    def set_current_data(self, df: pd.DataFrame) -> None:
        self.sheets[self.current_sheet] = df


# ------------------------------------------------------------------ input helpers

def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        raise SystemExit("\n检测到输入结束，程序已退出。")


def ask_nonempty(prompt: str) -> str:
    while True:
        raw = ask(prompt)
        if raw:
            return raw
        print("输入错误：输入不能为空，请重新输入。")


def ask_int(prompt: str, min_value=None, max_value=None, default=None) -> int:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        if not re.fullmatch(r"[+-]?\d+", raw):
            print("输入错误：请输入整数。")
            continue
        value = int(raw)
        if min_value is not None and value < min_value:
            print(f"输入错误：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：数值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt: str, min_value=None, exclusive_min: bool = False, default=None) -> float:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入错误：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入错误：数值必须为有限数字。")
            continue
        if min_value is not None:
            if exclusive_min and value <= min_value:
                print(f"输入错误：数值必须大于 {min_value}。")
                continue
            if not exclusive_min and value < min_value:
                print(f"输入错误：数值不能小于 {min_value}。")
                continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {suffix}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入错误：请输入 y 或 n。")


def ask_option(prompt: str, options: dict) -> str:
    for key, label in options.items():
        print(f"  {key}. {label}")
    while True:
        raw = ask(prompt)
        if raw in options:
            return raw
        print("输入错误：请输入列表中的编号。")


def choose(title: str, items: list, back_label: str = "返回") -> int:
    """Show a numbered menu. Returns 0 for back/exit, or the selected 1-based index."""
    print(f"\n========== {title} ==========")
    for index, label in enumerate(items, start=1):
        print(f"  {index}. {label}")
    print(f"  0. {back_label}")
    print("  提示：输入 g+编号（如 g2）可直接切换到其他主功能。")
    while True:
        raw = ask("请输入功能编号：")
        switch = re.fullmatch(r"[gG]([1-6])", raw)
        if switch:
            raise SwitchRequest(int(switch.group(1)))
        if re.fullmatch(r"\d+", raw) and int(raw) <= len(items):
            return int(raw)
        print("输入错误：请输入菜单中列出的编号。")


# ------------------------------------------------------------------ column helpers

def _candidates(df, numeric_only: bool) -> list:
    return [c for c in df.columns
            if not numeric_only or infer_data_type(df[c]) == DATA_NUMERICAL]


def _resolve(token: str, candidates: list):
    if token.isdigit():
        index = int(token)
        if 1 <= index <= len(candidates):
            return candidates[index - 1]
        return None
    for column in candidates:
        if str(column) == token:
            return column
    return None


def _print_columns(df, candidates: list) -> None:
    print("可选字段：")
    for index, column in enumerate(candidates, start=1):
        label = TYPE_LABELS[infer_data_type(df[column])]
        print(f"  {index}. {column}  [{label}]")


def ask_column(df, prompt: str, numeric_only: bool = False):
    candidates = _candidates(df, numeric_only)
    if not candidates:
        print("提示：当前数据中没有符合条件的字段。")
        return None
    _print_columns(df, candidates)
    while True:
        column = _resolve(ask(prompt), candidates)
        if column is not None:
            return column
        print("输入错误：请输入字段编号或字段名。")


def ask_columns(df, prompt: str) -> list:
    candidates = _candidates(df, False)
    _print_columns(df, candidates)
    while True:
        tokens = [t.strip() for t in re.split(r"[,，]", ask(prompt)) if t.strip()]
        resolved = [_resolve(t, candidates) for t in tokens]
        if tokens and all(r is not None for r in resolved):
            return resolved
        print("输入错误：请输入有效的字段编号或名称，多个字段用逗号分隔。")


def choose_delimiter() -> str:
    key = ask_option("请选择分隔符：", {k: v[1] for k, v in DELIMITERS.items()})
    return DELIMITERS[key][0]


def ensure_data(state: AppState) -> bool:
    if state.df is None:
        print("提示：请先在【数据导入】中导入数据。")
        return False
    return True


def finish_operation(state: AppState, operation_name: str, result: pd.DataFrame) -> None:
    print(f"\n【{operation_name}】结果（前 10 行，共 {len(result)} 行）：")
    print(result.head(10).to_string(index=False))
    state.history.add(operation_name, result.to_csv(index=False))
    if ask_yes_no("是否将该结果替换为当前工作表数据？", default=False):
        state.set_current_data(result)
        print("已更新当前工作表数据。")
    else:
        print("未修改当前工作表数据。")


def run_submenu(state: AppState, title: str, entries: list) -> None:
    """entries: list of (label, handler, needs_data)."""
    labels = [entry[0] for entry in entries]
    while True:
        choice = choose(title, labels)
        if choice == 0:
            return
        _, handler, needs_data = entries[choice - 1]
        if needs_data and not ensure_data(state):
            continue
        try:
            handler(state)
        except (ValueError, TypeError, KeyError, OSError) as exc:
            print(f"操作失败：{exc}")


# ------------------------------------------------------------------ 1. data import

def import_file(state: AppState) -> None:
    path = ask_nonempty("请输入 Excel 文件路径（.xlsx/.xls）：")
    try:
        data_file = data_io.open_data_file(path)
        names = data_io.list_worksheets(data_file)
    except DataImportError as exc:
        print(f"导入失败：{exc}")
        return
    print(f"共发现 {len(names)} 个工作表：")
    for index, name in enumerate(names, start=1):
        print(f"  {index}. {name}")
    mode = ask_option("请选择导入方式：", {"1": "导入单个工作表", "2": "批量导入全部工作表"})
    if mode == "1":
        index = ask_int("请输入工作表编号：", 1, len(names))
        selected = [names[index - 1]]
    else:
        selected = names
    try:
        sheets = data_io.import_worksheets(data_file, selected)
    except DataImportError as exc:
        print(f"导入失败：{exc}")
        return
    state.data_file = data_file
    state.sheets = sheets
    state.current_sheet = selected[0]
    print(f"导入成功：{data_file.fileName}，已导入 {len(sheets)} 个工作表。")
    for name, frame in sheets.items():
        info = data_io.build_worksheet(name, frame)
        print(f"  - {info.name}: {info.rowCount} 行 × {info.columnCount} 列")
    print(f"当前工作表：{state.current_sheet}")


def switch_sheet(state: AppState) -> None:
    names = list(state.sheets.keys())
    if len(names) == 1:
        print("当前仅导入了一个工作表。")
        return
    for index, name in enumerate(names, start=1):
        print(f"  {index}. {name}")
    index = ask_int("请输入要切换的工作表编号：", 1, len(names))
    state.current_sheet = names[index - 1]
    print(f"当前工作表已切换为：{state.current_sheet}")


def show_metadata(state: AppState) -> None:
    df = state.df
    print(f"工作表：{state.current_sheet}，{len(df)} 行 × {df.shape[1]} 列")
    rows = []
    for item in data_io.get_metadata(df):
        rows.append({
            "字段名": item["name"],
            "数据类型": TYPE_LABELS[item["dataType"]],
            "缺失比例": f"{item['missingRatio'] * 100:.2f}%",
            "唯一值数": item["distinctValueCount"],
            "是否分类字段": "是" if item["isCategorical"] else "否",
        })
    print(pd.DataFrame(rows).to_string(index=False))


def show_preview(state: AppState) -> None:
    rows = ask_int("请输入预览行数（默认 10）：", 1, None, default=10)
    print(data_io.preview(state.df, rows).to_string(index=False))


def menu_import(state: AppState) -> None:
    run_submenu(state, "数据导入", [
        ("导入 Excel 文件（支持批量导入工作表）", import_file, False),
        ("切换当前工作表", switch_sheet, True),
        ("查看字段元数据", show_metadata, True),
        ("数据预览", show_preview, True),
    ])


# ------------------------------------------------------------------ 2. format operations

def op_row_to_column(state: AppState) -> None:
    df = state.df
    key = ask_column(df, "请选择聚合关键字段编号或名称：")
    if key is None:
        return
    value = ask_column(df, "请选择值字段编号或名称：")
    if value is None:
        return
    delimiter = choose_delimiter()
    connector = ask("请输入中间连接符（可留空）：")
    prefix = ask("请输入前缀文本（可留空）：")
    suffix = ask("请输入后缀文本（可留空）：")
    result = dp.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    finish_operation(state, "行转列", result)


def op_column_to_row(state: AppState) -> None:
    columns = ask_columns(state.df, "请选择要转换的字段（多个字段用逗号分隔）：")
    connector = ask("请输入中间连接符（可留空）：")
    prefix = ask("请输入前缀文本（可留空）：")
    suffix = ask("请输入后缀文本（可留空）：")
    mark_key = ask_option("请选择文本标记方式（逗号固定为分隔符）：",
                          {"1": "不标记", "2": "单引号 '", "3": "双引号 \""})
    mark = {"1": "none", "2": "single", "3": "double"}[mark_key]
    result = dp.column_to_row(state.df, columns, connector, prefix, suffix, mark)
    finish_operation(state, "列转行", result)


def op_replace_enum(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择需要替换枚举值的字段：")
    if column is None:
        return
    values = df[column].dropna().map(lambda v: str(v)).unique()[:20]
    print("当前取值（最多显示 20 个）：" + "、".join(values))
    while True:
        try:
            mapping = dp.parse_mapping_text(ask("请输入映射（格式 原值=新值，多个用逗号分隔）：") )
            break
        except ValueError as exc:
            print(f"输入错误：{exc}")
    result = dp.replace_enum_values(df, column, mapping)
    finish_operation(state, "枚举值替换", result)


def op_format_numeric(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    if column is None:
        return
    decimals = ask_int("请输入小数位数（0-10，默认 2）：", 0, 10, default=2)
    mode = ask_option("请选择格式化方式：", {"1": "普通小数", "2": "百分比", "3": "科学计数法"})
    result = dp.format_numeric(df, column, decimals,
                               percentage=(mode == "2"), scientific=(mode == "3"))
    finish_operation(state, "数值格式化", result)


def op_standardize_dates(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择日期字段：")
    if column is None:
        return
    mode = ask_option("请选择 ISO 8601 输出格式：",
                      {"1": "日期 YYYY-MM-DD", "2": "日期时间 YYYY-MM-DDTHH:MM:SS"})
    fmt = "date" if mode == "1" else "datetime"
    result = dp.standardize_dates(df, column, fmt)
    finish_operation(state, "日期标准化", result)


def op_string_process(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择文本字段：")
    if column is None:
        return
    mode_key = ask_option("请选择字符串处理方式：", {
        "1": "转大写", "2": "转小写", "3": "首字母大写",
        "4": "去除所有空格", "5": "过滤特殊字符（保留字母、数字、中文、空白）"})
    mode = dp.STRING_MODES[int(mode_key) - 1]
    result = dp.process_strings(df, column, mode)
    finish_operation(state, "字符串处理", result)


def op_set_formatting_rule(state: AppState) -> None:
    print("当前格式化规则：" + state.formatting_rule.describe())
    rule = dp.FormattingRule()
    if ask_yes_no("是否设置小数位数？", default=False):
        rule.decimalPlaces = ask_int("请输入小数位数（0-10）：", 0, 10)
    mode = ask_option("数值显示方式：", {"1": "不设置", "2": "百分比", "3": "科学计数法"})
    rule.isPercentage = mode == "2"
    rule.isScientificNotation = mode == "3"
    if rule.isPercentage and rule.decimalPlaces is None:
        rule.decimalPlaces = 2
    if ask_yes_no("是否设置日期标准化（ISO 8601）？", default=False):
        rule.dateFormat = "date" if ask_option("日期格式：", {"1": "YYYY-MM-DD", "2": "YYYY-MM-DDTHH:MM:SS"}) == "1" else "datetime"
    if ask_yes_no("是否设置字符串处理？", default=False):
        key = ask_option("字符串处理方式：", {"1": "转大写", "2": "转小写", "3": "首字母大写",
                                             "4": "去除所有空格", "5": "过滤特殊字符"})
        rule.stringProcessingMode = dp.STRING_MODES[int(key) - 1]
    state.formatting_rule = rule
    print("格式化规则已更新：" + rule.describe())


def menu_format(state: AppState) -> None:
    run_submenu(state, "数据格式操作", [
        ("行转列（按关键字段聚合）", op_row_to_column, True),
        ("列转行（行模式，逗号分隔）", op_column_to_row, True),
        ("枚举值替换", op_replace_enum, True),
        ("数值格式化（小数位/百分比/科学计数法）", op_format_numeric, True),
        ("日期标准化（ISO 8601）", op_standardize_dates, True),
        ("字符串处理", op_string_process, True),
        ("设置导出格式化规则", op_set_formatting_rule, False),
    ])


# ------------------------------------------------------------------ 3. cleaning

HANDLING_FULL = {"1": "仅标记异常值", "2": "截断为边界值", "3": "替换为中位数", "4": "删除异常记录"}


def op_missing_stats(state: AppState) -> None:
    stats = dp.missing_record_statistics(state.df)
    print(f"总记录数：{stats['total_records']}")
    print(f"含缺失值的记录数：{stats['records_with_missing']}")
    print(f"完整记录数：{stats['complete_records']}")
    print(f"含缺失值记录比例：{stats['missing_record_ratio'] * 100:.2f}%")
    state.history.add("缺失值统计", "\n".join(f"{k}: {v}" for k, v in stats.items()))


def op_delete_missing(state: AppState) -> None:
    df = state.df
    if ask_yes_no("是否仅针对指定字段判断缺失？（否则针对全部字段）", default=False):
        columns = ask_columns(df, "请选择字段（多个字段用逗号分隔）：")
    else:
        columns = None
    result = dp.delete_missing_rows(df, columns)
    print(f"删除前 {len(df)} 条记录，删除后 {len(result)} 条记录。")
    finish_operation(state, "删除缺失值记录", result)


def op_fill_missing(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择需要填充的数值字段：", numeric_only=True)
    if column is None:
        return
    key = ask_option("请选择填充方式：", {"1": "均值", "2": "中位数", "3": "众数", "4": "自定义数值"})
    if key == "4":
        value = ask_float("请输入自定义填充值：")
        method = f"custom:{value}"
    else:
        method = {"1": "mean", "2": "median", "3": "mode"}[key]
    result = dp.handle_missing_values_fill(df, column, method)
    finish_operation(state, "缺失值填充", result)


def op_iqr_outliers(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    if column is None:
        return
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"IQR 方法共检测到 {len(outliers)} 条异常记录（总计 {len(df)} 条）。")
    if len(outliers):
        print(outliers.head(20).to_string(index=False))
    key = ask_option("请选择异常值处理方式：", HANDLING_FULL)
    result = dp.handle_outliers(df, column, "iqr", HANDLING_MAP[key])
    finish_operation(state, "IQR异常值处理", result)


def op_zscore(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    if column is None:
        return
    threshold = ask_float("请输入 Z-score 阈值（默认 3）：", min_value=0.0,
                          exclusive_min=True, default=3.0)
    result = dp.zscore_normalize(df, column, threshold)
    flag_count = int(result[f"{column}_zscore_outlier"].sum())
    print(f"Z-score 标准化完成，新增列：{column}_zscore；|z| > {threshold} 的异常记录 {flag_count} 条。")
    if ask_yes_no("是否对 Z-score 异常值进行处理？", default=False):
        key = ask_option("请选择异常值处理方式：", HANDLING_FULL)
        result = dp.handle_outliers(result, column, "zscore", HANDLING_MAP[key], threshold)
    finish_operation(state, "Z-score标准化与异常处理", result)


def menu_cleaning(state: AppState) -> None:
    run_submenu(state, "数据内容清洗", [
        ("缺失值统计（按记录维度）", op_missing_stats, True),
        ("删除缺失值记录", op_delete_missing, True),
        ("缺失值填充（仅数值字段）", op_fill_missing, True),
        ("IQR 异常值检测与处理", op_iqr_outliers, True),
        ("Z-score 标准化与异常值处理", op_zscore, True),
    ])


# ------------------------------------------------------------------ 4. statistics

def op_descriptive(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择字段：")
    if column is None:
        return
    stats = analysis.get_descriptive_stats(df, column)
    if "mean" in stats:
        rows = [
            ("均值", stats["mean"]), ("中位数", stats["median"]),
            ("标准差", stats["std"]), ("极差", stats["range"]),
            ("第一四分位数(25%)", stats["quartiles"]["25%"]),
            ("第三四分位数(75%)", stats["quartiles"]["75%"]),
        ]
        table = pd.DataFrame(rows, columns=["统计量", "数值"])
        table["数值"] = table["数值"].round(4)
        print(table.to_string(index=False))
        text = table.to_string(index=False)
    else:
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [f"{stats['frequencies'][k] * 100:.2f}%" for k in stats["counts"]],
        })
        print(table.head(50).to_string(index=False))
        print(f"众数：{stats['mode']}；唯一值数量：{stats['unique_count']}")
        text = table.to_string(index=False) + f"\n众数：{stats['mode']}；唯一值数量：{stats['unique_count']}"
    state.history.add(f"描述性统计-{column}", text)


def op_distribution(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    if column is None:
        return
    key = ask_option("请选择分箱方法：", {"1": "等宽分箱", "2": "等频分箱"})
    method = "equal_width" if key == "1" else "equal_frequency"
    bins = ask_int("请输入分箱数（2-50，默认 10）：", 2, 50, default=10)
    table = analysis.frequency_distribution(df, column, method, bins)
    print(table.to_string(index=False))
    state.history.add(f"频数分布-{column}", table.to_string(index=False))


def op_correlation(state: AppState) -> None:
    df = state.df
    key = ask_option("请选择相关系数方法：", {"1": "Pearson", "2": "Spearman"})
    method = "pearson" if key == "1" else "spearman"
    matrix = analysis.correlation_matrix(df, method)
    print(matrix.to_string())
    pairs = pd.DataFrame(analysis.correlation_pairs(matrix))
    if len(pairs):
        print("\n字段两两相关系数：")
        print(pairs.to_string(index=False))
    state.history.add(f"相关系数({method})", matrix.to_string())


def menu_stats(state: AppState) -> None:
    run_submenu(state, "统计分析", [
        ("描述性统计", op_descriptive, True),
        ("数值字段频数分布", op_distribution, True),
        ("字段相关系数", op_correlation, True),
    ])


# ------------------------------------------------------------------ 5. split & export

def _formatter_for(state: AppState):
    if ask_yes_no("导出时是否应用已配置的格式化规则？", default=False):
        return lambda frame: dp.apply_formatting_rules(frame, state.formatting_rule)
    return None


def op_split_excel(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择用于拆分的分类字段：")
    if column is None:
        return
    count = df[column].nunique(dropna=False)
    if count > 100 and not ask_yes_no(f"该字段有 {count} 个取值，将生成大量文件，是否继续？"):
        return
    output_dir = ask("请输入输出目录（默认 output）：") or "output"
    formatter = _formatter_for(state)
    splits = exporter.split_by_field(df, column)
    paths = exporter.export_split_excel(splits, output_dir, formatter)
    print(f"已生成 {len(paths)} 个 Excel 文件：")
    for path in paths:
        print(f"  {os.path.abspath(path)}")
    state.history.add("按字段拆分导出Excel", f"字段：{column}\n文件数：{len(paths)}\n" + "\n".join(paths))


def op_export_csv(state: AppState) -> None:
    df = state.df
    mode = ask_option("请选择导出方式：", {"1": "导出当前工作表为单个 CSV", "2": "按字段拆分后批量导出 CSV"})
    delimiter = choose_delimiter()
    while True:
        encoding = ask("请输入文件编码（默认 utf-8-sig）：") or "utf-8-sig"
        try:
            exporter.validate_encoding(encoding)
            break
        except ValueError as exc:
            print(f"输入错误：{exc}")
    formatter = _formatter_for(state)
    if mode == "1":
        path = ask("请输入输出文件路径（默认 export.csv）：") or "export.csv"
        written = exporter.export_csv(df, path, delimiter, encoding, formatter)
        print(f"已导出：{os.path.abspath(written)}")
        state.history.add("导出CSV", f"文件：{written}")
    else:
        column = ask_column(df, "请选择用于拆分的字段：")
        if column is None:
            return
        output_dir = ask("请输入输出目录（默认 output）：") or "output"
        splits = exporter.split_by_field(df, column)
        paths = exporter.export_split_csv(splits, output_dir, delimiter, encoding, formatter)
        print(f"已批量导出 {len(paths)} 个 CSV 文件。")
        state.history.add("批量导出CSV", "\n".join(paths))


def menu_export(state: AppState) -> None:
    run_submenu(state, "数据拆分与导出", [
        ("按分类字段拆分并导出为 Excel 文件", op_split_excel, True),
        ("导出为 CSV 文件（可拆分批量导出）", op_export_csv, True),
    ])


# ------------------------------------------------------------------ 6. history

def op_show_history(state: AppState) -> None:
    print(state.history.show())


def op_save_history(state: AppState) -> None:
    path = ask("请输入保存路径（默认 history.json）：") or "history.json"
    count = state.history.save_to_file(path)
    print(f"已保存 {count} 条历史记录到：{os.path.abspath(path)}")


def op_load_history(state: AppState) -> None:
    path = ask_nonempty("请输入历史记录文件路径：")
    count = state.history.load_from_file(path)
    print(f"已加载 {count} 条历史记录。")


def op_save_record_text(state: AppState) -> None:
    if len(state.history) == 0:
        print("暂无历史记录。")
        return
    index = ask_int("请输入要保存的记录编号：", 1, len(state.history))
    path = ask("请输入保存路径（默认 record.txt）：") or "record.txt"
    written = state.history.export_record_text(index, path)
    print(f"已保存到：{os.path.abspath(written)}")


def menu_history(state: AppState) -> None:
    run_submenu(state, "历史记录", [
        ("查看历史记录", op_show_history, False),
        ("保存历史记录到 JSON 文件", op_save_history, False),
        ("加载历史记录文件", op_load_history, False),
        ("将指定记录保存为文本文件", op_save_record_text, False),
    ])


# ------------------------------------------------------------------ main loop

HANDLERS = {1: menu_import, 2: menu_format, 3: menu_cleaning,
            4: menu_stats, 5: menu_export, 6: menu_history}


def run_main_loop(state: AppState) -> None:
    pending = None
    while True:
        try:
            if pending is None:
                choice = choose("主菜单", MAIN_MENU_ITEMS, back_label="退出程序")
            else:
                choice, pending = pending, None
            if choice == 0:
                print("感谢使用，再见！")
                return
            HANDLERS[choice](state)
        except SwitchRequest as request:
            pending = request.target


def main() -> None:
    print("欢迎使用命令行数据预处理与分析工具")
    state = AppState()
    run_main_loop(state)


if __name__ == "__main__":
    main()
