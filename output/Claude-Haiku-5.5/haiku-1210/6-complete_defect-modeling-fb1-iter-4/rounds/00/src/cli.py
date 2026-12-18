"""命令行交互界面：主菜单、输入校验、各功能流程与会话状态管理。"""

from __future__ import annotations

import datetime as dt
import os
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import pandas as pd

from analysis import (
    compute_correlation,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
    handle_outliers,
    iqr_bounds,
    zscore_normalize,
)
from data_io import (
    CATEGORICAL,
    DATE,
    NUMERICAL,
    DataImportError,
    Workbook,
    get_field_metadata,
    infer_data_type,
    load_sheets,
    open_workbook,
    preview_rows,
)
from data_processor import (
    FormattingRule,
    delete_missing_rows,
    format_numeric_column,
    handle_missing_values_fill,
    load_mapping_table,
    missing_value_statistics,
    process_strings,
    replace_enum_values,
    standardize_dates,
)
from history import OperationHistory
from splitter import export_split, split_by_field
from transformer import TransformationConfig, column_to_row, row_to_column


@dataclass
class MenuItem:
    """主菜单条目。"""

    label: str
    commandKey: str


@dataclass
class MainMenu:
    """主菜单。"""

    title: str
    items: List[MenuItem] = field(default_factory=list)


@dataclass
class UserSession:
    """用户会话与工作状态。"""

    sessionId: str
    startTime: dt.datetime
    history: OperationHistory
    workbook: Optional[Workbook] = None
    sheets: Dict[str, pd.DataFrame] = field(default_factory=dict)
    activeSheet: Optional[str] = None
    dataset: Optional[pd.DataFrame] = None
    previewRows: int = 5
    formattingRule: FormattingRule = field(default_factory=FormattingRule)
    mappingTable: Optional[dict] = None
    mappingPath: str = ""


class SwitchSection(Exception):
    """用于在任意输入处直接切换功能（#1~#6）、返回主菜单（#m）或退出（#q）。"""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


TYPE_LABELS = {NUMERICAL: "数值", CATEGORICAL: "分类", DATE: "日期"}

MAIN_MENU_ITEMS = [
    MenuItem("数据导入", "import"),
    MenuItem("数据格式操作", "format"),
    MenuItem("数据内容清洗", "clean"),
    MenuItem("统计分析", "analysis"),
    MenuItem("数据拆分与导出", "split"),
    MenuItem("操作历史", "history"),
]
SECTION_BY_NUMBER = {str(i): item.commandKey for i, item in enumerate(MAIN_MENU_ITEMS, 1)}

IMPORT_OPTIONS = [
    ("1", "选择并打开 Excel 文件"),
    ("2", "选择工作表"),
    ("3", "批量导入全部工作表"),
    ("4", "数据预览"),
    ("5", "查看字段元数据"),
]
FORMAT_OPTIONS = [
    ("1", "行列转换（行转列 / 列转行）"),
    ("2", "枚举值替换（映射表）"),
    ("3", "数值格式化"),
    ("4", "日期标准化"),
    ("5", "字符串处理"),
    ("6", "查看当前格式化规则"),
]
CLEAN_OPTIONS = [
    ("1", "缺失值统计（按字段与记录）"),
    ("2", "删除缺失值记录"),
    ("3", "填充缺失值"),
    ("4", "IQR 异常值检测"),
    ("5", "异常值处理（标记/截断/替换/删除）"),
    ("6", "Z-score 标准化"),
]
ANALYSIS_OPTIONS = [
    ("1", "描述性统计"),
    ("2", "频数分布（等宽/等频分箱）"),
    ("3", "相关系数（Pearson/Spearman）"),
]
HISTORY_OPTIONS = [
    ("1", "查看操作历史"),
    ("2", "保存当前数据集为结果文件"),
    ("3", "加载历史结果文件并显示"),
]
DATE_FORMAT_OPTIONS = [
    ("1", "%Y-%m-%d（如 2024-01-31）"),
    ("2", "%Y/%m/%d（如 2024/01/31）"),
    ("3", "%Y年%m月%d日（如 2024年01月31日）"),
    ("4", "%d/%m/%Y（如 31/01/2024）"),
    ("5", "%Y%m%d（如 20240131）"),
]
NUMBER_FORMAT_OPTIONS = [
    ("1", "固定小数位（如 12.35）"),
    ("2", "百分比（如 12.35%）"),
    ("3", "科学计数法（如 1.23e+01）"),
]
STRING_OPTIONS = [
    ("1", "转换为大写"),
    ("2", "转换为小写"),
    ("3", "首字母大写"),
    ("4", "去除首尾空格"),
    ("5", "去除所有空格"),
    ("6", "过滤特殊字符（保留字母、数字、汉字与下划线）"),
]
FILL_OPTIONS = [
    ("1", "均值（数值字段）"),
    ("2", "中位数（数值字段）"),
    ("3", "众数"),
    ("4", "向前填充"),
    ("5", "向后填充"),
    ("6", "自定义常量"),
]
OUTLIER_OPTIONS = [
    ("1", "标记异常值（新增标记列）"),
    ("2", "截断为边界值"),
    ("3", "替换为中位数"),
    ("4", "删除异常值所在记录"),
]
MARKING_OPTIONS = [
    ("1", "单引号 'value'"),
    ("2", "双引号 \"value\""),
    ("3", "不标记"),
]


# ---------------------------------------------------------------------------
# 基础输入函数（含输入校验与中文提示）
# ---------------------------------------------------------------------------

def ask(prompt: str) -> str:
    """读取一行输入；支持 #1~#6、#m、#q 全局跳转指令。"""
    while True:
        raw = input(prompt).strip()
        if not raw.startswith("#"):
            return raw
        code = raw[1:].strip().lower()
        if code == "q":
            raise SwitchSection("quit")
        if code == "m":
            raise SwitchSection("main")
        if code in SECTION_BY_NUMBER:
            raise SwitchSection(SECTION_BY_NUMBER[code])
        print("无效的跳转指令。可用：#1~#6 直接切换功能，#m 返回主菜单，#q 退出。")


def ask_yes_no(prompt: str) -> bool:
    while True:
        raw = ask(f"{prompt}（y/n）：").lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y 或 n。")


def ask_int(
    prompt: str,
    minimum: int,
    maximum: int,
    default: Optional[int] = None,
    allow_back: bool = False,
) -> Optional[int]:
    """读取整数并校验范围；allow_back=True 时输入 0 返回 None。"""
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        if allow_back and raw == "0":
            return None
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if not minimum <= value <= maximum:
            print(f"输入超出范围，请输入 {minimum} 到 {maximum} 之间的整数。")
            continue
        return value


def select_option(title: str, options: Sequence[Tuple[str, str]]) -> Optional[str]:
    """显示功能菜单并返回所选编号；输入 0 返回 None。"""
    print(f"\n===== {title} =====")
    for num, label in options:
        print(f"  {num}. {label}")
    print("  0. 返回上级菜单")
    valid = {num for num, _ in options}
    while True:
        raw = ask("请输入功能编号：")
        if raw == "0":
            return None
        if raw in valid:
            return raw
        print("输入无效，请输入列表中的编号。")


def ensure_data(session: UserSession) -> bool:
    if session.dataset is None:
        print("尚未导入数据，请先在【数据导入】中打开 Excel 文件。")
        return False
    return True


def ask_column(df: pd.DataFrame, prompt: str, types: Optional[Sequence[str]] = None) -> Optional[str]:
    """选择单个字段；输入 0 返回 None。"""
    candidates = [c for c in df.columns if types is None or infer_data_type(df[c]) in types]
    if not candidates:
        print("当前数据中没有符合条件的字段。")
        return None
    print("可选字段：")
    for index, column in enumerate(candidates, 1):
        label = TYPE_LABELS[infer_data_type(df[column])]
        rate = df[column].isna().mean()
        print(f"  {index}. {column}（{label}，缺失率 {rate:.1%}）")
    print("  0. 返回上级")
    while True:
        raw = ask(prompt)
        if raw == "0":
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(candidates):
            return candidates[int(raw) - 1]
        if raw in candidates:
            return raw
        print("输入无效，请输入字段编号或字段名称。")


def ask_columns(df: pd.DataFrame, prompt: str) -> Optional[List[str]]:
    """选择多个字段（逗号分隔的编号或名称）；输入 0 返回 None。"""
    all_columns = list(df.columns)
    print("可选字段：")
    for index, column in enumerate(all_columns, 1):
        print(f"  {index}. {column}")
    print("  0. 返回上级")
    while True:
        raw = ask(prompt)
        if raw == "0":
            return None
        tokens = [t.strip() for t in raw.replace("，", ",").split(",") if t.strip()]
        if not tokens:
            print("请至少选择一个字段。")
            continue
        selected: List[str] = []
        valid = True
        for token in tokens:
            if token.isdigit() and 1 <= int(token) <= len(all_columns):
                name = all_columns[int(token) - 1]
            elif token in all_columns:
                name = token
            else:
                valid = False
                break
            if name not in selected:
                selected.append(name)
        if valid:
            return selected
        print("包含无效的字段编号或名称，请重新输入。")


def set_dataset(session: UserSession, df: pd.DataFrame) -> None:
    session.dataset = df
    if session.activeSheet is not None:
        session.sheets[session.activeSheet] = df


def finish_operation(
    session: UserSession, result: pd.DataFrame, op_name: str, allow_replace: bool = False
) -> None:
    """展示操作结果，并可选择替换当前数据集或保存为文件。"""
    print(f"\n【{op_name}】结果预览（前 10 行，共 {len(result)} 行）：")
    print(result.head(10).to_string(index=False))
    if allow_replace and ask_yes_no("是否用该结果替换当前数据集"):
        set_dataset(session, result)
        print("当前数据集已更新。")
    if ask_yes_no("是否将结果保存为文件"):
        path = session.history.save_result(result, op_name)
        print(f"结果已保存：{path}")
    else:
        session.history.record(op_name)


def _activate_sheets(session: UserSession, names: Sequence[str]) -> None:
    if session.workbook is None:
        print("请先选择并打开 Excel 文件。")
        return
    try:
        loaded = load_sheets(session.workbook, names)
    except DataImportError as exc:
        print(f"导入失败：{exc}")
        return
    session.sheets.update(loaded)
    session.activeSheet = names[0]
    session.dataset = session.sheets[names[0]]
    rows, cols = session.dataset.shape
    print(f"当前工作表：{names[0]}，共 {rows} 行 × {cols} 列。")
    if len(names) > 1:
        print("已批量导入工作表：" + "、".join(names))


# ---------------------------------------------------------------------------
# 数据导入
# ---------------------------------------------------------------------------

def open_file_action(session: UserSession) -> None:
    path = ask("请输入 Excel 文件路径（.xlsx/.xls）：")
    if not path:
        print("文件路径不能为空。")
        return
    try:
        workbook = open_workbook(path)
    except DataImportError as exc:
        print(f"导入失败：{exc}")
        return
    session.workbook = workbook
    session.sheets = {}
    print(f"文件 {workbook.fileName} 共包含 {workbook.sheetCount} 个工作表：")
    for index, name in enumerate(workbook.sheetNames, 1):
        print(f"  {index}. {name}")
    _activate_sheets(session, [workbook.sheetNames[0]])


def select_sheet_action(session: UserSession) -> None:
    if session.workbook is None:
        print("请先选择并打开 Excel 文件。")
        return
    names = session.workbook.sheetNames
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    number = ask_int("请输入工作表编号（0 返回）：", 1, len(names), allow_back=True)
    if number is None:
        return
    name = names[number - 1]
    if name in session.sheets:
        session.activeSheet = name
        session.dataset = session.sheets[name]
        print(f"已切换到工作表：{name}")
    else:
        _activate_sheets(session, [name])


def import_all_action(session: UserSession) -> None:
    if session.workbook is None:
        print("请先选择并打开 Excel 文件。")
        return
    _activate_sheets(session, session.workbook.sheetNames)


def preview_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    n = ask_int(
        f"请输入预览行数（当前 {session.previewRows}，回车保持不变，0 返回）：",
        1,
        1000,
        default=session.previewRows,
        allow_back=True,
    )
    if n is None:
        return
    session.previewRows = n
    print(preview_rows(session.dataset, n).to_string())


def metadata_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    print(f"\n{'字段名':<20}{'数据类型':<10}{'缺失率':>10}")
    for item in get_field_metadata(session.dataset):
        print(f"{item.name:<20}{TYPE_LABELS[item.dataType]:<10}{item.missingRate:>10.2%}")
    rows, cols = session.dataset.shape
    print(f"共 {rows} 条记录，{cols} 个字段。")


def import_section(session: UserSession) -> None:
    actions = {
        "1": open_file_action,
        "2": select_sheet_action,
        "3": import_all_action,
        "4": preview_action,
        "5": metadata_action,
    }
    while True:
        choice = select_option("数据导入", IMPORT_OPTIONS)
        if choice is None:
            return
        actions[choice](session)


# ---------------------------------------------------------------------------
# 数据格式操作
# ---------------------------------------------------------------------------

def transform_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    mode_choice = select_option(
        "行列转换模式",
        [("1", "行转列（按关键字段聚合值字段）"), ("2", "列转行（逐行拼接所选字段）")],
    )
    if mode_choice is None:
        return
    delimiter = ask("请输入分隔符（回车默认为逗号）：") or ","
    connector = ask("请输入中间连接符（可留空）：")
    prefix = ask("请输入前缀文本（可留空）：")
    suffix = ask("请输入后缀文本（可留空）：")
    df = session.dataset

    if mode_choice == "1":
        key = ask_column(df, "请选择关键字段编号或名称：")
        if key is None:
            return
        value = ask_column(df, "请选择值字段编号或名称：")
        if value is None:
            return
        config = TransformationConfig(
            mode="row_to_column",
            delimiter=delimiter,
            connector=connector,
            prefix=prefix,
            suffix=suffix,
        )
        try:
            result = row_to_column(df, key, value, config)
        except ValueError as exc:
            print(f"转换失败：{exc}")
            return
        finish_operation(session, result, "行转列", allow_replace=True)
    else:
        marking_choice = select_option("文本标记方式", MARKING_OPTIONS)
        if marking_choice is None:
            return
        columns = ask_columns(df, "请输入需要拼接的字段编号或名称（逗号分隔）：")
        if not columns:
            return
        config = TransformationConfig(
            mode="column_to_row",
            delimiter=delimiter,
            connector=connector,
            prefix=prefix,
            suffix=suffix,
            textMarking={"1": "single", "2": "double", "3": "none"}[marking_choice],
        )
        try:
            result = column_to_row(df, columns, config)
        except ValueError as exc:
            print(f"转换失败：{exc}")
            return
        finish_operation(session, result, "列转行", allow_replace=True)


def enum_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    path = ask("请输入映射表路径（.xlsx/.xls/.csv，首列为原值，次列为替换值）：")
    if not path:
        print("映射表路径不能为空。")
        return
    try:
        mapping = load_mapping_table(path)
    except (DataImportError, ValueError) as exc:
        print(f"映射表加载失败：{exc}")
        return
    column = ask_column(session.dataset, "请选择要进行枚举替换的字段：")
    if column is None:
        return
    session.mappingTable = mapping
    session.mappingPath = path
    session.formattingRule.enumReplacementEnabled = True
    print(f"已加载映射规则 {len(mapping)} 条。")
    result = replace_enum_values(session.dataset, column, mapping)
    finish_operation(session, result, "枚举值替换", allow_replace=True)


def number_format_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session.dataset, "请选择数值字段编号或名称：", types=[NUMERICAL])
    if column is None:
        return
    decimals = ask_int("请输入小数位数（0-10，回车默认 2）：", 0, 10, default=2)
    if decimals is None:
        return
    choice = select_option("数值格式", NUMBER_FORMAT_OPTIONS)
    if choice is None:
        return
    number_format = {"1": "fixed", "2": "percent", "3": "scientific"}[choice]
    try:
        result = format_numeric_column(session.dataset, column, decimals, number_format)
    except ValueError as exc:
        print(f"格式化失败：{exc}")
        return
    session.formattingRule.decimalPlaces = decimals
    session.formattingRule.numberFormat = number_format
    if number_format != "fixed":
        print("提示：百分比与科学计数法结果为文本，后续数值统计可能不适用该字段。")
    finish_operation(session, result, "数值格式化", allow_replace=True)


def date_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session.dataset, "请选择日期字段编号或名称：", types=[DATE, CATEGORICAL])
    if column is None:
        return
    choice = select_option("日期格式", DATE_FORMAT_OPTIONS)
    if choice is None:
        return
    date_format = {"1": "%Y-%m-%d", "2": "%Y/%m/%d", "3": "%Y年%m月%d日", "4": "%d/%m/%Y", "5": "%Y%m%d"}[choice]
    try:
        result = standardize_dates(session.dataset, column, date_format)
    except ValueError as exc:
        print(f"日期标准化失败：{exc}")
        return
    session.formattingRule.dateFormat = date_format
    finish_operation(session, result, "日期标准化", allow_replace=True)


def string_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session.dataset, "请选择字符串字段编号或名称：", types=[CATEGORICAL])
    if column is None:
        return
    choice = select_option("字符串处理方式", STRING_OPTIONS)
    if choice is None:
        return
    mode = {"1": "upper", "2": "lower", "3": "title", "4": "trim", "5": "remove_spaces", "6": "filter_special"}[choice]
    result = process_strings(session.dataset, column, mode)
    session.formattingRule.stringProcessingMode = mode
    finish_operation(session, result, "字符串处理", allow_replace=True)


def show_rule_action(session: UserSession) -> None:
    rule = session.formattingRule
    print("\n当前格式化规则：")
    print(f"  枚举值替换：{'启用' if rule.enumReplacementEnabled else '未启用'}")
    print(f"  映射表：{session.mappingPath or '未设置'}")
    print(f"  小数位数：{rule.decimalPlaces}")
    print(f"  数值格式：{rule.numberFormat}")
    print(f"  日期格式：{rule.dateFormat}")
    print(f"  字符串处理：{rule.stringProcessingMode}")


def format_section(session: UserSession) -> None:
    actions = {
        "1": transform_action,
        "2": enum_action,
        "3": number_format_action,
        "4": date_action,
        "5": string_action,
        "6": show_rule_action,
    }
    while True:
        choice = select_option("数据格式操作", FORMAT_OPTIONS)
        if choice is None:
            return
        actions[choice](session)


# ---------------------------------------------------------------------------
# 数据内容清洗
# ---------------------------------------------------------------------------

def missing_stats_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    stats = missing_value_statistics(session.dataset)
    print(f"\n{'字段名':<20}{'缺失数':>10}{'缺失率':>10}")
    for row in stats["by_field"].itertuples(index=False):
        print(f"{row.field:<20}{row.missing_count:>10}{row.missing_rate:>10.2%}")
    record = stats["by_record"]
    print(f"存在缺失值的记录：{record['count']} 条，占比 {record['rate']:.2%}（共 {record['total']} 条）")


def delete_missing_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    scope_single = ask_yes_no("是否仅针对某个字段删除缺失记录（否则检查所有字段）")
    subset = None
    if scope_single:
        column = ask_column(session.dataset, "请选择字段编号或名称：")
        if column is None:
            return
        subset = [column]
    result = delete_missing_rows(session.dataset, subset)
    removed = len(session.dataset) - len(result)
    print(f"已删除 {removed} 条含缺失值的记录。")
    finish_operation(session, result, "删除缺失值记录", allow_replace=True)


def fill_missing_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session.dataset, "请选择需要填充的字段编号或名称：")
    if column is None:
        return
    if session.dataset[column].isna().sum() == 0:
        print("该字段没有缺失值，无需填充。")
        return
    choice = select_option("填充方式", FILL_OPTIONS)
    if choice is None:
        return
    if choice == "6":
        method = ask("请输入填充常量：")
        if not method:
            print("填充常量不能为空。")
            return
    else:
        method = {"1": "mean", "2": "median", "3": "mode", "4": "ffill", "5": "bfill"}[choice]
    try:
        result = handle_missing_values_fill(session.dataset, column, method)
    except ValueError as exc:
        print(f"填充失败：{exc}")
        return
    finish_operation(session, result, "填充缺失值", allow_replace=True)


def outlier_detect_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session.dataset, "请选择数值字段编号或名称：", types=[NUMERICAL])
    if column is None:
        return
    try:
        bounds = iqr_bounds(session.dataset, column)
        outliers = detect_outliers_iqr(session.dataset, column)
    except ValueError as exc:
        print(f"异常值检测失败：{exc}")
        return
    print(f"\nQ1 = {bounds['q1']:.4f}，Q3 = {bounds['q3']:.4f}，IQR = {bounds['iqr']:.4f}")
    print(f"异常值下界 = {bounds['lower']:.4f}，上界 = {bounds['upper']:.4f}")
    total = len(session.dataset)
    print(f"检测到异常值 {len(outliers)} 条，占比 {len(outliers) / total:.2%}" if total else "数据为空。")
    if not outliers.empty:
        print(outliers.head(20).to_string())
    session.history.record("IQR异常值检测")


def outlier_handle_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session.dataset, "请选择数值字段编号或名称：", types=[NUMERICAL])
    if column is None:
        return
    choice = select_option("异常值处理方式", OUTLIER_OPTIONS)
    if choice is None:
        return
    handling = {"1": "mark", "2": "clip", "3": "median", "4": "remove"}[choice]
    try:
        result = handle_outliers(session.dataset, column, handling)
    except ValueError as exc:
        print(f"异常值处理失败：{exc}")
        return
    finish_operation(session, result, "异常值处理", allow_replace=True)


def zscore_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session.dataset, "请选择数值字段编号或名称：", types=[NUMERICAL])
    if column is None:
        return
    try:
        result = zscore_normalize(session.dataset, column)
    except ValueError as exc:
        print(f"Z-score 标准化失败：{exc}")
        return
    finish_operation(session, result, "Z-score标准化", allow_replace=True)


def clean_section(session: UserSession) -> None:
    actions = {
        "1": missing_stats_action,
        "2": delete_missing_action,
        "3": fill_missing_action,
        "4": outlier_detect_action,
        "5": outlier_handle_action,
        "6": zscore_action,
    }
    while True:
        choice = select_option("数据内容清洗", CLEAN_OPTIONS)
        if choice is None:
            return
        actions[choice](session)


# ---------------------------------------------------------------------------
# 统计分析
# ---------------------------------------------------------------------------

def descriptive_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session.dataset, "请选择字段编号或名称：")
    if column is None:
        return
    try:
        stats = get_descriptive_stats(session.dataset, column)
    except ValueError as exc:
        print(f"统计失败：{exc}")
        return
    print(f"\n字段“{column}”描述性统计：")
    if "mean" in stats:
        print(f"  均值：{stats['mean']:.4f}")
        print(f"  中位数：{stats['median']:.4f}")
        print(f"  标准差：{stats['std']:.4f}")
        print(f"  极差：{stats['range']:.4f}")
        print(f"  25% 分位数（Q1）：{stats['quartiles']['25%']:.4f}")
        print(f"  75% 分位数（Q3）：{stats['quartiles']['75%']:.4f}")
    else:
        print(f"  唯一值数量：{stats['unique_count']}")
        print(f"  众数：{stats['mode']}")
        print("  取值频数：")
        for value, count in stats["counts"].items():
            print(f"    {value}：{count}（{stats['frequencies'][value]:.2%}）")
    session.history.record("描述性统计")


def frequency_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session.dataset, "请选择数值字段编号或名称：", types=[NUMERICAL])
    if column is None:
        return
    choice = select_option("分箱方式", [("1", "等宽分箱"), ("2", "等频分箱")])
    if choice is None:
        return
    method = "equal_width" if choice == "1" else "equal_frequency"
    bins = ask_int("请输入分箱数量（2-100，回车默认 10，0 返回）：", 2, 100, default=10, allow_back=True)
    if bins is None:
        return
    try:
        table = frequency_distribution(session.dataset, column, method, bins)
    except ValueError as exc:
        print(f"频数分布计算失败：{exc}")
        return
    print(table.to_string(index=False))
    finish_operation(session, table, "频数分布")


def correlation_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    first = ask_column(session.dataset, "请选择第一个数值字段：", types=[NUMERICAL])
    if first is None:
        return
    second = ask_column(session.dataset, "请选择第二个数值字段：", types=[NUMERICAL])
    if second is None:
        return
    choice = select_option("相关系数方法", [("1", "Pearson"), ("2", "Spearman")])
    if choice is None:
        return
    method = "pearson" if choice == "1" else "spearman"
    try:
        result = compute_correlation(session.dataset, first, second, method)
    except ValueError as exc:
        print(f"相关分析失败：{exc}")
        return
    print(f"{result.method.capitalize()} 相关系数（{first} 与 {second}）：{result.coefficient:.4f}")
    session.history.record("相关系数分析")


def analysis_section(session: UserSession) -> None:
    actions = {
        "1": descriptive_action,
        "2": frequency_action,
        "3": correlation_action,
    }
    while True:
        choice = select_option("统计分析", ANALYSIS_OPTIONS)
        if choice is None:
            return
        actions[choice](session)


# ---------------------------------------------------------------------------
# 数据拆分与导出
# ---------------------------------------------------------------------------

def split_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    df = session.dataset
    column = ask_column(df, "请选择用于拆分的分类字段编号或名称：", types=[CATEGORICAL])
    if column is None:
        return
    groups = split_by_field(df, column)
    names = list(groups.keys())
    print(f"共拆分为 {len(names)} 个分组：{'、'.join(names[:30])}{' ...' if len(names) > 30 else ''}")
    output_dir = ask("请输入导出目录（回车默认 output/split）：") or os.path.join("output", "split")
    apply_rule = ask_yes_no("导出时是否应用当前格式化规则")
    try:
        paths = export_split(
            df,
            column,
            output_dir,
            session.formattingRule if apply_rule else None,
            session.mappingTable if apply_rule else None,
        )
    except (OSError, ValueError, DataImportError) as exc:
        print(f"导出失败：{exc}")
        return
    for path in paths:
        print(f"  已导出：{path}")
    session.history.record("数据拆分导出", os.path.abspath(output_dir))
    print(f"共导出 {len(paths)} 个文件。")


def split_section(session: UserSession) -> None:
    while True:
        choice = select_option("数据拆分与导出", [("1", "按分类字段拆分并导出 Excel 文件")])
        if choice is None:
            return
        split_action(session)


# ---------------------------------------------------------------------------
# 操作历史
# ---------------------------------------------------------------------------

def history_view_action(session: UserSession) -> None:
    lines = session.history.list_entries()
    if not lines:
        print("暂无操作历史记录。")
        return
    print(f"\n共 {session.history.entry_count} 条操作历史：")
    for line in lines:
        print("  " + line)


def history_save_action(session: UserSession) -> None:
    if not ensure_data(session):
        return
    path = session.history.save_result(session.dataset, "保存当前数据集")
    print(f"结果已保存：{path}")


def history_load_action(session: UserSession) -> None:
    path = ask("请输入历史结果文件路径（.xlsx/.xls/.csv）：")
    if not path:
        print("文件路径不能为空。")
        return
    try:
        loaded = session.history.load_result(path)
    except DataImportError as exc:
        print(f"加载失败：{exc}")
        return
    print(loaded.head(10).to_string(index=False))
    if ask_yes_no("是否将加载的结果设为当前数据集"):
        session.activeSheet = session.activeSheet or "历史结果"
        set_dataset(session, loaded)
        print("当前数据集已更新。")
    session.history.record("加载历史结果", os.path.abspath(path))


def history_section(session: UserSession) -> None:
    actions = {
        "1": history_view_action,
        "2": history_save_action,
        "3": history_load_action,
    }
    while True:
        choice = select_option("操作历史", HISTORY_OPTIONS)
        if choice is None:
            return
        actions[choice](session)


# ---------------------------------------------------------------------------
# 主菜单与程序入口
# ---------------------------------------------------------------------------

SECTION_HANDLERS = {
    "import": import_section,
    "format": format_section,
    "clean": clean_section,
    "analysis": analysis_section,
    "split": split_section,
    "history": history_section,
}


def show_main_menu(session: UserSession) -> str:
    print("\n==============================")
    print("     数据预处理与分析工具")
    print("==============================")
    for index, item in enumerate(MAIN_MENU_ITEMS, 1):
        print(f"  {index}. {item.label}")
    print("  0. 退出程序")
    print("提示：任意输入处可输入 #1~#6 直接切换功能，#m 返回主菜单，#q 退出。")
    if session.dataset is not None:
        rows, cols = session.dataset.shape
        print(f"当前数据：{session.activeSheet}（{rows} 行 × {cols} 列）")
    while True:
        raw = ask("请选择功能编号：")
        if raw == "0":
            return "quit"
        if raw in SECTION_BY_NUMBER:
            return SECTION_BY_NUMBER[raw]
        print("输入无效，请输入菜单中的编号。")


def run() -> None:
    """程序主循环。"""
    session = UserSession(
        sessionId=uuid.uuid4().hex[:8],
        startTime=dt.datetime.now(),
        history=OperationHistory(),
    )
    print(f"欢迎使用命令行数据预处理与分析工具（会话 {session.sessionId}）")
    target: Optional[str] = None
    try:
        while True:
            try:
                if target is None:
                    target = show_main_menu(session)
                if target == "quit":
                    break
                if target == "main":
                    target = None
                    continue
                SECTION_HANDLERS[target](session)
                target = None
            except SwitchSection as switch:
                target = switch.target
    except (EOFError, KeyboardInterrupt):
        print("\n检测到退出信号，程序结束。")
    print("感谢使用，再见！")
