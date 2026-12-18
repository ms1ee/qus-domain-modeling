"""命令行交互菜单与主流程控制。"""
from __future__ import annotations

import os
from datetime import datetime
from typing import Callable, List, Tuple

import pandas as pd

from src import analysis, data_processor, exporter, formatter, importer, transformer
from src.analysis import BINNING_METHODS, CORRELATION_METHODS
from src.cli_io import (
    BackToMain,
    JumpTo,
    QuitProgram,
    ask_choice,
    ask_column,
    ask_float,
    ask_int,
    ask_multi_columns,
    ask_optional_int,
    ask_text,
    ask_yes_no,
    print_df,
    print_title,
)
from src.models import FormattingRule
from src.session import Session

MenuAction = Callable[[Session], None]


def _need_data(session: Session) -> bool:
    if not session.has_data:
        print("提示：当前没有数据，请先在【数据导入】中导入 Excel 文件。")
        return False
    return True


def _apply_result(session: Session, result: pd.DataFrame, operation: str, summary: str) -> None:
    print("处理结果预览：")
    print_df(result, 20)
    print(f"结果形状：{result.shape[0]} 行 × {result.shape[1]} 列")
    if ask_yes_no("是否将结果应用到当前工作表？", default=True):
        session.set_current_df(result, operation, summary)
        print("已应用到当前工作表。")
    else:
        print("已放弃本次结果。")


def _ensure_parent(path: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)


def run_submenu(title: str, items: List[Tuple[str, MenuAction]], session: Session) -> None:
    """通用子菜单循环：输入 0 返回主菜单。"""
    while True:
        print_title(title)
        for idx, (label, _) in enumerate(items, 1):
            print(f"  {idx}. {label}")
        print("  0. 返回主菜单")
        print("  提示：/m 返回主菜单；/g编号 直接切换功能（如 /g3）；/q 退出程序。")
        choice = ask_int("请输入操作编号：", 0, len(items))
        if choice == 0:
            return
        try:
            items[choice - 1][1](session)
        except (ValueError, KeyError, TypeError, OSError, ImportError) as exc:
            print(f"操作失败：{exc}")


# ---------------------------------------------------------------- 数据导入

def _import_workbook(session: Session, batch: bool) -> None:
    raw = ask_text("请输入 Excel 文件路径（.xlsx/.xls）：")
    path = raw.strip().strip('"').strip("'")
    names = importer.list_sheet_names(path)
    print(f"该文件共包含 {len(names)} 个工作表：")
    for idx, name in enumerate(names, 1):
        print(f"  {idx}. {name}")
    if batch:
        selected = names
    else:
        idx = ask_int(f"请选择要导入的工作表编号（1-{len(names)}）：", 1, len(names))
        selected = [names[idx - 1]]
    sheets = importer.load_sheets(path, selected)
    session.load_workbook(path, names, sheets)
    print(f"导入成功：已加载 {len(sheets)} 个工作表，当前工作表：{session.current_sheet}")


def _show_metadata(session: Session) -> None:
    if not _need_data(session):
        return
    df = session.current_df
    print(f"当前工作表：{session.current_sheet}（{len(df)} 行 × {df.shape[1]} 列）")
    print(importer.build_metadata(df).to_string(index=False))


def _preview(session: Session) -> None:
    if not _need_data(session):
        return
    n = ask_int(f"请输入预览行数（直接回车默认 {session.preview_row_count} 行）：",
                1, 100000, default=session.preview_row_count)
    session.preview_row_count = n
    print_df(importer.preview_rows(session.current_df, n), n)


def _switch_sheet(session: Session) -> None:
    if not session.sheets:
        print("提示：当前没有已导入的工作表。")
        return
    names = list(session.sheets)
    idx = ask_choice(names, "请选择要切换的工作表：")
    session.select_sheet(names[idx])
    print(f"当前工作表已切换为：{names[idx]}")


def import_menu(session: Session) -> None:
    items = [
        ("导入 Excel 文件（选择单个工作表）", lambda s: _import_workbook(s, batch=False)),
        ("批量导入 Excel 文件全部工作表", lambda s: _import_workbook(s, batch=True)),
        ("查看数据元数据（字段名/数据类型/缺失率）", _show_metadata),
        ("数据预览", _preview),
        ("切换当前工作表", _switch_sheet),
    ]
    run_submenu("数据导入", items, session)


# ---------------------------------------------------------------- 数据格式操作

def _row_to_column(session: Session) -> None:
    if not _need_data(session):
        return
    df = session.current_df
    key = ask_column(df, "请选择聚合键字段（编号或名称）：")
    if key is None:
        return
    value = ask_column(df, "请选择值字段（编号或名称）：")
    if value is None:
        return
    connector = ask_text("请输入中间连接符（直接回车默认 ,）：", default=",")
    prefix = ask_text("请输入前缀（可留空）：", allow_empty=True)
    suffix = ask_text("请输入后缀（可留空）：", allow_empty=True)
    result = transformer.row_to_column(df, key, value, connector, prefix, suffix)
    _apply_result(session, result, "行转列",
                  f"键字段={key}，值字段={value}，连接符={connector!r}")


def _column_to_row(session: Session) -> None:
    if not _need_data(session):
        return
    df = session.current_df
    col = ask_column(df, "请选择要拆分的字段（编号或名称）：")
    if col is None:
        return
    auto = transformer.detect_delimiter(df[col])
    print("自动识别的分隔符："
          + (transformer.DELIMITERS[auto] if auto is not None else "未识别"))
    delimiter_keys = list(transformer.DELIMITERS.keys())
    labels = ["自动识别"] + list(transformer.DELIMITERS.values())
    idx = ask_choice(labels, "请选择分隔符：")
    delimiter = auto if idx == 0 else delimiter_keys[idx - 1]
    mark_keys = list(transformer.TEXT_MARKING_MODES.keys())
    idx = ask_choice(list(transformer.TEXT_MARKING_MODES.values()), "请选择文本标记方式：")
    mark_mode = mark_keys[idx]
    prefix = ask_text("请输入前缀（可留空）：", allow_empty=True)
    suffix = ask_text("请输入后缀（可留空）：", allow_empty=True)
    result = transformer.column_to_row(df, col, delimiter, mark_mode, prefix, suffix)
    _apply_result(session, result, "列转行",
                  f"字段={col}，分隔符={delimiter!r}，文本标记={mark_mode}")


def _apply_mapping(session: Session) -> None:
    if not _need_data(session):
        return
    df = session.current_df
    path = ask_text("请输入映射表文件路径（第一行表头，前两列为原值/替换值）：")
    path = path.strip().strip('"').strip("'")
    mapping = formatter.load_mapping_table(path)
    print(f"映射表已加载，共 {len(mapping)} 条映射。")
    col = ask_column(df, "请选择要替换的字段（编号或名称）：")
    if col is None:
        return
    result = formatter.apply_mapping(df, col, mapping)
    _apply_result(session, result, "枚举值替换", f"字段={col}，映射条目={len(mapping)}")


def _format_numeric(session: Session) -> None:
    if not _need_data(session):
        return
    df = session.current_df
    col = ask_column(df, "请选择数值型字段（编号或名称）：", numeric_only=True)
    if col is None:
        return
    decimals = ask_int("请输入小数位数（0-15，直接回车默认 2）：", 0, 15, default=2)
    idx = ask_choice(["普通小数", "百分比", "科学计数法"], "请选择数值格式：")
    result = df.copy()
    result[col] = formatter.format_numeric(df[col], decimals,
                                           percentage=(idx == 1), scientific=(idx == 2))
    labels = ["普通小数", "百分比", "科学计数法"]
    _apply_result(session, result, "数值格式化",
                  f"字段={col}，小数位={decimals}，格式={labels[idx]}")


def _date_standardize(session: Session) -> None:
    if not _need_data(session):
        return
    df = session.current_df
    col = ask_column(df, "请选择日期字段（编号或名称）：")
    if col is None:
        return
    idx = ask_choice(["ISO 8601（YYYY-MM-DD）", "自定义格式"], "请选择日期格式：")
    if idx == 0:
        date_format = "ISO"
    else:
        date_format = ask_text("请输入 strftime 格式（如 %d/%m/%Y）：")
    result = df.copy()
    result[col] = formatter.standardize_dates(df[col], date_format)
    _apply_result(session, result, "日期标准化", f"字段={col}，格式={date_format}")


def _string_process(session: Session) -> None:
    if not _need_data(session):
        return
    df = session.current_df
    col = ask_column(df, "请选择字符串字段（编号或名称）：")
    if col is None:
        return
    keys = list(formatter.STRING_MODES.keys())
    idx = ask_choice(list(formatter.STRING_MODES.values()), "请选择处理方式：")
    mode = keys[idx]
    result = df.copy()
    result[col] = formatter.string_process(df[col], mode)
    _apply_result(session, result, "字符串处理", f"字段={col}，方式={mode}")


def format_menu(session: Session) -> None:
    items = [
        ("行转列（聚合）", _row_to_column),
        ("列转行（逐行拆分）", _column_to_row),
        ("枚举值替换（映射表）", _apply_mapping),
        ("数值格式化（小数位/百分比/科学计数法）", _format_numeric),
        ("日期标准化", _date_standardize),
        ("字符串处理（大小写/去空格/过滤特殊字符）", _string_process),
    ]
    run_submenu("数据格式操作", items, session)


# ---------------------------------------------------------------- 数据内容清洗

def _missing_stats(session: Session) -> None:
    if not _need_data(session):
        return
    stats = data_processor.missing_statistics(session.current_df)
    by_field = stats["by_field"].copy()
    by_field["缺失率"] = by_field["缺失率"].map(lambda v: f"{v * 100:.2f}%")
    print("按字段统计：")
    print(by_field.to_string(index=False))
    record = stats["by_record"]
    print("按记录统计：")
    print(f"  总记录数：{record['total_records']}")
    print(f"  含缺失值的记录数：{record['records_with_missing']}")
    print(f"  含缺失值记录比例：{record['missing_record_rate'] * 100:.2f}%")
    print("  缺失字段数分布：")
    print(record["distribution"].to_string(index=False))


def _delete_missing(session: Session) -> None:
    if not _need_data(session):
        return
    df = session.current_df
    idx = ask_choice(["删除任一字段缺失的记录", "仅针对指定字段删除"], "请选择删除范围：")
    col = None
    if idx == 1:
        col = ask_column(df, "请选择字段（编号或名称）：")
        if col is None:
            return
    result = data_processor.delete_missing(df, col)
    removed = len(df) - len(result)
    _apply_result(session, result, "删除缺失值",
                  f"范围={'全部字段' if col is None else col}，删除记录数={removed}")


def _fill_missing(session: Session) -> None:
    if not _need_data(session):
        return
    df = session.current_df
    col = ask_column(df, "请选择要填充的字段（编号或名称）：")
    if col is None:
        return
    options = ["均值（mean）", "中位数（median）", "众数（mode）", "自定义值"]
    idx = ask_choice(options, "请选择填充方式：")
    if idx == 3:
        method = ask_text("请输入自定义填充值：")
    else:
        method = ["mean", "median", "mode"][idx]
    result = data_processor.handle_missing_values_fill(df, col, method)
    _apply_result(session, result, "缺失值填充", f"字段={col}，方式={method}")


def _ask_outlier_handling() -> str:
    idx = ask_choice(["仅标记异常值", "用正常值中位数替换异常值", "不处理"], "请选择异常值处理方式：")
    return ["mark", "replace", "none"][idx]


def _iqr_detect(session: Session) -> None:
    if not _need_data(session):
        return
    df = session.current_df
    col = ask_column(df, "请选择数值型字段（编号或名称）：", numeric_only=True)
    if col is None:
        return
    outliers = analysis.detect_outliers_iqr(df, col)
    print(f"IQR 方法识别出 {len(outliers)} 个异常值：")
    print_df(outliers, 20)
    mode = _ask_outlier_handling()
    if mode == "none":
        return
    mask = analysis.iqr_outlier_mask(df[col])
    result = data_processor.handle_outliers(df, col, mask, mode)
    _apply_result(session, result, "IQR异常值处理",
                  f"字段={col}，异常值数={len(outliers)}，方式={mode}")


def _zscore_handle(session: Session) -> None:
    if not _need_data(session):
        return
    df = session.current_df
    col = ask_column(df, "请选择数值型字段（编号或名称）：", numeric_only=True)
    if col is None:
        return
    threshold = ask_float("请输入 Z-score 阈值（直接回车默认 3.0）：", 0.0001, None, default=3.0)
    outliers = analysis.detect_outliers_zscore(df, col, threshold)
    print(f"Z-score（阈值 {threshold}）识别出 {len(outliers)} 个异常值：")
    print_df(outliers, 20)
    mode = _ask_outlier_handling()
    if mode == "none":
        return
    mask = analysis.zscore_outlier_mask(df, col, threshold)
    result = data_processor.handle_outliers(df, col, mask, mode)
    _apply_result(session, result, "Z-score异常值处理",
                  f"字段={col}，阈值={threshold}，方式={mode}")


def _zscore_normalize(session: Session) -> None:
    if not _need_data(session):
        return
    df = session.current_df
    col = ask_column(df, "请选择数值型字段（编号或名称）：", numeric_only=True)
    if col is None:
        return
    result = data_processor.zscore_normalize(df, col)
    _apply_result(session, result, "Z-score标准化", f"字段={col}，新增列={col}_zscore")


def cleaning_menu(session: Session) -> None:
    items = [
        ("缺失值统计（按字段/按记录）", _missing_stats),
        ("删除缺失值", _delete_missing),
        ("填充缺失值（均值/中位数/众数/自定义）", _fill_missing),
        ("IQR 异常值检测与处理", _iqr_detect),
        ("Z-score 异常值检测与处理", _zscore_handle),
        ("Z-score 标准化转换", _zscore_normalize),
    ]
    run_submenu("数据内容清洗", items, session)


# ---------------------------------------------------------------- 统计分析

def _descriptive(session: Session) -> None:
    if not _need_data(session):
        return
    df = session.current_df
    col = ask_column(df, "请选择字段（编号或名称）：")
    if col is None:
        return
    stats = analysis.get_descriptive_stats(df, col)
    print(f"字段 {col} 的描述性统计：")
    if "mean" in stats:
        print(f"  均值：{stats['mean']:.6g}")
        print(f"  中位数：{stats['median']:.6g}")
        print(f"  标准差：{stats['std']:.6g}")
        print(f"  极差：{stats['range']:.6g}")
        print(f"  下四分位数 (25%)：{stats['quartiles']['25%']:.6g}")
        print(f"  上四分位数 (75%)：{stats['quartiles']['75%']:.6g}")
    else:
        print(f"  唯一值数量：{stats['unique_count']}")
        print(f"  众数：{stats['mode']}")
        freq_table = pd.DataFrame({
            "取值": [str(k) for k in stats["counts"]],
            "频数": list(stats["counts"].values()),
            "频率": [f"{v * 100:.2f}%" for v in stats["frequencies"].values()],
        })
        print_df(freq_table, 50)


def _freq_distribution(session: Session) -> None:
    if not _need_data(session):
        return
    df = session.current_df
    col = ask_column(df, "请选择数值型字段（编号或名称）：", numeric_only=True)
    if col is None:
        return
    idx = ask_choice(["等宽分箱", "等频分箱"], "请选择分箱方式：")
    method = BINNING_METHODS[idx]
    bins = ask_int("请输入分箱数（1-100，直接回车默认 10）：", 1, 100, default=10)
    table = analysis.frequency_distribution(df, col, method, bins)
    print_df(table, 100)
    session.record("频数分布", f"字段={col}，方式={method}，分箱数={bins}")


def _correlation(session: Session) -> None:
    if not _need_data(session):
        return
    df = session.current_df
    cols = ask_multi_columns(df, "请选择数值字段（至少2个，逗号分隔编号或名称）：",
                             numeric_only=True, min_count=2)
    if cols is None:
        return
    idx = ask_choice(["Pearson（皮尔逊）", "Spearman（斯皮尔曼）"], "请选择相关系数方法：")
    method = CORRELATION_METHODS[idx]
    matrix = analysis.correlation_matrix(df, cols, method)
    print(f"{method} 相关系数矩阵：")
    print(matrix.round(4).to_string())
    session.record("相关分析", f"字段={', '.join(map(str, cols))}，方法={method}")


def analysis_menu(session: Session) -> None:
    items = [
        ("描述性统计（数值/分类）", _descriptive),
        ("数值字段频数分布（等宽/等频）", _freq_distribution),
        ("字段间相关系数（Pearson/Spearman）", _correlation),
    ]
    run_submenu("统计分析", items, session)


# ---------------------------------------------------------------- 数据拆分与导出

def _ask_split_field(session: Session):
    df = session.current_df
    return ask_column(df, "请选择用于拆分的分类字段（编号或名称）：")


def _split_preview(session: Session) -> None:
    if not _need_data(session):
        return
    field = _ask_split_field(session)
    if field is None:
        return
    groups = exporter.split_by_field(session.current_df, field)
    print(f"按字段 {field} 拆分，共 {len(groups)} 组：")
    rows = []
    for name, data in groups.items():
        ok, reason = exporter.check_sheet_name(name)
        legal_name, _ = exporter.make_legal_sheet_name(name, set())
        rows.append({
            "取值": name,
            "记录数": len(data),
            "工作表名检查": reason,
            "导出工作表名": legal_name,
        })
    print(pd.DataFrame(rows).to_string(index=False))


def _ask_formatting_rule() -> FormattingRule:
    decimals = ask_optional_int("请输入小数位数（0-15，直接回车跳过）：", 0, 15)
    pct = ask_yes_no("是否将数值转换为百分比格式？", default=False)
    sci = ask_yes_no("是否使用科学计数法？", default=False)
    date_fmt = ask_text("请输入日期格式（ISO 或 strftime 格式，直接回车跳过）：", allow_empty=True)
    str_mode = None
    if ask_yes_no("是否进行字符串处理？", default=False):
        keys = list(formatter.STRING_MODES.keys())
        idx = ask_choice(list(formatter.STRING_MODES.values()), "请选择字符串处理方式：")
        str_mode = keys[idx]
    return FormattingRule(
        decimal_places=decimals,
        percentage_format=pct,
        scientific_notation=sci,
        date_format=date_fmt or None,
        string_processing_mode=str_mode,
    )


def _export_excel(session: Session) -> None:
    if not _need_data(session):
        return
    field = _ask_split_field(session)
    if field is None:
        return
    groups = exporter.split_by_field(session.current_df, field)
    rule = _ask_formatting_rule() if ask_yes_no("导出时是否应用格式化规则？", default=False) else None
    out_dir = ask_text(f"请输入输出目录（直接回车默认 {session.output_dir}）：",
                       default=session.output_dir)
    results = exporter.export_split_excel(groups, out_dir, rule)
    print(f"已导出 {len(results)} 个 Excel 文件：")
    for item in results:
        note = "（工作表名已改写）" if item["renamed"] else ""
        print(f"  {item['filePath']}  工作表：{item['sheetName']} {note}")
    session.record("导出Excel", f"字段={field}，文件数={len(results)}，目录={out_dir}")


def _export_csv(session: Session) -> None:
    if not _need_data(session):
        return
    field = _ask_split_field(session)
    if field is None:
        return
    groups = exporter.split_by_field(session.current_df, field)
    delimiter = ask_text("请输入 CSV 分隔符（直接回车默认逗号，\\t 表示制表符）：", default=",")
    encoding = ask_text("请输入文件编码（直接回车默认 utf-8-sig）：", default="utf-8-sig")
    rule = _ask_formatting_rule() if ask_yes_no("导出时是否应用格式化规则？", default=False) else None
    out_dir = ask_text(f"请输入输出目录（直接回车默认 {session.output_dir}）：",
                       default=session.output_dir)
    results = exporter.export_split_csv(groups, out_dir, delimiter, encoding, rule)
    print(f"已导出 {len(results)} 个 CSV 文件：")
    for item in results:
        print(f"  {item['filePath']}")
    session.record("导出CSV", f"字段={field}，文件数={len(results)}，编码={encoding}")


def export_menu(session: Session) -> None:
    items = [
        ("按字段拆分预览（含工作表名合法性检查）", _split_preview),
        ("拆分并导出为独立 Excel 文件", _export_excel),
        ("拆分并批量导出为 CSV 文件", _export_csv),
    ]
    run_submenu("数据拆分与导出", items, session)


# ---------------------------------------------------------------- 操作历史

def _view_history(session: Session) -> None:
    entries = session.history.entries
    if not entries:
        print("暂无操作历史记录。")
        return
    for idx, entry in enumerate(entries, 1):
        print(f"{idx:>3}. [{entry.timestamp}] {entry.operation_type} - {entry.summary}")


def _save_result(session: Session) -> None:
    if not _need_data(session):
        return
    default = os.path.join(session.output_dir,
                           f"result_{datetime.now():%Y%m%d_%H%M%S}.xlsx")
    path = ask_text(f"请输入保存路径（直接回车默认 {default}）：", default=default)
    if not path.lower().endswith(".xlsx"):
        print("输入无效：结果文件需以 .xlsx 结尾。")
        return
    _ensure_parent(path)
    session.current_df.to_excel(path, index=False)
    abs_path = os.path.abspath(path)
    session.record("保存结果", f"保存至 {abs_path}")
    print(f"结果已保存：{abs_path}")


def _save_history(session: Session) -> None:
    default = os.path.join(session.output_dir, f"history_{session.session_id}.json")
    path = ask_text(f"请输入历史记录保存路径（直接回车默认 {default}）：", default=default)
    saved = session.history.save(path)
    print(f"操作历史已保存：{saved}")


def _load_history(session: Session) -> None:
    path = ask_text("请输入要加载的历史记录文件路径（JSON）：")
    entries = session.history.load_entries(path.strip().strip('"').strip("'"))
    print(f"已加载 {len(entries)} 条历史记录：")
    for idx, entry in enumerate(entries, 1):
        print(f"{idx:>3}. [{entry.timestamp}] {entry.operation_type} - {entry.summary}")


def history_menu(session: Session) -> None:
    items = [
        ("查看当前操作历史", _view_history),
        ("保存当前结果为 Excel", _save_result),
        ("保存操作历史到文件（JSON）", _save_history),
        ("加载并查看历史记录文件", _load_history),
    ]
    run_submenu("操作历史与结果管理", items, session)


# ---------------------------------------------------------------- 主菜单与主循环

MAIN_MENU: List[Tuple[str, MenuAction]] = [
    ("数据导入", import_menu),
    ("数据格式操作", format_menu),
    ("数据内容清洗", cleaning_menu),
    ("统计分析", analysis_menu),
    ("数据拆分与导出", export_menu),
    ("操作历史与结果管理", history_menu),
]


def _print_main_menu() -> None:
    print_title("数据预处理与分析工具 - 主菜单")
    for idx, (label, _) in enumerate(MAIN_MENU, 1):
        print(f"  {idx}. {label}")
    print("  0. 退出程序")
    print("  提示：/q 随时退出；/m 返回主菜单；/g编号 直接切换功能（如 /g4）。")


def run(session: Session = None) -> None:
    """程序主循环。"""
    session = session or Session()
    print("欢迎使用数据预处理与分析命令行工具。")
    pending = None
    while True:
        try:
            if pending is None:
                _print_main_menu()
                choice = ask_int("请输入功能编号：", 0, len(MAIN_MENU))
                if choice == 0:
                    break
                pending = choice - 1
            handler = MAIN_MENU[pending][1]
            pending = None
            handler(session)
        except BackToMain:
            pending = None
        except JumpTo as jump:
            if 1 <= jump.group <= len(MAIN_MENU):
                pending = jump.group - 1
            else:
                print("输入无效：功能编号超出范围。")
                pending = None
        except QuitProgram:
            break
        except KeyboardInterrupt:
            print()
            break
    print("感谢使用，再见！")
