"""命令行各功能子菜单的交互流程。"""
from __future__ import annotations

import os
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import pandas as pd

import analysis
import data_io
import data_processor as dp
import exporter
from cli_utils import (
    InputCancelled,
    NavSignal,
    ask_column,
    ask_columns,
    ask_float,
    ask_int,
    ask_option,
    ask_text,
    ask_yes_no,
    print_df,
    print_kv,
    print_title,
)
from state import AppState

SEPARATOR_OPTIONS = [(",", "逗号(,)"), (";", "分号(;)"), ("\t", "制表符(Tab)")]
DATE_FORMAT_OPTIONS = [
    ("%Y-%m-%d", "ISO 8601 日期（YYYY-MM-DD）"),
    ("%Y-%m-%dT%H:%M:%S", "ISO 8601 日期时间（YYYY-MM-DDTHH:MM:SS）"),
    ("custom", "自定义格式"),
]


# ============================================================ 通用

def run_submenu(title: str, items: Sequence[Tuple[str, Callable[[], None]]]) -> None:
    """运行子菜单循环，直到用户选择 0 返回主菜单。"""
    while True:
        print_title(title)
        for index, (label, _) in enumerate(items, 1):
            print(f"  {index}. {label}")
        print("  0. 返回主菜单")
        print("提示：输入 /0 至 /6 可直接切换到对应功能；输入 q 可取消当前操作。")
        try:
            choice = ask_int("请选择操作编号", min_value=0, max_value=len(items))
        except InputCancelled:
            return
        if choice == 0:
            return
        action = items[choice - 1][1]
        try:
            action()
        except NavSignal:
            raise
        except InputCancelled:
            print("已取消当前操作。")
        except Exception as exc:  # 所有业务错误统一以中文提示反馈
            print(f"操作失败：{exc}")


def _commit(state: AppState, df: pd.DataFrame, operation: str, detail: str) -> None:
    state.set_current(df, operation, detail)
    print("操作完成，当前数据已更新（已记录到历史）。")
    print_df(state.df, state.preview_rows)


def _base_name(state: AppState) -> str:
    return state.current_sheet or "数据"


def _fmt(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def _mode_text(mode: Any) -> str:
    """将众数（单个值或列表）转换为显示文本。"""
    if isinstance(mode, (list, tuple)):
        return ", ".join(str(item) for item in mode)
    return str(mode)


# ============================================================ 1. 数据导入

def import_menu(state: AppState) -> None:
    run_submenu("数据导入", [
        ("导入Excel文件（选择工作表）", lambda: _import_excel(state)),
        ("查看数据元数据（字段、类型、缺失比例）", lambda: _show_metadata(state)),
        ("数据预览", lambda: _preview(state)),
        ("切换当前工作表", lambda: _switch_sheet(state)),
    ])


def _import_excel(state: AppState) -> None:
    raw = ask_text("请输入Excel文件路径（.xlsx/.xls）").strip('"').strip("'")
    path = data_io.check_excel_path(raw)
    sheets = data_io.list_sheet_names(path)
    if not sheets:
        raise ValueError("该Excel文件中没有工作表。")
    print(f"共识别到 {len(sheets)} 个工作表：")
    for index, name in enumerate(sheets, 1):
        print(f"  {index}. {name}")
    raw_choice = ask_text("请输入要导入的工作表编号（多个用逗号分隔，如 1,3；输入 all 批量导入全部）")
    if raw_choice.lower() == "all":
        selected = list(sheets)
    else:
        selected = []
        for token in raw_choice.replace("，", ",").split(","):
            token = token.strip()
            if not token.isdigit() or not 1 <= int(token) <= len(sheets):
                raise ValueError(f"无效的工作表编号：{token}")
            name = sheets[int(token) - 1]
            if name not in selected:
                selected.append(name)
    workbook = data_io.read_sheets(path, selected)
    state.set_workbook(path, workbook)
    state.add_history("数据导入", f"文件:{path}; 工作表:{', '.join(selected)}", state.df)
    print(f"成功导入 {len(workbook)} 个工作表，当前工作表：{state.current_sheet}")
    _show_metadata(state)


def _show_metadata(state: AppState) -> None:
    df = state.require_df()
    meta = data_io.get_metadata(df)
    print_title(f"数据元数据（{state.current_sheet}）")
    print(f"  记录数：{len(df)}    字段数：{df.shape[1]}")
    display = meta.copy()
    display["缺失比例"] = meta["缺失比例"].map(lambda x: f"{x:.2%}")
    print_df(display, max_rows=200)


def _preview(state: AppState) -> None:
    df = state.require_df()
    count = ask_int("请输入预览行数", default=state.preview_rows, min_value=1, max_value=1000)
    state.preview_rows = count
    print_df(data_io.preview_data(df, count), max_rows=count)


def _switch_sheet(state: AppState) -> None:
    if len(state.workbook) <= 1:
        print("当前仅有一个工作表，无需切换。")
        return
    names = list(state.workbook.keys())
    options = [(name, name) for name in names]
    chosen = ask_option("请选择要切换的工作表", options)
    state.switch_sheet(chosen)
    print(f"已切换到工作表：{chosen}")
    print_df(state.df, state.preview_rows)


# ============================================================ 2. 数据格式操作

def format_menu(state: AppState) -> None:
    run_submenu("数据格式操作", [
        ("行转列（按聚合键汇总值字段）", lambda: _rows_to_column(state)),
        ("列转行（按分隔符拆分为多行）", lambda: _column_to_rows(state)),
        ("枚举值替换（映射表）", lambda: _enum_rule(state)),
        ("数值格式化（小数位/百分比/科学计数法）", lambda: _numeric_rule(state)),
        ("日期标准化（ISO 8601/自定义格式）", lambda: _date_rule(state)),
        ("字符串处理（大小写/去空格/过滤特殊字符）", lambda: _string_rule(state)),
        ("查看已配置的格式化规则", lambda: _show_rules(state)),
        ("将格式化规则固化到当前数据", lambda: _bake_rules(state)),
        ("清空格式化规则", lambda: _clear_rules(state)),
    ])


def _rows_to_column(state: AppState) -> None:
    df = state.require_df()
    keys = ask_columns(df, "请输入聚合键字段（多个用逗号分隔）")
    value = ask_column(df, "请选择值字段")
    if value in keys:
        raise ValueError("值字段不能同时作为聚合键字段。")
    pivot = ask_column(df, "请选择透视列字段（留空表示不透视）", allow_empty=True)
    if pivot is not None and pivot in keys:
        raise ValueError("透视列字段不能同时作为聚合键字段。")
    connector = ask_text("请输入中间连接符（不透视时用于连接同组的值）", default=",")
    prefix = ask_text("请输入前缀文本（可留空）", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可留空）", allow_empty=True)
    result = dp.rows_to_column(df, keys, value, pivot_column=pivot, connector=connector,
                               prefix=prefix, suffix=suffix)
    _commit(state, result, "行转列",
            f"聚合键:{keys}; 值字段:{value}; 透视列:{pivot or '无'}; 连接符:{connector!r}")


def _column_to_rows(state: AppState) -> None:
    df = state.require_df()
    column = ask_column(df, "请选择需要拆分的字段")
    delimiter = ask_option("请选择分隔符", dp.DELIMITER_OPTIONS, default=1)
    if delimiter is None:
        detected = dp.detect_delimiter_column(df[column])
        label = dict((d, l) for d, l in dp.DELIMITER_OPTIONS if d is not None).get(detected, detected)
        print(f"自动识别的分隔符为：{label}")
    quote_mode = ask_option("请选择文本标记模式", list(dp.QUOTE_MODES.items()), default=1)
    prefix = ask_text("请输入前缀文本（可留空）", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可留空）", allow_empty=True)
    result = dp.split_column_to_rows(df, column, delimiter=delimiter, prefix=prefix,
                                     suffix=suffix, quote_mode=quote_mode)
    _commit(state, result, "列转行",
            f"字段:{column}; 分隔符:{delimiter!r}; 标记模式:{quote_mode}")


def _add_rule(state: AppState, rule: Dict[str, Any], label: str) -> None:
    df = state.require_df()
    candidate = state.format_rules + [rule]
    preview = dp.apply_format_rules(df, candidate)  # 先校验，失败则不添加规则
    state.format_rules.append(rule)
    state.add_history("格式化规则", f"{label}: {dp.describe_rule(rule)}")
    print(f"格式化规则已添加（共 {len(state.format_rules)} 条），将在预览与导出时生效。")
    print_df(preview, state.preview_rows)


def _enum_rule(state: AppState) -> None:
    df = state.require_df()
    column = ask_column(df, "请选择需要替换的枚举字段")
    method = ask_option("请选择映射方式", [
        (1, "从映射文件读取（前两列：原值、新值）"),
        (2, "手动输入映射关系"),
    ])
    if method == 1:
        path = ask_text("请输入映射文件路径").strip('"').strip("'")
        mapping = dp.load_mapping_file(path)
    else:
        print("输入格式示例：男=M;女=F")
        mapping = dp.parse_mapping_text(ask_text("请输入映射关系"))
    if not mapping:
        raise ValueError("映射关系为空，未执行替换。")
    _add_rule(state, {"op": "enum", "column": column, "mapping": mapping}, "枚举值替换")


def _numeric_rule(state: AppState) -> None:
    df = state.require_df()
    column = ask_column(df, "请选择数值字段", numeric=True)
    decimals = ask_int("请输入小数位数", default=2, min_value=0, max_value=10)
    mode = ask_option("请选择数值格式", [
        ("fixed", "固定小数位"),
        ("percent", "百分比"),
        ("scientific", "科学计数法"),
    ])
    _add_rule(state, {"op": "numeric", "column": column, "decimals": decimals, "mode": mode},
              "数值格式化")


def _date_rule(state: AppState) -> None:
    df = state.require_df()
    column = ask_column(df, "请选择日期字段")
    fmt = ask_option("请选择日期格式", DATE_FORMAT_OPTIONS)
    if fmt == "custom":
        fmt = ask_text("请输入自定义日期格式（如 %Y年%m月%d日）")
        try:
            datetime(2000, 1, 2, 3, 4, 5).strftime(fmt)
        except ValueError as exc:
            raise ValueError(f"日期格式不合法：{exc}") from exc
    _add_rule(state, {"op": "date", "column": column, "fmt": fmt}, "日期标准化")


def _string_rule(state: AppState) -> None:
    df = state.require_df()
    column = ask_column(df, "请选择字符串字段")
    mode = ask_option("请选择字符串处理方式", list(dp.STRING_MODES.items()))
    _add_rule(state, {"op": "string", "column": column, "mode": mode}, "字符串处理")


def _show_rules(state: AppState) -> None:
    if not state.format_rules:
        print("暂无格式化规则。")
        return
    print_title("已配置的格式化规则")
    for index, rule in enumerate(state.format_rules, 1):
        print(f"  {index}. {dp.describe_rule(rule)}")


def _bake_rules(state: AppState) -> None:
    rules = state.format_rules
    if not rules:
        raise ValueError("暂无格式化规则可应用。")
    df = state.require_df()
    result = dp.apply_format_rules(df, rules)
    state.format_rules = []
    _commit(state, result, "固化格式化规则", f"规则数:{len(rules)}")


def _clear_rules(state: AppState) -> None:
    if not state.format_rules:
        print("暂无格式化规则。")
        return
    if ask_yes_no("确认清空所有格式化规则？", default=False):
        state.format_rules = []
        print("已清空所有格式化规则。")


# ============================================================ 3. 数据内容清洗

def clean_menu(state: AppState) -> None:
    run_submenu("数据内容清洗", [
        ("缺失值统计（按字段/按记录）", lambda: _missing_stats(state)),
        ("删除缺失值", lambda: _drop_missing(state)),
        ("缺失值填充", lambda: _fill_missing(state)),
        ("IQR异常值检测", lambda: _iqr_detect(state)),
        ("Z-score标准化（标记异常）", lambda: _zscore(state)),
        ("异常值处理（标记/截断/替换/删除）", lambda: _outlier_handle(state)),
    ])


def _missing_stats(state: AppState) -> None:
    df = state.require_df()
    field_table, record_table = dp.missing_statistics(df)
    total_cells = int(df.isna().sum().sum())
    print_title("缺失值统计")
    print(f"  整体缺失单元格数：{total_cells}")
    print("\n按字段统计：")
    field_display = field_table.copy()
    field_display["缺失比例"] = field_table["缺失比例"].map(lambda x: f"{x:.2%}")
    print_df(field_display, max_rows=200)
    print("\n按记录统计：")
    record_display = record_table.copy()
    record_display["占比"] = record_table["占比"].map(lambda x: f"{x:.2%}")
    print_df(record_display, max_rows=200)


def _drop_missing(state: AppState) -> None:
    df = state.require_df()
    scope = ask_option("请选择删除范围", [("all", "所有字段"), ("some", "指定字段")])
    columns = None if scope == "all" else ask_columns(df, "请输入字段（多个用逗号分隔）")
    how = ask_option("请选择删除条件", [
        ("any", "任一指定字段缺失即删除"),
        ("all", "指定字段全部缺失才删除"),
    ])
    result = dp.drop_missing(df, columns, how)
    print(f"共删除 {len(df) - len(result)} 条记录。")
    _commit(state, result, "删除缺失值",
            f"范围:{'所有字段' if columns is None else columns}; 条件:{how}")


def _fill_missing(state: AppState) -> None:
    df = state.require_df()
    column = ask_column(df, "请选择需要填充的字段")
    method = ask_option("请选择填充方法", list(dp.FILL_METHODS.items()))
    result = dp.handle_missing_values_fill(df, column, method)
    _commit(state, result, "缺失值填充", f"字段:{column}; 方法:{method}")


def _iqr_detect(state: AppState) -> None:
    df = state.require_df()
    column = ask_column(df, "请选择数值字段", numeric=True)
    values = analysis.ensure_numeric(df, column)
    q1, q3, lower, upper = analysis.iqr_bounds(values)
    outliers = analysis.detect_outliers_iqr(df, column)
    ratio = f"{len(outliers) / len(df):.2%}" if len(df) else "0.00%"
    print_title(f"IQR异常值检测：{column}")
    print_kv([
        ("Q1 (25%)", _fmt(q1)),
        ("Q3 (75%)", _fmt(q3)),
        ("下界 Q1-1.5*IQR", _fmt(lower)),
        ("上界 Q3+1.5*IQR", _fmt(upper)),
        ("异常值数量", len(outliers)),
        ("异常值占比", ratio),
    ])
    print_df(outliers, max_rows=20)
    state.add_history("IQR异常检测", f"字段:{column}; 异常值数:{len(outliers)}",
                      outliers if not outliers.empty else None)


def _zscore(state: AppState) -> None:
    df = state.require_df()
    column = ask_column(df, "请选择数值字段", numeric=True)
    threshold = ask_float("请输入Z-score异常阈值", default=3.0, min_value=0.5, max_value=10.0)
    result = dp.zscore_normalize(df, column, threshold)
    flagged = int(result[f"{column}_Z异常"].sum())
    print(f"|Z| > {threshold} 的异常记录：{flagged} 条（已新增 Z 分数与异常标记列）。")
    _commit(state, result, "Z-score标准化", f"字段:{column}; 阈值:{threshold}")


def _outlier_handle(state: AppState) -> None:
    df = state.require_df()
    column = ask_column(df, "请选择数值字段", numeric=True)
    action = ask_option("请选择异常值处理方式", list(dp.OUTLIER_ACTIONS.items()))
    result = dp.handle_outliers(df, column, action)
    _commit(state, result, "异常值处理",
            f"字段:{column}; 方式:{dp.OUTLIER_ACTIONS[action]}")


# ============================================================ 4. 统计分析

def stats_menu(state: AppState) -> None:
    run_submenu("统计分析", [
        ("描述性统计", lambda: _descriptive(state)),
        ("频数分布（等宽/等频分箱）", lambda: _frequency(state)),
        ("相关系数（Pearson/Spearman）", lambda: _correlation(state)),
    ])


def _descriptive(state: AppState) -> None:
    df = state.require_df()
    column = ask_column(df, "请选择字段")
    stats = analysis.get_descriptive_stats(df, column)
    print_title(f"描述性统计：{column}")
    if "quartiles" in stats:
        print_kv([
            ("均值 (mean)", _fmt(stats["mean"])),
            ("中位数 (median)", _fmt(stats["median"])),
            ("标准差 (std, 样本)", _fmt(stats["std"])),
            ("极差 (range)", _fmt(stats["range"])),
            ("25% 分位数", _fmt(stats["quartiles"]["25%"])),
            ("75% 分位数", _fmt(stats["quartiles"]["75%"])),
        ])
        detail = f"字段:{column}; 类型:数值型; 均值={_fmt(stats['mean'])}"
    else:
        print_kv([
            ("唯一值数量", stats["unique_count"]),
            ("众数", _mode_text(stats["mode"])),
        ])
        rows = [{
            "取值": key,
            "频数": stats["counts"][key],
            "频率": f"{stats['frequencies'][key]:.2%}",
        } for key in stats["counts"]]
        print_df(pd.DataFrame(rows), max_rows=200)
        detail = f"字段:{column}; 类型:分类型; 唯一值数:{stats['unique_count']}"
    state.add_history("描述性统计", detail)


def _frequency(state: AppState) -> None:
    df = state.require_df()
    column = ask_column(df, "请选择数值字段", numeric=True)
    bins = ask_int("请输入分箱数量", default=10, min_value=1, max_value=1000)
    method = ask_option("请选择分箱方式", [("width", "等宽分箱"), ("freq", "等频分箱")])
    table = analysis.frequency_distribution(df, column, bins=bins, method=method)
    print_title(f"频数分布：{column}")
    print_df(table, max_rows=200)
    state.add_history("频数分布", f"字段:{column}; 分箱数:{bins}; 方式:{method}", table)


def _correlation(state: AppState) -> None:
    df = state.require_df()
    numeric = analysis.get_numeric_columns(df)
    if len(numeric) < 2:
        raise ValueError("数据中数值字段不足两个，无法计算相关系数。")
    print(f"数值字段：{', '.join(str(c) for c in numeric)}")
    columns: Optional[List[Any]] = None
    if ask_yes_no("是否仅选择部分字段参与计算？", default=False):
        columns = ask_columns(df, "请输入字段（多个用逗号分隔）")
    method = ask_option("请选择相关系数方法", [("pearson", "Pearson"), ("spearman", "Spearman")])
    matrix = analysis.correlation_matrix(df, columns, method)
    print_title(f"相关系数矩阵（{method}）")
    print_df(matrix.rename_axis("字段").reset_index(), max_rows=200)
    state.add_history("相关系数", f"方法:{method}; 字段:{list(matrix.columns)}",
                      matrix.rename_axis("字段").reset_index())


# ============================================================ 5. 数据拆分与导出

def export_menu(state: AppState) -> None:
    run_submenu("数据拆分与导出", [
        ("按分类字段拆分导出Excel（每个取值一个文件）", lambda: _export_split_excel(state)),
        ("按分类字段拆分导出CSV", lambda: _export_split_csv(state)),
        ("批量导出全部工作表为CSV", lambda: _export_workbook_csv(state)),
        ("导出当前数据为Excel文件", lambda: _export_current_excel(state)),
    ])


def _export_rules(state: AppState) -> Optional[List[Dict[str, Any]]]:
    if not state.format_rules:
        return None
    if ask_yes_no(f"检测到 {len(state.format_rules)} 条格式化规则，是否在导出时应用？", default=True):
        return list(state.format_rules)
    return None


def _report_paths(paths: List[str]) -> None:
    print(f"已导出 {len(paths)} 个文件：")
    for path in paths:
        print(f"  {path}")


def _export_split_excel(state: AppState) -> None:
    df = state.require_df()
    column = ask_column(df, "请选择用于拆分的分类字段")
    out_dir = ask_text("请输入输出目录", default=os.path.join(state.output_dir, "split_excel"))
    rules = _export_rules(state)
    paths = exporter.export_split_to_excel(df, column, out_dir, _base_name(state), rules)
    _report_paths(paths)
    state.add_history("拆分导出Excel", f"字段:{column}; 文件数:{len(paths)}; 目录:{out_dir}")


def _export_split_csv(state: AppState) -> None:
    df = state.require_df()
    column = ask_column(df, "请选择用于拆分的分类字段")
    sep = ask_option("请选择CSV分隔符", SEPARATOR_OPTIONS)
    out_dir = ask_text("请输入输出目录", default=os.path.join(state.output_dir, "split_csv"))
    rules = _export_rules(state)
    paths = exporter.export_split_to_csv(df, column, out_dir, _base_name(state), sep=sep,
                                         format_rules=rules)
    _report_paths(paths)
    state.add_history("拆分导出CSV", f"字段:{column}; 文件数:{len(paths)}; 目录:{out_dir}")


def _export_workbook_csv(state: AppState) -> None:
    state.sync_current()
    if not state.workbook:
        raise ValueError("没有可导出的工作表，请先导入数据。")
    sep = ask_option("请选择CSV分隔符", SEPARATOR_OPTIONS)
    out_dir = ask_text("请输入输出目录", default=os.path.join(state.output_dir, "csv_export"))
    base = os.path.splitext(os.path.basename(state.source_path or "数据"))[0]
    rules = _export_rules(state)
    paths = exporter.export_frames_csv(state.workbook, out_dir, base, sep=sep, format_rules=rules)
    _report_paths(paths)
    state.add_history("批量导出CSV", f"工作表数:{len(paths)}; 目录:{out_dir}")


def _export_current_excel(state: AppState) -> None:
    df = state.require_df()
    default_path = os.path.join(state.output_dir, f"{_base_name(state)}_导出.xlsx")
    path = ask_text("请输入导出文件路径", default=default_path)
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    rules = _export_rules(state)
    abs_path = exporter.export_single_excel(df, path, sheet_name=_base_name(state),
                                            format_rules=rules)
    print(f"已导出文件：{abs_path}")
    state.add_history("导出Excel", f"文件:{abs_path}")


# ============================================================ 6. 历史记录

def history_menu(state: AppState) -> None:
    run_submenu("历史记录", [
        ("查看历史记录", lambda: _view_history(state)),
        ("加载历史结果为当前数据", lambda: _load_history_result(state)),
        ("将当前数据保存到历史", lambda: _save_current_to_history(state)),
    ])


def _view_history(state: AppState) -> None:
    if not state.history:
        print("暂无历史记录。")
        return
    table = pd.DataFrame([{
        "编号": record["id"],
        "时间": record["time"],
        "操作": record["operation"],
        "详情": record["detail"],
        "结果文件": record.get("result_file") or "-",
    } for record in state.history])
    print_title("操作历史记录")
    print_df(table, max_rows=200)


def _load_history_result(state: AppState) -> None:
    if not state.history:
        raise ValueError("暂无历史记录可加载。")
    record_id = ask_int("请输入要加载的历史记录编号", min_value=1)
    df = state.load_result(record_id)
    state.df = df
    state.add_history("加载历史结果", f"加载历史编号:{record_id}")
    print(f"已加载历史记录 {record_id} 的结果为当前数据。")
    print_df(df, state.preview_rows)


def _save_current_to_history(state: AppState) -> None:
    df = state.require_df()
    note = ask_text("请输入备注说明（可留空）", allow_empty=True)
    state.add_history("手动保存", note or "当前数据", df)
    print("当前数据已保存到历史记录。")


MENU_FUNCTIONS: Dict[int, Callable[[AppState], None]] = {
    1: import_menu,
    2: format_menu,
    3: clean_menu,
    4: stats_menu,
    5: export_menu,
    6: history_menu,
}
