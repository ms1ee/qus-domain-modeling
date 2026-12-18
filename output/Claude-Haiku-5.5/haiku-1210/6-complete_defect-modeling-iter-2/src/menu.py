"""Interactive command-line menus and workflow orchestration."""

import os
from dataclasses import asdict
from datetime import datetime
from typing import Callable, List, Optional, Tuple

import pandas as pd

from src import analysis
from src import data_importer
from src import data_processor as dp
from src import exporter
from src.data_importer import DataFile
from src.state import Session, summarize_dataframe
from src.utils import (
    NavigateRequest,
    ask,
    ask_column,
    ask_column_list,
    ask_existing_file,
    ask_float,
    ask_int,
    ask_nonempty,
    ask_option,
    ask_yes_no,
    print_title,
)

DELIMITER_CHOICES = [
    (",", "逗号 ,"),
    (";", "分号 ;"),
    ("|", "竖线 |"),
    (" ", "空格"),
    ("\n", "换行"),
    ("\t", "制表符"),
    (None, "自定义分隔符"),
]

NAV_ALIASES = {"h": "6", "m": "m", "q": "0"}
MAIN_MENU_ITEMS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史"),
]

Action = Callable[[Session], None]


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def ask_delimiter() -> str:
    labels = [label for _, label in DELIMITER_CHOICES]
    index = ask_option("请选择分隔符：", labels)
    value = DELIMITER_CHOICES[index][0]
    if value is None:
        text = ask("请输入自定义分隔符：", strip=False)
        while text == "":
            print("输入错误：分隔符不能为空。")
            text = ask("请输入自定义分隔符：", strip=False)
        return text
    return value


def print_preview(df: pd.DataFrame, rows: int = 10) -> None:
    if df.empty:
        print("（结果为空）")
    else:
        print(df.head(rows).to_string(index=False))


def confirm_replace(session: Session, result: pd.DataFrame, operation: str) -> None:
    print_preview(result)
    if ask_yes_no("是否用该结果替换当前工作表数据？(y/n)", default=False):
        session.set_df(result)
        print("已替换当前工作表数据。")
    session.log(operation, summarize_dataframe(result))


def ask_record_index(session: Session) -> int:
    if not session.history:
        raise RuntimeError("当前没有历史记录")
    return ask_int(f"请输入记录编号（1-{len(session.history)}）：", 1, len(session.history)) - 1


def _require_file(session: Session) -> None:
    if session.data_file is None:
        raise RuntimeError("请先导入Excel文件（数据导入 → 选择Excel文件）")


def _ask_excel_path() -> str:
    while True:
        text = ask_nonempty("请输入Excel文件路径（.xlsx 或 .xls）：")
        try:
            return data_importer.validate_excel_path(text)
        except (ValueError, FileNotFoundError) as exc:
            print(f"输入错误：{exc}")


def run_action(action: Action, session: Session) -> None:
    """Run an action and report errors in Chinese without leaving the menu."""
    try:
        action(session)
    except (NavigateRequest, EOFError):
        raise
    except Exception as exc:  # noqa: BLE001 - keep the program running on user errors
        print(f"操作失败：{exc}")


def run_submenu(title: str, options: List[Tuple[str, str, Action]], session: Session) -> None:
    while True:
        print_title(title)
        for key, label, _ in options:
            print(f"  {key}. {label}")
        print("  0. 返回主菜单")
        print("提示：可输入 @编号 直接切换功能（如 @3），@m 返回主菜单。")
        choice = ask("请选择操作编号：")
        if choice == "0":
            return
        matched = [action for key, _, action in options if key == choice]
        if not matched:
            print("输入错误：请输入菜单中列出的操作编号。")
            continue
        run_action(matched[0], session)


# ---------------------------------------------------------------------------
# 1. Data import
# ---------------------------------------------------------------------------

def action_import_file(session: Session) -> None:
    path = _ask_excel_path()
    names = data_importer.list_worksheet_names(path)
    extension = os.path.splitext(path)[1].lower().lstrip(".")
    session.data_file = DataFile(filePath=path, fileFormat=extension, sheetCount=len(names))
    session.sheet_names = names
    print(f"文件 {os.path.basename(path)} 共包含 {len(names)} 个工作表：")
    for index, name in enumerate(names, start=1):
        print(f"  {index}. {name}")
    if ask_yes_no("是否立即批量导入全部工作表？(y/n)", default=False):
        session.load_sheets(path, names)
        print(f"已导入全部工作表，当前工作表：{session.current_sheet}")
    session.log("数据导入", f"文件：{path}；工作表数量：{len(names)}；名称：{', '.join(names)}")


def action_select_sheets(session: Session) -> None:
    _require_file(session)
    names = session.sheet_names
    print("可选工作表：")
    for index, name in enumerate(names, start=1):
        print(f"  {index}. {name}")
    while True:
        text = ask_nonempty("请输入要导入的工作表序号（多个用逗号分隔，如 1,3；输入 all 表示全部）：")
        try:
            selected = data_importer.parse_sheet_selection(text, names)
            break
        except ValueError as exc:
            print(f"输入错误：{exc}")
    session.load_sheets(session.data_file.filePath, selected)
    print(f"已导入工作表：{', '.join(selected)}；当前工作表：{session.current_sheet}")
    session.log("数据导入", f"导入工作表：{', '.join(selected)}")


def action_switch_sheet(session: Session) -> None:
    if not session.selected_sheets:
        raise RuntimeError("尚未导入任何工作表")
    index = ask_option("请选择当前工作表：", session.selected_sheets)
    session.set_current_sheet(session.selected_sheets[index])
    print(f"当前工作表已切换为：{session.current_sheet}")


def action_metadata(session: Session) -> None:
    df = session.get_df()
    print_title(f"工作表『{session.current_sheet}』元信息：{len(df)} 行 × {df.shape[1]} 列")
    rows = []
    for meta in data_importer.field_metadata(df):
        rows.append({
            "字段名称": meta["name"],
            "数据类型": data_importer.DATA_TYPE_LABELS[meta["dataType"]],
            "缺失比例": f"{meta['missingValueProportion']:.2%}",
        })
    table = pd.DataFrame(rows)
    text = table.to_string(index=False)
    print(text)
    session.log("数据元信息", text)


def action_preview(session: Session) -> None:
    df = session.get_df()
    n = ask_int(f"请输入预览行数（回车使用默认值 {session.preview_rows}）：", 1, 100000,
                default=session.preview_rows)
    print_title(f"数据预览（前 {n} 行）")
    print(data_importer.preview_rows(df, n).to_string(index=False))


def action_set_preview_rows(session: Session) -> None:
    session.preview_rows = ask_int("请输入新的默认预览行数（1-1000）：", 1, 1000)
    print(f"默认预览行数已设置为 {session.preview_rows}")


def action_restore_sheet(session: Session) -> None:
    session.reset_current_sheet()
    print(f"工作表『{session.current_sheet}』已恢复为原始数据。")
    session.log("恢复原始数据", f"工作表：{session.current_sheet}")


def menu_import(session: Session) -> None:
    options = [
        ("1", "选择Excel文件并查看工作表列表", action_import_file),
        ("2", "选择工作表（支持多选/批量导入）", action_select_sheets),
        ("3", "切换当前工作表", action_switch_sheet),
        ("4", "查看数据元信息", action_metadata),
        ("5", "数据预览", action_preview),
        ("6", "设置默认预览行数", action_set_preview_rows),
        ("7", "恢复当前工作表为原始数据", action_restore_sheet),
    ]
    run_submenu("数据导入", options, session)


# ---------------------------------------------------------------------------
# 2. Data format operations
# ---------------------------------------------------------------------------

def action_row_to_column(session: Session) -> None:
    df = session.get_df()
    key = ask_column(df, "请选择聚合关键字段（序号或名称）：")
    value = ask_column(df, "请选择需要合并的值字段（序号或名称）：")
    while value == key:
        print("输入错误：关键字段与值字段不能相同。")
        value = ask_column(df, "请选择需要合并的值字段（序号或名称）：")
    delimiter = ask_delimiter()
    connector = ask("请输入中间连接符（可留空）：", strip=False)
    prefix = ask("请输入前缀文本（可留空）：", strip=False)
    suffix = ask("请输入后缀文本（可留空）：", strip=False)
    result = dp.transform_row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    confirm_replace(session, result, "行转列")


def action_column_to_row(session: Session) -> None:
    df = session.get_df()
    column = ask_column(df, "请选择需要转换的字段（序号或名称）：")
    delimiter = ask_delimiter()
    connector = ask("请输入中间连接符（可留空）：", strip=False)
    prefix = ask("请输入前缀文本（可留空）：", strip=False)
    suffix = ask("请输入后缀文本（可留空）：", strip=False)
    mark_index = ask_option("请选择文本标记方式：", ["不加标记", "单引号 '", "双引号 \""])
    mark_mode = dp.TEXT_MARK_MODES[mark_index]
    row_by_row = ask_yes_no("是否逐行输出（每个值单独一行）？(y/n)", default=False)
    result = dp.transform_column_to_row(df, column, delimiter, connector, prefix, suffix,
                                        mark_mode, row_by_row)
    confirm_replace(session, result, "列转行")


def action_enum_replace(session: Session) -> None:
    df = session.get_df()
    column = ask_column(df, "请选择需要替换枚举值的字段（序号或名称）：")
    source = ask_option("请选择映射表来源：", ["从 CSV/Excel 映射文件读取", "手动输入映射关系"])
    if source == 0:
        path = ask_existing_file("请输入映射文件路径：")
        mapping = dp.load_mapping_file(path)
        session.format_rule.mapping_file_path = path
    else:
        text = ask_nonempty("请输入映射关系（格式：原值=新值，多组用分号分隔）：")
        mapping = dp.parse_mapping_text(text)
    result = dp.replace_enum_values(df, column, mapping)
    session.set_df(result)
    session.format_rule.enum_mappings[column] = mapping
    print(f"已完成枚举值替换，共 {len(mapping)} 组映射。")
    print_preview(result)
    session.log("枚举值替换", f"字段：{column}；映射组数：{len(mapping)}\n" + summarize_dataframe(result, 5))


def action_numeric_format(session: Session) -> None:
    df = session.get_df()
    column = ask_column(df, "请选择需要格式化的数值字段（序号或名称）：", numeric_only=True)
    decimal_places = ask_int("请输入小数位数（0-10，回车默认 2）：", 0, 10, default=2)
    format_index = ask_option("请选择数值格式：", ["普通小数", "百分比", "科学计数法"])
    number_format = dp.NUMBER_FORMATS[format_index]
    result = dp.format_numeric_column(df, column, decimal_places, number_format)
    session.set_df(result)
    rule = session.format_rule
    rule.decimal_places = decimal_places
    rule.number_format = number_format
    if column not in rule.numeric_columns:
        rule.numeric_columns.append(column)
    print_preview(result)
    session.log("数值格式化", f"字段：{column}；小数位：{decimal_places}；格式：{number_format}")


def _ask_date_format() -> str:
    choices = ["YYYY-MM-DD", "YYYY/MM/DD", "YYYY年MM月DD日", "自定义格式（strftime，如 %d/%m/%Y）"]
    index = ask_option("请选择日期输出格式：", choices)
    presets = ["%Y-%m-%d", "%Y/%m/%d", "%Y年%m月%d日"]
    if index < len(presets):
        return presets[index]
    while True:
        fmt = ask_nonempty("请输入 strftime 格式字符串：")
        try:
            datetime(2024, 1, 2, 3, 4, 5).strftime(fmt)
            return fmt
        except ValueError:
            print("输入错误：日期格式字符串无效。")


def action_date_standardize(session: Session) -> None:
    df = session.get_df()
    column = ask_column(df, "请选择日期字段（序号或名称）：")
    date_format = _ask_date_format()
    result = dp.standardize_dates(df, column, date_format)
    session.set_df(result)
    rule = session.format_rule
    rule.date_format = date_format
    if column not in rule.date_columns:
        rule.date_columns.append(column)
    print_preview(result)
    session.log("日期标准化", f"字段：{column}；格式：{date_format}")


def action_string_process(session: Session) -> None:
    df = session.get_df()
    columns = ask_column_list(df, "请输入需要处理的字段（序号或名称，多个用逗号分隔）：")
    labels = ["转大写", "转小写", "首字母大写", "去除所有空格", "过滤特殊字符"]
    modes = ["upper", "lower", "title", "remove_spaces", "remove_special"]
    index = ask_option("请选择字符串处理方式：", labels)
    result = dp.process_strings(df, columns, modes[index])
    session.set_df(result)
    rule = session.format_rule
    rule.string_processing_mode = modes[index]
    for column in columns:
        if column not in rule.string_columns:
            rule.string_columns.append(column)
    print_preview(result)
    session.log("字符串处理", f"字段：{', '.join(map(str, columns))}；方式：{labels[index]}")


def action_view_rule(session: Session) -> None:
    print_title("当前格式化规则")
    for key, value in asdict(session.format_rule).items():
        print(f"  {key}: {value}")


def menu_format(session: Session) -> None:
    options = [
        ("1", "行转列（按关键字段聚合合并）", action_row_to_column),
        ("2", "列转行（逐行或合并输出，支持文本标记）", action_column_to_row),
        ("3", "枚举值替换（映射表）", action_enum_replace),
        ("4", "数值格式化（小数位/百分比/科学计数法）", action_numeric_format),
        ("5", "日期标准化", action_date_standardize),
        ("6", "字符串处理（大小写/空格/特殊字符）", action_string_process),
        ("7", "查看当前格式化规则", action_view_rule),
    ]
    run_submenu("数据格式操作", options, session)


# ---------------------------------------------------------------------------
# 3. Data content cleaning
# ---------------------------------------------------------------------------

def action_missing_stats(session: Session) -> None:
    df = session.get_df()
    stats = dp.missing_statistics(df)
    print_title("缺失值统计")
    print(stats["by_field"].to_string(index=False))
    print(f"总记录数：{stats['total_rows']}")
    print(f"含缺失值的记录数：{stats['rows_with_missing']}（比例 {stats['row_missing_proportion']:.2%}）")
    print(f"完整记录数：{stats['complete_rows']}")
    text = stats["by_field"].to_string(index=False) + (
        f"\n含缺失值记录：{stats['rows_with_missing']} / {stats['total_rows']}"
    )
    session.log("缺失值统计", text)


def action_delete_missing(session: Session) -> None:
    df = session.get_df()
    choice = ask_option("请选择删除方式：", ["删除含缺失值的记录", "删除缺失比例超过阈值的字段"])
    if choice == 0:
        columns = None
        if ask_yes_no("是否仅针对指定字段判断缺失？(y/n)", default=False):
            columns = ask_column_list(df, "请输入判断缺失的字段（序号或名称，多个用逗号分隔）：")
        result = dp.delete_missing_rows(df, columns)
        operation = "删除缺失记录"
    else:
        threshold = ask_float("请输入缺失比例阈值（0-1，例如 0.5 表示 50%）：", 0, 1)
        result = dp.delete_missing_columns(df, threshold)
        operation = "删除缺失字段"
    print(f"处理前 {df.shape[0]} 行 × {df.shape[1]} 列，处理后 {result.shape[0]} 行 × {result.shape[1]} 列")
    confirm_replace(session, result, operation)


def action_fill_missing(session: Session) -> None:
    df = session.get_df()
    column = ask_column(df, "请选择需要填充的字段（序号或名称）：")
    labels = ["均值（仅数值字段）", "中位数（仅数值字段）", "众数", "前向填充", "后向填充", "自定义常量"]
    methods = ["mean", "median", "mode", "ffill", "bfill", None]
    index = ask_option("请选择填充方式：", labels)
    method = methods[index]
    if method is None:
        method = ask_nonempty("请输入填充常量：")
    result = dp.handle_missing_values_fill(df, column, method)
    confirm_replace(session, result, "缺失值填充")


def action_iqr_detect(session: Session) -> None:
    df = session.get_df()
    column = ask_column(df, "请选择需要检测异常值的数值字段（序号或名称）：", numeric_only=True)
    lower, upper = analysis.iqr_bounds(df, column)
    outliers = analysis.detect_outliers_iqr(df, column)
    print_title(f"IQR异常值检测：字段 {column}")
    print(f"正常范围：[{lower:.4f}, {upper:.4f}]")
    print(f"异常值数量：{len(outliers)}（比例 {len(outliers) / len(df):.2%}）" if len(df) else "无数据")
    if not outliers.empty:
        print(outliers.head(session.preview_rows).to_string(index=False))
    session.log("IQR异常值检测",
                f"字段：{column}；范围：[{lower:.4f}, {upper:.4f}]；异常值数量：{len(outliers)}")


def action_outlier_handle(session: Session) -> None:
    df = session.get_df()
    column = ask_column(df, "请选择需要处理异常值的数值字段（序号或名称）：", numeric_only=True)
    lower, upper = analysis.iqr_bounds(df, column)
    labels = ["标记异常（新增标记列）", "替换为边界值（截断）", "替换为空值", "删除异常记录"]
    index = ask_option(f"请选择处理方式（正常范围 [{lower:.4f}, {upper:.4f}]）：", labels)
    mode = dp.OUTLIER_MODES[index]
    result = dp.handle_outliers(df, column, lower, upper, mode)
    confirm_replace(session, result, "异常值处理")


def action_zscore(session: Session) -> None:
    df = session.get_df()
    column = ask_column(df, "请选择需要Z-score标准化的数值字段（序号或名称）：", numeric_only=True)
    new_name = ask("请输入新字段名称（回车使用默认名称）：", strip=True)
    result = dp.zscore_normalize(df, column, new_name if new_name else None)
    confirm_replace(session, result, "Z-score标准化")


def menu_clean(session: Session) -> None:
    options = [
        ("1", "缺失值统计（按字段与记录）", action_missing_stats),
        ("2", "删除缺失值", action_delete_missing),
        ("3", "缺失值填充", action_fill_missing),
        ("4", "IQR异常值检测", action_iqr_detect),
        ("5", "异常值处理（标记/替换/删除）", action_outlier_handle),
        ("6", "Z-score标准化", action_zscore),
    ]
    run_submenu("数据内容清洗", options, session)


# ---------------------------------------------------------------------------
# 4. Statistical analysis
# ---------------------------------------------------------------------------

def action_descriptive(session: Session) -> None:
    df = session.get_df()
    column = ask_column(df, "请选择需要统计的字段（序号或名称）：")
    stats = analysis.get_descriptive_stats(df, column)
    print_title(f"描述性统计：字段 {column}")
    if "mean" in stats:
        print(f"  均值：{stats['mean']:.4f}")
        print(f"  中位数：{stats['median']:.4f}")
        print(f"  标准差：{stats['std']:.4f}")
        print(f"  极差：{stats['range']:.4f}")
        print(f"  25% 分位数（Q1）：{stats['quartiles']['25%']:.4f}")
        print(f"  75% 分位数（Q3）：{stats['quartiles']['75%']:.4f}")
        text = (f"均值={stats['mean']:.4f}; 中位数={stats['median']:.4f}; 标准差={stats['std']:.4f}; "
                f"极差={stats['range']:.4f}; Q1={stats['quartiles']['25%']:.4f}; "
                f"Q3={stats['quartiles']['75%']:.4f}")
    else:
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [stats["frequencies"][k] for k in stats["counts"]],
        })
        print(table.to_string(index=False))
        print(f"众数：{stats['mode']}")
        print(f"唯一值数量：{stats['unique_count']}")
        text = table.to_string(index=False) + f"\n众数：{stats['mode']}；唯一值数量：{stats['unique_count']}"
    session.log("描述性统计", text)


def action_frequency(session: Session) -> None:
    df = session.get_df()
    column = ask_column(df, "请选择数值字段（序号或名称）：", numeric_only=True)
    index = ask_option("请选择分箱方式：", ["等宽分箱", "等频分箱"])
    method = analysis.BINNING_METHODS[index]
    bins = ask_int("请输入分箱数量（2-100，回车默认 10）：", 2, 100, default=10)
    table = analysis.frequency_distribution(df, column, method, bins)
    print_title(f"频数分布：字段 {column}")
    print(table.to_string(index=False))
    session.log("频数分布", table.to_string(index=False))


def action_correlation(session: Session) -> None:
    df = session.get_df()
    choice = ask_option("请选择计算方式：", ["两个字段的相关系数", "数值字段相关系数矩阵"])
    index = ask_option("请选择相关系数方法：", ["Pearson", "Spearman"])
    method = analysis.CORRELATION_METHODS[index]
    if choice == 0:
        column_a = ask_column(df, "请选择第一个数值字段（序号或名称）：", numeric_only=True)
        column_b = ask_column(df, "请选择第二个数值字段（序号或名称）：", numeric_only=True)
        while column_b == column_a:
            print("输入错误：请选择两个不同的字段。")
            column_b = ask_column(df, "请选择第二个数值字段（序号或名称）：", numeric_only=True)
        coefficient = analysis.correlation_coefficient(df, column_a, column_b, method)
        print_title(f"{method.capitalize()} 相关系数")
        print(f"  {column_a} 与 {column_b} 的相关系数：{coefficient:.4f}")
        session.log("相关系数", f"方法：{method}；{column_a} vs {column_b}：{coefficient:.4f}")
    else:
        matrix = analysis.correlation_matrix(df, method)
        print_title(f"{method.capitalize()} 相关系数矩阵")
        print(matrix.round(4).to_string())
        session.log("相关系数矩阵", matrix.round(4).to_string())


def menu_analysis(session: Session) -> None:
    options = [
        ("1", "描述性统计", action_descriptive),
        ("2", "数值字段频数分布（等宽/等频分箱）", action_frequency),
        ("3", "相关系数（Pearson/Spearman）", action_correlation),
    ]
    run_submenu("统计分析", options, session)


# ---------------------------------------------------------------------------
# 5. Data splitting and export
# ---------------------------------------------------------------------------

def action_split_export(session: Session) -> None:
    df = session.get_df()
    field_name = ask_column(df, "请选择拆分字段（按其取值分别导出，序号或名称）：")
    output_dir = ask("请输入输出目录（回车默认为 output）：", strip=True) or "output"
    rule = None
    if ask_yes_no("是否应用已配置的格式化规则？(y/n)", default=False):
        rule = session.format_rule
    outputs = exporter.export_split_files(df, field_name, output_dir, rule)
    print_title(f"拆分导出完成，共 {len(outputs)} 个文件")
    for item in outputs:
        print(f"  文件：{item.filePath}  工作表：{item.worksheetName}")
    session.log("数据拆分导出",
                f"拆分字段：{field_name}；文件数：{len(outputs)}\n" +
                "\n".join(f"{o.filePath} [{o.worksheetName}]" for o in outputs))


def action_export_current(session: Session) -> None:
    df = session.get_df()
    path = ask_nonempty("请输入导出文件路径（如 result.xlsx）：")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    export_df = df
    if ask_yes_no("是否应用已配置的格式化规则？(y/n)", default=False):
        export_df = dp.apply_formatting_rule(df, session.format_rule)
    absolute = exporter.export_dataframe(export_df, path, session.current_sheet or "Sheet1")
    print(f"已导出至：{absolute}")
    session.log("导出当前工作表", f"文件：{absolute}；工作表：{session.current_sheet}")


def menu_export(session: Session) -> None:
    options = [
        ("1", "按字段拆分并导出为独立Excel文件", action_split_export),
        ("2", "导出当前工作表为Excel文件", action_export_current),
    ]
    run_submenu("数据拆分与导出", options, session)


# ---------------------------------------------------------------------------
# 6. Operation history
# ---------------------------------------------------------------------------

def action_view_history(session: Session) -> None:
    if not session.history:
        print("暂无操作历史记录。")
        return
    print_title("操作历史记录")
    for index, record in enumerate(session.history, start=1):
        first_line = record.result_data.splitlines()[0] if record.result_data else ""
        print(f"  {index}. [{record.timestamp:%Y-%m-%d %H:%M:%S}] {record.operation_type} | {first_line}")
    if ask_yes_no("是否查看某条记录的详细结果？(y/n)", default=False):
        index = ask_record_index(session)
        record = session.history[index]
        print_title(f"记录 {index + 1}：{record.operation_type}")
        print(record.result_data)


def action_save_history(session: Session) -> None:
    default_path = os.path.join("history", f"history_{session.session_id}.json")
    path = ask(f"请输入保存路径（回车默认为 {default_path}）：", strip=True) or default_path
    count = session.save_history(path)
    print(f"已保存 {count} 条历史记录至：{os.path.abspath(path)}")


def action_load_history(session: Session) -> None:
    path = ask_existing_file("请输入历史记录JSON文件路径：")
    count = session.load_history(path)
    print(f"已加载 {count} 条历史记录，当前共 {len(session.history)} 条。")


def action_save_record_result(session: Session) -> None:
    index = ask_record_index(session)
    default_path = f"record_{index + 1}.txt"
    path = ask(f"请输入保存路径（回车默认为 {default_path}）：", strip=True) or default_path
    absolute = session.export_record_result(index, path)
    print(f"已保存历史结果至：{absolute}")


def menu_history(session: Session) -> None:
    options = [
        ("1", "查看历史记录（可查看详情）", action_view_history),
        ("2", "保存历史记录到JSON文件", action_save_history),
        ("3", "加载历史记录JSON文件", action_load_history),
        ("4", "保存某条历史结果到文本文件", action_save_record_result),
    ]
    run_submenu("操作历史", options, session)


# ---------------------------------------------------------------------------
# Main menu and application loop
# ---------------------------------------------------------------------------

MAIN_HANDLERS = {
    "1": menu_import,
    "2": menu_format,
    "3": menu_clean,
    "4": menu_analysis,
    "5": menu_export,
    "6": menu_history,
}


def show_main_menu() -> str:
    print_title("命令行数据预处理与分析工具 - 主菜单")
    for key, label in MAIN_MENU_ITEMS:
        print(f"  {key}. {label}")
    print("  0. 退出程序")
    print("提示：任意菜单中输入 @编号 可直接切换功能（如 @3），@h 查看历史，@m 返回主菜单。")
    return ask("请选择功能编号：")


def run_app() -> None:
    session = Session()
    pending: Optional[str] = None
    print("欢迎使用命令行数据预处理与分析工具。")
    while True:
        try:
            if pending is None:
                choice = show_main_menu()
            else:
                choice, pending = pending, None
            if choice == "0":
                break
            handler = MAIN_HANDLERS.get(choice)
            if handler is None:
                print("输入错误：请输入主菜单中列出的功能编号。")
                continue
            handler(session)
        except NavigateRequest as nav:
            target = NAV_ALIASES.get(nav.target, nav.target)
            if target == "m":
                pending = None
            elif target == "0" or target in MAIN_HANDLERS:
                pending = target
            else:
                print("输入错误：无效的快捷指令，可用 @1-@6、@h（历史）、@m（主菜单）。")
                pending = None
        except (EOFError, KeyboardInterrupt):
            print("\n检测到输入结束，程序退出。")
            break
    print("感谢使用，再见！")
