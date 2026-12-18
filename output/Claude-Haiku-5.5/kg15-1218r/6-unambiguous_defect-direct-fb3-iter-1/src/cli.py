"""Interactive command-line interface: menus, operations and navigation."""

from __future__ import annotations

import json
import os
from typing import Callable, Dict

import pandas as pd

import analysis
import data_io
import data_processor as dp
import export
from cli_utils import (
    JumpRequest,
    ask,
    ask_choice,
    ask_columns,
    ask_float,
    ask_int,
    ask_yes_no,
    print_error,
    print_info,
    print_table,
)
from state import AppState, to_jsonable

MAIN_MENU_ITEMS = [
    "数据导入",
    "数据格式操作",
    "数据内容清洗",
    "统计分析",
    "数据拆分与导出",
    "操作历史",
]

FILL_LABELS = [
    "均值填充（数值型）",
    "中位数填充（数值型）",
    "众数填充",
    "零值填充",
    "前向填充",
    "后向填充",
    "删除缺失记录",
]

STRING_LABELS = [
    "转大写",
    "转小写",
    "首字母大写",
    "去除首尾空格",
    "去除所有空格",
    "过滤特殊字符",
]

DATE_LABELS = [
    "ISO 8601 日期（YYYY-MM-DD）",
    "ISO 8601 日期时间（YYYY-MM-DDTHH:MM:SS）",
    "自定义格式",
]

NUMERIC_LABEL_TYPE = data_io.NUMERIC_TYPE


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _require_df(state: AppState) -> pd.DataFrame:
    if not state.has_data():
        raise ValueError("当前没有可用数据，请先执行【数据导入】。")
    return state.current_df


def _columns_of_type(df: pd.DataFrame, type_name: str) -> list:
    cols = [c for c in df.columns if data_io.infer_column_type(df[c]) == type_name]
    if not cols:
        raise ValueError(f"当前数据中没有{type_name}字段。")
    return cols


def _ask_formatter(state: AppState):
    if not state.format_rules:
        return None
    if ask_yes_no("是否应用已配置的格式化规则", default=True):
        return state.build_formatter()
    return None


def _print_result(result) -> None:
    if result is None:
        print_info("（无结果数据）")
    elif isinstance(result, pd.DataFrame):
        print_table(result, max_rows=100)
    else:
        print_info(json.dumps(to_jsonable(result), ensure_ascii=False, indent=2))


def _run_submenu(title: str, actions) -> None:
    """Generic submenu loop. actions: list of (label, callable)."""
    while True:
        print_info(f"\n========== {title} ==========")
        for i, (label, _) in enumerate(actions, 1):
            print_info(f"  {i}. {label}")
        print_info("  0. 返回主菜单")
        print_info("  提示：输入 @编号 可直接跳转到其他功能（例如 @3）")
        raw = ask("请选择操作编号").strip()
        if raw in ("0", "m", "M", "主菜单"):
            return
        if raw.startswith("@"):
            num = raw[1:].strip()
            if num.isdigit() and 1 <= int(num) <= len(MAIN_MENU_ITEMS):
                raise JumpRequest(int(num))
            print_error(f"跳转编号无效，请输入 @1 至 @{len(MAIN_MENU_ITEMS)}。")
            continue
        if not raw.isdigit() or not 1 <= int(raw) <= len(actions):
            print_error("无效的操作编号，请重新输入。")
            continue
        try:
            actions[int(raw) - 1][1]()
        except JumpRequest:
            raise
        except Exception as exc:  # validation / processing errors shown in Chinese
            print_error(str(exc))


# ---------------------------------------------------------------------------
# 1. Data import
# ---------------------------------------------------------------------------

def _ask_sheet_selection(sheets) -> list:
    while True:
        raw = ask("请输入要导入的工作表编号（多个用逗号分隔）")
        parts = [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]
        if not parts or not all(p.isdigit() for p in parts):
            print_error("请输入有效的工作表编号（例如 1,3）。")
            continue
        indexes = [int(p) for p in parts]
        if any(not 1 <= i <= len(sheets) for i in indexes):
            print_error(f"工作表编号必须在 1 至 {len(sheets)} 之间。")
            continue
        selected = []
        for i in indexes:
            name = sheets[i - 1]
            if name not in selected:
                selected.append(name)
        return selected


def import_file(state: AppState) -> None:
    path = data_io.validate_excel_path(ask("请输入 Excel 文件路径"))
    sheets = data_io.list_sheet_names(path)
    if not sheets:
        raise ValueError("该文件中没有工作表。")
    print_info(f"共检测到 {len(sheets)} 个工作表：")
    for i, name in enumerate(sheets, 1):
        print_info(f"  {i}. {name}")
    mode = ask_choice("请选择导入方式", ["单个工作表", "多个工作表", "全部工作表"], default=1)
    if mode == 0:
        idx = ask_int("请输入要导入的工作表编号", 1, 1, len(sheets))
        selected = [sheets[idx - 1]]
    elif mode == 1:
        selected = _ask_sheet_selection(sheets)
    else:
        selected = list(sheets)
    frames = data_io.read_sheets(path, selected)
    state.load_datasets(path, frames)
    state.add_history("数据导入", f"导入 {os.path.basename(path)}：{', '.join(selected)}")
    print_info(f"成功导入 {len(selected)} 个工作表，当前工作表：{state.active_sheet}")
    show_metadata(state)


def show_metadata(state: AppState) -> None:
    df = _require_df(state)
    meta = data_io.get_metadata(df)
    display = meta.copy()
    display["缺失比例"] = display["缺失比例"].map(lambda v: f"{v:.2%}")
    print_info(f"当前工作表：{state.active_sheet}（{len(df)} 行 × {df.shape[1]} 列）")
    print_table(display, max_rows=500)


def preview_data(state: AppState) -> None:
    df = _require_df(state)
    n = ask_int("请输入预览行数", 10, 1, 1000)
    print_table(data_io.preview_rows(df, n), max_rows=n)


def switch_sheet(state: AppState) -> None:
    if len(state.datasets) < 2:
        raise ValueError("当前仅导入了一个工作表，无需切换。")
    names = list(state.datasets)
    print_info("已导入的工作表：")
    idx = ask_choice("请选择要切换到的工作表", names)
    state.switch_sheet(names[idx])
    print_info(f"当前工作表已切换为：{state.active_sheet}")


def feature_import(state: AppState) -> None:
    _run_submenu("数据导入", [
        ("导入 Excel 文件（单表/多表/全部）", lambda: import_file(state)),
        ("查看数据元数据", lambda: show_metadata(state)),
        ("数据预览", lambda: preview_data(state)),
        ("切换当前工作表", lambda: switch_sheet(state)),
    ])


# ---------------------------------------------------------------------------
# 2. Data format operations
# ---------------------------------------------------------------------------

def row_to_column(state: AppState) -> None:
    df = _require_df(state)
    keys = ask_columns("请选择聚合键字段（可多选，用逗号分隔）", list(df.columns))
    value_candidates = [c for c in df.columns if c not in keys]
    if not value_candidates:
        raise ValueError("没有可用于展开的值字段。")
    value = ask_columns("请选择值字段", value_candidates, max_count=1)[0]
    mode_idx = ask_choice("请选择转换方式", ["展开为多列（pivot）", "合并为单列（join）"], default=1)
    connector = ask("请输入中间连接符", ",")
    prefix = ask("请输入前缀文本", "")
    suffix = ask("请输入后缀文本", "")
    result = dp.transform_row_to_column(
        df, keys, value, mode=dp.ROW_TO_COLUMN_MODES[mode_idx],
        connector=connector, prefix=prefix, suffix=suffix)
    state.set_current(result)
    state.add_history("行转列", f"聚合键={keys}，值字段={value}，结果 {len(result)} 行", result)
    print_info(f"行转列完成，结果共 {len(result)} 行、{result.shape[1]} 列：")
    print_table(result, max_rows=20)


def column_to_row(state: AppState) -> None:
    df = _require_df(state)
    column = ask_columns("请选择需要按分隔符拆分的字段", list(df.columns), max_count=1)[0]
    delim_idx = ask_choice("请选择分隔符", ["自动识别", "逗号 ,", "分号 ;", "空格", "制表符"], default=1)
    delimiter = [None, ",", ";", " ", "\t"][delim_idx]
    quote_idx = ask_choice("请选择文本标记方式", ["不加引号", "双引号 \"", "单引号 '"], default=1)
    quote_mode = ("none", "double", "single")[quote_idx]
    prefix = ask("请输入前缀文本", "")
    suffix = ask("请输入后缀文本", "")
    connector = ask("请输入中间连接符（用于生成拼接列）", ",")
    result = dp.transform_column_to_row(
        df, column, delimiter=delimiter, quote_mode=quote_mode,
        prefix=prefix, suffix=suffix, connector=connector)
    state.set_current(result)
    state.add_history("列转行", f"字段={column}，结果 {len(result)} 行", result)
    print_info(f"列转行完成，结果共 {len(result)} 行：")
    print_table(result, max_rows=20)


def enum_replace(state: AppState) -> None:
    df = _require_df(state)
    column = ask_columns("请选择需要替换枚举值的字段", list(df.columns), max_count=1)[0]
    path = ask("请输入映射表文件路径（.csv/.xlsx，每行：原值,新值，无表头）")
    mapping = dp.load_mapping_file(path.strip().strip('"'))
    result = dp.replace_enum_values(df, column, mapping)
    state.set_current(result)
    state.add_format_rule(
        f"枚举替换[{column}]({len(mapping)}条映射)", [column],
        lambda d, c=column, m=mapping: dp.replace_enum_values(d, c, m))
    state.add_history("枚举值替换", f"字段={column}，映射 {len(mapping)} 条", None)
    print_info("枚举值替换完成，并已加入格式化规则（导出时可选择应用）。")
    print_table(result, max_rows=10)


def numeric_format(state: AppState) -> None:
    df = _require_df(state)
    cols = ask_columns("请选择需要格式化的数值字段（多个用逗号分隔）",
                       _columns_of_type(df, NUMERIC_LABEL_TYPE))
    decimals = ask_int("请输入小数位数", 2, 0, 10)
    mode_idx = ask_choice("请选择数值格式", ["普通数值（保留小数）", "百分比", "科学计数法"], default=1)
    mode = dp.NUMBER_MODES[mode_idx]
    result = dp.format_numeric(df, cols, decimals, mode)
    state.set_current(result)
    state.add_format_rule(
        f"数值格式化[{','.join(map(str, cols))}] {mode} {decimals}位", list(cols),
        lambda d, c=list(cols), n=decimals, m=mode: dp.format_numeric(d, c, n, m))
    state.add_history("数值格式化", f"字段={cols}，模式={mode}，小数位={decimals}", None)
    print_info("数值格式化完成，并已加入格式化规则。")
    print_table(result, max_rows=10)


def date_standardize(state: AppState) -> None:
    df = _require_df(state)
    column = ask_columns("请选择日期字段", list(df.columns), max_count=1)[0]
    idx = ask_choice("请选择日期格式", DATE_LABELS, default=1)
    if idx == 2:
        fmt = ask("请输入自定义格式（例如 %Y/%m/%d）")
        if not fmt:
            raise ValueError("自定义格式不能为空。")
        try:
            pd.Timestamp("2000-01-31").strftime(fmt)
        except ValueError as exc:
            raise ValueError(f"无效的日期格式：{exc}") from exc
    else:
        fmt = dp.DATE_FORMATS[("iso_date", "iso_datetime")[idx]]
    result = dp.format_dates(df, column, fmt)
    state.set_current(result)
    state.add_format_rule(f"日期标准化[{column}] {fmt}", [column],
                          lambda d, c=column, f=fmt: dp.format_dates(d, c, f))
    state.add_history("日期标准化", f"字段={column}，格式={fmt}", None)
    print_info("日期标准化完成，并已加入格式化规则。")
    print_table(result, max_rows=10)


def string_process(state: AppState) -> None:
    df = _require_df(state)
    cols = ask_columns("请选择需要处理的文本字段（多个用逗号分隔）", list(df.columns))
    idx = ask_choice("请选择字符串处理模式", STRING_LABELS, default=1)
    mode = dp.STRING_MODES[idx]
    result = dp.process_strings(df, cols, mode)
    state.set_current(result)
    state.add_format_rule(f"字符串处理[{','.join(map(str, cols))}] {mode}", list(cols),
                          lambda d, c=list(cols), m=mode: dp.process_strings(d, c, m))
    state.add_history("字符串处理", f"字段={cols}，模式={mode}", None)
    print_info("字符串处理完成，并已加入格式化规则。")
    print_table(result, max_rows=10)


def show_format_rules(state: AppState) -> None:
    rules = state.list_format_rules()
    if not rules:
        print_info("当前没有已配置的格式化规则。")
        return
    print_info("已配置的格式化规则（导出时可选择应用）：")
    for i, desc in enumerate(rules, 1):
        print_info(f"  {i}. {desc}")


def feature_format(state: AppState) -> None:
    _run_submenu("数据格式操作", [
        ("行转列（聚合展开）", lambda: row_to_column(state)),
        ("列转行（按分隔符拆分）", lambda: column_to_row(state)),
        ("枚举值替换", lambda: enum_replace(state)),
        ("数值格式化", lambda: numeric_format(state)),
        ("日期标准化", lambda: date_standardize(state)),
        ("字符串处理", lambda: string_process(state)),
        ("查看已配置的格式化规则", lambda: show_format_rules(state)),
    ])


# ---------------------------------------------------------------------------
# 3. Data content cleaning
# ---------------------------------------------------------------------------

def missing_statistics(state: AppState) -> None:
    df = _require_df(state)
    stats = dp.missing_value_statistics(df)
    print_info("按字段统计：")
    print_table(stats["by_field"], max_rows=500)
    print_info("按记录统计：")
    print_table(stats["by_record"], max_rows=500)
    state.add_history("缺失值统计", f"共 {len(df)} 条记录", stats["by_field"])


def missing_fill(state: AppState) -> None:
    df = _require_df(state)
    column = ask_columns("请选择需要处理缺失值的字段", list(df.columns), max_count=1)[0]
    idx = ask_choice("请选择处理方式", FILL_LABELS, default=1)
    method = dp.FILL_METHODS[idx]
    before = len(df)
    result = dp.handle_missing_values_fill(df, column, method)
    state.set_current(result)
    state.add_history("缺失值处理", f"字段={column}，方法={method}，记录数 {before} -> {len(result)}", None)
    print_info(f"缺失值处理完成，记录数：{before} -> {len(result)}")
    print_table(result.head(10), max_rows=10)


def iqr_detect(state: AppState) -> None:
    df = _require_df(state)
    column = ask_columns("请选择数值字段", _columns_of_type(df, data_io.NUMERIC_TYPE), max_count=1)[0]
    lower, upper = analysis.iqr_bounds(df[column])
    outliers = analysis.detect_outliers_iqr(df, column)
    print_info(f"IQR 下界：{lower:.4f}，上界：{upper:.4f}，异常值数量：{len(outliers)}")
    print_table(outliers, max_rows=50)
    state.add_history("IQR异常值检测", f"字段={column}，异常值 {len(outliers)} 条", outliers)


def zscore_detect(state: AppState) -> None:
    df = _require_df(state)
    column = ask_columns("请选择数值字段", _columns_of_type(df, data_io.NUMERIC_TYPE), max_count=1)[0]
    threshold = ask_float("请输入 Z-score 阈值", 3.0, min_value=0.0001)
    z = analysis.zscore_series(df[column])
    mask = z.abs() > threshold
    outliers = df.loc[mask].copy()
    print_info(f"|Z| > {threshold} 的异常值数量：{int(mask.sum())}")
    print_table(outliers, max_rows=50)
    if ask_yes_no("是否将 Z-score 标准化结果添加为新列", default=True):
        state.set_current(dp.add_zscore_column(df, column))
        print_info(f"已添加列：{column}_zscore")
    state.add_history("Z-score检测", f"字段={column}，阈值={threshold}，异常值 {int(mask.sum())} 条", outliers)


def outlier_handle(state: AppState) -> None:
    df = _require_df(state)
    column = ask_columns("请选择数值字段", _columns_of_type(df, data_io.NUMERIC_TYPE), max_count=1)[0]
    method_idx = ask_choice("请选择检测方法", ["IQR（四分位距）", "Z-score"], default=1)
    method = ("iqr", "zscore")[method_idx]
    threshold = 3.0
    if method == "zscore":
        threshold = ask_float("请输入 Z-score 阈值", 3.0, min_value=0.0001)
    action_idx = ask_choice(
        "请选择异常值处理方式",
        ["标记异常值（新增标记列）", "截断到边界", "替换为空值", "替换为中位数"],
        default=1)
    action = dp.OUTLIER_ACTIONS[action_idx]
    result = dp.handle_outliers(df, column, action, method=method, threshold=threshold)
    state.set_current(result)
    state.add_history("异常值处理", f"字段={column}，检测={method}，处理={action}", None)
    print_info("异常值处理完成。")
    print_table(result.head(10), max_rows=10)


def feature_cleaning(state: AppState) -> None:
    _run_submenu("数据内容清洗", [
        ("缺失值统计", lambda: missing_statistics(state)),
        ("缺失值处理（填充/删除）", lambda: missing_fill(state)),
        ("IQR 异常值检测", lambda: iqr_detect(state)),
        ("Z-score 标准化与异常检测", lambda: zscore_detect(state)),
        ("异常值处理（标记/替换）", lambda: outlier_handle(state)),
    ])


# ---------------------------------------------------------------------------
# 4. Statistical analysis
# ---------------------------------------------------------------------------

def _print_stats(column: str, stats: dict) -> None:
    print_info(f"\n字段：{column}")
    if "counts" in stats:
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [f"{stats['frequencies'][k]:.2%}" for k in stats["counts"]],
        })
        print_table(table, max_rows=30)
        mode_value = stats["mode"]
        modes = mode_value if isinstance(mode_value, list) else [mode_value]
        print_info(f"众数：{', '.join(map(str, modes))}；唯一值数量：{stats['unique_count']}")
    else:
        q = stats["quartiles"]
        print_info(
            f"均值={stats['mean']:.4f}  中位数={stats['median']:.4f}  标准差={stats['std']:.4f}  "
            f"极差={stats['range']:.4f}  25%分位数={q['25%']:.4f}  75%分位数={q['75%']:.4f}")


def descriptive_stats(state: AppState) -> None:
    df = _require_df(state)
    cols = ask_columns("请选择需要统计的字段（多个用逗号分隔）", list(df.columns))
    results: Dict[str, dict] = {}
    for col in cols:
        stats = analysis.get_descriptive_stats(df, col)
        results[str(col)] = stats
        _print_stats(str(col), stats)
    state.add_history("描述性统计", f"字段={[str(c) for c in cols]}", results)


def frequency_distribution(state: AppState) -> None:
    df = _require_df(state)
    column = ask_columns("请选择数值字段", _columns_of_type(df, data_io.NUMERIC_TYPE), max_count=1)[0]
    bins = ask_int("请输入分箱数量", 10, 2, 100)
    idx = ask_choice("请选择分箱方式", ["等宽分箱", "等频分箱"], default=1)
    method = analysis.DISTRIBUTION_METHODS[idx]
    table = analysis.get_frequency_distribution(df, column, bins, method)
    print_table(table, max_rows=200)
    state.add_history("频数分布", f"字段={column}，分箱={bins}，方式={method}", table)


def correlation(state: AppState) -> None:
    df = _require_df(state)
    cols = ask_columns("请选择至少两个数值字段（多个用逗号分隔）",
                       _columns_of_type(df, data_io.NUMERIC_TYPE))
    if len(cols) < 2:
        raise ValueError("至少选择两个数值字段计算相关系数。")
    idx = ask_choice("请选择相关系数方法", ["Pearson", "Spearman"], default=1)
    method = analysis.CORRELATION_METHODS[idx]
    corr = analysis.get_correlation_matrix(df, cols, method)
    print_info(corr.round(4).to_string())
    table = corr.round(4).reset_index().rename(columns={"index": "字段"})
    state.add_history("相关系数", f"方法={method}，字段={[str(c) for c in cols]}", table)


def feature_stats(state: AppState) -> None:
    _run_submenu("统计分析", [
        ("描述性统计", lambda: descriptive_stats(state)),
        ("频数分布（等宽/等频分箱）", lambda: frequency_distribution(state)),
        ("相关系数矩阵（Pearson/Spearman）", lambda: correlation(state)),
    ])


# ---------------------------------------------------------------------------
# 5. Data splitting and export
# ---------------------------------------------------------------------------

def _ask_split(df: pd.DataFrame):
    column = ask_columns("请选择用于拆分的分类字段", list(df.columns), max_count=1)[0]
    groups = export.split_by_column(df, column)
    preview = pd.DataFrame({
        "原始取值": list(groups.keys()),
        "行数": [len(g) for g in groups.values()],
        "工作表名（合法化后）": [export.sanitize_sheet_name(k, set()) for k in groups.keys()],
    })
    print_info(f"按字段 '{column}' 拆分为 {len(groups)} 组：")
    print_table(preview, max_rows=100)
    return column, groups


def split_export_workbook(state: AppState) -> None:
    df = _require_df(state)
    column, groups = _ask_split(df)
    path = ask("请输入输出 Excel 文件路径", "拆分结果.xlsx")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    formatter = _ask_formatter(state)
    mapping = export.export_groups_to_workbook(groups, path, formatter)
    print_info(f"已导出到：{os.path.abspath(path)}")
    for original, sheet in mapping.items():
        print_info(f"  {original} -> 工作表 '{sheet}'")
    state.add_history("拆分导出（单工作簿）", f"字段={column}，{len(groups)} 个工作表，文件={path}", None)


def split_export_separate(state: AppState) -> None:
    df = _require_df(state)
    column, groups = _ask_split(df)
    directory = ask("请输入输出目录", "./output")
    formatter = _ask_formatter(state)
    paths = export.export_groups_to_separate_workbooks(groups, directory, formatter)
    print_info("已生成以下 Excel 文件：")
    for p in paths:
        print_info(f"  {os.path.abspath(p)}")
    state.add_history("拆分导出（独立Excel）", f"字段={column}，{len(paths)} 个文件", None)


def split_export_csv(state: AppState) -> None:
    df = _require_df(state)
    column, groups = _ask_split(df)
    directory = ask("请输入输出目录", "./output_csv")
    sep_idx = ask_choice("请选择 CSV 分隔符", ["逗号 ,", "分号 ;", "制表符"], default=1)
    sep = [",", ";", "\t"][sep_idx]
    enc_idx = ask_choice("请选择编码", ["UTF-8 带BOM（Excel 兼容）", "UTF-8"], default=1)
    encoding = ("utf-8-sig", "utf-8")[enc_idx]
    formatter = _ask_formatter(state)
    paths = export.export_groups_to_csv(groups, directory, encoding=encoding, sep=sep, formatter=formatter)
    print_info("已生成以下 CSV 文件：")
    for p in paths:
        print_info(f"  {os.path.abspath(p)}")
    state.add_history("拆分导出（CSV）", f"字段={column}，{len(paths)} 个文件", None)


def feature_export(state: AppState) -> None:
    _run_submenu("数据拆分与导出", [
        ("按字段拆分并导出为单个Excel工作簿（多工作表）", lambda: split_export_workbook(state)),
        ("按字段拆分并导出为独立Excel文件", lambda: split_export_separate(state)),
        ("按字段拆分并批量导出为CSV", lambda: split_export_csv(state)),
    ])


# ---------------------------------------------------------------------------
# 6. Operation history
# ---------------------------------------------------------------------------

def show_history(state: AppState) -> None:
    if not state.history:
        print_info("暂无操作历史。")
        return
    table = pd.DataFrame([{
        "编号": e.index,
        "时间": e.timestamp,
        "操作": e.operation,
        "摘要": e.summary,
        "可保存结果": "是" if e.result is not None else "否",
    } for e in state.history])
    print_table(table, max_rows=500)


def _ask_history_index(state: AppState) -> int:
    if not state.history:
        raise ValueError("暂无操作历史记录。")
    return ask_int("请输入历史记录编号", None, 1, len(state.history))


def show_history_result(state: AppState) -> None:
    idx = _ask_history_index(state)
    entry = state.get_history_entry(idx)
    print_info(f"[{entry.timestamp}] {entry.operation}：{entry.summary}")
    _print_result(entry.result)


def save_history_result(state: AppState) -> None:
    idx = _ask_history_index(state)
    directory = ask("请输入保存目录", "./history_results")
    path = state.save_history_result(idx, directory)
    print_info(f"历史结果已保存到：{os.path.abspath(path)}")


def load_history_result(state: AppState) -> None:
    path = ask("请输入历史结果文件路径（.csv 或 .json）")
    entry = state.load_history_result(path)
    print_info(f"已加载为历史记录 #{entry.index}")
    _print_result(entry.result)


def feature_history(state: AppState) -> None:
    _run_submenu("操作历史", [
        ("查看操作历史记录", lambda: show_history(state)),
        ("显示历史结果详情", lambda: show_history_result(state)),
        ("保存历史结果", lambda: save_history_result(state)),
        ("加载历史结果", lambda: load_history_result(state)),
    ])


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

FEATURES: Dict[int, Callable[[AppState], None]] = {
    1: feature_import,
    2: feature_format,
    3: feature_cleaning,
    4: feature_stats,
    5: feature_export,
    6: feature_history,
}


def _ask_main_menu() -> int:
    print_info("\n========== 主菜单 ==========")
    for i, name in enumerate(MAIN_MENU_ITEMS, 1):
        print_info(f"  {i}. {name}")
    print_info("  0. 退出程序")
    return ask_int("请选择功能编号", None, 0, len(MAIN_MENU_ITEMS))


def main() -> None:
    state = AppState()
    print_info("欢迎使用命令行数据预处理与分析工具")
    target = None
    try:
        while True:
            try:
                if target is None:
                    target = _ask_main_menu()
                    if target == 0:
                        print_info("感谢使用，再见！")
                        return
                FEATURES[target](state)
                target = None
            except JumpRequest as jump:
                target = jump.target
    except KeyboardInterrupt:
        print_info("\n程序已中断，退出。")
