"""命令行数据预处理与分析工具入口。运行方式：在项目根目录执行 python -m src.main"""
from __future__ import annotations

import json
import os
from typing import Callable, List, Optional, Sequence, Tuple

import pandas as pd
from pandas.api import types as ptypes

from src import analysis, data_loader, data_processor, exporter
from src.state import SessionState
from src.utils import (
    Navigate,
    ask_choice,
    ask_column,
    ask_columns,
    ask_delimiter,
    ask_float,
    ask_int,
    ask_multi_choice,
    ask_text,
    ask_yes_no,
    print_dataframe,
    print_error,
    print_info,
    print_title,
)

MAIN_MENU_ITEMS = ["数据导入", "数据格式操作", "数据内容清洗", "统计分析", "数据拆分与导出", "操作历史"]
NUMBER_MODE_LABELS = [
    ("decimal", "小数位数保留"),
    ("percent", "百分比格式（如 12.35%）"),
    ("scientific", "科学计数法（如 1.24e+03）"),
]
DATE_FORMAT_LABELS = [("date", "YYYY-MM-DD"), ("datetime", "YYYY-MM-DDTHH:MM:SS")]
STRING_MODE_LABELS = [
    ("upper", "转换为大写"),
    ("lower", "转换为小写"),
    ("title", "首字母大写"),
    ("strip", "去除首尾空格"),
    ("remove_spaces", "去除所有空格"),
    ("remove_special", "过滤特殊字符"),
]
FILL_LABELS = [("mean", "均值"), ("median", "中位数"), ("mode", "众数"), ("custom", "自定义数值")]
TREAT_ACTION_LABELS = [
    ("mark", "标记异常值（新增标记列）"),
    ("clip", "截断为边界值"),
    ("median", "替换为中位数"),
    ("nan", "替换为空值"),
]
QUOTE_LABELS = [("single", "单引号 '"), ("double", '双引号 "'), ("none", "不加标记")]


# ---------------------------------------------------------------- 通用工具

def _error_message(exc: Exception) -> str:
    if isinstance(exc, KeyError) and exc.args:
        return str(exc.args[0])
    return str(exc) or exc.__class__.__name__


def _report_error(exc: Exception) -> None:
    print_error(_error_message(exc))


def _run_menu(title: str, items: Sequence[Tuple[str, Callable[[], None]]],
              back_label: str = "返回主菜单") -> None:
    """通用子菜单循环：执行操作后保持在当前子菜单，直到用户选择返回。"""
    labels = [label for label, _ in items] + [back_label]
    while True:
        print_title(title)
        index = ask_choice(labels)
        if index == len(items):
            return
        try:
            items[index][1]()
        except Navigate:
            raise
        except Exception as exc:
            _report_error(exc)


def _ensure_data(state: SessionState) -> None:
    if not state.has_data():
        raise RuntimeError("尚未导入数据，请先执行“数据导入”。")


def _is_numeric_column(series: pd.Series) -> bool:
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def _numeric_columns(df: pd.DataFrame) -> List[str]:
    return [c for c in df.columns if _is_numeric_column(df[c])]


def _text_columns(df: pd.DataFrame) -> List[str]:
    return [c for c in df.columns
            if not _is_numeric_column(df[c]) and not ptypes.is_datetime64_any_dtype(df[c])]


def _ratio(part: int, total: int) -> str:
    return f"{part / total:.2%}" if total else "0.00%"


def _finish(state: SessionState, result: pd.DataFrame, operation: str, summary: str) -> None:
    """统一的结果处理：预览、可选替换当前数据集、记录历史。"""
    print_title("处理结果预览")
    print_dataframe(result, state.preview_rows)
    if ask_yes_no("是否用处理结果替换当前数据集？", default=True):
        state.set_active_df(result)
        print_info("当前数据集已更新。")
    state.history.add(operation, summary, result)
    print_info("结果已记录到操作历史。")


# ---------------------------------------------------------------- 数据导入

def menu_import(state: SessionState) -> None:
    _run_menu("数据导入", [
        ("导入 Excel 文件（单表 / 多表 / 全部工作表）", lambda: action_import(state)),
        ("查看数据元数据", lambda: action_metadata(state)),
        ("数据预览", lambda: action_preview(state)),
        ("切换当前工作表", lambda: action_switch(state)),
    ])


def action_import(state: SessionState) -> None:
    raw = ask_text("请输入 Excel 文件路径（.xlsx/.xls）: ")
    path = raw.strip().strip('"').strip("'")
    data_loader.validate_excel_path(path)
    names = data_loader.list_sheet_names(path)
    print_title("工作表列表")
    print_info(f"共识别到 {len(names)} 个工作表。")
    for idx, name in enumerate(names, start=1):
        print(f"  {idx}. {name}")
    mode = ask_choice(["导入单个工作表", "批量导入指定的多个工作表", "导入全部工作表"],
                      "请选择导入方式: ")
    if mode == 0:
        selected = [names[ask_choice(names, "请选择工作表编号: ")]]
    elif mode == 1:
        selected = [names[i] for i in ask_multi_choice(names, "请输入工作表编号（多个用逗号分隔）: ")]
    else:
        selected = list(names)
    frames = data_loader.load_sheets(path, selected)
    state.datasets = dict(frames)
    state.active_name = selected[0]
    state.source_path = path
    print_title("导入结果")
    for name in selected:
        df = frames[name]
        print_info(f"工作表 '{name}'：{df.shape[0]} 行，{df.shape[1]} 列")
    state.history.add("数据导入", f"文件 {os.path.basename(path)}，工作表：{', '.join(selected)}")


def action_metadata(state: SessionState) -> None:
    _ensure_data(state)
    df = state.active_df()
    print_title(f"元数据：{state.active_name}")
    print(data_loader.get_metadata(df).to_string(index=False))
    print_info(f"记录数：{len(df)}，字段数：{df.shape[1]}")


def action_preview(state: SessionState) -> None:
    _ensure_data(state)
    df = state.active_df()
    rows = ask_int(f"请输入预览行数（默认 {state.preview_rows}）: ",
                   default=state.preview_rows, min_value=1)
    print_title(f"数据预览：{state.active_name}（前 {rows} 行）")
    print_dataframe(data_loader.preview(df, rows), rows)


def action_switch(state: SessionState) -> None:
    _ensure_data(state)
    names = list(state.datasets.keys())
    if len(names) == 1:
        print_info("当前仅有一个工作表。")
        return
    idx = ask_choice(names, "请选择要作为当前数据集的工作表编号: ")
    state.active_name = names[idx]
    print_info(f"当前工作表已切换为 '{state.active_name}'。")


# ---------------------------------------------------------------- 数据格式操作

def menu_format(state: SessionState) -> None:
    _run_menu("数据格式操作", [
        ("枚举值替换", lambda: action_enum_replace(state)),
        ("数值格式化", lambda: action_number_format(state)),
        ("日期标准化（ISO 8601）", lambda: action_date_format(state)),
        ("字符串处理", lambda: action_string_process(state)),
        ("行转列（聚合）", lambda: action_row_to_column(state)),
        ("列转行（逐行模式）", lambda: action_column_to_row(state)),
    ])


def action_enum_replace(state: SessionState) -> None:
    _ensure_data(state)
    df = state.active_df()
    column = ask_column(list(df.columns), "请选择需要替换枚举值的字段编号或名称: ")
    print_info("映射格式：原值=新值，多组用逗号分隔，例如 男=M,女=F")
    mapping = data_processor.parse_mapping_text(ask_text("请输入映射关系: "))
    result = data_processor.replace_enum_values(df, column, mapping)
    _finish(state, result, "枚举值替换", f"字段 {column}：{mapping}")


def action_number_format(state: SessionState) -> None:
    _ensure_data(state)
    df = state.active_df()
    numeric = _numeric_columns(df)
    if not numeric:
        raise ValueError("当前数据集没有数值型字段。")
    columns = ask_columns(numeric, "请选择需要格式化的数值字段（多个用逗号分隔）: ")
    idx = ask_choice([label for _, label in NUMBER_MODE_LABELS], "请选择数值格式: ")
    mode = NUMBER_MODE_LABELS[idx][0]
    places = ask_int("请输入小数位数（默认 2）: ", default=2, min_value=0, max_value=15)
    result = data_processor.format_numeric(df, columns, mode, places)
    _finish(state, result, "数值格式化", f"字段 {columns}，模式 {mode}，小数位 {places}")


def action_date_format(state: SessionState) -> None:
    _ensure_data(state)
    df = state.active_df()
    columns = ask_columns(list(df.columns), "请选择需要标准化的日期字段（多个用逗号分隔）: ")
    idx = ask_choice([label for _, label in DATE_FORMAT_LABELS], "请选择目标日期格式: ")
    fmt = DATE_FORMAT_LABELS[idx][0]
    result = data_processor.standardize_dates(df, columns, fmt)
    _finish(state, result, "日期标准化", f"字段 {columns}，格式 {fmt}")


def action_string_process(state: SessionState) -> None:
    _ensure_data(state)
    df = state.active_df()
    text_cols = _text_columns(df)
    if not text_cols:
        raise ValueError("当前数据集没有文本字段。")
    columns = ask_columns(text_cols, "请选择需要处理的文本字段（多个用逗号分隔）: ")
    idx = ask_choice([label for _, label in STRING_MODE_LABELS], "请选择字符串处理方式: ")
    mode = STRING_MODE_LABELS[idx][0]
    result = data_processor.process_strings(df, columns, mode)
    _finish(state, result, "字符串处理", f"字段 {columns}，方式 {mode}")


def action_row_to_column(state: SessionState) -> None:
    _ensure_data(state)
    df = state.active_df()
    key = ask_column(list(df.columns), "请选择聚合关键字段（分组依据）编号或名称: ")
    value_columns = ask_columns([c for c in df.columns if c != key],
                                "请选择需要合并的值字段（多个用逗号分隔）: ")
    delimiter = ask_delimiter("请选择同一分组内取值之间的分隔符: ")
    connector = ask_text("请输入中间连接符（可留空）: ", allow_empty=True)
    prefix = ask_text("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可留空）: ", allow_empty=True)
    result = data_processor.row_to_column(df, key, value_columns, delimiter,
                                          connector, prefix, suffix)
    _finish(state, result, "行转列（聚合）", f"关键字段 {key}，值字段 {value_columns}")


def action_column_to_row(state: SessionState) -> None:
    _ensure_data(state)
    df = state.active_df()
    columns = ask_columns(list(df.columns), "请选择参与逐行合并的字段（多个用逗号分隔）: ")
    print_info("连接符用于字段名与值之间（例如 '=' 得到 name='Alice'）；留空则只输出值。")
    connector = ask_text("请输入字段名与值之间的连接符（可留空）: ", allow_empty=True)
    prefix = ask_text("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可留空）: ", allow_empty=True)
    idx = ask_choice([label for _, label in QUOTE_LABELS], "请选择文本标记方式: ")
    quote = QUOTE_LABELS[idx][0]
    result = data_processor.column_to_row(df, columns, connector, prefix, suffix, quote)
    _finish(state, result, "列转行（逐行模式）", f"字段 {columns}，文本标记 {quote}")


# ---------------------------------------------------------------- 数据内容清洗

def menu_clean(state: SessionState) -> None:
    _run_menu("数据内容清洗", [
        ("缺失值统计（按记录维度）", lambda: action_missing_stats(state)),
        ("删除缺失记录", lambda: action_delete_missing(state)),
        ("缺失值填充（仅数值字段）", lambda: action_fill_missing(state)),
        ("IQR 异常值检测", lambda: action_iqr_detect(state)),
        ("Z-score 标准化与异常检测", lambda: action_zscore(state)),
        ("异常值处理（标记 / 替换）", lambda: action_outlier_handle(state)),
    ])


def action_missing_stats(state: SessionState) -> None:
    _ensure_data(state)
    stats = data_processor.missing_record_stats(state.active_df())
    print_title("缺失值统计（按记录维度）")
    print(f"记录总数：{stats['total_records']}")
    print(f"含缺失值的记录数：{stats['missing_records']}")
    print(f"完整记录数：{stats['complete_records']}")
    print(f"缺失记录占比：{stats['missing_ratio']:.2%}")


def action_delete_missing(state: SessionState) -> None:
    _ensure_data(state)
    df = state.active_df()
    idx = ask_choice(["依据所有字段判断", "依据指定字段判断"])
    columns = None if idx == 0 else ask_columns(list(df.columns), "请选择用于判断缺失的字段: ")
    result = data_processor.delete_missing_rows(df, columns)
    print_info(f"删除前 {len(df)} 条记录，删除后 {len(result)} 条记录。")
    _finish(state, result, "删除缺失记录", f"删除 {len(df) - len(result)} 条记录")


def action_fill_missing(state: SessionState) -> None:
    _ensure_data(state)
    df = state.active_df()
    numeric = _numeric_columns(df)
    if not numeric:
        raise ValueError("当前数据集没有数值型字段，无法进行缺失值填充。")
    column = ask_column(numeric, "请选择需要填充的数值字段编号或名称: ")
    idx = ask_choice([label for _, label in FILL_LABELS], "请选择填充方式: ")
    key = FILL_LABELS[idx][0]
    if key == "custom":
        value = ask_float("请输入自定义填充值: ")
        method = f"custom:{value}"
    else:
        method = key
    result = data_processor.handle_missing_values_fill(df, column, method)
    _finish(state, result, "缺失值填充", f"字段 {column}，方式 {method}")


def action_iqr_detect(state: SessionState) -> None:
    _ensure_data(state)
    df = state.active_df()
    numeric = _numeric_columns(df)
    if not numeric:
        raise ValueError("当前数据集没有数值型字段。")
    column = ask_column(numeric, "请选择需要检测异常值的数值字段编号或名称: ")
    outliers = analysis.detect_outliers_iqr(df, column)
    print_title(f"IQR 异常值检测：{column}")
    print_info(f"异常值数量：{len(outliers)}，占比：{_ratio(len(outliers), len(df))}")
    print_dataframe(outliers, state.preview_rows)
    state.history.add("IQR异常值检测", f"字段 {column}，异常值 {len(outliers)} 条", outliers)


def action_zscore(state: SessionState) -> None:
    _ensure_data(state)
    df = state.active_df()
    numeric = _numeric_columns(df)
    if not numeric:
        raise ValueError("当前数据集没有数值型字段。")
    column = ask_column(numeric, "请选择需要进行 Z-score 处理的数值字段编号或名称: ")
    threshold = ask_float("请输入 Z-score 阈值（大于 0，默认 3.0）: ",
                          default=3.0, min_value=0.0001)
    outliers = analysis.detect_outliers_zscore(df, column, threshold)
    print_title(f"Z-score 异常检测：{column}（阈值 {threshold}）")
    print_info(f"异常值数量：{len(outliers)}，占比：{_ratio(len(outliers), len(df))}")
    print_dataframe(outliers, state.preview_rows)
    result = analysis.add_zscore_column(df, column)
    print_info(f"已生成标准化列 '{column}_zscore'。")
    _finish(state, result, "Z-score标准化",
            f"字段 {column}，阈值 {threshold}，异常值 {len(outliers)} 条")


def action_outlier_handle(state: SessionState) -> None:
    _ensure_data(state)
    df = state.active_df()
    numeric = _numeric_columns(df)
    if not numeric:
        raise ValueError("当前数据集没有数值型字段。")
    column = ask_column(numeric, "请选择需要处理异常值的数值字段编号或名称: ")
    idx = ask_choice(["IQR 算法（1.5 倍四分位距）", "Z-score 阈值"], "请选择异常值检测方法: ")
    method = analysis.OUTLIER_METHODS[idx]
    threshold = 3.0
    if method == "zscore":
        threshold = ask_float("请输入 Z-score 阈值（默认 3.0）: ", default=3.0, min_value=0.0001)
    a_idx = ask_choice([label for _, label in TREAT_ACTION_LABELS], "请选择异常值处理方式: ")
    action = TREAT_ACTION_LABELS[a_idx][0]
    result = analysis.treat_outliers(df, column, method, action, threshold)
    _finish(state, result, "异常值处理", f"字段 {column}，检测 {method}，处理 {action}")


# ---------------------------------------------------------------- 统计分析

def menu_analysis(state: SessionState) -> None:
    _run_menu("统计分析", [
        ("描述性统计", lambda: action_descriptive(state)),
        ("数值字段频数分布", lambda: action_frequency(state)),
        ("字段相关系数", lambda: action_correlation(state)),
    ])


def _stats_to_table(stats: dict) -> pd.DataFrame:
    if "counts" in stats:
        rows = []
        for value, count in stats["counts"].items():
            rate = stats["frequencies"].get(value, 0.0)
            rows.append({"项目": f"取值 {value}", "值": f"频数 {count}，频率 {rate:.2%}"})
        rows.append({"项目": "众数", "值": stats["mode"]})
        rows.append({"项目": "唯一值数量", "值": stats["unique_count"]})
    else:
        quartiles = stats["quartiles"]
        rows = [
            {"项目": "均值", "值": stats["mean"]},
            {"项目": "中位数", "值": stats["median"]},
            {"项目": "标准差", "值": stats["std"]},
            {"项目": "极差", "值": stats["range"]},
            {"项目": "25%分位数", "值": quartiles["25%"]},
            {"项目": "75%分位数", "值": quartiles["75%"]},
        ]
    return pd.DataFrame(rows)


def action_descriptive(state: SessionState) -> None:
    _ensure_data(state)
    df = state.active_df()
    column = ask_column(list(df.columns), "请选择需要统计的字段编号或名称: ")
    stats = analysis.get_descriptive_stats(df, column)
    table = _stats_to_table(stats)
    print_title(f"描述性统计：{column}")
    print(table.to_string(index=False))
    state.history.add("描述性统计", f"字段 {column}", table)


def action_frequency(state: SessionState) -> None:
    _ensure_data(state)
    df = state.active_df()
    numeric = _numeric_columns(df)
    if not numeric:
        raise ValueError("当前数据集没有数值型字段。")
    column = ask_column(numeric, "请选择需要生成频数分布的数值字段编号或名称: ")
    bins = ask_int("请输入分箱数量（默认 10，至少 2）: ", default=10, min_value=2)
    idx = ask_choice(["等宽分箱", "等频分箱"], "请选择分箱方式: ")
    method = analysis.BIN_METHODS[idx]
    table = analysis.frequency_distribution(df, column, bins, method)
    print_title(f"频数分布：{column}（{method}，{bins} 组）")
    print(table.to_string(index=False))
    state.history.add("频数分布", f"字段 {column}，{method}，{bins} 组", table)


def action_correlation(state: SessionState) -> None:
    _ensure_data(state)
    df = state.active_df()
    numeric = _numeric_columns(df)
    if len(numeric) < 2:
        raise ValueError("当前数据集的数值字段少于两个，无法计算相关系数。")
    columns = ask_columns(numeric, "请选择至少两个数值字段（多个用逗号分隔）: ")
    idx = ask_choice(["Pearson 相关系数", "Spearman 秩相关系数"], "请选择相关系数方法: ")
    method = analysis.CORRELATION_METHODS[idx]
    matrix = analysis.correlation_matrix(df, columns, method)
    print_title(f"相关系数矩阵（{method}）")
    print(matrix.round(4).to_string())
    table = matrix.round(4).reset_index().rename(columns={"index": "字段"})
    state.history.add("相关系数", f"字段 {columns}，{method}", table)


# ---------------------------------------------------------------- 数据拆分与导出

def menu_export(state: SessionState) -> None:
    _run_menu("数据拆分与导出", [
        ("按字段拆分并导出 Excel", lambda: action_split_export(state)),
        ("批量导出 CSV", lambda: action_csv_export(state)),
        ("配置导出时的格式化规则", lambda: action_config_rules(state)),
    ])


def _ask_output_dir(state: SessionState) -> str:
    text = ask_text(f"请输入输出目录（默认 {state.output_dir}）: ", allow_empty=True)
    return text or state.output_dir


def _default_base_name(state: SessionState) -> str:
    if state.source_path:
        return os.path.splitext(os.path.basename(state.source_path))[0]
    return "data"


def _rules_for_export(state: SessionState) -> Optional[dict]:
    if state.format_rules and ask_yes_no("是否应用已配置的格式化规则？", default=True):
        return state.format_rules
    return None


def action_split_export(state: SessionState) -> None:
    _ensure_data(state)
    df = state.active_df()
    column = ask_column(list(df.columns), "请选择用于拆分的分类字段编号或名称: ")
    idx = ask_choice(["每个取值导出为独立 Excel 文件（工作表名为合法取值）",
                      "所有取值导出到同一工作簿的多个工作表"],
                     "请选择导出方式: ")
    mode = exporter.SPLIT_MODES[idx]
    rules = _rules_for_export(state)
    default_name = _default_base_name(state)
    base_name = ask_text(f"请输入导出文件名前缀（默认 {default_name}）: ",
                         allow_empty=True) or default_name
    out_dir = _ask_output_dir(state)
    results = exporter.export_split_workbooks(df, column, out_dir, base_name, mode, rules)
    print_title("导出结果")
    for item in results:
        note = "" if item["sheet"] == item["value"] else f"（工作表名已调整为 '{item['sheet']}'）"
        print(f"取值 '{item['value']}' -> {item['path']}，{item['rows']} 行{note}")
    state.history.add("拆分导出", f"字段 {column}，{len(results)} 组，方式 {mode}")
    print_info("导出完成。")


def action_csv_export(state: SessionState) -> None:
    _ensure_data(state)
    idx = ask_choice(["导出当前数据集", "批量导出全部工作表"], "请选择导出范围: ")
    if idx == 0:
        datasets = {state.active_name: state.active_df()}
    else:
        datasets = dict(state.datasets)
    delimiter = ask_delimiter("请选择 CSV 分隔符: ")
    encoding = ask_text("请输入文件编码（默认 utf-8-sig）: ", allow_empty=True) or "utf-8-sig"
    rules = _rules_for_export(state)
    out_dir = _ask_output_dir(state)
    paths = exporter.export_csv_batch(datasets, out_dir, delimiter, encoding, rules)
    print_title("导出结果")
    for path in paths:
        print(f"已导出：{path}")
    state.history.add("批量导出CSV", f"{len(paths)} 个文件，编码 {encoding}")


def _rule_enum(state: SessionState) -> None:
    df = state.active_df()
    column = ask_column(list(df.columns), "请选择需要配置枚举替换规则的字段: ")
    print_info("映射格式：原值=新值，多组用逗号分隔。")
    mapping = data_processor.parse_mapping_text(ask_text("请输入映射关系: "))
    rules = [item for item in state.format_rules.get("enum", []) if item["column"] != column]
    rules.append({"column": column, "mapping": mapping})
    state.format_rules["enum"] = rules
    print_info(f"已设置字段 '{column}' 的枚举替换规则。")


def _rule_number(state: SessionState) -> None:
    df = state.active_df()
    numeric = _numeric_columns(df)
    if not numeric:
        raise ValueError("当前数据集没有数值型字段。")
    columns = ask_columns(numeric, "请选择需要格式化的数值字段: ")
    idx = ask_choice([label for _, label in NUMBER_MODE_LABELS], "请选择数值格式: ")
    mode = NUMBER_MODE_LABELS[idx][0]
    places = ask_int("请输入小数位数（默认 2）: ", default=2, min_value=0, max_value=15)
    state.format_rules["number"] = {"columns": columns, "mode": mode, "decimal_places": places}
    print_info("已设置数值格式化规则。")


def _rule_date(state: SessionState) -> None:
    df = state.active_df()
    columns = ask_columns(list(df.columns), "请选择需要标准化的日期字段: ")
    idx = ask_choice([label for _, label in DATE_FORMAT_LABELS], "请选择目标日期格式: ")
    state.format_rules["date"] = {"columns": columns, "fmt": DATE_FORMAT_LABELS[idx][0]}
    print_info("已设置日期标准化规则。")


def _rule_string(state: SessionState) -> None:
    df = state.active_df()
    text_cols = _text_columns(df)
    if not text_cols:
        raise ValueError("当前数据集没有文本字段。")
    columns = ask_columns(text_cols, "请选择需要处理的文本字段: ")
    idx = ask_choice([label for _, label in STRING_MODE_LABELS], "请选择字符串处理方式: ")
    state.format_rules["string"] = {"columns": columns, "mode": STRING_MODE_LABELS[idx][0]}
    print_info("已设置字符串处理规则。")


def _show_rules(state: SessionState) -> None:
    if not state.format_rules:
        print_info("当前没有配置格式化规则。")
        return
    print(json.dumps(state.format_rules, ensure_ascii=False, indent=2))


def _clear_rules(state: SessionState) -> None:
    state.format_rules.clear()
    print_info("已清空所有格式化规则。")


def action_config_rules(state: SessionState) -> None:
    _ensure_data(state)
    _run_menu("格式化规则配置", [
        ("设置枚举值替换规则", lambda: _rule_enum(state)),
        ("设置数值格式化规则", lambda: _rule_number(state)),
        ("设置日期标准化规则", lambda: _rule_date(state)),
        ("设置字符串处理规则", lambda: _rule_string(state)),
        ("查看当前规则", lambda: _show_rules(state)),
        ("清空所有规则", lambda: _clear_rules(state)),
    ], back_label="返回上一级")


# ---------------------------------------------------------------- 操作历史

def menu_history(state: SessionState) -> None:
    _run_menu("操作历史", [
        ("查看历史记录列表", lambda: state.history.show()),
        ("查看某条记录的结果数据", lambda: action_show_record(state)),
        ("保存历史记录", lambda: action_save_history(state)),
        ("加载历史记录", lambda: action_load_history(state)),
    ])


def action_show_record(state: SessionState) -> None:
    record_id = ask_int("请输入历史记录编号: ", min_value=1)
    record = state.history.get(record_id)
    print_title(f"记录 {record.record_id}：{record.operation}（{record.timestamp}）")
    print_info(f"摘要：{record.summary}")
    if record.data is None:
        print_info("该记录没有结果数据。")
    else:
        print_dataframe(record.data, state.preview_rows)


def action_save_history(state: SessionState) -> None:
    default_dir = os.path.join(state.output_dir, "history")
    directory = ask_text(f"请输入保存目录（默认 {default_dir}）: ",
                         allow_empty=True) or default_dir
    path = state.history.save(directory)
    print_info(f"历史记录已保存至：{path}")


def action_load_history(state: SessionState) -> None:
    path = ask_text("请输入历史记录文件路径（history.json）: ").strip().strip('"')
    if not os.path.isfile(path):
        raise FileNotFoundError(f"历史记录文件不存在：{path}")
    count = state.history.load(path)
    print_info(f"已加载 {count} 条历史记录。")


# ---------------------------------------------------------------- 主程序

def run() -> None:
    state = SessionState()
    handlers = {
        1: menu_import,
        2: menu_format,
        3: menu_clean,
        4: menu_analysis,
        5: menu_export,
        6: menu_history,
    }
    pending: Optional[int] = None
    print_title("命令行数据预处理与分析工具")
    print_info("在任意输入处输入 /m 返回主菜单，输入 /1 ~ /6 可直接切换到对应功能。")
    while True:
        try:
            if pending is None:
                print_title("主菜单")
                for idx, label in enumerate(MAIN_MENU_ITEMS, start=1):
                    print(f"  {idx}. {label}")
                print("  0. 退出程序")
                choice = ask_int("请输入功能编号: ", min_value=0, max_value=len(MAIN_MENU_ITEMS))
            else:
                choice = pending
                pending = None
            if choice == 0:
                print_info("程序已退出。")
                return
            handlers[choice](state)
        except Navigate as nav:
            pending = nav.target if nav.target in handlers else None
        except Exception as exc:
            _report_error(exc)


def main() -> None:
    try:
        run()
    except KeyboardInterrupt:
        print("\n程序已中断退出。")


if __name__ == "__main__":
    main()
