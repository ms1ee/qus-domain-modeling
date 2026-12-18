"""Interactive command-line menus.

Each menu runner returns None (go back to the main menu) or a main-menu key
("0"-"6") to switch directly to another function without returning to the main menu.
"""
from __future__ import annotations

import os
from typing import Callable

import pandas as pd

import analysis as an
import data_io
import data_processor as dp
import exporter as ex
from app_state import AppState
from cli_utils import (ask, ask_choice, ask_column, ask_columns, ask_float,
                       ask_int, ask_yes_no, df_to_text)
from data_io import TYPE_CATEGORICAL, TYPE_DATE, TYPE_NUMERIC

MAIN_KEYS = {"0", "1", "2", "3", "4", "5", "6"}
Option = tuple[str, str, Callable[[AppState], None]]


# ------------------------------------------------------------------ helpers

def _require_file(state: AppState):
    if state.data_file is None:
        raise ValueError("请先执行【数据导入】中的“导入Excel文件”。")
    return state.data_file


def _require_df(state: AppState) -> pd.DataFrame:
    if state.working_df is None:
        raise ValueError("当前没有可用数据，请先在【数据导入】中选择工作表。")
    return state.working_df


def _columns_of_type(df: pd.DataFrame, kind: str) -> list:
    return [c for c in df.columns if data_io.infer_data_type(df[c]) == kind]


def _pick_typed_column(df: pd.DataFrame, kind: str, prompt: str):
    candidates = _columns_of_type(df, kind)
    if not candidates:
        raise ValueError(f"当前数据中没有可用的{kind}字段。")
    return ask_column(candidates, prompt)


def _record(state: AppState, op_name: str, content: str, saved: str | None = None) -> None:
    state.history.add(op_name, content, saved)


def _commit(state: AppState, new_df: pd.DataFrame, op_name: str, summary: str) -> None:
    """Preview a processing result and, on confirmation, make it the working data."""
    preview_text = df_to_text(new_df.head(state.preview_rows))
    print("\n处理结果预览：")
    print(preview_text)
    if ask_yes_no("是否将处理结果应用到当前工作数据", True):
        state.working_df = new_df
        _record(state, op_name, f"{summary}\n{preview_text}")
        print("已应用到当前工作数据。")
    else:
        print("已取消本次操作。")


def _maybe_formatter(state: AppState):
    if ask_yes_no("导出前是否应用已配置的格式化规则", False):
        rule = state.formatting_rule
        if rule.is_empty():
            print("提示：尚未配置格式化规则，将按原始数据导出。")
        return lambda frame: dp.apply_formatting_rule(frame, rule)
    return None


def run_submenu(title: str, options: list[Option], state: AppState) -> str | None:
    while True:
        print(f"\n===== {title} =====")
        for key, label, _ in options:
            print(f"  {key}. {label}")
        print("  b. 返回主菜单    >N. 直接切换到主菜单第N项功能（N为0-6）")
        raw = ask("请输入功能编号").strip().lower()
        if raw == "b":
            return None
        if raw.startswith(">"):
            target = raw[1:].strip()
            if target in MAIN_KEYS:
                return target
            print("输入无效：请输入有效的主菜单编号（0-6）。")
            continue
        for key, _, func in options:
            if raw == key:
                try:
                    func(state)
                except EOFError:
                    raise
                except Exception as exc:  # noqa: BLE001 - keep the CLI running on user errors
                    print(f"操作失败：{exc}")
                break
        else:
            print("输入无效：请输入菜单中列出的功能编号。")


# ------------------------------------------------------------------ 1. data import

def _import_file(state: AppState) -> None:
    raw = ask("请输入Excel文件路径（.xlsx 或 .xls）")
    info = data_io.open_data_file(raw)
    state.data_file = info
    state.worksheets = []
    state.working_df = None
    lines = [
        f"文件路径：{info.file_path}",
        f"文件格式：{info.file_format}",
        f"工作表数量：{info.sheet_count}",
        f"导入时间：{info.import_time:%Y-%m-%d %H:%M:%S}",
    ]
    lines += [f"  {i}. {name}" for i, name in enumerate(info.sheet_names, 1)]
    text = "\n".join(lines)
    print(text)
    _record(state, "数据导入", text)


def _parse_sheet_selection(raw: str, names: list[str]) -> list[str]:
    text = raw.strip()
    if text.lower() == "all":
        return list(names)
    selected: list[str] = []
    tokens = [t.strip() for t in text.replace("，", ",").split(",") if t.strip()]
    for token in tokens:
        if token.isdigit() and 1 <= int(token) <= len(names):
            name = names[int(token) - 1]
        elif token in names:
            name = token
        else:
            raise ValueError(f"工作表 '{token}' 无效，请输入有效的编号或名称。")
        if name not in selected:
            selected.append(name)
    if not selected:
        raise ValueError("请至少选择一个工作表。")
    return selected


def _select_sheets(state: AppState) -> None:
    info = _require_file(state)
    print("工作表列表：")
    for i, name in enumerate(info.sheet_names, 1):
        print(f"  {i}. {name}")
    raw = ask("请输入要导入的工作表编号或名称（多个用逗号分隔，输入 all 导入全部）", "1")
    selected = _parse_sheet_selection(raw, info.sheet_names)
    frames = data_io.read_sheets(info.file_path, selected)
    state.worksheets = data_io.build_worksheets(frames)
    state.working_df = data_io.combine_sheets(frames)
    lines = [f"已导入工作表：{', '.join(selected)}"]
    for ws in state.worksheets:
        lines.append(f"  {ws.name}: {ws.row_count} 行, {ws.column_count} 列")
    lines.append(f"当前工作数据：{len(state.working_df)} 行, {state.working_df.shape[1]} 列")
    text = "\n".join(lines)
    print(text)
    _record(state, "工作表选择", text)


def _show_metadata(state: AppState) -> None:
    df = _require_df(state)
    text = (f"行数：{len(df)}，列数：{df.shape[1]}\n"
            + df_to_text(data_io.get_metadata(df)))
    print(text)
    _record(state, "元数据解析", text)


def _preview(state: AppState) -> None:
    df = _require_df(state)
    n = ask_int("请输入预览行数", state.preview_rows, 1, 1000)
    state.preview_rows = n
    print(df_to_text(df.head(n)))


def run_import_menu(state: AppState) -> str | None:
    return run_submenu("数据导入", [
        ("1", "导入Excel文件（读取工作表列表）", _import_file),
        ("2", "选择工作表（单个 / 多个 / 全部）", _select_sheets),
        ("3", "查看数据元数据（字段、类型、缺失率）", _show_metadata),
        ("4", "数据预览（前N行）", _preview),
    ], state)


# ------------------------------------------------------------------ 2. data format operation

def _row_column_transform(state: AppState) -> None:
    df = _require_df(state)
    mode = ask_choice("请选择转换方向", [
        ("row_to_column", "行转列（按聚合键合并同键记录）"),
        ("column_to_row", "列转行（按分隔符拆分为多行）"),
    ], "row_to_column")
    prefix = ask("请输入前缀文本（可留空）", "")
    suffix = ask("请输入后缀文本（可留空）", "")
    text_mark = ask_choice("请选择文本标记方式", [
        ("none", "无标记"), ("single", "单引号"), ("double", "双引号"),
    ], "none")
    if mode == "row_to_column":
        key = ask_column(df.columns, "请选择聚合键字段")
        candidates = [c for c in df.columns if c != key]
        values = ask_columns(candidates, "请选择需要转换的值字段（多个用逗号分隔）")
        connector = ask("请输入中间连接符（直接回车为逗号加空格）", ", ")
        new_df = dp.row_to_column(df, key, values, connector, prefix, suffix, text_mark)
        summary = (f"行转列：聚合键={key}, 值字段={values}, 连接符={connector!r}, "
                   f"前缀={prefix!r}, 后缀={suffix!r}, 文本标记={text_mark}")
    else:
        column = ask_column(df.columns, "请选择需要拆分的字段")
        choice = ask_choice("请选择分隔符（auto 为自动识别）", [
            ("auto", "自动识别"), ("comma", "逗号 ,"), ("semicolon", "分号 ;"),
            ("space", "空格"), ("tab", "制表符"),
        ], "auto")
        delimiter = None if choice == "auto" else dp.DELIMITER_CHARS[choice]
        new_df = dp.column_to_row(df, column, delimiter, prefix, suffix, text_mark)
        summary = (f"列转行：字段={column}, 分隔符={choice}, "
                   f"前缀={prefix!r}, 后缀={suffix!r}, 文本标记={text_mark}")
    _commit(state, new_df, "行列转换", summary)


def _enum_replace(state: AppState) -> None:
    df = _require_df(state)
    column = ask_column(df.columns, "请选择需要替换枚举值的字段")
    path = ask("请输入映射表文件路径（首行为表头，第一列原值，第二列新值）")
    mapping = dp.load_mapping_file(path)
    state.mapping = mapping
    print(f"已加载映射关系 {len(mapping)} 条。")
    new_df = dp.replace_enum_values(df, column, mapping)
    _commit(state, new_df, "枚举值替换", f"字段={column}, 映射条目={len(mapping)}, 映射文件={path}")


def _numeric_format(state: AppState) -> None:
    df = _require_df(state)
    column = _pick_typed_column(df, TYPE_NUMERIC, "请选择数值字段")
    decimals = ask_int("请输入小数位数", 2, 0, 15)
    fmt = ask_choice("请选择数字格式", [
        ("decimal", "普通小数"), ("percent", "百分比"), ("scientific", "科学计数法"),
    ], "decimal")
    new_df = dp.format_numeric(df, column, decimals, fmt)
    _commit(state, new_df, "数字格式化", f"字段={column}, 小数位数={decimals}, 格式={fmt}")


def _date_standardize(state: AppState) -> None:
    df = _require_df(state)
    column = _pick_typed_column(df, TYPE_DATE, "请选择日期字段")
    choice = ask_choice("请选择日期格式", [
        ("iso", "ISO 8601（YYYY-MM-DD）"), ("custom", "自定义格式"),
    ], "iso")
    fmt = "iso" if choice == "iso" else ask("请输入自定义格式（如 %Y/%m/%d）", "%Y-%m-%d")
    new_df = dp.standardize_dates(df, column, fmt)
    _commit(state, new_df, "日期标准化", f"字段={column}, 日期格式={fmt}")


def _string_process(state: AppState) -> None:
    df = _require_df(state)
    column = ask_column(df.columns, "请选择字符串字段")
    mode = ask_choice("请选择字符串处理模式", list(dp.STRING_MODE_LABELS.items()), "trim")
    new_df = dp.process_strings(df, column, mode)
    _commit(state, new_df, "字符串处理", f"字段={column}, 模式={dp.STRING_MODE_LABELS[mode]}")


def _set_formatting_rule(state: AppState) -> None:
    rule = state.formatting_rule
    decimals = ask_int("请输入小数位数（0-15，输入 -1 表示不设置）", -1, -1, 15)
    rule.decimal_places = None if decimals < 0 else decimals
    nf = ask_choice("请选择数字格式", [
        ("none", "不设置"), ("decimal", "普通小数"), ("percent", "百分比"), ("scientific", "科学计数法"),
    ], "none")
    rule.number_format = None if nf == "none" else nf
    df_choice = ask_choice("请选择日期格式", [
        ("none", "不设置"), ("iso", "ISO 8601（YYYY-MM-DD）"), ("custom", "自定义格式"),
    ], "none")
    if df_choice == "custom":
        rule.date_format = ask("请输入自定义日期格式（如 %Y/%m/%d）", "%Y-%m-%d")
    elif df_choice == "iso":
        rule.date_format = "iso"
    else:
        rule.date_format = None
    sm = ask_choice("请选择字符串处理模式", [("none", "不设置")] + list(dp.STRING_MODE_LABELS.items()), "none")
    rule.string_processing_mode = None if sm == "none" else sm
    text = f"当前格式化规则：{rule.describe()}"
    print(text)
    _record(state, "设置格式化规则", text)


def run_format_menu(state: AppState) -> str | None:
    return run_submenu("数据格式操作", [
        ("1", "行列转换（行转列 / 列转行）", _row_column_transform),
        ("2", "枚举值替换（映射表）", _enum_replace),
        ("3", "数字格式化（小数位 / 百分比 / 科学计数法）", _numeric_format),
        ("4", "日期标准化（ISO 8601 / 自定义）", _date_standardize),
        ("5", "字符串处理（大小写 / 空格 / 特殊字符）", _string_process),
        ("6", "设置格式化规则（用于导出）", _set_formatting_rule),
    ], state)


# ------------------------------------------------------------------ 3. data cleaning

def _missing_stats(state: AppState) -> None:
    df = _require_df(state)
    field_stats, record_stats = dp.missing_value_statistics(df)
    text = (df_to_text(field_stats) + "\n\n按记录统计：\n"
            + "\n".join(f"  {k}: {v}" for k, v in record_stats.items()))
    print(text)
    _record(state, "缺失值统计", text)


def _missing_fill(state: AppState) -> None:
    df = _require_df(state)
    column = ask_column(df.columns, "请选择字段")
    method = ask_choice("请选择缺失值处理方式", [
        ("mean", "均值填充（数值型）"), ("median", "中位数填充（数值型）"),
        ("mode", "众数填充"), ("custom", "自定义值填充"), ("drop", "删除缺失记录"),
    ], "drop")
    if method == "custom":
        value = ask("请输入自定义填充值")
        method_arg = f"custom:{value}"
    else:
        method_arg = method
    new_df = dp.handle_missing_values_fill(df, column, method_arg)
    _commit(state, new_df, "缺失值处理", f"字段={column}, 方法={method_arg}")


def _iqr_detect(state: AppState) -> None:
    df = _require_df(state)
    column = _pick_typed_column(df, TYPE_NUMERIC, "请选择数值字段")
    low, high = an.iqr_bounds(df[column], an.DEFAULT_IQR_MULTIPLIER)
    outliers = an.detect_outliers_iqr(df, column)
    text = (f"字段 {column} 的IQR正常范围：[{low:.4f}, {high:.4f}]\n"
            f"异常值数量：{len(outliers)}\n"
            + df_to_text(outliers.head(state.preview_rows)))
    print(text)
    _record(state, "IQR异常检测", text)


def _zscore_normalize(state: AppState) -> None:
    df = _require_df(state)
    column = _pick_typed_column(df, TYPE_NUMERIC, "请选择数值字段")
    threshold = ask_float("请输入Z-score异常阈值", 3.0, 0.0)
    outliers = an.detect_outliers_zscore(df, column, threshold)
    print(f"|Z-score| > {threshold} 的异常值数量：{len(outliers)}")
    new_df = an.zscore_normalize(df, column)
    _commit(state, new_df, "Z-score标准化",
            f"字段={column}, 阈值={threshold}, 异常值数量={len(outliers)}")


def _outlier_handle(state: AppState) -> None:
    df = _require_df(state)
    column = _pick_typed_column(df, TYPE_NUMERIC, "请选择数值字段")
    method = ask_choice("请选择异常检测方法", [("iqr", "IQR四分位距法"), ("zscore", "Z-score法")], "iqr")
    default_threshold = 1.5 if method == "iqr" else 3.0
    label = "IQR倍数" if method == "iqr" else "Z-score阈值"
    threshold = ask_float(f"请输入{label}", default_threshold, 0.0)
    mode = ask_choice("请选择处理方式", [
        ("mark", "标记异常值（新增标记列）"),
        ("nan", "替换为缺失值"),
        ("median", "替换为非异常值中位数"),
        ("bounds", "截断至边界值"),
    ], "mark")
    new_df = an.handle_outliers(df, column, method, threshold, mode)
    _commit(state, new_df, "异常值处理",
            f"字段={column}, 方法={method}, 阈值={threshold}, 处理方式={mode}")


def run_clean_menu(state: AppState) -> str | None:
    return run_submenu("数据内容清洗", [
        ("1", "缺失值统计（按字段 / 按记录）", _missing_stats),
        ("2", "缺失值处理（删除 / 填充）", _missing_fill),
        ("3", "IQR异常值检测", _iqr_detect),
        ("4", "Z-score标准化", _zscore_normalize),
        ("5", "异常值处理（标记 / 替换）", _outlier_handle),
    ], state)


# ------------------------------------------------------------------ 4. statistical analysis

def _format_descriptive(column, stats: dict) -> str:
    if "quartiles" in stats:
        return "\n".join([
            f"字段：{column}（数值型）",
            f"均值：{stats['mean']:.4f}",
            f"中位数：{stats['median']:.4f}",
            f"标准差：{stats['std']:.4f}",
            f"极差：{stats['range']:.4f}",
            f"25%分位数（Q1）：{stats['quartiles']['25%']:.4f}",
            f"75%分位数（Q3）：{stats['quartiles']['75%']:.4f}",
        ])
    table = pd.DataFrame({
        "取值": list(stats["counts"].keys()),
        "频数": list(stats["counts"].values()),
        "频率(%)": [round(stats["frequencies"][k] * 100, 2) for k in stats["counts"]],
    }, columns=["取值", "频数", "频率(%)"])
    return (f"字段：{column}（分类型）\n唯一值数量：{stats['unique_count']}\n"
            f"众数：{stats['mode']}\n" + df_to_text(table))


def _descriptive(state: AppState) -> None:
    df = _require_df(state)
    column = ask_column(df.columns, "请选择字段")
    stats = an.get_descriptive_stats(df, column)
    text = _format_descriptive(column, stats)
    print(text)
    _record(state, "描述性统计", text)


def _frequency(state: AppState) -> None:
    df = _require_df(state)
    column = _pick_typed_column(df, TYPE_NUMERIC, "请选择数值字段")
    method = ask_choice("请选择分箱方法", [
        ("equal_width", "等宽分箱"), ("equal_frequency", "等频分箱"),
    ], "equal_width")
    bins = ask_int("请输入分箱数", 10, 1, 1000)
    table = an.frequency_distribution(df, column, method, bins)
    text = f"字段：{column}，分箱方法：{method}，分箱数：{bins}\n" + df_to_text(table)
    print(text)
    _record(state, "频数分布", text)


def _correlation(state: AppState) -> None:
    df = _require_df(state)
    numeric = _columns_of_type(df, TYPE_NUMERIC)
    if len(numeric) < 2:
        raise ValueError("数值型字段不足两个，无法计算相关系数。")
    col_a = ask_column(numeric, "请选择第一个数值字段")
    col_b = ask_column([c for c in numeric if c != col_a], "请选择第二个数值字段")
    method = ask_choice("请选择相关系数方法", [
        ("pearson", "Pearson（线性相关）"), ("spearman", "Spearman（秩相关）"),
    ], "pearson")
    coef = an.correlation(df, col_a, col_b, method)
    if pd.isna(coef):
        text = "无法计算相关系数（字段可能为常量）。"
    else:
        text = f"{method} 相关系数（{col_a} 与 {col_b}）：{coef:.4f}"
    print(text)
    _record(state, "相关系数", text)


def _correlation_matrix(state: AppState) -> None:
    df = _require_df(state)
    method = ask_choice("请选择相关系数方法", [
        ("pearson", "Pearson"), ("spearman", "Spearman"),
    ], "pearson")
    matrix = an.correlation_matrix(df, method)
    text = f"{method} 相关系数矩阵：\n" + df_to_text(matrix.round(4).reset_index().rename(columns={"index": "字段"}))
    print(text)
    _record(state, "相关系数矩阵", text)


def run_stats_menu(state: AppState) -> str | None:
    return run_submenu("统计分析", [
        ("1", "描述性统计（数值 / 分类字段）", _descriptive),
        ("2", "数值字段频数分布（等宽 / 等频分箱）", _frequency),
        ("3", "字段相关系数（Pearson / Spearman）", _correlation),
        ("4", "相关系数矩阵", _correlation_matrix),
    ], state)


# ------------------------------------------------------------------ 5. splitting & export

def _split_check(state: AppState) -> None:
    df = _require_df(state)
    field_name = ask_column(df.columns, "请选择拆分字段")
    groups = ex.split_by_field(df, field_name)
    legal = ex.plan_sheet_names(list(groups.keys()))
    table = pd.DataFrame([
        {"字段取值": key, "合法工作表名": legal[key], "记录数": len(sub)}
        for key, sub in groups.items()
    ], columns=["字段取值", "合法工作表名", "记录数"])
    text = f"拆分字段 {field_name} 共 {len(groups)} 个分组\n" + df_to_text(table)
    print(text)
    _record(state, "拆分检查", text)


def _split_export_excel(state: AppState) -> None:
    df = _require_df(state)
    field_name = ask_column(df.columns, "请选择拆分字段")
    groups = ex.split_by_field(df, field_name)
    out_dir = ask("请输入输出目录", "output")
    formatter = _maybe_formatter(state)
    paths = ex.export_split_excel(groups, out_dir, formatter)
    text = f"按字段 {field_name} 拆分导出 {len(paths)} 个Excel文件：\n" + "\n".join(paths)
    print(text)
    _record(state, "拆分导出Excel", text, os.path.abspath(out_dir))


def _split_export_csv(state: AppState) -> None:
    df = _require_df(state)
    field_name = ask_column(df.columns, "请选择拆分字段")
    groups = ex.split_by_field(df, field_name)
    out_dir = ask("请输入输出目录", "output")
    delim_key = ask_choice("请选择CSV分隔符", [
        ("comma", "逗号 ,"), ("semicolon", "分号 ;"), ("tab", "制表符"),
    ], "comma")
    encoding = ask_choice("请选择文件编码", [
        ("utf-8-sig", "UTF-8（带BOM，Excel兼容）"), ("utf-8", "UTF-8"), ("gbk", "GBK"),
    ], "utf-8-sig")
    formatter = _maybe_formatter(state)
    paths = ex.export_split_csv(groups, out_dir, ex.CSV_DELIMITERS[delim_key], encoding, formatter)
    text = f"按字段 {field_name} 拆分导出 {len(paths)} 个CSV文件：\n" + "\n".join(paths)
    print(text)
    _record(state, "拆分导出CSV", text, os.path.abspath(out_dir))


def _export_current(state: AppState) -> None:
    df = _require_df(state)
    path = ask("请输入输出文件路径（.xlsx 或 .csv）", os.path.join("output", "result.xlsx"))
    delimiter = ","
    encoding = "utf-8-sig"
    if path.lower().endswith(".csv"):
        delim_key = ask_choice("请选择CSV分隔符", [
            ("comma", "逗号 ,"), ("semicolon", "分号 ;"), ("tab", "制表符"),
        ], "comma")
        delimiter = ex.CSV_DELIMITERS[delim_key]
        encoding = ask_choice("请选择文件编码", [
            ("utf-8-sig", "UTF-8（带BOM，Excel兼容）"), ("utf-8", "UTF-8"), ("gbk", "GBK"),
        ], "utf-8-sig")
    formatter = _maybe_formatter(state)
    saved = ex.export_dataframe(df, path, delimiter, encoding, formatter)
    text = f"已导出当前数据：{saved}"
    print(text)
    _record(state, "导出数据", text, saved)


def run_export_menu(state: AppState) -> str | None:
    return run_submenu("数据拆分与导出", [
        ("1", "拆分检查（查看分组与合法工作表名）", _split_check),
        ("2", "按字段拆分并导出为多个Excel文件", _split_export_excel),
        ("3", "按字段拆分并导出为多个CSV文件", _split_export_csv),
        ("4", "导出当前数据（Excel / CSV）", _export_current),
    ], state)


# ------------------------------------------------------------------ 6. history

def _history_list(state: AppState) -> None:
    print(state.history.summary_text())


def _history_detail(state: AppState) -> None:
    if len(state.history) == 0:
        raise ValueError("暂无历史记录。")
    index = ask_int("请输入要查看的历史记录编号", 1, 1, len(state.history))
    record = state.history.get(index)
    print(f"类型：{record.operation_type}")
    print(f"时间：{record.timestamp:%Y-%m-%d %H:%M:%S}")
    if record.saved_file_path:
        print(f"已保存到：{record.saved_file_path}")
    print("内容：")
    print(record.content)


def _history_save_result(state: AppState) -> None:
    if len(state.history) == 0:
        raise ValueError("暂无历史记录。")
    index = ask_int("请输入要保存结果的历史记录编号", 1, 1, len(state.history))
    path = ask("请输入保存路径", os.path.join("output", f"history_{index}.txt"))
    saved = state.history.save_record_content(index, path)
    print(f"已保存到：{saved}")


def _history_save_all(state: AppState) -> None:
    if len(state.history) == 0:
        raise ValueError("暂无历史记录。")
    path = ask("请输入历史记录保存路径（JSON）", os.path.join("output", "history.json"))
    saved = state.history.save_to_file(path)
    print(f"历史记录已保存到：{saved}")


def _history_load(state: AppState) -> None:
    path = ask("请输入历史记录文件路径（JSON）")
    mode = ask_choice("请选择加载方式", [
        ("replace", "替换当前历史记录"), ("append", "追加到当前历史记录"),
    ], "append")
    count = state.history.load_from_file(data_io.normalize_path(path), append=(mode == "append"))
    print(f"已加载 {count} 条历史记录。")


def run_history_menu(state: AppState) -> str | None:
    return run_submenu("历史记录", [
        ("1", "查看历史记录列表", _history_list),
        ("2", "查看某条历史记录详情", _history_detail),
        ("3", "保存某条历史结果到文本文件", _history_save_result),
        ("4", "保存全部历史记录（JSON）", _history_save_all),
        ("5", "加载历史记录（JSON）", _history_load),
    ], state)


MAIN_RUNNERS: dict[str, Callable[[AppState], str | None]] = {
    "1": run_import_menu,
    "2": run_format_menu,
    "3": run_clean_menu,
    "4": run_stats_menu,
    "5": run_export_menu,
    "6": run_history_menu,
}
