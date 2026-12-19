"""交互式菜单层：将命令行输入与各功能模块连接起来。"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Callable

import pandas as pd

from . import analysis, config, data_import, data_processor, splitter
from .io_utils import (
    NavigationSignal,
    ask_choice,
    ask_column,
    ask_columns,
    ask_float,
    ask_int,
    ask_nonempty,
    ask_path,
    ask_text,
    ask_yes_no,
    format_obj,
    print_dataframe,
    print_error,
    print_info,
    print_success,
)
from .state import AppState

MenuItem = tuple[str, str, Callable[[AppState], None]]

QUOTE_CHOICES = {"1": "none", "2": "all", "3": "non_numeric", "4": "single"}
DATE_FORMATS = {
    "1": "%Y-%m-%d",
    "2": "%Y-%m-%dT%H:%M:%S",
    "3": "%Y/%m/%d",
    "4": "%Y年%m月%d日",
}
STRING_CHOICES = [
    ("1", "转为大写", "upper"),
    ("2", "转为小写", "lower"),
    ("3", "每个单词首字母大写", "title"),
    ("4", "去除首尾空格", "trim"),
    ("5", "去除全部空格", "remove_spaces"),
    ("6", "过滤特殊字符", "filter_special"),
]


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------

def _run_submenu(state: AppState, title: str, items: list[MenuItem]) -> None:
    options = [(key, label) for key, label, _ in items] + [("0", "返回主菜单")]
    handlers = {key: fn for key, _, fn in items}
    while True:
        choice = ask_choice(title, options)
        if choice == "0":
            return
        try:
            handlers[choice](state)
        except NavigationSignal:
            raise
        except Exception as exc:  # noqa: BLE001 - 单个操作失败不退出子菜单
            print_error(f"操作失败：{exc}")


def _require_data(state: AppState) -> pd.DataFrame:
    df = state.current
    if df is None:
        raise ValueError("当前没有可用数据，请先在“数据导入与元数据解析”中导入数据。")
    return df


def _commit(state: AppState, operation: str, summary: str, new_df: pd.DataFrame) -> None:
    """展示处理结果，确认后更新当前数据，并记录历史。"""
    print_info(f"处理结果：{summary}")
    print_dataframe(new_df, max_rows=config.DEFAULT_PREVIEW_ROWS)
    if ask_yes_no("是否将该结果设为当前工作数据？", default=True):
        state.set_current(new_df)
        print_success("已更新当前工作数据。")
    state.record(operation, summary, result=new_df)


def _ask_delimiter(allow_auto: bool) -> str | None:
    options = [("1", "逗号 ,"), ("2", "分号 ;"), ("3", "空格"), ("4", "Tab 制表符")]
    if allow_auto:
        options.append(("5", "自动识别"))
    options.append(("6", "自定义分隔符"))
    choice = ask_choice("请选择分隔符", options)
    mapping = {"1": ",", "2": ";", "3": " ", "4": "\t"}
    if choice in mapping:
        return mapping[choice]
    if choice == "5":
        return None
    return ask_nonempty("请输入自定义分隔符: ")


def _delimiter_label(delim: str | None) -> str:
    if delim is None:
        return "自动识别"
    return config.DELIMITER_LABELS.get(delim, f"自定义 {delim!r}")


# ---------------------------------------------------------------------------
# 1. 数据导入与元数据解析
# ---------------------------------------------------------------------------

def _ask_sheet_selection(sheets: list[str]) -> list[str]:
    while True:
        raw = ask_nonempty("请输入工作表编号或名称（多个用逗号分隔，all 表示全部）: ")
        try:
            return data_import.parse_sheet_selection(raw, sheets)
        except ValueError as exc:
            print_error(str(exc))


def _import_file(state: AppState) -> None:
    path = ask_path("请输入 Excel 文件路径（.xlsx/.xls）: ")
    sheets = data_import.list_sheet_names(path)
    print_info(f"检测到 {len(sheets)} 个工作表：")
    for idx, name in enumerate(sheets, 1):
        print_info(f"  {idx}. {name}")
    selected = _ask_sheet_selection(sheets)
    datasets = data_import.read_sheets(path, selected)
    state.add_datasets(datasets, path)
    for name in selected:
        df = datasets[name]
        print_info(f"工作表“{name}”：{len(df)} 行 × {df.shape[1]} 列")
    print_info(f"当前工作表：{state.active_name}")
    metadata = data_import.build_metadata(state.current)
    print_dataframe(metadata, max_rows=200)
    state.record("数据导入", f"文件：{path}；工作表：{', '.join(selected)}", result=metadata)


def _show_metadata(state: AppState) -> None:
    df = _require_data(state)
    print_info(f"当前工作表：{state.active_name}（{len(df)} 行 × {df.shape[1]} 列）")
    print_dataframe(data_import.build_metadata(df), max_rows=500)


def _preview(state: AppState) -> None:
    df = _require_data(state)
    rows = ask_int(f"请输入预览行数（默认 {config.DEFAULT_PREVIEW_ROWS}，最大 {config.MAX_PREVIEW_ROWS}）: ",
                   default=config.DEFAULT_PREVIEW_ROWS, min_value=1, max_value=config.MAX_PREVIEW_ROWS)
    print_dataframe(df.head(rows), max_rows=rows)


def _switch_sheet(state: AppState) -> None:
    names = list(state.datasets.keys())
    if len(names) < 2:
        print_info("当前只有一个工作表，无需切换。")
        return
    options = [(str(i), name) for i, name in enumerate(names, 1)]
    choice = ask_choice("切换当前工作表", options)
    state.select_sheet(names[int(choice) - 1])
    print_success(f"当前工作表已切换为：{state.active_name}")


def run_import_menu(state: AppState) -> None:
    _run_submenu(state, "数据导入与元数据解析", [
        ("1", "导入 Excel 文件（选择工作表）", _import_file),
        ("2", "查看数据元数据（字段名、类型、缺失比例）", _show_metadata),
        ("3", "数据预览", _preview),
        ("4", "切换当前工作表", _switch_sheet),
    ])


# ---------------------------------------------------------------------------
# 2. 数据格式操作
# ---------------------------------------------------------------------------

def _row_to_column(state: AppState) -> None:
    df = _require_data(state)
    keys = ask_columns(list(df.columns), "请选择聚合关键字段（多个用逗号分隔）: ")
    candidates = [c for c in df.columns if c not in keys]
    if not candidates:
        raise ValueError("除聚合关键字段外没有可转换的字段。")
    value_col = ask_column(candidates, "请选择需要转换的值字段: ")
    mode_choice = ask_choice("转换方式", [
        ("1", "扩展为多列（值字段_1、值字段_2 ...）"),
        ("2", "合并为单列（使用连接符拼接）"),
    ])
    connector = ", "
    if mode_choice == "2":
        connector = ask_text("请输入连接符（直接回车默认为 “, ”）: ", default=", ")
    prefix = ask_text("请输入前缀文本（可留空）: ")
    suffix = ask_text("请输入后缀文本（可留空）: ")
    mode = "expand" if mode_choice == "1" else "join"
    result = data_processor.rows_to_columns(df, keys, value_col, mode, connector, prefix, suffix)
    summary = (f"行转列：聚合字段={keys}，值字段={value_col}，"
               f"模式={'扩展为多列' if mode == 'expand' else '合并为单列'}")
    _commit(state, "行转列", summary, result)


def _column_to_row(state: AppState) -> None:
    df = _require_data(state)
    column = ask_column(list(df.columns), "请选择需要转换的字段: ")
    detected = data_processor.detect_delimiter(df[column])
    if detected is None:
        print_info("自动识别结果：未识别到常见分隔符（逗号/分号/空格/Tab）。")
    else:
        print_info(f"自动识别结果：{_delimiter_label(detected)}")
    mode = ask_choice("转换模式", [
        ("1", "列转行：按分隔符把单元格拆分为多行"),
        ("2", "逐行文本化：将每行的多个字段合并为一条文本（可加引号标记）"),
    ])
    if mode == "1":
        delim = _ask_delimiter(allow_auto=True)
        result = data_processor.split_column_to_rows(df, column, delim)
        summary = f"列转行：字段={column}，分隔符={_delimiter_label(delim)}，" \
                  f"结果 {len(result)} 行"
        _commit(state, "列转行", summary, result)
        return
    columns = ask_columns(list(df.columns), "请选择参与逐行文本化的字段: ")
    delim = _ask_delimiter(allow_auto=False)
    prefix = ask_text("请输入前缀文本（可留空）: ")
    suffix = ask_text("请输入后缀文本（可留空）: ")
    quote_choice = ask_choice("文本标记方式", [
        ("1", "不加引号"),
        ("2", "全部字段加双引号"),
        ("3", "仅文本字段加双引号（数值不加）"),
        ("4", "全部字段加单引号"),
    ])
    result = data_processor.row_text_conversion(
        df, columns, delim, prefix, suffix, QUOTE_CHOICES[quote_choice])
    summary = f"逐行文本化：字段={columns}，分隔符={_delimiter_label(delim)}，" \
              f"引号模式={quote_choice}"
    _commit(state, "逐行文本化", summary, result)


def _add_rule(state: AppState, rule: dict) -> None:
    """预览格式化规则效果，确认后加入规则列表（导出时或手动应用时生效）。"""
    df = _require_data(state)
    desc = data_processor.describe_rule(rule)
    print_info(f"规则：{desc}")
    preview = data_processor.apply_format_rules(df.head(config.DEFAULT_PREVIEW_ROWS), [rule])
    print_dataframe(preview, max_rows=config.DEFAULT_PREVIEW_ROWS)
    if ask_yes_no("确认添加该格式化规则？", default=True):
        state.format_rules.append(rule)
        print_success(f"已添加规则（当前共 {len(state.format_rules)} 条）。")


def _enum_replace(state: AppState) -> None:
    df = _require_data(state)
    column = ask_column(list(df.columns), "请选择需要替换取值的字段: ")
    path = ask_path("请输入映射表文件路径（.csv/.xlsx/.json，表格首行为表头，前两列为原值与目标值）: ")
    mapping = data_processor.load_mapping(path)
    print_info(f"已读取 {len(mapping)} 条映射关系。")
    keep = ask_yes_no("未在映射表中的值是否保留原值？", default=True)
    rule = {"type": "enum", "column": column, "mapping": mapping, "keep_unmatched": keep}
    _add_rule(state, rule)


def _numeric_format(state: AppState) -> None:
    df = _require_data(state)
    cols = analysis.numeric_columns(df)
    if not cols:
        raise ValueError("没有可进行数值格式化的数值型字段。")
    column = ask_column(cols, "请选择需要格式化的数值字段: ")
    decimals = ask_int(f"请输入保留小数位数（0-{config.MAX_DECIMALS}，默认 {config.DEFAULT_DECIMALS}）: ",
                       default=config.DEFAULT_DECIMALS, min_value=0, max_value=config.MAX_DECIMALS)
    mode_choice = ask_choice("数值格式化方式", [
        ("1", "普通小数（四舍五入）"),
        ("2", "百分比（如 12.35%）"),
        ("3", "科学计数法（如 1.23E+04）"),
    ])
    mode = {"1": "decimal", "2": "percent", "3": "scientific"}[mode_choice]
    rule = {"type": "numeric", "column": column, "decimals": decimals, "mode": mode}
    _add_rule(state, rule)


def _date_format(state: AppState) -> None:
    df = _require_data(state)
    column = ask_column(list(df.columns), "请选择日期字段: ")
    choice = ask_choice("日期输出格式", [
        ("1", "ISO 8601 日期（YYYY-MM-DD）"),
        ("2", "ISO 8601 日期时间（YYYY-MM-DDTHH:MM:SS）"),
        ("3", "斜杠格式（YYYY/MM/DD）"),
        ("4", "中文格式（YYYY年MM月DD日）"),
        ("5", "自定义 strftime 格式"),
    ])
    if choice == "5":
        while True:
            fmt = ask_nonempty("请输入自定义格式（如 %d/%m/%Y）: ")
            try:
                datetime.now().strftime(fmt)
                break
            except ValueError:
                print_error("格式字符串无效，请重新输入。")
    else:
        fmt = DATE_FORMATS[choice]
    rule = {"type": "date", "column": column, "fmt": fmt}
    _add_rule(state, rule)


def _string_process(state: AppState) -> None:
    df = _require_data(state)
    column = ask_column(list(df.columns), "请选择字符串字段: ")
    choice = ask_choice("字符串处理方式", [(k, label) for k, label, _ in STRING_CHOICES])
    mode = next(m for k, _, m in STRING_CHOICES if k == choice)
    rule = {"type": "string", "column": column, "mode": mode}
    _add_rule(state, rule)


def _manage_rules(state: AppState) -> None:
    if not state.format_rules:
        print_info("当前没有已配置的格式化规则。")
        return
    print_info("已配置的格式化规则：")
    for idx, rule in enumerate(state.format_rules, 1):
        print_info(f"  {idx}. {data_processor.describe_rule(rule)}")
    choice = ask_choice("规则管理", [
        ("1", "将全部规则应用到当前数据并清空规则列表"),
        ("2", "清空规则列表（不修改当前数据）"),
    ])
    if choice == "2":
        state.format_rules = []
        print_success("已清空规则列表。")
        return
    df = _require_data(state)
    new_df = data_processor.apply_format_rules(df, state.format_rules)
    summary = "应用格式化规则：" + "；".join(data_processor.describe_rule(r) for r in state.format_rules)
    state.format_rules = []
    _commit(state, "应用格式化规则", summary, new_df)


def run_format_menu(state: AppState) -> None:
    _run_submenu(state, "数据格式操作", [
        ("1", "行转列（聚合转换）", _row_to_column),
        ("2", "列转行（分隔符拆分 / 逐行文本化）", _column_to_row),
        ("3", "枚举值替换（映射表）", _enum_replace),
        ("4", "数值格式化（小数位 / 百分比 / 科学计数法）", _numeric_format),
        ("5", "日期标准化（ISO 8601 / 自定义格式）", _date_format),
        ("6", "字符串处理（大小写 / 空格 / 特殊字符）", _string_process),
        ("7", "查看 / 管理已配置的格式化规则", _manage_rules),
    ])


# ---------------------------------------------------------------------------
# 3. 数据内容清洗
# ---------------------------------------------------------------------------

def _missing_stats(state: AppState) -> None:
    df = _require_data(state)
    stats = data_processor.missing_value_stats(df)
    print_info("【按字段统计】")
    print_dataframe(stats["by_field"], max_rows=500)
    rec = stats["by_record"]
    print_info("【按记录统计】")
    print_info(f"  总记录数：{rec['总记录数']}")
    print_info(f"  含缺失值记录数：{rec['含缺失值记录数']}（{rec['含缺失值记录比例']:.2%}）")
    print_info("  每条记录缺失字段数分布：")
    for missing_count, records in rec["每条记录缺失字段数分布"].items():
        print_info(f"    缺失 {missing_count} 个字段：{records} 条记录")
    state.record("缺失值统计", f"记录数={rec['总记录数']}，含缺失值记录={rec['含缺失值记录数']}",
                 result=stats["by_field"])


def _missing_delete(state: AppState) -> None:
    df = _require_data(state)
    choice = ask_choice("缺失值删除方式", [
        ("1", "删除含有任意缺失值的记录"),
        ("2", "删除所有字段均为缺失的记录"),
        ("3", "删除缺失比例超过阈值的字段"),
    ])
    if choice == "3":
        threshold = ask_float("请输入缺失比例阈值（0-1，如 0.5 表示 50%）: ",
                              min_value=0.0, max_value=1.0)
        new_df = data_processor.drop_missing_columns(df, threshold)
        summary = f"删除缺失比例超过 {threshold:.0%} 的字段，删除前 {df.shape[1]} 列，删除后 {new_df.shape[1]} 列"
    else:
        how = "any" if choice == "1" else "all"
        new_df = data_processor.drop_missing(df, how)
        summary = f"删除记录（{'含任意缺失' if how == 'any' else '全部缺失'}），" \
                  f"删除前 {len(df)} 行，删除后 {len(new_df)} 行"
    _commit(state, "缺失值删除", summary, new_df)


def _missing_fill(state: AppState) -> None:
    df = _require_data(state)
    column = ask_column(list(df.columns), "请选择需要填充缺失值的字段: ")
    missing = int(df[column].isna().sum())
    if missing == 0:
        print_info("该字段没有缺失值，无需填充。")
        return
    print_info(f"该字段共有 {missing} 个缺失值。")
    choice = ask_choice("填充方法", [
        ("1", "均值（仅数值型字段）"),
        ("2", "中位数（仅数值型字段，对异常值稳健）"),
        ("3", "众数（适用于分类型字段）"),
        ("4", "补 0"),
        ("5", "前向填充（沿用前一条有效值）"),
        ("6", "后向填充（沿用后一条有效值）"),
        ("7", "填充为“未知”"),
    ])
    names = {"1": "mean", "2": "median", "3": "mode", "4": "zero",
             "5": "ffill", "6": "bfill", "7": "unknown"}
    labels = {"1": "均值", "2": "中位数", "3": "众数", "4": "补0",
              "5": "前向填充", "6": "后向填充", "7": "未知"}
    new_df = data_processor.handle_missing_values_fill(df, column, names[choice])
    filled = missing - int(new_df[column].isna().sum())
    summary = f"字段={column}，方法={labels[choice]}，填充 {filled} 个缺失值"
    _commit(state, "缺失值填充", summary, new_df)


def _iqr_detect(state: AppState) -> None:
    df = _require_data(state)
    cols = analysis.numeric_columns(df)
    if not cols:
        raise ValueError("没有可进行 IQR 检测的数值型字段。")
    column = ask_column(cols, "请选择需要检测异常值的数值字段: ")
    lower, upper = analysis.iqr_bounds(df, column)
    outliers = analysis.detect_outliers_iqr(df, column)
    ratio = len(outliers) / len(df) if len(df) else 0.0
    print_info(f"IQR 正常范围：[{lower:.4f}, {upper:.4f}]")
    print_info(f"异常值数量：{len(outliers)} 条（占 {ratio:.2%}）")
    print_dataframe(outliers, max_rows=config.PRINT_MAX_ROWS)
    summary = f"IQR 异常值检测：字段={column}，范围=[{lower:.4f}, {upper:.4f}]，异常值 {len(outliers)} 条"
    state.record("IQR异常值检测", summary, result=outliers)


def _zscore(state: AppState) -> None:
    df = _require_data(state)
    cols = analysis.numeric_columns(df)
    if not cols:
        raise ValueError("没有可进行 Z-score 标准化的数值型字段。")
    column = ask_column(cols, "请选择需要标准化的数值字段: ")
    threshold = ask_float(f"请输入 Z-score 异常阈值（默认 {config.DEFAULT_ZSCORE_THRESHOLD}）: ",
                          default=config.DEFAULT_ZSCORE_THRESHOLD, min_value=0.1)
    new_df = analysis.zscore_normalize(df, column, threshold)
    flagged = int(new_df[f"{column}_zscore_outlier"].sum())
    summary = f"Z-score 标准化：字段={column}，阈值={threshold}，标记异常 {flagged} 条"
    _commit(state, "Z-score标准化", summary, new_df)


def _outlier_handle(state: AppState) -> None:
    df = _require_data(state)
    cols = analysis.numeric_columns(df)
    if not cols:
        raise ValueError("没有可进行异常值处理的数值型字段。")
    column = ask_column(cols, "请选择需要处理异常值的数值字段: ")
    rule_choice = ask_choice("异常值判定规则", [("1", "IQR 四分位距"), ("2", "Z-score")])
    rule = "iqr" if rule_choice == "1" else "zscore"
    default_threshold = 1.5 if rule == "iqr" else config.DEFAULT_ZSCORE_THRESHOLD
    threshold = ask_float(f"请输入判定阈值（IQR 倍数或 Z-score 阈值，默认 {default_threshold}）: ",
                          default=default_threshold, min_value=0.1)
    method_choice = ask_choice("异常值处理方式", [
        ("1", "标记（新增标记列，不改变原值）"),
        ("2", "替换为缺失值"),
        ("3", "截断到边界值（Winsorize）"),
        ("4", "替换为中位数"),
    ])
    method = {"1": "mark", "2": "nan", "3": "clip", "4": "median"}[method_choice]
    new_df = analysis.handle_outliers(df, column, rule, method, threshold)
    summary = (f"异常值处理：字段={column}，判定={'IQR' if rule == 'iqr' else 'Z-score'}"
               f"（阈值 {threshold}），方式={method}")
    _commit(state, "异常值处理", summary, new_df)


def run_cleaning_menu(state: AppState) -> None:
    _run_submenu(state, "数据内容清洗", [
        ("1", "缺失值统计（按字段 / 按记录）", _missing_stats),
        ("2", "缺失值删除", _missing_delete),
        ("3", "缺失值填充", _missing_fill),
        ("4", "IQR 异常值检测", _iqr_detect),
        ("5", "Z-score 标准化与异常标记", _zscore),
        ("6", "异常值处理（标记 / 置空 / 截断 / 中位数替换）", _outlier_handle),
    ])


# ---------------------------------------------------------------------------
# 4. 统计分析
# ---------------------------------------------------------------------------

def _descriptive(state: AppState) -> None:
    df = _require_data(state)
    column = ask_column(list(df.columns), "请选择需要统计的字段: ")
    col_type = analysis.infer_column_type(df[column])
    stats = analysis.get_descriptive_stats(df, column)
    print_info(f"字段“{column}”类型：{analysis.TYPE_LABELS[col_type]}")
    print_info(format_obj(stats))
    state.record("描述性统计", f"字段={column}（{analysis.TYPE_LABELS[col_type]}）", result=stats)


def _distribution(state: AppState) -> None:
    df = _require_data(state)
    cols = analysis.numeric_columns(df)
    if not cols:
        raise ValueError("没有可生成频数分布的数值型字段。")
    column = ask_column(cols, "请选择数值字段: ")
    bins = ask_int(f"请输入分组数（1-{config.MAX_BINS}，默认 {config.DEFAULT_BINS}）: ",
                   default=config.DEFAULT_BINS, min_value=1, max_value=config.MAX_BINS)
    method_choice = ask_choice("分箱方式", [("1", "等宽分箱"), ("2", "等频分箱")])
    method = "width" if method_choice == "1" else "frequency"
    table = analysis.frequency_distribution(df, column, bins, method)
    print_dataframe(table, max_rows=200)
    state.record("频数分布", f"字段={column}，分组数={bins}，方式={'等宽' if method == 'width' else '等频'}",
                 result=table)


def _correlation(state: AppState) -> None:
    df = _require_data(state)
    cols = analysis.numeric_columns(df)
    if len(cols) < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数。")
    selected = ask_columns(cols, "请选择参与相关分析的数值字段（至少两个，多个用逗号分隔）: ", min_count=2)
    method_choice = ask_choice("相关系数方法", [
        ("1", "Pearson（线性相关）"),
        ("2", "Spearman（秩相关）"),
    ])
    method = "pearson" if method_choice == "1" else "spearman"
    corr = analysis.correlation_matrix(df, selected, method)
    print_dataframe(corr.round(4).reset_index(names="字段"), max_rows=200)
    state.record("相关系数", f"方法={method}，字段={selected}", result=corr.round(4))


def run_stats_menu(state: AppState) -> None:
    _run_submenu(state, "统计分析", [
        ("1", "描述性统计（数值型 / 分类型）", _descriptive),
        ("2", "数值字段频数分布（等宽 / 等频分箱）", _distribution),
        ("3", "字段间相关系数（Pearson / Spearman）", _correlation),
    ])


# ---------------------------------------------------------------------------
# 5. 数据拆分与导出
# ---------------------------------------------------------------------------

def _prepare_groups(state: AppState) -> tuple[str, dict[str, pd.DataFrame]]:
    df = _require_data(state)
    column = ask_column(list(df.columns), "请选择拆分字段（按该字段的不同取值拆分）: ")
    groups = splitter.split_by_column(df, column)
    print_info(f"共拆分为 {len(groups)} 组：")
    for name, group in groups.items():
        print_info(f"  {name}：{len(group)} 条记录")
    if state.format_rules and ask_yes_no(
            f"是否应用已配置的 {len(state.format_rules)} 条格式化规则后再导出？", default=True):
        groups = {k: data_processor.apply_format_rules(g, state.format_rules) for k, g in groups.items()}
    return column, groups


def _export_separate_excel(state: AppState) -> None:
    column, groups = _prepare_groups(state)
    directory = ask_text(f"请输入导出目录（默认 {config.EXPORT_DIR}）: ", default=str(config.EXPORT_DIR))
    paths = splitter.export_excel_separate_files(groups, directory)
    print_success(f"已导出 {len(paths)} 个 Excel 文件到 {directory}")
    result = pd.DataFrame({"文件路径": [str(p) for p in paths]})
    state.record("拆分导出（独立Excel文件）", f"拆分字段={column}，文件数={len(paths)}", result=result)


def _export_multi_sheet(state: AppState) -> None:
    column, groups = _prepare_groups(state)
    path = ask_text(f"请输入导出文件路径（默认 {config.EXPORT_DIR / 'split_result.xlsx'}）: ",
                    default=str(config.EXPORT_DIR / "split_result.xlsx"))
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    target = splitter.export_excel_multi_sheets(groups, path)
    print_success(f"已导出到 {target}（共 {len(groups)} 个工作表）")
    state.record("拆分导出（多工作表Excel）", f"拆分字段={column}，工作表数={len(groups)}",
                 result=pd.DataFrame({"文件路径": [str(target)]}))


def _export_csv(state: AppState) -> None:
    column, groups = _prepare_groups(state)
    sep_choice = ask_choice("CSV 分隔符", [("1", "逗号 ,"), ("2", "分号 ;"), ("3", "Tab 制表符")])
    sep = {"1": ",", "2": ";", "3": "\t"}[sep_choice]
    enc_choice = ask_choice("CSV 编码", [
        ("1", "UTF-8 with BOM（utf-8-sig，Excel 兼容）"),
        ("2", "UTF-8"),
        ("3", "GBK（中文 Windows 兼容）"),
    ])
    encoding = {"1": "utf-8-sig", "2": "utf-8", "3": "gbk"}[enc_choice]
    directory = ask_text(f"请输入导出目录（默认 {config.EXPORT_DIR / 'csv'}）: ",
                         default=str(config.EXPORT_DIR / "csv"))
    paths = splitter.export_csv_files(groups, directory, sep, encoding)
    print_success(f"已批量导出 {len(paths)} 个 CSV 文件到 {directory}")
    state.record("拆分导出（CSV）", f"拆分字段={column}，文件数={len(paths)}",
                 result=pd.DataFrame({"文件路径": [str(p) for p in paths]}))


def run_export_menu(state: AppState) -> None:
    _run_submenu(state, "数据拆分与导出", [
        ("1", "按字段拆分：每组一个独立 Excel 文件（文件名与工作表名为合法分组值）", _export_separate_excel),
        ("2", "按字段拆分：所有分组写入同一 Excel 文件的多个工作表", _export_multi_sheet),
        ("3", "按字段拆分：批量导出 CSV", _export_csv),
    ])


# ---------------------------------------------------------------------------
# 6. 历史记录
# ---------------------------------------------------------------------------

def _history_list(state: AppState) -> None:
    if not state.history:
        print_info("暂无历史记录。")
        return
    rows = [{"编号": e.entry_id, "时间": e.timestamp, "操作": e.operation, "摘要": e.summary}
            for e in state.history]
    print_dataframe(pd.DataFrame(rows), max_rows=500)


def _history_detail(state: AppState) -> None:
    if not state.history:
        print_info("暂无历史记录。")
        return
    entry_id = ask_int("请输入记录编号: ", min_value=1)
    entry = state.get_entry(entry_id)
    print_info(f"编号 {entry.entry_id} | {entry.timestamp} | {entry.operation}")
    print_info(f"摘要：{entry.summary}")
    result = entry.result
    if isinstance(result, pd.DataFrame):
        print_dataframe(result, max_rows=200)
    elif result is None:
        print_info("（该记录没有保存结果数据）")
    else:
        print_info(format_obj(result))


def _history_save(state: AppState) -> None:
    default = str(config.HISTORY_FILE)
    path = ask_text(f"请输入保存路径（默认 {default}）: ", default=default)
    target = state.save_history(path)
    print_success(f"已保存 {len(state.history)} 条历史记录到 {target}")


def _history_load(state: AppState) -> None:
    path = ask_path("请输入历史记录文件路径: ")
    replace = ask_yes_no("是否替换当前历史记录（否则追加到末尾）？", default=False)
    count = state.load_history(path, replace=replace)
    print_success(f"已加载 {count} 条历史记录，当前共 {len(state.history)} 条。")


def _history_export(state: AppState) -> None:
    if not state.history:
        print_info("暂无历史记录。")
        return
    entry_id = ask_int("请输入需要导出的记录编号: ", min_value=1)
    entry = state.get_entry(entry_id)
    if not isinstance(entry.result, pd.DataFrame):
        raise ValueError("该记录不是表格结果，无法导出为 Excel。")
    default = str(config.EXPORT_DIR / f"history_{entry.entry_id}.xlsx")
    path = ask_text(f"请输入导出文件路径（默认 {default}）: ", default=default)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    entry.result.to_excel(target, index=False)
    print_success(f"已导出到 {target}")


def run_history_menu(state: AppState) -> None:
    _run_submenu(state, "历史记录", [
        ("1", "查看历史记录列表", _history_list),
        ("2", "查看某条历史记录详情", _history_detail),
        ("3", "保存历史记录到文件", _history_save),
        ("4", "从文件加载历史记录", _history_load),
        ("5", "将历史表格结果导出为 Excel", _history_export),
    ])
