"""交互式命令菜单：各功能模块的入口与操作流程。"""
from __future__ import annotations

import os
import re
from typing import Callable, List, Optional, Sequence, Tuple

import pandas as pd

import analysis
import data_processor as dp
import exporter
import io_handler
import transformer
from models import Dataset, Workbook
from session import OUTPUT_DIR, Session
from validators import (SwitchMenu, ask, ask_choice, ask_column, ask_columns,
                        ask_file_path, ask_float, ask_index_list, ask_int, ask_text,
                        ask_yes_no, show_error)

Action = Callable[[Session], None]

MAIN_MENU = [(1, "数据导入"), (2, "数据格式操作"), (3, "数据内容清洗"),
             (4, "统计分析"), (5, "数据拆分与导出"), (6, "操作历史")]

DELIMITER_OPTIONS = [(",", "逗号 ,"), (";", "分号 ;"), ("|", "竖线 |"), (" ", "空格"), ("\t", "制表符")]
PREVIEW_ROWS = 10


# ============================================================ 通用辅助

def _safe(func: Action) -> Action:
    """捕获操作中的业务异常并以中文提示，不影响菜单切换信号。"""
    def wrapper(session: Session) -> None:
        try:
            func(session)
        except Exception as exc:  # SwitchMenu 为 BaseException，不会被捕获
            show_error(str(exc) or type(exc).__name__)
    wrapper.__name__ = func.__name__
    return wrapper


def _require_dataset(session: Session):
    if session.current is None:
        show_error("当前没有可用数据集，请先在【数据导入】中导入数据。")
    return session.current


def _run_submenu(session: Session, title: str, actions: Sequence[Tuple[str, Action]]) -> None:
    while True:
        print(f"\n【{title}】")
        for idx, (label, _) in enumerate(actions, 1):
            print(f"  {idx}. {label}")
        print("  0. 返回主菜单")
        choice = ask_int("请选择操作编号：", 0, len(actions))
        if choice == 0:
            return
        actions[choice - 1][1](session)


def _safe_file_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", name)


def _commit_result(session: Session, new_df: pd.DataFrame, operation: str, detail: str = "") -> None:
    """预览结果，并询问是否应用到当前数据集。"""
    print("结果预览：")
    print(new_df.head(PREVIEW_ROWS).to_string(index=False))
    print(f"结果共 {len(new_df)} 行、{new_df.shape[1]} 列。")
    if ask_yes_no("是否将结果应用到当前数据集？(y/n)："):
        session.current.df = new_df
        session.log(operation, "成功", detail)
        print("已应用到当前数据集。")
    else:
        session.log(operation, "未应用", detail)
        print("已放弃本次结果。")


def _print_metadata(df: pd.DataFrame) -> None:
    print(f"记录数：{len(df)}，字段数：{df.shape[1]}")
    print(analysis.get_field_metadata(df).to_string(index=False))


def _stats_to_frame(stats: dict) -> pd.DataFrame:
    rows = []
    for key, value in stats.items():
        if isinstance(value, dict):
            for sub_key, sub_value in value.items():
                rows.append({"指标": f"{key}[{sub_key}]", "值": sub_value})
        else:
            rows.append({"指标": key, "值": value})
    return pd.DataFrame(rows, columns=["指标", "值"])


def _offer_snapshot(session: Session, frame: pd.DataFrame, label: str) -> None:
    if ask_yes_no("是否保存本次结果为快照？(y/n)："):
        snapshot = session.save_snapshot(frame, label)
        print(f"快照已保存：{snapshot.file_path}")


# ============================================================ 主菜单

def _show_main_menu(session: Session) -> None:
    current = session.current.name if session.current else "无"
    print("\n" + "=" * 46)
    print("     数据预处理与分析工具 - 主菜单")
    print("=" * 46)
    print(f"  当前数据集：{current}")
    for num, label in MAIN_MENU:
        print(f"  {num}. {label}")
    print("  0. 退出程序")
    print("  提示：任意菜单输入 !1~!6 可直接切换功能，!m 返回主菜单")


# ============================================================ 1. 数据导入

@_safe
def _open_workbook(session: Session) -> None:
    path = ask_file_path("请输入 Excel 文件路径（.xlsx/.xls）：", [".xlsx", ".xls"])
    names = io_handler.list_worksheets(path)
    session.workbook = Workbook(os.path.abspath(path),
                                os.path.splitext(path)[1].lower().lstrip("."), len(names))
    session.worksheet_names = names
    print(f"已识别工作簿，共 {len(names)} 个工作表：")
    for idx, name in enumerate(names, 1):
        print(f"  {idx}. {name}")
    session.log("打开工作簿", "成功", os.path.abspath(path))


def _import_sheets(session: Session, indexes: List[int]) -> None:
    names = [session.worksheet_names[i] for i in indexes]
    frames = io_handler.load_worksheets(session.workbook.file_path, names)
    for name in names:
        session.add_dataset(Dataset(name, frames[name], session.workbook.file_path))
    session.set_current(names[0])
    for name in names:
        ds = session.datasets[name]
        print(f"已导入工作表 '{name}'：{ds.row_count} 行 × {ds.column_count} 列")
    session.log("导入工作表", "成功", ",".join(names))


def _require_workbook(session: Session) -> bool:
    if session.workbook is None:
        show_error("请先打开工作簿（菜单项 1）。")
        return False
    return True


@_safe
def _import_single(session: Session) -> None:
    if not _require_workbook(session):
        return
    count = len(session.worksheet_names)
    idx = ask_int(f"请输入要导入的工作表编号（1-{count}）：", 1, count) - 1
    _import_sheets(session, [idx])


@_safe
def _import_batch(session: Session) -> None:
    if not _require_workbook(session):
        return
    count = len(session.worksheet_names)
    indexes = ask_index_list("请输入要批量导入的工作表编号（逗号分隔，如 1,3；输入 all 表示全部）：", count)
    _import_sheets(session, indexes)


@_safe
def _switch_dataset(session: Session) -> None:
    if not session.datasets:
        show_error("当前没有已导入的数据集。")
        return
    options = [(f"{name}（{ds.row_count} 行 × {ds.column_count} 列）", name)
               for name, ds in session.datasets.items()]
    session.set_current(ask_choice("请选择要使用的数据集：", options))
    print(f"当前数据集已切换为：{session.current_name}")


@_safe
def _show_metadata(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    _print_metadata(ds.df)


@_safe
def _preview(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    rows = ask_int(f"请输入预览行数（1-1000，默认{PREVIEW_ROWS}）：", 1, 1000, default=PREVIEW_ROWS)
    print(ds.df.head(rows).to_string())


def menu_import(session: Session) -> None:
    _run_submenu(session, "数据导入", [
        ("打开 Excel 工作簿并识别工作表", _open_workbook),
        ("导入单个工作表", _import_single),
        ("批量导入多个工作表", _import_batch),
        ("切换当前数据集", _switch_dataset),
        ("查看数据元数据", _show_metadata),
        ("数据预览", _preview),
    ])


# ============================================================ 2. 数据格式操作

@_safe
def _set_format_rule(session: Session) -> None:
    rule = session.formatting_rule
    rule.decimal_places = ask_int("请输入小数位数（0-10，默认2）：", 0, 10, default=2)
    rule.number_format = ask_choice("请选择数值格式：", [
        ("普通小数", "decimal"), ("百分比", "percent"), ("科学计数法", "scientific")])
    rule.date_format = ask_choice("请选择日期格式：", [
        ("ISO 8601（YYYY-MM-DD，当前唯一支持的日期格式）", "ISO 8601")])
    rule.string_mode = ask_choice("请选择字符串处理方式：", [
        ("不处理", "none"), ("转大写", "upper"), ("转小写", "lower"), ("首字母大写", "title"),
        ("去除所有空格", "no_space"), ("过滤特殊字符", "filter_special")])
    session.log("设置格式规则", "成功",
                f"小数位={rule.decimal_places}, 数值格式={rule.number_format}, "
                f"字符串处理={rule.string_mode}")
    print("格式规则已更新。")


@_safe
def _enum_mapping(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    column = ask_column(ds.df, "请选择需要替换枚举值的字段：")
    if column is None:
        return
    text = ask_text("请输入映射关系（格式：原值=新值，多个以英文逗号分隔，如 男=M,女=F）：")
    mapping = dp.parse_mapping_text(text)
    session.formatting_rule.enum_mappings.setdefault(column, {}).update(mapping)
    new_df = dp.apply_enum_mapping(ds.df, column, mapping)
    _commit_result(session, new_df, "枚举值替换", f"{column}: {mapping}")


@_safe
def _apply_format_rule(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    new_df = dp.apply_formatting_rule(ds.df, session.formatting_rule)
    _commit_result(session, new_df, "应用格式规则", "")


@_safe
def _transform_data(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    df = ds.df
    mode = ask_choice("请选择转换方式：", [
        ("行转列（按聚合键合并值）", "row_to_column"),
        ("列转行（逐行合并为一个字符串，分隔符固定为逗号）", "column_to_row")])
    if mode == "row_to_column":
        key = ask_column(df, "请选择聚合键字段：")
        if key is None:
            return
        value = ask_column(df, "请选择值字段：")
        if value is None:
            return
        delimiter = ask_choice("请选择分隔符：", DELIMITER_OPTIONS)
        connector = ask_text("请输入中间连接符（可留空）：", allow_empty=True)
        prefix = ask_text("请输入前缀文本（可留空）：", allow_empty=True)
        suffix = ask_text("请输入后缀文本（可留空）：", allow_empty=True)
        result = transformer.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
        detail = f"行转列 key={key}, value={value}, delimiter={delimiter!r}"
    else:
        columns = ask_columns(df, "请选择参与合并的字段（逗号分隔，输入 all 表示全部）：")
        if not columns:
            return
        connector = ask_text("请输入中间连接符（可留空）：", allow_empty=True)
        prefix = ask_text("请输入前缀文本（可留空）：", allow_empty=True)
        suffix = ask_text("请输入后缀文本（可留空）：", allow_empty=True)
        marking = ask_choice("请选择文本标记方式：", [
            ("不加标记", "none"), ("单引号 '", "single"), ("双引号 \"", "double")])
        result = transformer.column_to_row(df, columns, connector, prefix, suffix, marking)
        detail = f"列转行 columns={columns}, marking={marking}"
    print("转换结果预览：")
    print(result.head(PREVIEW_ROWS).to_string(index=False))
    name = f"{ds.name}_转换结果"
    session.add_dataset(Dataset(name, result, ds.source))
    session.set_current(name)
    session.log("行列转换", "成功", detail)
    print(f"转换结果已保存为新数据集：{name}")


def menu_format(session: Session) -> None:
    _run_submenu(session, "数据格式操作", [
        ("设置格式规则（小数位、数值格式、日期格式、字符串处理）", _set_format_rule),
        ("枚举值替换", _enum_mapping),
        ("将格式规则应用到当前数据集", _apply_format_rule),
        ("行列转换", _transform_data),
    ])


# ============================================================ 3. 数据内容清洗

@_safe
def _missing_stats(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    for key, value in dp.missing_summary(ds.df).items():
        print(f"  {key}：{value}")
    session.log("缺失值统计", "成功", ds.name)


@_safe
def _delete_missing(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    columns = None
    if ask_yes_no("是否仅考虑指定字段的缺失值？(y/n)："):
        columns = ask_columns(ds.df, "请选择字段（逗号分隔，all 表示全部）：")
        if not columns:
            return
    new_df = dp.delete_missing_rows(ds.df, columns)
    print(f"将删除 {len(ds.df) - len(new_df)} 条含缺失值的记录。")
    _commit_result(session, new_df, "删除缺失值记录", f"字段={columns or '全部'}")


@_safe
def _fill_missing(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    column = ask_column(ds.df, "请选择需要填充的数值字段：", numeric_only=True)
    if column is None:
        return
    method = ask_choice("请选择填充方式：", [
        ("均值", "mean"), ("中位数", "median"), ("众数", "mode"), ("自定义值", "custom")])
    if method == "custom":
        value = ask_float("请输入自定义填充值：")
        method = f"custom:{value}"
    new_df = dp.handle_missing_values_fill(ds.df, column, method)
    _commit_result(session, new_df, "缺失值填充", f"字段={column}, 方法={method}")


@_safe
def _iqr_detect(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    column = ask_column(ds.df, "请选择需要检测异常值的数值字段：", numeric_only=True)
    if column is None:
        return
    lower, upper = analysis.iqr_bounds(ds.df, column)
    outliers = analysis.detect_outliers_iqr(ds.df, column)
    print(f"IQR 下界：{lower:.4f}，上界：{upper:.4f}")
    print(f"检测到异常值记录：{len(outliers)} 条")
    if not outliers.empty:
        print(outliers.head(PREVIEW_ROWS).to_string())
    session.log("IQR异常值检测", "成功", f"字段={column}, 异常值数={len(outliers)}")


@_safe
def _handle_outliers(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    column = ask_column(ds.df, "请选择需要处理异常值的数值字段：", numeric_only=True)
    if column is None:
        return
    handling = ask_choice("请选择异常值处理方式：", [
        ("标记（新增是否异常列）", "mark"), ("截断至 IQR 边界", "clip"),
        ("替换为中位数", "median"), ("删除异常记录", "remove")])
    new_df = dp.handle_outliers(ds.df, column, handling)
    _commit_result(session, new_df, "异常值处理", f"字段={column}, 方式={handling}")


@_safe
def _zscore(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    column = ask_column(ds.df, "请选择需要进行 Z-score 标准化的数值字段：", numeric_only=True)
    if column is None:
        return
    threshold = ask_float("请输入 Z-score 异常阈值（大于 0，如 3）：", 0, min_exclusive=True)
    new_df = dp.zscore_normalize(ds.df, column, threshold)
    _commit_result(session, new_df, "Z-score标准化", f"字段={column}, 阈值={threshold}")


def menu_clean(session: Session) -> None:
    _run_submenu(session, "数据内容清洗", [
        ("缺失值统计（按记录）", _missing_stats),
        ("删除含缺失值的记录", _delete_missing),
        ("缺失值填充（仅数值字段）", _fill_missing),
        ("IQR 异常值检测", _iqr_detect),
        ("异常值处理（标记/截断/替换/删除）", _handle_outliers),
        ("Z-score 标准化", _zscore),
    ])


# ============================================================ 4. 统计分析

@_safe
def _descriptive(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    column = ask_column(ds.df, "请选择需要统计的字段：")
    if column is None:
        return
    stats = analysis.get_descriptive_stats(ds.df, column)
    print(f"\n字段 '{column}' 描述性统计：")
    for key, value in stats.items():
        if isinstance(value, dict):
            print(f"  {key}：")
            for sub_key, sub_value in value.items():
                print(f"    {sub_key}：{sub_value}")
        else:
            print(f"  {key}：{value}")
    session.log("描述性统计", "成功", column)
    _offer_snapshot(session, _stats_to_frame(stats), f"描述统计_{column}")


@_safe
def _frequency(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    column = ask_column(ds.df, "请选择数值字段：", numeric_only=True)
    if column is None:
        return
    method = ask_choice("请选择分箱方式：", [
        ("等宽分箱", "equal_width"), ("等频分箱", "equal_frequency")])
    bins = ask_int("请输入分箱数量（2-100，默认10）：", 2, 100, default=10)
    table = analysis.frequency_distribution(ds.df, column, method, bins)
    print(table.to_string(index=False))
    session.log("频数分布", "成功", f"字段={column}, 方式={method}, 分箱数={bins}")
    _offer_snapshot(session, table, f"频数分布_{column}")


@_safe
def _correlation(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    columns = ask_columns(ds.df, "请选择参与相关分析的数值字段（至少2个，逗号分隔）：", numeric_only=True)
    if len(columns) < 2:
        show_error("相关分析至少需要两个数值字段。")
        return
    method = ask_choice("请选择相关系数方法：", [
        ("Pearson（皮尔逊）", "pearson"), ("Spearman（斯皮尔曼）", "spearman")])
    matrix = analysis.correlation_matrix(ds.df, columns, method)
    print(matrix.round(4).to_string())
    session.log("相关系数计算", "成功", f"方法={method}, 字段={columns}")
    frame = matrix.round(6).rename_axis("字段").reset_index()
    _offer_snapshot(session, frame, f"相关系数_{method}")


@_safe
def _analysis_metadata(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    _print_metadata(ds.df)


def menu_analysis(session: Session) -> None:
    _run_submenu(session, "统计分析", [
        ("字段元数据", _analysis_metadata),
        ("描述性统计", _descriptive),
        ("数据分布分析（频数分布）", _frequency),
        ("字段相关系数", _correlation),
    ])


# ============================================================ 5. 数据拆分与导出

def _default_path(name: str, suffix: str) -> str:
    return os.path.join(OUTPUT_DIR, f"{_safe_file_name(name)}{suffix}")


def _with_extension(path: str, extension: str) -> str:
    return path if path.lower().endswith(extension) else path + extension


@_safe
def _export_excel(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    default = _default_path(ds.name, ".xlsx")
    path = _with_extension(ask_text(f"请输入导出路径（默认：{default}）：", default=default), ".xlsx")
    rule = session.formatting_rule if ask_yes_no("是否应用已配置的格式化规则？(y/n)：") else None
    exporter.export_excel(ds.df, path, rule)
    print(f"已导出：{os.path.abspath(path)}")
    session.log("导出Excel", "成功", path, path)


@_safe
def _export_split_excel(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    field = ask_column(ds.df, "请选择拆分字段：")
    if field is None:
        return
    distinct = int(ds.df[field].dropna().nunique())
    if distinct > 200 and not ask_yes_no(f"拆分将生成 {distinct} 个工作表，是否继续？(y/n)："):
        return
    default = _default_path(f"{ds.name}_按{field}拆分", ".xlsx")
    path = _with_extension(ask_text(f"请输入导出路径（默认：{default}）：", default=default), ".xlsx")
    rule = session.formatting_rule if ask_yes_no("是否应用已配置的格式化规则？(y/n)：") else None
    mapping = exporter.export_split_excel(ds.df, field, path, rule)
    print("拆分结果（字段值 -> 工作表名）：")
    for value, sheet in mapping.items():
        print(f"  {value} -> {sheet}")
    print(f"已导出：{os.path.abspath(path)}")
    session.log("按字段拆分导出Excel", "成功", f"字段={field}, 工作表数={len(mapping)}", path)


@_safe
def _export_split_csv(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    field = ask_column(ds.df, "请选择拆分字段：")
    if field is None:
        return
    default = _default_path(f"{ds.name}_按{field}拆分_csv", "")
    directory = ask_text(f"请输入导出目录（默认：{default}）：", default=default)
    delimiter = ask_choice("请选择 CSV 分隔符：", DELIMITER_OPTIONS)
    encoding = ask_text("请输入文件编码（默认 utf-8-sig）：", default="utf-8-sig")
    rule = session.formatting_rule if ask_yes_no("是否应用已配置的格式化规则？(y/n)：") else None
    paths = exporter.export_split_csv(ds.df, field, directory, delimiter, encoding, rule)
    print(f"已批量导出 {len(paths)} 个 CSV 文件到：{os.path.abspath(directory)}")
    session.log("按字段拆分批量导出CSV", "成功", f"字段={field}, 文件数={len(paths)}", directory)


@_safe
def _export_csv(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    default = _default_path(ds.name, ".csv")
    path = _with_extension(ask_text(f"请输入导出路径（默认：{default}）：", default=default), ".csv")
    delimiter = ask_choice("请选择 CSV 分隔符：", DELIMITER_OPTIONS)
    encoding = ask_text("请输入文件编码（默认 utf-8-sig）：", default="utf-8-sig")
    rule = session.formatting_rule if ask_yes_no("是否应用已配置的格式化规则？(y/n)：") else None
    exporter.export_csv(ds.df, path, delimiter, encoding, rule)
    print(f"已导出：{os.path.abspath(path)}")
    session.log("导出CSV", "成功", path, path)


def menu_export(session: Session) -> None:
    _run_submenu(session, "数据拆分与导出", [
        ("导出当前数据集为 Excel", _export_excel),
        ("按字段拆分并导出为 Excel（每个字段值一个工作表）", _export_split_excel),
        ("按字段拆分并批量导出 CSV", _export_split_csv),
        ("导出当前数据集为 CSV", _export_csv),
    ])


# ============================================================ 6. 操作历史

@_safe
def _view_history(session: Session) -> None:
    print(f"本次会话开始时间：{session.start_time:%Y-%m-%d %H:%M:%S}")
    if not session.operations:
        print("暂无操作记录。")
        return
    for idx, rec in enumerate(session.operations, 1):
        print(f"  {idx}. {rec.timestamp:%H:%M:%S} | {rec.operation_type} | {rec.status} | {rec.detail}")


@_safe
def _save_snapshot(session: Session) -> None:
    ds = _require_dataset(session)
    if ds is None:
        return
    label = ask_text(f"请输入快照名称（默认：{ds.name}）：", default=ds.name)
    snapshot = session.save_snapshot(ds.df, label)
    print(f"快照已保存：{snapshot.file_path}")


@_safe
def _list_snapshots(session: Session) -> None:
    if not session.snapshots:
        print("暂无已保存的快照。")
        return
    for idx, snap in enumerate(session.snapshots, 1):
        print(f"  {idx}. {snap.saved_at:%Y-%m-%d %H:%M:%S} | {snap.label} | {snap.file_path}")


@_safe
def _load_snapshot(session: Session) -> None:
    if not session.snapshots:
        show_error("暂无已保存的快照。")
        return
    _list_snapshots(session)
    idx = ask_int(f"请选择要加载的快照编号（1-{len(session.snapshots)}）：",
                  1, len(session.snapshots)) - 1
    dataset = session.load_snapshot(idx)
    print(f"快照已加载为当前数据集：{dataset.name}（{dataset.row_count} 行 × {dataset.column_count} 列）")


def menu_history(session: Session) -> None:
    _run_submenu(session, "操作历史", [
        ("查看本次会话操作记录", _view_history),
        ("保存当前数据为结果快照", _save_snapshot),
        ("查看已保存的快照列表", _list_snapshots),
        ("加载快照为当前数据集", _load_snapshot),
    ])


# ============================================================ 应用主循环

HANDLERS = {1: menu_import, 2: menu_format, 3: menu_clean,
            4: menu_analysis, 5: menu_export, 6: menu_history}


def run_app(session: Session) -> None:
    pending: Optional[int] = None
    while True:
        try:
            if pending is None:
                _show_main_menu(session)
                choice = ask_int("请选择功能编号：", 0, 6)
                if choice == 0:
                    return
                pending = choice
            target = pending
            pending = None
            HANDLERS[target](session)
        except SwitchMenu as switch:
            pending = switch.target or None
