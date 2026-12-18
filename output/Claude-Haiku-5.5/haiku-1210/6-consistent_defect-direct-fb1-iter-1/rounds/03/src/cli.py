"""命令行交互：主菜单、功能子菜单、参数校验与流程控制。"""
from __future__ import annotations

import os
from typing import Callable, List, Optional, Tuple

import pandas as pd
from pandas.api import types as ptypes

from .analysis import (correlation_matrix, detect_outliers_iqr, frequency_distribution,
                       get_descriptive_stats, is_numerical_column, iqr_bounds)
from .data_io import get_metadata, list_sheet_names, read_sheets, validate_excel_path
from .data_processor import (TransformConfig, apply_format_rules, apply_rule,
                             column_to_row, drop_missing_rows, handle_missing_values_fill,
                             handle_outliers, missing_statistics, row_to_column,
                             zscore_normalize)
from .exporter import export_batch_csv, export_excel, export_split_excel, split_by_column
from .state import AppState
from .utils import (UserCancel, ask, ask_choice, ask_column, ask_columns, ask_float,
                    ask_int, ask_nonempty, ask_yes_no, parse_kv_pairs, print_frame,
                    sanitize_file_name, sanitize_sheet_name)

MODULE_ITEMS: List[Tuple[str, str]] = [
    ("import", "数据导入"),
    ("format", "数据格式操作"),
    ("cleaning", "数据内容清洗"),
    ("stats", "统计分析"),
    ("export", "数据拆分与导出"),
    ("history", "操作历史"),
]

AGG_DELIMITER_OPTIONS = [("逗号 ,", ","), ("分号 ;", ";"), ("空格", " "),
                         ("竖线 |", "|"), ("制表符", "\t"), ("换行", "\n")]
QUOTE_OPTIONS = [("不加标记", "none"), ("单引号 '", "single"), ("双引号 \"", "double")]
NUMERIC_MODE_OPTIONS = [("保留小数位数", "decimal"), ("百分比", "percent"),
                        ("科学计数法", "scientific")]
DATE_FORMAT_OPTIONS = [("ISO 8601 日期 (YYYY-MM-DD)", "date"),
                       ("ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)", "datetime")]
STRING_MODE_OPTIONS = [("转为大写", "upper"), ("转为小写", "lower"),
                       ("首字母大写", "title"), ("去除所有空格", "remove_spaces"),
                       ("过滤特殊字符", "filter_special")]
FILL_OPTIONS = [("均值", "mean"), ("中位数", "median"), ("众数", "mode"),
                ("自定义值", "custom")]
OUTLIER_OPTIONS = [("标记异常值（新增标记字段）", "mark"),
                   ("用中位数替换异常值", "replace")]
CSV_DELIMITER_OPTIONS = [("逗号 ,", ","), ("分号 ;", ";"), ("制表符", "\t"), ("竖线 |", "|")]
BIN_METHOD_OPTIONS = [("等宽分箱", "width"), ("等频分箱", "frequency")]
CORR_METHOD_OPTIONS = [("Pearson", "pearson"), ("Spearman", "spearman")]

RULE_TYPE_LABELS = {"enum": "枚举值替换", "numeric": "数值格式化",
                    "date": "日期标准化", "string": "字符串处理"}
NUMERIC_LABELS = dict((v, k) for k, v in NUMERIC_MODE_OPTIONS)
DATE_LABELS = dict((v, k) for k, v in DATE_FORMAT_OPTIONS)
STRING_LABELS = dict((v, k) for k, v in STRING_MODE_OPTIONS)


# ----------------------------------------------------------------- 通用工具
def _choose(prompt: str, options: List[Tuple[str, object]]):
    """展示 (标签, 值) 选项列表，返回用户所选的值。"""
    index = ask_choice(prompt, [label for label, _ in options])
    return options[index][1]


def _numeric_columns(df: pd.DataFrame) -> list:
    return [c for c in df.columns
            if ptypes.is_numeric_dtype(df[c]) and not ptypes.is_bool_dtype(df[c])]


def _numerical_columns(df: pd.DataFrame) -> list:
    return [c for c in _numeric_columns(df) if is_numerical_column(df[c])]


def _fmt(value) -> str:
    if value is None:
        return "N/A"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def _finish_transform(state: AppState, operation: str, detail: str, result: pd.DataFrame,
                      replace_default: bool = False, allow_replace: bool = True) -> None:
    """展示处理结果，询问是否设为当前数据，并记录历史与结果文件。"""
    print("处理结果预览：")
    print_frame(result, state.preview_rows)
    replace = allow_replace and ask_yes_no("是否将处理结果设为当前工作表数据?",
                                           default=replace_default)
    if replace:
        state.set_current_df(result)
        print("已更新当前工作表数据。")
    saved = state.add_history(operation, detail, result)
    print(f"操作已记录，结果文件：{saved}")


def _ask_use_rules(state: AppState) -> bool:
    if not state.format_rules:
        return False
    return ask_yes_no("是否应用已配置的格式化规则?", default=True)


def _describe_rule(rule: dict) -> str:
    kind = RULE_TYPE_LABELS.get(rule["type"], rule["type"])
    if rule["type"] == "enum":
        extra = ", ".join(f"{k}->{v}" for k, v in rule["mapping"].items())
    elif rule["type"] == "numeric":
        extra = f"{NUMERIC_LABELS.get(rule['mode'], rule['mode'])}, 小数位={rule['decimals']}"
    elif rule["type"] == "date":
        extra = DATE_LABELS.get(rule["fmt"], rule["fmt"])
    else:
        extra = STRING_LABELS.get(rule["mode"], rule["mode"])
    return f"{kind} | 字段={rule['column']} | {extra}"


def _format_stats_lines(column, stats: dict) -> List[str]:
    lines = [f"字段: {column}"]
    if "mean" in stats:
        q = stats["quartiles"]
        lines.append("  类型: 数值型")
        lines.append(f"  均值={_fmt(stats['mean'])}  中位数={_fmt(stats['median'])}  "
                     f"标准差={_fmt(stats['std'])}  极差={_fmt(stats['range'])}")
        lines.append(f"  25%分位数={_fmt(q['25%'])}  75%分位数={_fmt(q['75%'])}")
    elif "counts" in stats:
        lines.append("  类型: 分类型")
        lines.append(f"  唯一值数={stats['unique_count']}  众数={_fmt(stats['mode'])}")
        for value, count in stats["counts"].items():
            rate = stats["frequencies"][value]
            lines.append(f"    {value}: 频数={count} 频率={rate:.2%}")
    elif "min" in stats:
        lines.append("  类型: 日期型")
        lines.append(f"  最早={_fmt(stats['min'])}  最晚={_fmt(stats['max'])}  "
                     f"唯一值数={stats['unique_count']}")
    else:
        lines.append("  类型: 文本型")
        lines.append(f"  唯一值数={stats['unique_count']}  众数={_fmt(stats['mode'])}")
    return lines


# ----------------------------------------------------------------- 菜单框架
def main_menu(state: AppState) -> str:
    while True:
        print("\n==============================")
        print("  数据预处理与分析工具 - 主菜单")
        print("==============================")
        print(f"当前工作簿: {state.workbook_path or '未导入'}")
        print(f"当前工作表: {state.active_sheet or '未选择'}")
        for idx, (_, label) in enumerate(MODULE_ITEMS, 1):
            print(f"{idx}. {label}")
        print("0. 退出程序")
        choice = ask("请输入功能编号: ")
        if choice == "0":
            return "exit"
        if choice.isdigit() and 1 <= int(choice) <= len(MODULE_ITEMS):
            return MODULE_ITEMS[int(choice) - 1][0]
        print("输入无效：请输入菜单中列出的编号。")


def switch_module() -> Optional[str]:
    """在任意子菜单中切换到其他功能模块。取消时返回 None。"""
    print("可切换的功能模块：")
    for idx, (_, label) in enumerate(MODULE_ITEMS, 1):
        print(f"{idx}. {label}")
    print("0. 取消")
    while True:
        choice = ask("请输入模块编号: ")
        if choice == "0":
            return None
        if choice.isdigit() and 1 <= int(choice) <= len(MODULE_ITEMS):
            return MODULE_ITEMS[int(choice) - 1][0]
        print("输入无效：请输入菜单中列出的编号。")


def run_submenu(state: AppState, title: str,
                actions: List[Tuple[str, Callable[[AppState], None]]]) -> str:
    """通用子菜单循环。返回 'main' 或目标模块键。"""
    while True:
        print(f"\n----- {title} -----")
        for idx, (label, _) in enumerate(actions, 1):
            print(f"{idx}. {label}")
        print("8. 切换到其他功能模块")
        print("0. 返回主菜单")
        choice = ask("请输入操作编号: ")
        if choice == "0":
            return "main"
        if choice == "8":
            target = switch_module()
            if target:
                return target
            continue
        if not choice.isdigit() or not 1 <= int(choice) <= len(actions):
            print("输入无效：请输入菜单中列出的编号。")
            continue
        _, func = actions[int(choice) - 1]
        try:
            func(state)
        except UserCancel:
            raise
        except Exception as exc:  # 所有业务错误均转换为中文提示，不中断程序
            print(f"操作失败：{exc}")


# ----------------------------------------------------------------- 数据导入
def action_import(state: AppState) -> None:
    raw = ask_nonempty("请输入 Excel 文件路径(.xlsx/.xls): ")
    path = validate_excel_path(raw)
    names = list_sheet_names(path)
    if not names:
        raise ValueError("该文件中没有工作表。")
    print("检测到以下工作表：")
    for idx, name in enumerate(names, 1):
        print(f"  {idx}. {name}")
    selected = _ask_sheet_selection(names)
    loaded = read_sheets(path, selected)
    state.workbook_path = path
    state.sheets = loaded
    state.active_sheet = selected[0]
    for name in selected:
        df = loaded[name]
        print(f"工作表 [{name}]: {len(df)} 行 × {df.shape[1]} 列")
    state.add_history("数据导入", f"文件={path} 工作表={', '.join(selected)}")
    print(f"导入完成，当前工作表：{state.active_sheet}")


def _ask_sheet_selection(names: List[str]) -> List[str]:
    while True:
        raw = ask("请输入要导入的工作表编号(多个用逗号分隔，输入 all 批量导入全部): ")
        if raw.lower() in ("all", "全部"):
            return list(names)
        parts = [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]
        if not parts:
            print("输入无效：请至少选择一个工作表。")
            continue
        selected: List[str] = []
        valid = True
        for part in parts:
            if part.isdigit() and 1 <= int(part) <= len(names):
                name = names[int(part) - 1]
            elif part in names:
                name = part
            else:
                print(f"输入无效：'{part}' 不是有效的工作表编号或名称。")
                valid = False
                break
            if name not in selected:
                selected.append(name)
        if valid and selected:
            return selected


def action_switch_sheet(state: AppState) -> None:
    if not state.sheets:
        raise RuntimeError("尚未导入数据。")
    names = list(state.sheets.keys())
    index = ask_choice("请选择要切换的工作表: ", names)
    state.active_sheet = names[index]
    print(f"当前工作表已切换为：{state.active_sheet}")


def action_metadata(state: AppState) -> None:
    df = state.current_df
    print(f"工作表 [{state.active_sheet}] 元数据：")
    print_frame(get_metadata(df))


def action_preview(state: AppState) -> None:
    df = state.current_df
    rows = ask_int(f"请输入预览行数(默认 {state.preview_rows}): ",
                   default=state.preview_rows, minimum=1, maximum=100000)
    state.preview_rows = rows
    print_frame(df, rows)


def import_menu(state: AppState) -> str:
    return run_submenu(state, "数据导入", [
        ("导入 Excel 文件（选择或批量导入工作表）", action_import),
        ("切换当前工作表", action_switch_sheet),
        ("查看数据元数据", action_metadata),
        ("数据预览", action_preview),
    ])


# ----------------------------------------------------------------- 数据格式操作
def _ask_transform_config(aggregate: bool) -> TransformConfig:
    if aggregate:
        delimiter = _choose("请选择值之间的分隔符: ", AGG_DELIMITER_OPTIONS)
        quote_mode = "none"
    else:
        delimiter = ","
        print("列转行（逐行模式）固定使用逗号作为分隔符。")
        quote_mode = _choose("请选择文本标记方式: ", QUOTE_OPTIONS)
    connector = ask("请输入中间连接符(可留空): ")
    prefix = ask("请输入前缀文本(可留空): ")
    suffix = ask("请输入后缀文本(可留空): ")
    return TransformConfig(delimiter=delimiter, connector=connector,
                           prefix=prefix, suffix=suffix, quote_mode=quote_mode)


def action_row_to_column(state: AppState) -> None:
    df = state.current_df
    key = ask_column(df, "请选择聚合键字段(相同键的值将合并为一行): ")
    value = ask_column(df, "请选择需要聚合的值字段: ",
                       candidates=[c for c in df.columns if c != key])
    config = _ask_transform_config(aggregate=True)
    result = row_to_column(df, key, value, config)
    detail = f"行转列 键={key} 值={value} 分隔符={config.delimiter!r}"
    _finish_transform(state, "行转列", detail, result, replace_default=False)


def action_column_to_row(state: AppState) -> None:
    df = state.current_df
    columns = ask_columns(df, "请选择需要按行合并的字段(可多选，逗号分隔): ")
    config = _ask_transform_config(aggregate=False)
    result = column_to_row(df, columns, config)
    detail = f"列转行 字段={columns} 标记={config.quote_mode}"
    _finish_transform(state, "列转行", detail, result, replace_default=False)


def _build_enum_rule(df: pd.DataFrame) -> dict:
    column = ask_column(df, "请选择需要替换枚举值的字段: ")
    print("请输入映射关系，格式为 键=值，多个映射用逗号或分号分隔，例如: 1=男,2=女")
    mapping = parse_kv_pairs(ask_nonempty("映射关系: "))
    return {"type": "enum", "column": column, "mapping": mapping}


def _build_numeric_rule(df: pd.DataFrame) -> dict:
    candidates = _numeric_columns(df)
    if not candidates:
        raise ValueError("当前数据没有数值型字段。")
    column = ask_column(df, "请选择数值字段: ", candidates=candidates)
    mode = _choose("请选择格式化方式: ", NUMERIC_MODE_OPTIONS)
    decimals = ask_int("请输入小数位数(0-15，默认 2): ", default=2, minimum=0, maximum=15)
    return {"type": "numeric", "column": column, "mode": mode, "decimals": decimals}


def _build_date_rule(df: pd.DataFrame) -> dict:
    column = ask_column(df, "请选择日期字段: ")
    fmt = _choose("请选择 ISO 8601 输出格式: ", DATE_FORMAT_OPTIONS)
    return {"type": "date", "column": column, "fmt": fmt}


def _build_string_rule(df: pd.DataFrame) -> dict:
    column = ask_column(df, "请选择需要处理的字段: ")
    mode = _choose("请选择字符串处理方式: ", STRING_MODE_OPTIONS)
    return {"type": "string", "column": column, "mode": mode}


def action_enum(state: AppState) -> None:
    df = state.current_df
    rule = _build_enum_rule(df)
    result = apply_rule(df, rule)
    detail = f"枚举值替换 字段={rule['column']} 映射={rule['mapping']}"
    _finish_transform(state, "枚举值替换", detail, result, replace_default=True)


def action_numeric(state: AppState) -> None:
    df = state.current_df
    rule = _build_numeric_rule(df)
    result = apply_rule(df, rule)
    detail = f"数值格式化 字段={rule['column']} 方式={rule['mode']} 小数位={rule['decimals']}"
    _finish_transform(state, "数值格式化", detail, result, replace_default=True)


def action_date(state: AppState) -> None:
    df = state.current_df
    rule = _build_date_rule(df)
    result = apply_rule(df, rule)
    detail = f"日期标准化 字段={rule['column']} 格式={rule['fmt']}"
    _finish_transform(state, "日期标准化", detail, result, replace_default=True)


def action_string(state: AppState) -> None:
    df = state.current_df
    rule = _build_string_rule(df)
    result = apply_rule(df, rule)
    detail = f"字符串处理 字段={rule['column']} 方式={rule['mode']}"
    _finish_transform(state, "字符串处理", detail, result, replace_default=True)


def action_rules(state: AppState) -> None:
    """配置导出时应用的格式化规则。"""
    while True:
        print("\n当前格式化规则（导出时可选择应用）：")
        if not state.format_rules:
            print("  (暂无规则)")
        for idx, rule in enumerate(state.format_rules, 1):
            print(f"  {idx}. {_describe_rule(rule)}")
        print("1. 添加枚举值替换规则")
        print("2. 添加数值格式化规则")
        print("3. 添加日期标准化规则")
        print("4. 添加字符串处理规则")
        print("5. 清空所有规则")
        print("0. 返回")
        choice = ask("请输入操作编号: ")
        if choice == "0":
            return
        if choice == "5":
            state.format_rules.clear()
            print("已清空所有规则。")
            continue
        builders = {"1": _build_enum_rule, "2": _build_numeric_rule,
                    "3": _build_date_rule, "4": _build_string_rule}
        if choice not in builders:
            print("输入无效：请输入菜单中列出的编号。")
            continue
        rule = builders[choice](state.current_df)
        apply_rule(state.current_df, rule)  # 预先校验规则可执行
        state.format_rules.append(rule)
        print(f"已添加规则：{_describe_rule(rule)}")


def format_menu(state: AppState) -> str:
    return run_submenu(state, "数据格式操作", [
        ("行转列（按键聚合）", action_row_to_column),
        ("列转行（逐行模式）", action_column_to_row),
        ("枚举值替换", action_enum),
        ("数值格式化（小数位/百分比/科学计数法）", action_numeric),
        ("日期标准化（ISO 8601）", action_date),
        ("字符串处理（大小写/去空格/过滤特殊字符）", action_string),
        ("配置导出格式化规则", action_rules),
    ])


# ----------------------------------------------------------------- 数据内容清洗
def action_missing_stats(state: AppState) -> None:
    stats = missing_statistics(state.current_df)
    print(f"总记录数: {stats['total_records']}")
    print(f"含缺失值的记录数: {stats['missing_records']}")
    print(f"完整记录数: {stats['complete_records']}")
    print(f"含缺失值记录占比: {stats['missing_record_ratio']:.2%}")


def action_drop_missing(state: AppState) -> None:
    df = state.current_df
    scope = ask_choice("请选择删除范围: ", ["任一字段缺失即删除整条记录", "仅针对选定字段"])
    columns = None if scope == 0 else ask_columns(df, "请选择需要检查的字段: ")
    result = drop_missing_rows(df, columns)
    print(f"删除 {len(df) - len(result)} 条记录，剩余 {len(result)} 条。")
    scope_text = "全部字段" if columns is None else ",".join(map(str, columns))
    _finish_transform(state, "删除缺失值", f"范围={scope_text}", result, replace_default=True)


def action_fill_missing(state: AppState) -> None:
    df = state.current_df
    candidates = _numeric_columns(df)
    if not candidates:
        raise ValueError("没有可填充的数值型字段（缺失值填充仅适用于数值字段）。")
    column = ask_column(df, "请选择数值字段: ", candidates=candidates)
    method_key = _choose("请选择填充方式: ", FILL_OPTIONS)
    if method_key == "custom":
        value = ask_float("请输入自定义填充值: ")
        method = f"custom:{value}"
    else:
        method = method_key
    result = handle_missing_values_fill(df, column, method)
    _finish_transform(state, "缺失值填充", f"字段={column} 方法={method}",
                      result, replace_default=True)


def action_iqr(state: AppState) -> None:
    df = state.current_df
    candidates = _numeric_columns(df)
    if not candidates:
        raise ValueError("没有可检测的数值型字段。")
    column = ask_column(df, "请选择数值字段进行 IQR 异常检测: ", candidates=candidates)
    lower, upper = iqr_bounds(df[column])
    outliers = detect_outliers_iqr(df, column)
    print(f"IQR 正常范围: [{lower:.4f}, {upper:.4f}]")
    print(f"检测到异常记录 {len(outliers)} 条。")
    if len(outliers):
        print_frame(outliers, state.preview_rows)
        if ask_yes_no("是否将异常记录保存到历史结果?", default=False):
            saved = state.add_history("IQR异常检测", f"字段={column} 异常数={len(outliers)}",
                                      outliers)
            print(f"结果文件：{saved}")


def action_zscore(state: AppState) -> None:
    df = state.current_df
    candidates = _numeric_columns(df)
    if not candidates:
        raise ValueError("没有可标准化的数值型字段。")
    column = ask_column(df, "请选择数值字段: ", candidates=candidates)
    threshold = ask_float("请输入 Z-score 异常阈值(默认 3.0，必须大于 0): ",
                          default=3.0, minimum=0, exclusive_minimum=True)
    result = zscore_normalize(df, column, threshold)
    flagged = int(result[f"{column}_is_outlier"].sum())
    print(f"Z-score 阈值 {threshold}，超出阈值的记录 {flagged} 条。")
    _finish_transform(state, "Z-score标准化", f"字段={column} 阈值={threshold}",
                      result, replace_default=True)


def action_outlier_handle(state: AppState) -> None:
    df = state.current_df
    candidates = _numeric_columns(df)
    if not candidates:
        raise ValueError("没有可处理的数值型字段。")
    column = ask_column(df, "请选择数值字段: ", candidates=candidates)
    action = _choose("请选择异常值处理方式: ", OUTLIER_OPTIONS)
    result = handle_outliers(df, column, action)
    _finish_transform(state, "异常值处理", f"字段={column} 方式={action}",
                      result, replace_default=True)


def cleaning_menu(state: AppState) -> str:
    return run_submenu(state, "数据内容清洗", [
        ("缺失值统计（按记录维度）", action_missing_stats),
        ("删除缺失值记录", action_drop_missing),
        ("填充缺失值（仅数值字段）", action_fill_missing),
        ("IQR 异常值检测", action_iqr),
        ("Z-score 标准化转换", action_zscore),
        ("异常值处理（标记/替换）", action_outlier_handle),
    ])


# ----------------------------------------------------------------- 统计分析
def _format_stat_block(column, stats: dict) -> None:
    for line in _format_stats_lines(column, stats):
        print(line)


def action_descriptive(state: AppState) -> None:
    df = state.current_df
    columns = ask_columns(df, "请选择需要统计的字段(直接回车表示全部字段): ",
                          allow_empty=True) or list(df.columns)
    for column in columns:
        stats = get_descriptive_stats(df, column)
        _format_stat_block(column, stats)


def action_distribution(state: AppState) -> None:
    df = state.current_df
    candidates = _numerical_columns(df)
    if not candidates:
        raise ValueError("没有符合条件的数值字段（唯一值数量需大于 10）。")
    column = ask_column(df, "请选择数值字段: ", candidates=candidates)
    bins = ask_int("请输入分箱数量(默认 10): ", default=10, minimum=1, maximum=1000)
    method = _choose("请选择分箱方式: ", BIN_METHOD_OPTIONS)
    result = frequency_distribution(df, column, bins, method)
    detail = f"频数分布 字段={column} 分箱数={bins} 方式={method}"
    _finish_transform(state, "频数分布", detail, result, allow_replace=False)


def action_correlation(state: AppState) -> None:
    df = state.current_df
    candidates = _numeric_columns(df)
    if len(candidates) < 2:
        raise ValueError("相关系数分析至少需要两个数值型字段。")
    columns = ask_columns(df, "请选择参与分析的数值字段(直接回车表示全部数值字段): ",
                          candidates=candidates, allow_empty=True) or candidates
    method = _choose("请选择相关系数方法: ", CORR_METHOD_OPTIONS)
    matrix = correlation_matrix(df, columns, method)
    matrix.index.name = "字段"
    result = matrix.reset_index()
    print_frame(result)
    _finish_transform(state, "相关系数分析", f"方法={method} 字段={columns}",
                      result, allow_replace=False)


def stats_menu(state: AppState) -> str:
    return run_submenu(state, "统计分析", [
        ("描述统计", action_descriptive),
        ("数据分布分析（频数分布）", action_distribution),
        ("相关系数分析", action_correlation),
    ])


# ----------------------------------------------------------------- 数据拆分与导出
def action_split_export(state: AppState) -> None:
    df = state.current_df
    column = ask_column(df, "请选择用于拆分的分类字段: ")
    unique_count = int(df[column].nunique())
    if unique_count > 200 and not ask_yes_no(
            f"该字段有 {unique_count} 个取值，将生成大量文件，是否继续?", default=False):
        return
    if _ask_use_rules(state):
        df = apply_format_rules(df, state.format_rules)
    groups = split_by_column(df, column)
    default_dir = os.path.join(state.output_dir, f"split_{sanitize_file_name(column)}")
    out_dir = ask(f"请输入导出目录(直接回车默认 {default_dir}): ") or default_dir
    paths = export_split_excel(groups, out_dir)
    print(f"已导出 {len(paths)} 个 Excel 文件：")
    for path in paths:
        print(f"  {path}")
    state.add_history("拆分导出", f"字段={column} 文件数={len(paths)} 目录={out_dir}")


def action_export_excel(state: AppState) -> None:
    df = state.current_df
    if _ask_use_rules(state):
        df = apply_format_rules(df, state.format_rules)
    default_path = os.path.join(state.output_dir, "export.xlsx")
    path = ask(f"请输入导出文件路径(直接回车默认 {default_path}): ") or default_path
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    sheet = sanitize_sheet_name(ask("请输入工作表名称(直接回车默认 Sheet1): ") or "Sheet1")
    saved = export_excel(df, path, sheet)
    print(f"已导出至：{saved}")
    state.add_history("导出Excel", f"工作表={sheet} 文件={saved}")


def action_batch_csv(state: AppState) -> None:
    if not state.sheets:
        raise RuntimeError("尚未导入数据。")
    delimiter = _choose("请选择 CSV 分隔符: ", CSV_DELIMITER_OPTIONS)
    encoding = ask("请输入文件编码(直接回车默认 utf-8-sig): ") or "utf-8-sig"
    use_rules = _ask_use_rules(state)
    default_dir = os.path.join(state.output_dir, "csv")
    out_dir = ask(f"请输入导出目录(直接回车默认 {default_dir}): ") or default_dir
    frames = {}
    for name, df in state.sheets.items():
        frames[name] = apply_format_rules(df, state.format_rules) if use_rules else df
    paths = export_batch_csv(frames, out_dir, delimiter, encoding)
    print(f"已批量导出 {len(paths)} 个 CSV 文件：")
    for path in paths:
        print(f"  {path}")
    state.add_history("批量导出CSV", f"文件数={len(paths)} 目录={out_dir} 编码={encoding}")


def export_menu(state: AppState) -> str:
    return run_submenu(state, "数据拆分与导出", [
        ("按分类字段拆分并导出为多个 Excel 文件", action_split_export),
        ("导出当前数据为 Excel 文件", action_export_excel),
        ("批量导出为 CSV 文件", action_batch_csv),
    ])


# ----------------------------------------------------------------- 操作历史
def _ask_history_index(state: AppState) -> int:
    if not state.history:
        raise ValueError("暂无操作历史记录。")
    index = ask_int(f"请输入历史记录编号(1-{len(state.history)}): ",
                    minimum=1, maximum=len(state.history))
    return index - 1


def action_show_history(state: AppState) -> None:
    state.show_history()


def action_load_history(state: AppState) -> None:
    index = _ask_history_index(state)
    entry = state.get_history_entry(index)
    path = entry.get("result_file")
    if not path:
        raise ValueError("该记录没有保存结果文件。")
    df = AppState.load_result_file(path)
    print("历史结果预览：")
    print_frame(df, state.preview_rows)
    if ask_yes_no("是否将该结果设为当前数据?", default=True):
        state.set_current_df(df, name=state.active_sheet or "历史结果")
        print("已加载为当前数据。")


def action_view_history_result(state: AppState) -> None:
    index = _ask_history_index(state)
    entry = state.get_history_entry(index)
    path = entry.get("result_file")
    if not path:
        raise ValueError("该记录没有保存结果文件。")
    df = AppState.load_result_file(path)
    print_frame(df, state.preview_rows)


def action_save_current(state: AppState) -> None:
    df = state.current_df
    saved = state.add_history("保存当前数据", f"工作表={state.active_sheet}", df)
    print(f"当前数据已保存至：{saved}")


def history_menu(state: AppState) -> str:
    return run_submenu(state, "操作历史", [
        ("查看操作历史", action_show_history),
        ("加载历史结果为当前数据", action_load_history),
        ("查看历史结果内容", action_view_history_result),
        ("保存当前数据为结果文件", action_save_current),
    ])


# ----------------------------------------------------------------- 程序入口
HANDLERS = {
    "import": import_menu,
    "format": format_menu,
    "cleaning": cleaning_menu,
    "stats": stats_menu,
    "export": export_menu,
    "history": history_menu,
}


def run(base_dir: Optional[str] = None) -> None:
    """启动交互式命令行程序。"""
    state = AppState(base_dir)
    print("欢迎使用命令行数据预处理与分析工具。")
    target = "main"
    try:
        while True:
            if target == "main":
                target = main_menu(state)
            if target == "exit":
                break
            target = HANDLERS[target](state)
    except (UserCancel, KeyboardInterrupt):
        print()
    print("感谢使用，再见！")
