"""Interactive submenus implementing the PRD functional areas."""
import os
from typing import Callable, Optional

import pandas as pd

import analysis
import data_loader
import data_processor
import exporter
import formatter
import transformer
from data_loader import KIND_CATEGORICAL, KIND_DATE, KIND_LABELS, KIND_NUMERIC
from history import Result, Session
from utils import (
    ask_float, ask_index_list, ask_int, ask_path, ask_text, ask_yes_no,
    pick_option, print_df, print_error, print_info,
)

SAFE_ERRORS = (ValueError, TypeError, KeyError, OSError, IndexError, ZeroDivisionError)
DEFAULT_OUTPUT_DIR = os.path.join(os.getcwd(), "output")
ENCODING_CHOICES = [
    ("utf-8-sig", "UTF-8（带BOM，Excel可直接打开）"),
    ("utf-8", "UTF-8"),
    ("gbk", "GBK（中文Windows环境）"),
]
SEPARATOR_CHOICES = [(",", "逗号 ,"), (";", "分号 ;"), ("\t", "Tab制表符")]


def df_to_text(df: pd.DataFrame) -> str:
    return df.to_string(index=False)


class AppState:
    """保存会话中的数据集、当前数据集、输出设置和操作历史。"""

    def __init__(self):
        self.session = Session()
        self.workbook: Optional[str] = None
        self.datasets = {}
        self.current_name: Optional[str] = None
        self.output_dir = DEFAULT_OUTPUT_DIR
        self.preview_rows = 10
        self.apply_format_on_export = False
        self.format_rule = formatter.FormattingRule()

    @property
    def history(self):
        return self.session.history

    def has_data(self) -> bool:
        return self.current_name is not None and self.current_name in self.datasets

    def current_df(self) -> pd.DataFrame:
        return self.datasets[self.current_name]

    def ensure_data(self) -> bool:
        if not self.has_data():
            print_error("当前没有可用数据，请先执行【数据导入】。")
            return False
        return True

    def replace_current(self, df: pd.DataFrame, operation: str) -> None:
        backup = f"{self.current_name}_原始"
        if backup not in self.datasets:
            self.datasets[backup] = self.current_df()
        self.datasets[self.current_name] = df
        self.history.add(operation, Result(None, "table", df_to_text(df)))
        print_info(f"已更新当前数据集“{self.current_name}”（原始数据已备份为“{backup}”）。")

    def save_as_new(self, df: pd.DataFrame, label: str) -> str:
        base = f"{self.current_name}_{label}"
        name = base
        index = 2
        while name in self.datasets:
            name = f"{base}_{index}"
            index += 1
        self.datasets[name] = df
        self.current_name = name
        self.history.add(f"{label}（生成数据集：{name}）", Result(None, "table", df_to_text(df)))
        print_info(f"已生成新数据集“{name}”并设为当前数据集。")
        return name

    def record_text(self, operation: str, content: str) -> None:
        self.history.add(operation, Result(None, "text", content))


def run_safely(func: Callable, *args, **kwargs):
    try:
        return func(*args, **kwargs)
    except SAFE_ERRORS as exc:
        print_error(str(exc) or "操作失败，请检查输入。")
        return None


def choose_column(df: pd.DataFrame, title: str, kinds=None) -> Optional[str]:
    options = []
    for col in df.columns:
        kind = data_loader.classify_column(df[col])
        if kinds is None or kind in kinds:
            options.append((col, f"{col}（{KIND_LABELS[kind]}）"))
    if not options:
        print_error("当前数据集中没有符合条件的字段。")
        return None
    return pick_option(title, options)


def show_metadata(df: pd.DataFrame) -> None:
    meta = data_loader.get_metadata(df)
    print_info(f"记录数：{len(df)}    字段数：{df.shape[1]}")
    print_df(meta, max_rows=max(len(meta), 1), index=False)


def ask_formatting_rule() -> formatter.FormattingRule:
    rule = formatter.FormattingRule()
    if ask_yes_no("是否统一设置数值字段的小数位数", default=True):
        rule.decimal_places = ask_int("请输入小数位数", default=2, min_value=0, max_value=10)
    rule.percentage_format = ask_yes_no("数值字段是否转换为百分比格式", default=False)
    rule.scientific_notation = ask_yes_no("数值字段是否使用科学计数法", default=False)
    if ask_yes_no("是否标准化日期字段", default=False):
        choice = pick_option("日期格式", [("iso", "ISO 8601 标准格式（YYYY-MM-DD）"),
                                          ("custom", "自定义格式（如 %Y年%m月%d日）")])
        if choice == "custom":
            rule.date_format = ask_text("请输入自定义日期格式")
        elif choice == "iso":
            rule.date_format = "ISO"
    if ask_yes_no("是否处理字符串字段", default=False):
        mode = pick_option("字符串处理模式", list(formatter.STRING_PROCESSING_MODES.items()))
        rule.string_processing_mode = mode
    return rule


def _export_rule(state: AppState):
    if state.apply_format_on_export and not state.format_rule.is_empty():
        return state.format_rule
    return None


# ---------------------------------------------------------------- 数据导入

def run_data_import(state: AppState) -> None:
    while True:
        options = [
            ("import", "选择Excel文件并导入工作表"),
            ("meta", "查看当前数据集元数据"),
            ("preview", f"数据预览（当前预览行数：{state.preview_rows}）"),
            ("switch", "切换当前数据集"),
            ("rows", "设置预览行数"),
        ]
        key = pick_option("数据导入", options)
        if key is None:
            return
        if key == "import":
            run_safely(_import_workbook, state)
        elif key == "meta":
            if state.ensure_data():
                show_metadata(state.current_df())
        elif key == "preview":
            if state.ensure_data():
                n = ask_int("请输入预览行数", default=state.preview_rows, min_value=1, max_value=1000)
                print_df(data_loader.preview(state.current_df(), n), max_rows=n)
        elif key == "switch":
            run_safely(_switch_dataset, state)
        elif key == "rows":
            state.preview_rows = ask_int("请输入默认预览行数", default=state.preview_rows,
                                         min_value=1, max_value=1000)


def _import_workbook(state: AppState) -> None:
    path = ask_path("请输入Excel文件路径（.xlsx/.xls）")
    workbook = data_loader.Workbook(path)
    try:
        count = workbook.sheet_count
        print_info(f"文件：{workbook.file_path}")
        print_info(f"共识别到 {count} 个工作表：")
        for idx, name in enumerate(workbook.sheet_names, 1):
            print_info(f"  {idx}. {name}")
        if count == 0:
            raise ValueError("该Excel文件中没有工作表。")
        mode = pick_option("导入方式", [
            ("single", "选择单个工作表"),
            ("multi", "选择多个工作表"),
            ("all", "批量导入全部工作表"),
        ])
        if mode is None:
            return
        if mode == "single":
            indexes = [ask_int("请输入工作表编号", min_value=1, max_value=count) - 1]
        elif mode == "multi":
            indexes = ask_index_list("请输入要导入的工作表编号（逗号分隔，如 1,3）", count)
        else:
            indexes = list(range(count))

        imported = []
        for idx in indexes:
            name = workbook.sheet_names[idx]
            df = workbook.read_sheet(name)
            state.datasets[name] = df
            imported.append(name)
            print_info(f"已导入工作表“{name}”：{len(df)} 行 × {df.shape[1]} 列")
        state.current_name = imported[0]
        state.workbook = workbook.file_path
        state.history.add(f"导入Excel：{os.path.basename(path)}（{len(imported)} 个工作表）")
        print_info(f"当前数据集：{state.current_name}")
        show_metadata(state.current_df())
    finally:
        workbook.close()


def _switch_dataset(state: AppState) -> None:
    if not state.datasets:
        raise ValueError("当前没有已导入的数据集。")
    options = []
    for name, df in state.datasets.items():
        mark = "  [当前]" if name == state.current_name else ""
        options.append((name, f"{name}（{len(df)} 行 × {df.shape[1]} 列）{mark}"))
    name = pick_option("切换当前数据集", options)
    if name:
        state.current_name = name
        print_info(f"已切换到数据集“{name}”。")


# ---------------------------------------------------------------- 数据格式操作

def run_format_operations(state: AppState) -> None:
    handlers = {
        "row_col": _row_column_flow,
        "enum": _enum_flow,
        "number": _number_flow,
        "date": _date_flow,
        "string": _string_flow,
        "rule": _rule_flow,
    }
    while True:
        options = [
            ("row_col", "行列转换（行转列 / 列转行）"),
            ("enum", "枚举值替换（使用映射表）"),
            ("number", "数值格式化（小数位 / 百分比 / 科学计数法）"),
            ("date", "日期类型标准化"),
            ("string", "字符串处理（大小写 / 空格 / 特殊字符）"),
            ("rule", "综合格式化规则（批量应用到当前数据集）"),
        ]
        key = pick_option("数据格式操作", options)
        if key is None:
            return
        if state.ensure_data():
            run_safely(handlers[key], state)


def _ask_affix() -> tuple:
    connector = ask_text("请输入中间连接符（可留空，如 : 或 -）", allow_empty=True)
    prefix = ask_text("请输入前缀文本（可留空）", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可留空）", allow_empty=True)
    return connector, prefix, suffix


def _row_column_flow(state: AppState) -> None:
    direction = pick_option("行列转换", [
        ("r2c", "行转列（按聚合键汇总值字段）"),
        ("c2r", "列转行（按分隔符拆分为多行）"),
    ])
    if direction == "r2c":
        _row_to_column(state)
    elif direction == "c2r":
        _column_to_row(state)


def _row_to_column(state: AppState) -> None:
    df = state.current_df()
    key_col = choose_column(df, "选择聚合键字段（分组依据）")
    if key_col is None:
        return
    value_col = choose_column(df, "选择值字段")
    if value_col is None:
        return
    mode = pick_option("转换方式", [
        (transformer.SPREAD_MODE, "展开为多列（同一键的值依次放入 值字段_1、值字段_2 …）"),
        (transformer.JOIN_MODE, "合并为单列（同一键的值使用连接符拼接）"),
    ])
    if mode is None:
        return
    connector, prefix, suffix = _ask_affix()
    config = transformer.TransformationConfig(connector=connector, prefix=prefix, suffix=suffix)
    result = transformer.row_to_column(df, key_col, value_col, config, mode)
    print_df(result, max_rows=20)
    state.save_as_new(result, "行转列")


def _column_to_row(state: AppState) -> None:
    df = state.current_df()
    col = choose_column(df, "选择需要拆分的字段")
    if col is None:
        return
    delim = pick_option("分隔符选择", [
        ("auto", "自动识别（逗号/分号/空格/Tab）"),
        (",", "逗号 ,"),
        (";", "分号 ;"),
        (" ", "空格"),
        ("\t", "Tab制表符"),
    ])
    if delim is None:
        return
    marking = pick_option("文本标记模式", list(transformer.TEXT_MARK_MODES.items()))
    if marking is None:
        return
    connector, prefix, suffix = _ask_affix()
    config = transformer.TransformationConfig(
        delimiter=None if delim == "auto" else delim,
        connector=connector, prefix=prefix, suffix=suffix,
        text_marking_mode=marking,
    )
    result = transformer.column_to_row(df, col, config)
    print_df(result, max_rows=20)
    state.save_as_new(result, "列转行")


def _enum_flow(state: AppState) -> None:
    df = state.current_df()
    path = ask_path("请输入映射表文件路径（.csv/.xlsx/.xls，第一列原值、第二列替换值）")
    mapping = formatter.load_mapping_table(path)
    print_info(f"已加载映射条目：{len(mapping)} 条")
    col = choose_column(df, "选择需要替换枚举值的字段", kinds=(KIND_CATEGORICAL,))
    if col is None:
        return
    result = formatter.replace_enum_values(df, col, mapping)
    state.replace_current(result, f"枚举值替换：{col}")


def _number_flow(state: AppState) -> None:
    df = state.current_df()
    col = choose_column(df, "选择需要格式化的数值字段", kinds=(KIND_NUMERIC,))
    if col is None:
        return
    decimals = ask_int("请输入保留小数位数", default=2, min_value=0, max_value=10)
    percent = ask_yes_no("是否转换为百分比格式（如 0.1234 → 12.34%）", default=False)
    scientific = ask_yes_no("是否使用科学计数法（同时选择时科学计数法优先）", default=False)
    result = df.copy()
    result[col] = formatter.format_numeric_column(df[col], decimals, percent, scientific)
    state.replace_current(result, f"数值格式化：{col}")


def _date_flow(state: AppState) -> None:
    df = state.current_df()
    col = choose_column(df, "选择日期字段", kinds=(KIND_DATE, KIND_CATEGORICAL))
    if col is None:
        return
    choice = pick_option("日期格式", [
        ("iso", "ISO 8601 标准格式（YYYY-MM-DD）"),
        ("custom", "自定义格式（如 %Y年%m月%d日）"),
    ])
    if choice is None:
        return
    fmt = None
    if choice == "custom":
        fmt = ask_text("请输入自定义日期格式（strftime 格式）")
    result = df.copy()
    result[col] = formatter.standardize_dates(df[col], fmt)
    state.replace_current(result, f"日期标准化：{col}")


def _string_flow(state: AppState) -> None:
    df = state.current_df()
    col = choose_column(df, "选择字符串字段", kinds=(KIND_CATEGORICAL,))
    if col is None:
        return
    mode = pick_option("字符串处理模式", list(formatter.STRING_PROCESSING_MODES.items()))
    if mode is None:
        return
    result = df.copy()
    result[col] = formatter.process_strings(df[col], mode)
    state.replace_current(result, f"字符串处理：{col}（{mode}）")


def _rule_flow(state: AppState) -> None:
    df = state.current_df()
    rule = ask_formatting_rule()
    print_info("将应用的规则：")
    for line in rule.describe():
        print_info(f"  {line}")
    result = formatter.apply_formatting_rule(df, rule)
    state.save_as_new(result, "综合格式化")


# ---------------------------------------------------------------- 数据内容清洗

def run_cleaning(state: AppState) -> None:
    handlers = {
        "stat": _missing_stats_flow,
        "fill": _missing_fill_flow,
        "iqr": _iqr_flow,
        "zscore": _zscore_flow,
        "outlier": _outlier_handle_flow,
    }
    while True:
        options = [
            ("stat", "缺失值统计（按字段 / 按记录）"),
            ("fill", "缺失值处理（删除或填充）"),
            ("iqr", "异常值检测（IQR 四分位距）"),
            ("zscore", "Z-score 异常检测与标准化"),
            ("outlier", "异常值处理（标记 / 截断 / 替换 / 删除）"),
        ]
        key = pick_option("数据内容清洗", options)
        if key is None:
            return
        if state.ensure_data():
            run_safely(handlers[key], state)


def _missing_stats_flow(state: AppState) -> None:
    df = state.current_df()
    field_stats, record_stats = data_processor.missing_value_statistics(df)
    print_info("【字段维度缺失统计】")
    print_df(field_stats, max_rows=max(len(field_stats), 1))
    print_info("【记录维度缺失统计】")
    print_df(record_stats, max_rows=max(len(record_stats), 1))
    state.record_text("缺失值统计", df_to_text(field_stats) + "\n\n" + df_to_text(record_stats))


def _missing_fill_flow(state: AppState) -> None:
    df = state.current_df()
    col = choose_column(df, "选择需要处理缺失值的字段")
    if col is None:
        return
    options = list(data_processor.FILL_METHODS.items()) + [("constant", "自定义值填充")]
    method = pick_option("缺失值处理方式", options)
    if method is None:
        return
    before = int(df[col].isna().sum())
    if method == "constant":
        value = ask_text("请输入填充值", allow_empty=True)
        result = data_processor.fill_missing_with_constant(df, col, value)
    else:
        result = data_processor.handle_missing_values_fill(df, col, method)
    after = int(result[col].isna().sum())
    print_info(f"字段“{col}”缺失数：{before} → {after}，记录数：{len(df)} → {len(result)}")
    state.replace_current(result, f"缺失值处理：{col}（{method}）")


def _iqr_flow(state: AppState) -> None:
    df = state.current_df()
    col = choose_column(df, "选择数值字段进行 IQR 异常检测", kinds=(KIND_NUMERIC,))
    if col is None:
        return
    lower, upper, q1, q3 = analysis.iqr_bounds(df[col])
    outliers = analysis.detect_outliers_iqr(df, col)
    text = (f"字段：{col}\nQ1={q1:.4f}  Q3={q3:.4f}\n"
            f"判定区间：[{lower:.4f}, {upper:.4f}]\n异常值数量：{len(outliers)}")
    print_info(text)
    if not outliers.empty:
        print_df(outliers, max_rows=50)
    state.record_text("IQR异常值检测", text + ("\n" + df_to_text(outliers) if not outliers.empty else ""))


def _zscore_flow(state: AppState) -> None:
    df = state.current_df()
    col = choose_column(df, "选择数值字段进行 Z-score 检测", kinds=(KIND_NUMERIC,))
    if col is None:
        return
    threshold = ask_float("请输入 Z-score 阈值", default=analysis.DEFAULT_Z_THRESHOLD, min_value=0.0)
    outliers = analysis.detect_outliers_zscore(df, col, threshold)
    text = f"字段：{col}\nZ-score阈值：{threshold}\n异常值数量：{len(outliers)}"
    print_info(text)
    if not outliers.empty:
        print_df(outliers, max_rows=50)
    state.record_text("Z-score异常值检测", text)
    if ask_yes_no("是否将 Z-score 标准化结果新增为字段并更新当前数据集", default=False):
        result = analysis.normalize_zscore(df, col)
        state.replace_current(result, f"Z-score标准化：{col}")


def _outlier_handle_flow(state: AppState) -> None:
    df = state.current_df()
    col = choose_column(df, "选择需要处理异常值的数值字段", kinds=(KIND_NUMERIC,))
    if col is None:
        return
    method = pick_option("检测方法", list(data_processor.OUTLIER_METHODS.items()))
    if method is None:
        return
    default_threshold = 1.5 if method == "iqr" else analysis.DEFAULT_Z_THRESHOLD
    threshold = ask_float("请输入阈值（IQR 系数或 Z-score 阈值）", default=default_threshold, min_value=0.0)
    action = pick_option("处理方式", list(data_processor.OUTLIER_ACTIONS.items()))
    if action is None:
        return
    result = data_processor.handle_outliers(df, col, method, threshold, action)
    state.replace_current(result, f"异常值处理：{col}（{method}，{action}）")


# ---------------------------------------------------------------- 统计分析

def _describe_text(column: str, stats: dict) -> str:
    lines = [f"字段：{column}"]
    if "mean" in stats:
        q = stats["quartiles"]
        lines += [
            f"均值：{stats['mean']:.4f}",
            f"中位数：{stats['median']:.4f}",
            f"标准差（样本）：{stats['std']:.4f}",
            f"极差：{stats['range']:.4f}",
            f"25%分位数（Q1）：{q['25%']:.4f}",
            f"75%分位数（Q3）：{q['75%']:.4f}",
        ]
        return "\n".join(lines)
    lines.append(f"唯一值数量：{stats['unique_count']}")
    lines.append(f"众数：{'、'.join(stats['mode'])}")
    rows = [{"取值": k, "频数": c, "频率": f"{stats['frequencies'][k] * 100:.2f}%"}
            for k, c in stats["counts"].items()]
    lines.append(pd.DataFrame(rows).to_string(index=False))
    return "\n".join(lines)


def run_statistics(state: AppState) -> None:
    handlers = {
        "desc": _descriptive_flow,
        "dist": _distribution_flow,
        "corr": _correlation_flow,
    }
    while True:
        options = [
            ("desc", "描述性统计（数值字段 / 分类字段）"),
            ("dist", "数值字段频数分布（等宽 / 等频分箱）"),
            ("corr", "字段间相关系数（Pearson / Spearman）"),
        ]
        key = pick_option("统计分析", options)
        if key is None:
            return
        if state.ensure_data():
            run_safely(handlers[key], state)


def _descriptive_flow(state: AppState) -> None:
    df = state.current_df()
    col = choose_column(df, "选择需要统计的字段")
    if col is None:
        return
    stats = analysis.get_descriptive_stats(df, col)
    text = _describe_text(col, stats)
    print_info(text)
    state.record_text("描述性统计", text)


def _distribution_flow(state: AppState) -> None:
    df = state.current_df()
    col = choose_column(df, "选择数值字段", kinds=(KIND_NUMERIC,))
    if col is None:
        return
    method = pick_option("分箱方法", [
        ("equal_width", "等宽分箱"),
        ("equal_frequency", "等频分箱"),
    ])
    if method is None:
        return
    bins = ask_int("请输入分箱数量", default=analysis.DEFAULT_BINS, min_value=1, max_value=100)
    table = analysis.frequency_distribution(df, col, method, bins)
    print_df(table, max_rows=max(len(table), 1))
    state.record_text(f"频数分布：{col}", df_to_text(table))


def _correlation_flow(state: AppState) -> None:
    df = state.current_df()
    col1 = choose_column(df, "选择第一个数值字段", kinds=(KIND_NUMERIC,))
    if col1 is None:
        return
    col2 = choose_column(df, "选择第二个数值字段", kinds=(KIND_NUMERIC,))
    if col2 is None:
        return
    method = pick_option("相关系数方法", [("pearson", "Pearson（线性相关）"),
                                          ("spearman", "Spearman（秩相关）")])
    if method is None:
        return
    coefficient = analysis.correlation(df, col1, col2, method)
    text = f"{method.capitalize()} 相关系数（{col1} 与 {col2}）：{coefficient:.4f}"
    print_info(text)
    state.record_text("相关系数计算", text)


# ---------------------------------------------------------------- 数据拆分与导出

def _select_partitions(state: AppState):
    df = state.current_df()
    field = choose_column(df, "选择拆分字段（分类型字段）", kinds=(KIND_CATEGORICAL,))
    if field is None:
        return None
    partitions = exporter.split_by_field(df, field)
    rows = [{"字段值": p.field_value, "工作表名": p.sheet_name, "记录数": p.row_count}
            for p in partitions]
    print_info(f"按字段“{field}”共拆分为 {len(partitions)} 组：")
    print_df(pd.DataFrame(rows), max_rows=max(len(rows), 1))
    return partitions


def _report_outputs(state: AppState, operation: str, paths) -> None:
    print_info("已输出文件：")
    for path in paths:
        print_info(f"  {path}")
    state.history.add(operation, Result(os.path.abspath(state.output_dir), "text", "\n".join(paths)))


def _split_excel(state: AppState) -> None:
    partitions = _select_partitions(state)
    if not partitions:
        return
    if not ask_yes_no("确认导出以上拆分结果为独立 Excel 文件", default=True):
        return
    paths = exporter.export_split_excel(partitions, state.output_dir, state.current_name,
                                        _export_rule(state))
    _report_outputs(state, "拆分导出Excel", paths)


def _split_csv(state: AppState) -> None:
    partitions = _select_partitions(state)
    if not partitions:
        return
    encoding = pick_option("CSV编码", ENCODING_CHOICES)
    if encoding is None:
        return
    separator = pick_option("CSV分隔符", SEPARATOR_CHOICES)
    if separator is None:
        return
    paths = exporter.export_split_csv(partitions, state.output_dir, state.current_name,
                                      encoding, separator, _export_rule(state))
    _report_outputs(state, "拆分批量导出CSV", paths)


def _export_single(state: AppState) -> None:
    df = state.current_df()
    fmt = pick_option("导出格式", [("excel", "Excel（.xlsx）"), ("csv", "CSV")])
    if fmt is None:
        return
    base = exporter.safe_filename(state.current_name)
    rule = _export_rule(state)
    if fmt == "excel":
        path = os.path.join(state.output_dir, f"{base}.xlsx")
        saved = exporter.export_dataframe_excel(df, path, state.current_name, rule)
    else:
        encoding = pick_option("CSV编码", ENCODING_CHOICES)
        if encoding is None:
            return
        separator = pick_option("CSV分隔符", SEPARATOR_CHOICES)
        if separator is None:
            return
        path = os.path.join(state.output_dir, f"{base}.csv")
        saved = exporter.export_dataframe_csv(df, path, encoding, separator, rule)
    _report_outputs(state, "导出当前数据集", [saved])


def _toggle_format_on_export(state: AppState) -> None:
    if state.apply_format_on_export:
        state.apply_format_on_export = False
        print_info("导出时将不应用格式化规则。")
        return
    if state.format_rule.is_empty():
        print_info("尚未配置格式化规则，请先进行配置。")
        state.format_rule = ask_formatting_rule()
    state.apply_format_on_export = True
    print_info("导出时将应用格式化规则。")


def _configure_export_rule(state: AppState) -> None:
    state.format_rule = ask_formatting_rule()
    print_info("导出格式化规则已更新。")


def _set_output_dir(state: AppState) -> None:
    path = ask_text("请输入输出目录路径（不存在时将自动创建）")
    state.output_dir = os.path.abspath(path)
    print_info(f"输出目录已设置为：{state.output_dir}")


def run_split_export(state: AppState) -> None:
    while True:
        options = [
            ("preview", "按字段拆分预览（查看各分组行数与工作表名）"),
            ("excel", "按字段拆分并导出为多个 Excel 文件"),
            ("csv", "按字段拆分并批量导出为 CSV 文件"),
            ("single", "导出当前数据集为单个文件"),
            ("toggle", f"导出时应用格式化规则（当前：{'是' if state.apply_format_on_export else '否'}）"),
            ("rule", "配置导出用格式化规则"),
            ("dir", f"设置输出目录（当前：{state.output_dir}）"),
        ]
        key = pick_option("数据拆分与导出", options)
        if key is None:
            return
        if key == "dir":
            run_safely(_set_output_dir, state)
            continue
        if key == "toggle":
            run_safely(_toggle_format_on_export, state)
            continue
        if key == "rule":
            run_safely(_configure_export_rule, state)
            continue
        if not state.ensure_data():
            continue
        handlers = {
            "preview": _select_partitions,
            "excel": _split_excel,
            "csv": _split_csv,
            "single": _export_single,
        }
        run_safely(handlers[key], state)


# ---------------------------------------------------------------- 操作历史

def run_history(state: AppState) -> None:
    while True:
        options = [
            ("list", "查看操作历史记录"),
            ("detail", "查看某条历史结果"),
            ("save", "保存某条历史结果到文件"),
            ("load", "加载已保存的结果文件"),
            ("export", "导出历史记录为 JSON 文件"),
        ]
        key = pick_option("操作历史", options)
        if key is None:
            return
        run_safely(_history_action, state, key)


def _history_action(state: AppState, key: str) -> None:
    history = state.history
    if key == "list":
        print_info(history.format_list())
        return
    if key == "load":
        path = ask_path("请输入结果文件路径（.txt）")
        result = history.load_result_file(path)
        print_info(result.content)
        return
    if len(history) == 0:
        raise ValueError("暂无操作历史记录。")
    if key == "detail":
        number = ask_int("请输入历史记录编号", min_value=1, max_value=len(history))
        entry = history.get(number)
        if entry.result is None:
            print_info("该历史记录没有保存结果。")
        else:
            print_info(entry.result.content)
    elif key == "save":
        number = ask_int("请输入要保存的历史记录编号", min_value=1, max_value=len(history))
        path = history.save_result(number, state.output_dir)
        print_info(f"结果已保存至：{path}")
    elif key == "export":
        path = ask_text("请输入导出 JSON 文件路径")
        saved = history.export_history(path)
        print_info(f"历史记录已导出至：{saved}")


MAIN_MENU = [
    (1, "数据导入", run_data_import),
    (2, "数据格式操作", run_format_operations),
    (3, "数据内容清洗", run_cleaning),
    (4, "统计分析", run_statistics),
    (5, "数据拆分与导出", run_split_export),
    (6, "操作历史记录", run_history),
]
