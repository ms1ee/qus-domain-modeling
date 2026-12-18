"""Entry point: interactive command-line data preprocessing and analysis tool.

Run with:  python -m src.main   (from the project root)
or:        python src/main.py
"""

import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

from src import ui
from src.ui import BackToMain, ExitProgram, SwitchMenu
from src.data_io import (FIELD_TYPE_CATEGORICAL, FIELD_TYPE_DATE,
                         FIELD_TYPE_LABELS, FIELD_TYPE_NUMERICAL,
                         create_worksheet, get_field_metadata, get_field_types,
                         list_sheet_names, load_data_file, preview_data,
                         read_worksheets, validate_excel_path, DataFileError)
from src.data_processor import (apply_formatting_rule, column_to_row,
                                delete_missing_values, format_numeric,
                                handle_missing_values_fill, handle_outliers,
                                load_mapping_table, missing_value_statistics,
                                process_strings, replace_enum_values,
                                row_to_column, standardize_dates,
                                zscore_normalize)
from src import analysis
from src.analysis import (compute_iqr_bounds, correlation_matrix,
                          detect_outliers_iqr, frequency_distribution,
                          get_descriptive_stats)
from src.splitter import export_split, preview_split, split_dataframe_by_field
from src.session import DEFAULT_OUTPUT_DIR, AnalysisResult, CommandSession

DELIMITER_OPTIONS = [("分号 ;", ";"), ("逗号 ,", ","), ("竖线 |", "|"),
                     ("空格", " "), ("换行", "\n"), ("自定义", None)]
MARKING_OPTIONS = [("单引号 'text'", "singleQuote"), ('双引号 "text"', "doubleQuote"),
                   ("不加标记", "none")]
NUMBER_FORMAT_OPTIONS = [("小数 (decimal)", "decimal"), ("百分比 (percentage)", "percentage"),
                         ("科学计数法 (scientific)", "scientific")]
DATE_FORMAT_OPTIONS = [("2024-01-31 (%Y-%m-%d)", "%Y-%m-%d"),
                       ("2024/01/31 (%Y/%m/%d)", "%Y/%m/%d"),
                       ("31/01/2024 (%d/%m/%Y)", "%d/%m/%Y"),
                       ("2024年01月31日 (%Y年%m月%d日)", "%Y年%m月%d日"),
                       ("20240131 (%Y%m%d)", "%Y%m%d"),
                       ("自定义格式", None)]
STRING_MODE_OPTIONS = [("转换大小写", "caseConversion"), ("去除空格", "spaceRemoval"),
                       ("过滤特殊字符", "specialCharFiltering")]
CASE_OPTIONS = [("大写 (upper)", "upper"), ("小写 (lower)", "lower"),
                ("首字母大写 (title)", "title")]
FILL_OPTIONS = [("均值 (mean)", "mean"), ("中位数 (median)", "median"),
                ("众数 (mode)", "mode"), ("前向填充 (ffill)", "ffill"),
                ("后向填充 (bfill)", "bfill"), ("指定常量", None)]
MAIN_MENU_LABELS = ["数据导入", "数据格式操作", "数据内容清洗", "统计分析",
                    "数据拆分与导出", "历史记录"]


# ---------------------------------------------------------------- helpers

def choose_option(title, pairs):
    index = ui.ask_choice(title, [label for label, _ in pairs])
    return pairs[index][1]


def choose_delimiter() -> str:
    value = choose_option("请选择分隔符：", DELIMITER_OPTIONS)
    if value is None:
        value = ui.ask_text("请输入自定义分隔符: ", allow_empty=False)
    return value


def require_data(session) -> bool:
    if not session.has_data():
        print("提示：当前没有数据，请先在【数据导入】中载入 Excel 文件。")
        return False
    return True


def _candidate_columns(df, allowed=None):
    types = get_field_types(df)
    return [col for col in df.columns if allowed is None or types[col] in allowed]


def _resolve_token(token, candidates):
    if token.isdigit() and 1 <= int(token) <= len(candidates):
        return candidates[int(token) - 1]
    for col in candidates:
        if str(col) == token:
            return col
    return None


def choose_column(df, prompt, allowed=None, multiple=False):
    """Let the user choose one (or several) fields by number or name."""
    candidates = _candidate_columns(df, allowed)
    if not candidates:
        raise ValueError("当前数据中没有符合条件的字段。")
    types = get_field_types(df)
    print("可选字段：")
    for index, col in enumerate(candidates, start=1):
        print(f"  {index}. {col} ({FIELD_TYPE_LABELS[types[col]]})")
    hint = "（多个字段请用逗号分隔）" if multiple else ""
    while True:
        text = ui.ask(f"{prompt}{hint}: ")
        tokens = [token.strip() for token in text.split(",") if token.strip()]
        if not tokens:
            print("输入错误：请输入字段编号或名称。")
            continue
        if not multiple and len(tokens) > 1:
            print("输入错误：只能选择一个字段。")
            continue
        selected = []
        valid = True
        for token in tokens:
            col = _resolve_token(token, candidates)
            if col is None:
                print(f"输入错误：无效字段 '{token}'。")
                valid = False
                break
            if col not in selected:
                selected.append(col)
        if valid:
            return selected if multiple else selected[0]


def ask_excel_path() -> str:
    while True:
        text = ui.ask("请输入 Excel 文件路径(.xlsx/.xls): ").strip('"')
        try:
            validate_excel_path(text)
            return text
        except DataFileError as exc:
            print(f"输入错误：{exc}")


def present_text_result(session, operation_name, result_type, text):
    print(f"\n【{operation_name}】结果：")
    print(text)
    entry = session.record(operation_name, AnalysisResult(result_type, text))
    if ui.ask_yes_no("是否将本次结果保存到文件", default=False):
        path = session.save_result(entry)
        print(f"结果已保存至：{path}")


def present_dataframe_result(session, operation_name, result_df):
    print(f"\n【{operation_name}】结果预览（前 5 行）：")
    print(result_df.head(5).to_string(index=False))
    name = session.set_dataset(f"{session.active_name}_{operation_name}", result_df, make_active=True)
    session.record(operation_name)
    print(f"结果已保存为当前数据集 '{name}'，共 {len(result_df)} 行 x {result_df.shape[1]} 列。")


def submenu(session, title, actions):
    """Run a submenu. Each action is (label, function(session))."""
    while True:
        print(f"\n--- {title} ---")
        for index, (label, _) in enumerate(actions, start=1):
            print(f"  {index}. {label}")
        print("  0. 返回主菜单")
        print("提示：输入 m 返回主菜单，输入 @编号 直接切换功能（如 @3）")
        choice = ui.ask("请选择功能编号: ")
        if choice == "0":
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(actions):
            print("输入错误：请输入菜单中存在的编号。")
            continue
        try:
            actions[int(choice) - 1][1](session)
        except (BackToMain, SwitchMenu, ExitProgram):
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")


# ---------------------------------------------------------------- 2.1 data import

def load_file_action(session):
    path = ask_excel_path()
    info = load_data_file(path)
    sheet_names = list_sheet_names(path)
    print(f"文件 {os.path.basename(info.file_path)} 共包含 {info.sheet_count} 个工作表：")
    for index, name in enumerate(sheet_names, start=1):
        print(f"  {index}. {name}")
    indices = ui.ask_index_selection(
        len(sheet_names), "请输入要导入的工作表编号（多个用逗号分隔，支持 1-3 形式，all 表示全部）: ")
    selected = [sheet_names[i] for i in indices]
    frames = read_worksheets(path, selected)
    session.source_file = info.file_path
    first_name = None
    print("已导入的工作表：")
    for name in selected:
        df = frames[name]
        worksheet = create_worksheet(name, df, is_selected=True)
        stored = session.set_dataset(name, df, make_active=False)
        if first_name is None:
            first_name = stored
        print(f"  - {stored}: {worksheet.row_count} 行 x {worksheet.column_count} 列")
    session.active_name = first_name
    session.record("数据导入")
    print(f"当前数据集已设置为 '{session.active_name}'。")


def show_metadata_action(session):
    if not require_data(session):
        return
    df = session.active_df()
    print(f"数据集 '{session.active_name}'：{df.shape[0]} 行 x {df.shape[1]} 列")
    print(get_field_metadata(df).to_string(index=False))


def preview_action(session):
    if not require_data(session):
        return
    n = ui.ask_int("请输入预览行数 N (1-100，默认 5): ", 1, 100, default=5)
    print(preview_data(session.active_df(), n).to_string(index=False))


def switch_dataset_action(session):
    names = list(session.datasets.keys())
    if not names:
        print("提示：当前没有已加载的数据集。")
        return
    index = ui.ask_choice("请选择要设为当前的数据集：", names)
    session.active_name = names[index]
    print(f"当前数据集已切换为 '{session.active_name}'。")


def list_datasets_action(session):
    if not session.datasets:
        print("提示：当前没有已加载的数据集。")
        return
    print("已加载的数据集：")
    for name, df in session.datasets.items():
        marker = "（当前）" if name == session.active_name else ""
        print(f"  - {name}: {df.shape[0]} 行 x {df.shape[1]} 列 {marker}")


def import_menu(session):
    submenu(session, "数据导入", [
        ("载入 Excel 文件并选择工作表", load_file_action),
        ("查看当前数据集元信息", show_metadata_action),
        ("数据预览", preview_action),
        ("切换当前数据集", switch_dataset_action),
        ("查看已加载的数据集", list_datasets_action),
    ])


# ---------------------------------------------------------------- 2.2 format operations

def row_to_column_action(session):
    if not require_data(session):
        return
    df = session.active_df()
    key = choose_column(df, "请选择聚合关键字段")
    value = choose_column(df, "请选择值字段")
    delimiter = choose_delimiter()
    connector = ui.ask_text("请输入关键字与合并结果之间的连接符（可留空）: ")
    prefix = ui.ask_text("请输入每个值的前缀文本（可留空）: ")
    suffix = ui.ask_text("请输入每个值的后缀文本（可留空）: ")
    result = row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    present_dataframe_result(session, "行转列", result)


def column_to_row_action(session):
    if not require_data(session):
        return
    df = session.active_df()
    value_columns = choose_column(df, "请选择需要转换的字段", multiple=True)
    delimiter = choose_delimiter()
    connector = ui.ask_text("请输入字段名与值之间的连接符（可留空）: ")
    prefix = ui.ask_text("请输入每个值的前缀文本（可留空）: ")
    suffix = ui.ask_text("请输入每个值的后缀文本（可留空）: ")
    marking = choose_option("请选择文本标记方式：", MARKING_OPTIONS)
    result = column_to_row(df, value_columns, delimiter, connector, prefix, suffix, marking)
    present_dataframe_result(session, "列转行", result)


def enum_replace_action(session):
    if not require_data(session):
        return
    df = session.active_df()
    path = ui.ask_text("请输入映射表文件路径(.xlsx/.xls/.csv，第一列原值、第二列替换值): ",
                       allow_empty=False).strip('"')
    mapping = load_mapping_table(path)
    print(f"已加载 {len(mapping)} 条映射规则。")
    column = choose_column(df, "请选择需要替换的字段")
    result = replace_enum_values(df, column, mapping)
    present_dataframe_result(session, "枚举值替换", result)


def number_format_action(session):
    if not require_data(session):
        return
    df = session.active_df()
    column = choose_column(df, "请选择数值字段", allowed=(FIELD_TYPE_NUMERICAL,))
    decimal_places = ui.ask_int("请输入小数位数 (0-10，默认 2): ", 0, 10, default=2)
    number_format = choose_option("请选择数值格式：", NUMBER_FORMAT_OPTIONS)
    result = format_numeric(df, column, decimal_places, number_format)
    present_dataframe_result(session, "数值格式化", result)


def _choose_date_format():
    value = choose_option("请选择日期格式：", DATE_FORMAT_OPTIONS)
    if value is None:
        value = ui.ask_text("请输入自定义日期格式（如 %Y.%m.%d）: ", allow_empty=False)
    return value


def date_action(session):
    if not require_data(session):
        return
    df = session.active_df()
    column = choose_column(df, "请选择日期字段", allowed=(FIELD_TYPE_DATE, FIELD_TYPE_CATEGORICAL))
    date_format = _choose_date_format()
    result = standardize_dates(df, column, date_format)
    present_dataframe_result(session, "日期标准化", result)


def string_action(session):
    if not require_data(session):
        return
    df = session.active_df()
    column = choose_column(df, "请选择字符串字段", allowed=(FIELD_TYPE_CATEGORICAL,))
    mode = choose_option("请选择字符串处理方式：", STRING_MODE_OPTIONS)
    case = "upper"
    if mode == "caseConversion":
        case = choose_option("请选择大小写转换方式：", CASE_OPTIONS)
    result = process_strings(df, column, mode, case)
    present_dataframe_result(session, "字符串处理", result)


def configure_format_rule_action(session):
    rule = session.format_rule
    rule.decimal_places = ui.ask_int(
        f"请输入默认小数位数 (0-10，当前 {rule.decimal_places}，回车保持不变): ",
        0, 10, default=rule.decimal_places)
    rule.number_format = choose_option("请选择默认数值格式：", NUMBER_FORMAT_OPTIONS)
    rule.date_format = _choose_date_format()
    mode = choose_option("请选择默认字符串处理方式：",
                         [("不处理", None)] + STRING_MODE_OPTIONS)
    rule.string_mode = mode
    if mode == "caseConversion":
        rule.string_case = choose_option("请选择大小写转换方式：", CASE_OPTIONS)
    print(f"格式化规则已更新：小数位数={rule.decimal_places}，数值格式={rule.number_format}，"
          f"日期格式={rule.date_format}，字符串处理={rule.string_mode or '不处理'}")


def format_menu(session):
    submenu(session, "数据格式操作", [
        ("行转列", row_to_column_action),
        ("列转行（逐行模式）", column_to_row_action),
        ("枚举值替换", enum_replace_action),
        ("数值格式化", number_format_action),
        ("日期标准化", date_action),
        ("字符串处理", string_action),
        ("配置默认格式化规则（用于导出）", configure_format_rule_action),
    ])


# ---------------------------------------------------------------- 2.3 cleaning

def missing_stats_action(session):
    if not require_data(session):
        return
    by_field, by_record = missing_value_statistics(session.active_df())
    text = ("按字段统计：\n" + by_field.to_string(index=False) +
            "\n\n按记录统计：\n" + by_record.to_string(index=False))
    present_text_result(session, "缺失值统计", "missing_statistics", text)


def missing_delete_action(session):
    if not require_data(session):
        return
    df = session.active_df()
    scope = ui.ask_choice("请选择删除范围：", ["删除含任意缺失值的记录", "仅依据指定字段删除"])
    columns = None
    if scope == 1:
        columns = choose_column(df, "请选择依据的字段", multiple=True)
    result = delete_missing_values(df, columns)
    print(f"共删除 {len(df) - len(result)} 条记录。")
    present_dataframe_result(session, "缺失值删除", result)


def missing_fill_action(session):
    if not require_data(session):
        return
    df = session.active_df()
    column = choose_column(df, "请选择需要填充的字段")
    method = choose_option("请选择填充方式：", FILL_OPTIONS)
    if method is None:
        constant = ui.ask_text("请输入填充常量: ", allow_empty=False)
        method = f"constant:{constant}"
    result = handle_missing_values_fill(df, column, method)
    present_dataframe_result(session, "缺失值填充", result)


def iqr_outlier_action(session):
    if not require_data(session):
        return
    df = session.active_df()
    column = choose_column(df, "请选择数值字段", allowed=(FIELD_TYPE_NUMERICAL,))
    q1, q3, iqr, lower, upper = compute_iqr_bounds(df[column])
    outliers = detect_outliers_iqr(df, column)
    text = (f"字段：{column}\n"
            f"Q1={q1:.4f}，Q3={q3:.4f}，IQR={iqr:.4f}\n"
            f"下界={lower:.4f}，上界={upper:.4f}\n"
            f"异常值数量：{len(outliers)}\n\n"
            + (outliers.to_string(index=False) if len(outliers) else "未发现异常值。"))
    present_text_result(session, "IQR异常值检测", "outlier_detection", text)


def zscore_action(session):
    if not require_data(session):
        return
    df = session.active_df()
    column = choose_column(df, "请选择数值字段", allowed=(FIELD_TYPE_NUMERICAL,))
    result = zscore_normalize(df, column)
    present_dataframe_result(session, "Z-score标准化", result)


def outlier_handle_action(session):
    if not require_data(session):
        return
    df = session.active_df()
    column = choose_column(df, "请选择数值字段", allowed=(FIELD_TYPE_NUMERICAL,))
    handling = choose_option("请选择异常值处理方式：", [
        ("标记异常值（新增标记列）", "mark"),
        ("替换异常值（截断至 IQR 边界）", "replace"),
    ])
    result = handle_outliers(df, column, handling)
    present_dataframe_result(session, "异常值处理", result)


def clean_menu(session):
    submenu(session, "数据内容清洗", [
        ("缺失值统计", missing_stats_action),
        ("缺失值删除", missing_delete_action),
        ("缺失值填充", missing_fill_action),
        ("IQR异常值检测", iqr_outlier_action),
        ("Z-score标准化", zscore_action),
        ("异常值处理（标记/替换）", outlier_handle_action),
    ])


# ---------------------------------------------------------------- 2.4 statistics

def format_descriptive_text(column, stats) -> str:
    lines = [f"字段：{column}"]
    if "mean" in stats:
        lines += [
            f"均值: {stats['mean']:.4f}",
            f"中位数: {stats['median']:.4f}",
            f"标准差: {stats['std']:.4f}",
            f"极差: {stats['range']:.4f}",
            f"25%分位数(Q1): {stats['quartiles']['25%']:.4f}",
            f"75%分位数(Q3): {stats['quartiles']['75%']:.4f}",
        ]
    else:
        keys = list(stats["counts"].keys())
        table = pd.DataFrame({
            "取值": keys,
            "频数": [stats["counts"][k] for k in keys],
            "频率": [round(stats["frequencies"][k], 4) for k in keys],
        })
        lines += [
            f"唯一值数量: {stats['unique_count']}",
            f"众数: {stats['mode']}",
            table.to_string(index=False),
        ]
    return "\n".join(lines)


def descriptive_action(session):
    if not require_data(session):
        return
    df = session.active_df()
    column = choose_column(df, "请选择需要统计的字段")
    stats = get_descriptive_stats(df, column)
    present_text_result(session, "描述性统计", "descriptive_statistics",
                        format_descriptive_text(column, stats))


def frequency_action(session):
    if not require_data(session):
        return
    df = session.active_df()
    column = choose_column(df, "请选择数值字段", allowed=(FIELD_TYPE_NUMERICAL,))
    method = choose_option("请选择分箱方式：", [("等宽分箱", "equalWidth"),
                                              ("等频分箱", "equalFrequency")])
    bins = ui.ask_int("请输入分箱数 (2-50，默认 10): ", 2, 50, default=10)
    table = frequency_distribution(df, column, method, bins)
    present_text_result(session, "频数分布", "frequency_distribution",
                        f"字段：{column}（{method}，{bins} 箱）\n" + table.to_string(index=False))


def correlation_action(session):
    if not require_data(session):
        return
    df = session.active_df()
    columns = choose_column(df, "请选择至少两个数值字段", allowed=(FIELD_TYPE_NUMERICAL,),
                            multiple=True)
    if len(columns) < 2:
        raise ValueError("请至少选择两个数值字段。")
    method = choose_option("请选择相关系数方法：", [("Pearson", "Pearson"),
                                                  ("Spearman", "Spearman")])
    matrix = correlation_matrix(df, columns, method)
    present_text_result(session, "相关系数分析", "correlation",
                        f"{method} 相关系数矩阵：\n" + matrix.round(4).to_string())


def analysis_menu(session):
    submenu(session, "统计分析", [
        ("描述性统计", descriptive_action),
        ("频数分布", frequency_action),
        ("相关系数", correlation_action),
    ])


# ---------------------------------------------------------------- 2.5 split & export

def split_preview_action(session):
    if not require_data(session):
        return
    df = session.active_df()
    field = choose_column(df, "请选择拆分字段", allowed=(FIELD_TYPE_CATEGORICAL, FIELD_TYPE_DATE))
    print(preview_split(df, field).to_string(index=False))


def split_export_action(session):
    if not require_data(session):
        return
    df = session.active_df()
    field = choose_column(df, "请选择拆分字段", allowed=(FIELD_TYPE_CATEGORICAL, FIELD_TYPE_DATE))
    group_count = len(split_dataframe_by_field(df, field))
    if group_count > 100 and not ui.ask_yes_no(f"将生成 {group_count} 个文件，确认继续", default=False):
        print("已取消导出。")
        return
    apply_rule = ui.ask_yes_no("导出时是否应用已配置的格式化规则", default=False)
    default_dir = os.path.join(DEFAULT_OUTPUT_DIR, "split")
    output_dir = ui.ask_text(f"请输入导出目录（默认 {default_dir}）: ", default=default_dir)
    outputs = export_split(df, field, output_dir,
                           session.format_rule if apply_rule else None)
    print(f"共导出 {len(outputs)} 个文件：")
    for item in outputs:
        print(f"  - {item.file_path}（工作表：{item.sheet_name}）")
    entry = session.record("数据拆分与导出")
    entry.saved_path = os.path.abspath(output_dir)


def split_menu(session):
    submenu(session, "数据拆分与导出", [
        ("按字段拆分预览", split_preview_action),
        ("拆分并导出独立 Excel 文件", split_export_action),
    ])


# ---------------------------------------------------------------- 2.6 history

def _format_time(moment) -> str:
    return moment.strftime("%Y-%m-%d %H:%M:%S")


def list_history_action(session):
    if not session.history:
        print("暂无历史记录。")
        return
    print("历史记录：")
    for index, entry in enumerate(session.history, start=1):
        saved = entry.saved_path or "未保存"
        print(f"  {index}. [{_format_time(entry.timestamp)}] {entry.operation_name} | 保存位置：{saved}")


def _choose_history_with_result(session):
    candidates = [entry for entry in session.history if entry.result is not None]
    if not candidates:
        print("暂无可查看的历史结果。")
        return None
    labels = [f"{entry.operation_name} ({_format_time(entry.timestamp)})" for entry in candidates]
    index = ui.ask_choice("请选择历史结果：", labels)
    return candidates[index]


def show_history_result_action(session):
    entry = _choose_history_with_result(session)
    if entry is None:
        return
    print(f"\n【{entry.operation_name}】{_format_time(entry.timestamp)}")
    print(entry.result.content)


def save_history_result_action(session):
    entry = _choose_history_with_result(session)
    if entry is None:
        return
    if entry.saved_path:
        print(f"该结果已保存于：{entry.saved_path}")
        return
    path = session.save_result(entry)
    print(f"结果已保存至：{path}")


def load_result_action(session):
    path = ui.ask_text("请输入已保存的结果文件路径(.txt): ", allow_empty=False).strip('"')
    result = CommandSession.load_result_file(path)
    print(f"\n【加载的结果】{path}")
    print(result.content)
    session.record("加载历史结果", result)


def history_menu(session):
    submenu(session, "历史记录", [
        ("查看历史记录列表", list_history_action),
        ("查看某条历史结果内容", show_history_result_action),
        ("保存某条历史结果到文件", save_history_result_action),
        ("加载已保存的结果文件", load_result_action),
    ])


# ---------------------------------------------------------------- main loop

DISPATCH = {
    "1": import_menu,
    "2": format_menu,
    "3": clean_menu,
    "4": analysis_menu,
    "5": split_menu,
    "6": history_menu,
}


def show_main_menu():
    print("\n" + "=" * 50)
    print("          数据预处理与分析工具 - 主菜单")
    print("=" * 50)
    for index, label in enumerate(MAIN_MENU_LABELS, start=1):
        print(f"  {index}. {label}")
    print("  0. 退出程序")
    print("提示：输入 @编号 可直接切换功能（如 @3），输入 m 返回主菜单")


def run():
    session = CommandSession()
    print("欢迎使用数据预处理与分析工具！")
    pending = None
    while True:
        try:
            if pending is None:
                show_main_menu()
                choice = ui.ask("请选择功能编号: ")
            else:
                choice, pending = pending, None
            if choice == "0":
                print("感谢使用，再见！")
                return
            handler = DISPATCH.get(choice)
            if handler is None:
                print("输入错误：请输入主菜单中存在的编号。")
                continue
            handler(session)
        except SwitchMenu as exc:
            pending = exc.target
        except BackToMain:
            pending = None
        except ExitProgram:
            print("\n输入结束，程序退出。")
            return
        except KeyboardInterrupt:
            print("\n检测到中断信号，程序退出。")
            return
        except Exception as exc:
            print(f"操作失败：{exc}")


if __name__ == "__main__":
    run()
