"""Interactive command-line menus of the data preprocessing and analysis tool."""

from __future__ import annotations

import functools
import json
import os
import pprint
import re
from typing import Callable, List, Optional, Tuple

import pandas as pd

import analysis
import data_io
import data_processor
import splitter
from state import AppState
from utils import (
    Navigate,
    ask,
    ask_column,
    ask_columns,
    ask_float,
    ask_int,
    ask_option,
    ask_text,
    ask_yes_no,
    print_error,
    print_info,
    print_options,
    print_table,
    print_title,
)

Handler = Callable[[AppState], None]


# ----------------------------------------------------------- submenu framework

def run_submenu(title: str, items: List[Tuple[str, Handler]], state: AppState) -> None:
    """Show a submenu until the user returns (0) or navigates away (b/m/q/@N)."""
    while True:
        print_title(title)
        for index, (label, _) in enumerate(items, start=1):
            print(f"  {index}. {label}")
        print("  0. 返回主菜单")
        print("  提示：b/m 返回主菜单，q 退出程序，@编号 直接切换到其他模块（@1 至 @6）")
        choice = ask_int("请选择操作编号: ", minimum=0, maximum=len(items))
        if choice == 0:
            return
        _, handler = items[choice - 1]
        try:
            handler(state)
        except Navigate as nav:
            if nav.action == "back":
                continue
            raise
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            print_error(f"操作失败：{exc}")


MODULE_TITLES = {
    1: "数据导入",
    2: "数据格式操作",
    3: "数据内容清洗",
    4: "统计分析",
    5: "数据拆分与导出",
    6: "历史记录",
}


def _show_main_menu(state: AppState) -> None:
    print_title("命令行数据预处理与分析工具 - 主菜单")
    for number, title in MODULE_TITLES.items():
        print(f"  {number}. {title}")
    print("  0. 退出程序")
    if state.current_sheet is not None:
        print_info(f"当前工作表：{state.current_sheet}（来源：{os.path.basename(state.source_path or '')}）")
    print("  提示：可在任意菜单输入 @编号 直接切换模块（如 @4）；输入 q 退出程序")


# --------------------------------------------------------- module 1: import

def menu_import(state: AppState) -> None:
    run_submenu("数据导入", [
        ("导入 Excel 文件（单个 / 多个 / 全部工作表）", import_workbook),
        ("查看字段元数据", show_metadata),
        ("数据预览", preview_data),
        ("切换当前工作表", switch_sheet),
    ], state)


def _ask_workbook() -> Tuple[str, List[str]]:
    while True:
        raw = ask("请输入 Excel 文件路径（.xlsx / .xls）: ")
        try:
            path = data_io.validate_excel_path(raw)
            return path, data_io.list_sheet_names(path)
        except (ValueError, FileNotFoundError, ImportError) as exc:
            print_error(str(exc))


def _ask_multi_sheets(names: List[str]) -> List[str]:
    while True:
        raw = ask("请输入工作表编号（多个用逗号分隔，如 1,3）: ")
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        try:
            indices = [int(t) for t in tokens]
        except ValueError:
            print_error("工作表编号无效，请输入数字编号。")
            continue
        if not indices or any(i < 1 or i > len(names) for i in indices):
            print_error(f"工作表编号无效，请输入 1 至 {len(names)} 之间的编号。")
            continue
        return [names[i - 1] for i in dict.fromkeys(indices)]


def import_workbook(state: AppState) -> None:
    path, sheet_names = _ask_workbook()
    print_info(f"文件包含 {len(sheet_names)} 个工作表：")
    print_options(sheet_names)
    mode = ask_option("请选择导入方式：", ["选择单个工作表", "选择多个工作表", "批量导入全部工作表"])
    if mode == 0:
        index = ask_option("请选择工作表：", sheet_names)
        selected = [sheet_names[index]]
    elif mode == 1:
        selected = _ask_multi_sheets(sheet_names)
    else:
        selected = list(sheet_names)
    workbook = data_io.read_sheets(path, selected)
    state.load_sheets(path, workbook)
    print_info(f"成功导入 {len(workbook)} 个工作表，当前工作表：{state.current_sheet}")
    show_metadata(state)


def show_metadata(state: AppState) -> None:
    df = state.require_data()
    print_info(f"工作表：{state.current_sheet}  行数：{len(df)}  列数：{df.shape[1]}")
    print_table(data_io.get_metadata(df))


def preview_data(state: AppState) -> None:
    df = state.require_data()
    n = ask_int("请输入预览行数（默认 10）: ", default=10, minimum=1, maximum=1000)
    print_info(f"显示前 {min(n, len(df))} 行，共 {len(df)} 行。")
    print(data_io.preview(df, n).to_string())


def switch_sheet(state: AppState) -> None:
    names = state.sheet_names()
    if not names:
        raise ValueError("请先导入数据。")
    if len(names) == 1:
        print_info("当前只有一个工作表。")
        return
    index = ask_option("请选择要切换到的工作表：", names)
    state.set_current_sheet(names[index])
    print_info(f"已切换到工作表：{state.current_sheet}")


# -------------------------------------------------------- module 2: formats

def menu_format(state: AppState) -> None:
    run_submenu("数据格式操作", [
        ("行转列（按键聚合，合并值字段）", row_to_column_op),
        ("列转行（按分隔符逐项拆分）", column_to_row_op),
        ("枚举值替换（映射表）", mapping_op),
        ("数值格式化（小数位 / 百分比 / 科学计数法）", numeric_format_op),
        ("日期标准化（ISO 8601 / 自定义格式）", date_format_op),
        ("字符串处理（大小写 / 空格 / 特殊字符）", string_op),
    ], state)


def _apply_format(state: AppState, operation: str, func: Callable[[pd.DataFrame], pd.DataFrame]) -> None:
    df = state.require_data()
    result = func(df)
    state.commit(operation, result)
    print_info(f"{operation} 完成：{len(result)} 行，{result.shape[1]} 列，已更新当前数据并记入历史记录。")
    print(result.head(5).to_string())
    if ask_yes_no("是否将该操作保存为导出时的格式化规则？(y/n): ", default=False):
        state.add_format_rule(operation, func)
        print_info("已保存为导出格式化规则，导出时可选择应用。")


def _ask_connector() -> str:
    raw = ask_text("请输入中间连接符（直接回车默认为“, ”，输入“无”表示不加连接符）: ", allow_empty=True)
    if raw == "":
        return ", "
    if raw == "无":
        return ""
    return raw


def row_to_column_op(state: AppState) -> None:
    df = state.require_data()
    columns = [str(c) for c in df.columns]
    keys = ask_columns(columns, "请选择聚合键字段（多个字段用逗号分隔）: ")
    candidates = [c for c in columns if c not in keys]
    if not candidates:
        raise ValueError("没有可用于合并的值字段，请至少保留一个非聚合键字段。")
    value = ask_column(candidates, "请选择需要合并的值字段: ")
    connector = _ask_connector()
    prefix = ask_text("请输入前缀文本（可直接回车留空）: ", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可直接回车留空）: ", allow_empty=True)
    func = functools.partial(data_processor.row_to_column, key_columns=keys, value_column=value,
                             connector=connector, prefix=prefix, suffix=suffix)
    _apply_format(state, f"行转列: 键={','.join(keys)}, 值={value}", func)


def column_to_row_op(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(list(df.columns), "请选择需要拆分的字段: ")
    delim_index = ask_option("请选择分隔符：", ["自动识别", "逗号 ,", "分号 ;", "空格", "Tab 制表符"])
    delimiter = ["auto", ",", ";", " ", "\t"][delim_index]
    mark_index = ask_option("请选择文本标记方式：", ["单引号 '", "双引号 \"", "不加标记"])
    text_mark = ["single", "double", "none"][mark_index]
    prefix = ask_text("请输入前缀文本（可直接回车留空）: ", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可直接回车留空）: ", allow_empty=True)
    func = functools.partial(data_processor.column_to_row, column=column, delimiter=delimiter,
                             text_mark=text_mark, prefix=prefix, suffix=suffix)
    _apply_format(state, f"列转行: 字段={column}", func)


def _ask_mapping() -> dict:
    while True:
        raw = ask("请输入映射表文件路径（.xlsx/.xls/.csv，第一列为原值，第二列为替换值）: ")
        try:
            return data_processor.load_mapping_file(raw)
        except Exception as exc:
            print_error(f"映射表加载失败：{exc}")


def mapping_op(state: AppState) -> None:
    df = state.require_data()
    mapping = _ask_mapping()
    print_info(f"已加载 {len(mapping)} 条映射规则。")
    column = ask_column(list(df.columns), "请选择需要替换枚举值的字段: ")
    func = functools.partial(data_processor.apply_value_mapping, column=column, mapping=mapping)
    _apply_format(state, f"枚举值替换: {column}", func)


def _ask_numeric_column(df: pd.DataFrame, prompt: str = "请选择数值型字段: ") -> str:
    columns = data_io.columns_by_type(df, data_io.NUMERIC_TYPE)
    if not columns:
        raise ValueError("当前工作表没有可用的数值型字段。")
    return ask_column(columns, prompt)


def numeric_format_op(state: AppState) -> None:
    df = state.require_data()
    column = _ask_numeric_column(df)
    index = ask_option("请选择格式化方式：", ["保留指定小数位数", "百分比显示", "科学计数法"])
    mode = ["decimal", "percent", "scientific"][index]
    decimals = ask_int("请输入小数位数（0-10，默认 2）: ", default=2, minimum=0, maximum=10)
    func = functools.partial(data_processor.format_numeric, column=column, mode=mode, decimals=decimals)
    _apply_format(state, f"数值格式化: {column} ({mode}, {decimals}位)", func)


DATE_OPTIONS = [
    ("ISO 8601 日期（YYYY-MM-DD）", "%Y-%m-%d"),
    ("ISO 8601 日期时间（YYYY-MM-DDTHH:MM:SS）", "%Y-%m-%dT%H:%M:%S"),
    ("斜杠格式（YYYY/MM/DD）", "%Y/%m/%d"),
    ("中文格式（YYYY年MM月DD日）", "%Y年%m月%d日"),
    ("自定义格式（strftime 语法）", None),
]


def date_format_op(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(list(df.columns), "请选择日期字段: ")
    index = ask_option("请选择目标日期格式：", [label for label, _ in DATE_OPTIONS])
    fmt = DATE_OPTIONS[index][1]
    if fmt is None:
        fmt = ask_text("请输入自定义日期格式（如 %d/%m/%Y）: ")
    func = functools.partial(data_processor.standardize_dates, column=column, date_format=fmt)
    _apply_format(state, f"日期标准化: {column} ({fmt})", func)


def string_op(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(list(df.columns), "请选择字符串字段: ")
    index = ask_option("请选择字符串处理方式：", [
        "转大写", "转小写", "首字母大写（Title）", "去除首尾空格",
        "去除全部空格", "过滤特殊字符",
    ])
    mode = ["upper", "lower", "title", "strip", "remove_spaces", "filter_special"][index]
    func = functools.partial(data_processor.string_process, column=column, mode=mode)
    _apply_format(state, f"字符串处理: {column} ({mode})", func)


# -------------------------------------------------------- module 3: cleaning

def menu_cleaning(state: AppState) -> None:
    run_submenu("数据内容清洗", [
        ("缺失值统计（字段 / 记录维度）", missing_stats_op),
        ("缺失值处理（删除 / 填充）", missing_fill_op),
        ("异常值检测（IQR / Z-score）", outlier_detect_op),
        ("异常值处理（标记 / 替换）", outlier_handle_op),
    ], state)


def missing_stats_op(state: AppState) -> None:
    df = state.require_data()
    field_df, record_df, affected = data_processor.missing_summary(df)
    print_title("字段维度缺失统计")
    print_table(field_df)
    print_title("记录维度缺失统计")
    print_table(record_df)
    print_info(f"共 {len(df)} 条记录，含缺失值的记录 {affected} 条。")
    state.record("缺失值统计", field_df)


def missing_fill_op(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(list(df.columns), "请选择需要处理缺失值的字段: ")
    index = ask_option("请选择处理方式：", [
        "均值填充（数值型）",
        "中位数填充（数值型）",
        "众数填充",
        "自定义值填充",
        "删除该字段为空的记录",
        "删除任意字段为空的记录",
    ])
    if index == 5:
        result = data_processor.drop_rows_with_missing(df)
    else:
        if index == 3:
            value = ask_text("请输入自定义填充值: ")
            method = f"custom:{value}"
        elif index == 4:
            method = "drop"
        else:
            method = ["mean", "median", "mode"][index]
        result = data_processor.handle_missing_values_fill(df, column, method)
    before = int(df[column].isna().sum())
    after = int(result[column].isna().sum()) if column in result.columns else 0
    state.commit(f"缺失值处理: {column} ({index})", result)
    print_info(f"处理完成：记录数 {len(df)} → {len(result)}；字段“{column}”缺失数 {before} → {after}。")


def _ask_outlier_method() -> Tuple[str, float]:
    index = ask_option("请选择异常值检测方法：", ["IQR 四分位距法", "Z-score 标准分数法"])
    if index == 0:
        return "iqr", 3.0
    threshold = ask_float("请输入 Z-score 阈值（默认 3.0）: ", default=3.0, minimum=0.0001)
    return "zscore", threshold


def outlier_detect_op(state: AppState) -> None:
    df = state.require_data()
    column = _ask_numeric_column(df)
    method, threshold = _ask_outlier_method()
    if method == "iqr":
        q1, q3, lower, upper = analysis.iqr_bounds(analysis.to_numeric_series(df, column))
        print_info(f"Q1={q1:.4f}  Q3={q3:.4f}  下界={lower:.4f}  上界={upper:.4f}")
        outliers = analysis.detect_outliers_iqr(df, column)
    else:
        outliers = analysis.detect_outliers_zscore(df, column, threshold)
    print_info(f"检测到异常值 {len(outliers)} 条，占比 {len(outliers) / len(df) * 100:.2f}%。")
    if len(outliers):
        print_table(outliers, max_rows=50)
    state.record(f"异常值检测: {column} ({method})", outliers)


def outlier_handle_op(state: AppState) -> None:
    df = state.require_data()
    column = _ask_numeric_column(df)
    method, threshold = _ask_outlier_method()
    action = ask_option("请选择异常值处理方式：", ["标记异常值（新增标记列）", "替换异常值"])
    if action == 0:
        result = data_processor.mark_outliers(df, column, method=method, threshold=threshold)
        operation = f"异常值标记: {column} ({method})"
    else:
        strategy_index = ask_option("请选择替换策略：", ["用中位数替换", "用均值替换", "截断至边界值"])
        strategy = ["median", "mean", "bound"][strategy_index]
        result = data_processor.replace_outliers(df, column, method=method,
                                                 threshold=threshold, strategy=strategy)
        operation = f"异常值替换: {column} ({method}, {strategy})"
    state.commit(operation, result)
    print_info(f"{operation} 完成，已更新当前数据并记入历史记录。")


# ------------------------------------------------------- module 4: analysis

def menu_analysis(state: AppState) -> None:
    run_submenu("统计分析", [
        ("描述性统计", descriptive_op),
        ("数据分布分析（频数分布表 / 分箱）", distribution_op),
        ("相关系数分析（Pearson / Spearman）", correlation_op),
    ], state)


def descriptive_op(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(list(df.columns), "请选择需要统计的字段: ")
    stats = analysis.get_descriptive_stats(df, column)
    print_title(f"描述性统计：{column}")
    if "quartiles" in stats:
        rows = [
            {"指标": "均值", "数值": round(stats["mean"], 4)},
            {"指标": "中位数", "数值": round(stats["median"], 4)},
            {"指标": "标准差", "数值": round(stats["std"], 4)},
            {"指标": "极差", "数值": round(stats["range"], 4)},
            {"指标": "25% 分位数", "数值": round(stats["quartiles"]["25%"], 4)},
            {"指标": "75% 分位数", "数值": round(stats["quartiles"]["75%"], 4)},
        ]
        print_table(pd.DataFrame(rows))
    else:
        counts = stats["counts"]
        frequencies = stats["frequencies"]
        table = pd.DataFrame({
            "取值": [str(k) for k in counts.keys()],
            "频数": list(counts.values()),
            "频率": [round(frequencies[k], 4) for k in counts.keys()],
        })
        print_table(table)
        print_info(f"众数：{stats['mode']}    唯一值数量：{stats['unique_count']}")
    state.record(f"描述性统计: {column}", stats)


def distribution_op(state: AppState) -> None:
    df = state.require_data()
    column = _ask_numeric_column(df)
    index = ask_option("请选择分箱方式：", ["等宽分箱", "等频分箱"])
    bins = ask_int("请输入分箱数量（2-100，默认 10）: ", default=10, minimum=2, maximum=100)
    method = ["width", "frequency"][index]
    table = analysis.frequency_distribution(df, column, bins=bins, method=method)
    print_title(f"频数分布表：{column}（{'等宽' if method == 'width' else '等频'}，{bins} 箱）")
    print_table(table)
    state.record(f"频数分布: {column} ({method}, {bins})", table)


def correlation_op(state: AppState) -> None:
    df = state.require_data()
    numeric_columns = data_io.columns_by_type(df, data_io.NUMERIC_TYPE)
    if len(numeric_columns) < 2:
        raise ValueError("相关系数分析至少需要两个数值型字段。")
    columns = ask_columns(numeric_columns, "请选择需要计算相关系数的字段（至少两个，逗号分隔）: ")
    if len(columns) < 2:
        raise ValueError("至少需要选择两个数值字段。")
    index = ask_option("请选择相关系数方法：", ["Pearson", "Spearman"])
    method = ["pearson", "spearman"][index]
    matrix = analysis.correlation_matrix(df, columns, method=method)
    print_title(f"相关系数矩阵（{method}）")
    print(matrix.to_string())
    state.record(f"相关系数分析 ({method}): {', '.join(columns)}", matrix)


# ------------------------------------------------------ module 5: export

def menu_export(state: AppState) -> None:
    run_submenu("数据拆分与导出", [
        ("按字段拆分并导出为一个 Excel 工作簿（每个取值一个工作表）", export_workbook_op),
        ("按字段拆分并导出为多个独立 Excel 文件", export_files_op),
        ("按字段拆分并批量导出为 CSV 文件", export_csv_op),
        ("导出当前数据", export_current_op),
    ], state)


def _base_name(state: AppState) -> str:
    if state.source_path:
        return os.path.splitext(os.path.basename(state.source_path))[0]
    return "data"


def _ask_output_dir(state: AppState) -> str:
    raw = ask(f"请输入输出目录（直接回车默认 {state.output_dir}）: ")
    return raw or state.output_dir


def _ask_filename(default: str, ext: str) -> str:
    while True:
        raw = ask(f"请输入输出文件名（直接回车默认 {default}）: ") or default
        if re.search(r'[\\/:*?"<>|]', raw):
            print_error('文件名不能包含 \\ / : * ? " < > | 等字符。')
            continue
        if not raw.lower().endswith(ext):
            raw += ext
        return raw


def _ask_formatter(state: AppState):
    if not state.format_rules:
        return None
    if ask_yes_no(f"是否应用已配置的格式化规则（共 {len(state.format_rules)} 条）？(y/n): ", default=True):
        return state.build_formatter()
    return None


def _ask_split(df: pd.DataFrame) -> Tuple[str, dict]:
    column = ask_column(list(df.columns), "请选择用于拆分的字段: ")
    parts = splitter.split_by_column(df, column)
    print_info(f"按“{column}”拆分后共 {len(parts)} 份：")
    for key, part in list(parts.items())[:50]:
        print(f"  - {key}: {len(part)} 行")
    if len(parts) > 50:
        print("  ...")
    return column, parts


def _ask_csv_options() -> Tuple[str, str]:
    sep_index = ask_option("请选择 CSV 分隔符：", ["逗号 ,", "分号 ;", "制表符 Tab", "竖线 |"])
    sep = [",", ";", "\t", "|"][sep_index]
    enc_index = ask_option("请选择文件编码：", [
        "utf-8-sig（推荐，Excel 可直接打开）", "utf-8", "gbk", "自定义编码",
    ])
    if enc_index == 3:
        encoding = ask_text("请输入编码名称（如 utf-16）: ")
    else:
        encoding = ["utf-8-sig", "utf-8", "gbk"][enc_index]
    while True:
        try:
            data_io.validate_encoding(encoding)
            return sep, encoding
        except ValueError as exc:
            print_error(str(exc))
            encoding = ask_text("请重新输入编码名称: ")


def export_workbook_op(state: AppState) -> None:
    df = state.require_data()
    column, parts = _ask_split(df)
    formatter = _ask_formatter(state)
    out_dir = _ask_output_dir(state)
    filename = _ask_filename(f"{_base_name(state)}_按{column}拆分.xlsx", ".xlsx")
    path = os.path.join(out_dir, filename)
    names = splitter.export_split_workbook(parts, path, formatter)
    print_info(f"已导出 {path}，包含 {len(names)} 个工作表。")
    state.record(f"按字段拆分导出工作簿: {column}",
                 f"文件：{path}；工作表：{', '.join(names)}")


def export_files_op(state: AppState) -> None:
    df = state.require_data()
    column, parts = _ask_split(df)
    formatter = _ask_formatter(state)
    out_dir = _ask_output_dir(state)
    folder = os.path.join(out_dir, f"{_base_name(state)}_按{column}拆分")
    paths = splitter.export_split_files(parts, folder, formatter)
    print_info(f"已导出 {len(paths)} 个独立 Excel 文件至：{folder}")
    state.record(f"按字段拆分导出独立文件: {column}", f"目录：{folder}；文件数：{len(paths)}")


def export_csv_op(state: AppState) -> None:
    df = state.require_data()
    column, parts = _ask_split(df)
    sep, encoding = _ask_csv_options()
    formatter = _ask_formatter(state)
    out_dir = _ask_output_dir(state)
    folder = os.path.join(out_dir, f"{_base_name(state)}_按{column}拆分_csv")
    paths = splitter.export_split_csv(parts, folder, sep=sep, encoding=encoding, formatter=formatter)
    print_info(f"已批量导出 {len(paths)} 个 CSV 文件至：{folder}")
    state.record(f"批量导出CSV: {column}", f"目录：{folder}；文件数：{len(paths)}")


def export_current_op(state: AppState) -> None:
    df = state.require_data()
    index = ask_option("请选择导出格式：", ["Excel (.xlsx)", "CSV (.csv)"])
    formatter = _ask_formatter(state)
    if formatter is not None:
        df = formatter(df)
    out_dir = _ask_output_dir(state)
    if index == 0:
        filename = _ask_filename(f"{_base_name(state)}_导出.xlsx", ".xlsx")
        path = os.path.join(out_dir, filename)
        sheet = splitter.legal_sheet_name(state.current_sheet or "Sheet1", set())
        data_io.export_excel({sheet: df}, path)
    else:
        sep_index = ask_option("请选择 CSV 分隔符：", ["逗号 ,", "分号 ;", "制表符 Tab", "竖线 |"])
        sep = [",", ";", "\t", "|"][sep_index]
        encoding = ask_text("请输入编码（直接回车默认 utf-8-sig）: ", allow_empty=True) or "utf-8-sig"
        data_io.validate_encoding(encoding)
        filename = _ask_filename(f"{_base_name(state)}_导出.csv", ".csv")
        path = os.path.join(out_dir, filename)
        data_io.export_csv(df, path, sep=sep, encoding=encoding)
    print_info(f"已导出：{path}")
    state.record("导出当前数据", f"文件：{path}")


# ----------------------------------------------------------- module 6: history

def menu_history(state: AppState) -> None:
    run_submenu("历史记录", [
        ("查看历史记录列表", list_history_op),
        ("查看某条历史结果", view_result_op),
        ("保存某条历史结果到文件", save_result_op),
        ("加载历史结果文件", load_result_op),
    ], state)


def _result_kind(result) -> str:
    if isinstance(result, pd.DataFrame):
        return f"表格（{len(result)} 行 × {result.shape[1]} 列）"
    if isinstance(result, dict):
        return "字典"
    return "文本"


def list_history_op(state: AppState) -> None:
    entries = state.history.entries()
    if not entries:
        print_info("暂无历史记录。")
        return
    table = pd.DataFrame([{
        "编号": e.entry_id,
        "时间": e.created_at,
        "操作": e.operation,
        "结果类型": _result_kind(e.result),
    } for e in entries])
    print_table(table)


def _ask_entry_id(state: AppState) -> int:
    entries = state.history.entries()
    if not entries:
        raise ValueError("暂无历史记录。")
    return ask_int(f"请输入历史记录编号（1-{len(entries)}）: ", minimum=1, maximum=len(entries))


def view_result_op(state: AppState) -> None:
    entry = state.history.get(_ask_entry_id(state))
    print_title(f"历史结果 #{entry.entry_id}：{entry.operation}")
    result = entry.result
    if isinstance(result, pd.DataFrame):
        print_table(result, max_rows=200)
    elif isinstance(result, dict):
        print(pprint.pformat(result, width=80, sort_dicts=False))
    else:
        print(str(result))


def save_result_op(state: AppState) -> None:
    entry_id = _ask_entry_id(state)
    out_dir = _ask_output_dir(state)
    path = state.history.save(entry_id, out_dir)
    print_info(f"历史结果已保存至：{path}")


def load_result_op(state: AppState) -> None:
    while True:
        raw = ask("请输入要加载的结果文件路径（.csv / .json / .txt）: ")
        try:
            entry = state.history.load(raw.strip().strip('"').strip("'"))
            break
        except (ValueError, FileNotFoundError, OSError) as exc:
            print_error(str(exc))
    print_info(f"已加载为历史记录 #{entry.entry_id}，可在「查看历史结果」中查看。")


# ------------------------------------------------------------------ main loop

MODULE_HANDLERS = {
    1: menu_import,
    2: menu_format,
    3: menu_cleaning,
    4: menu_analysis,
    5: menu_export,
    6: menu_history,
}


def main() -> None:
    state = AppState()
    pending: Optional[int] = None
    print_title("欢迎使用命令行数据预处理与分析工具")
    try:
        while True:
            try:
                if pending is None:
                    _show_main_menu(state)
                    choice = ask_int("请选择功能编号: ", minimum=0, maximum=len(MODULE_HANDLERS))
                    if choice == 0:
                        break
                    pending = choice
                MODULE_HANDLERS[pending](state)
                pending = None
            except Navigate as nav:
                if nav.action == "quit":
                    break
                pending = nav.target if nav.action == "jump" else None
    except KeyboardInterrupt:
        print()
    print("程序已退出，再见。")
