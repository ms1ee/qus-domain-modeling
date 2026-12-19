"""Interactive command-line interface."""
import codecs
import json
import os

import pandas as pd

import analysis
import data_processor as dp
import exporter
import file_io
from session import Session
from utils import (
    MenuSwitch,
    ask,
    ask_choice,
    ask_column,
    ask_column_list,
    ask_file_path,
    ask_float,
    ask_int,
    ask_yes_no,
    is_numeric_series,
    parse_mapping,
    show_menu,
)

MAIN_MENU = {
    "1": "数据导入",
    "2": "数据格式操作",
    "3": "数据内容清洗",
    "4": "统计分析",
    "5": "数据拆分与导出",
    "6": "历史记录与结果",
    "0": "退出程序",
}

TYPE_LABELS = {"numerical": "数值", "text": "文本", "date": "日期"}


# ---------------------------------------------------------------- helpers

def safe_run(session, op_name, func):
    """Run an operation, log its status and print friendly Chinese errors."""
    try:
        result = func()
    except (MenuSwitch, EOFError):
        raise
    except Exception as exc:  # any validation or processing error
        session.log(op_name, "失败")
        message = exc.args[0] if exc.args else str(exc)
        print(f"错误：{message}")
        return None
    session.log(op_name, "成功")
    return result


def offer_save(session, result_type, text):
    if ask_yes_no("是否将本次结果保存到文件？"):
        path = session.save_result(result_type, text)
        print(f"结果已保存至: {path}")


def print_table(df, limit=None):
    if limit is not None:
        df = df.head(limit)
    print(df.to_string())


def _fmt(value):
    if value is None or pd.isna(value):
        return "N/A"
    return f"{value:.4f}"


def format_descriptive(column, stats):
    lines = [f"字段 '{column}' 描述性统计"]
    if "counts" in stats:
        lines.append("统计方式: 分类统计")
        lines.append(f"唯一值数量: {stats['unique_count']}")
        lines.append(f"众数: {stats['mode']}")
        lines.append("取值 | 频数 | 频率")
        for value, count in stats["counts"].items():
            lines.append(f"{value} | {count} | {stats['frequencies'][value]:.2%}")
    else:
        lines.append("统计方式: 数值统计")
        lines.append(f"均值: {_fmt(stats['mean'])}")
        lines.append(f"中位数: {_fmt(stats['median'])}")
        lines.append(f"标准差: {_fmt(stats['std'])}")
        lines.append(f"极差: {_fmt(stats['range'])}")
        quartiles = stats["quartiles"]
        lines.append(f"四分位数: 25%={_fmt(quartiles['25%'])}, 75%={_fmt(quartiles['75%'])}")
    return "\n".join(lines)


def ask_mapping():
    print("请输入映射关系，格式为 原值=新值，多组之间用英文分号 ; 分隔，例如: 男=M;女=F")
    while True:
        try:
            return parse_mapping(ask("映射关系"))
        except ValueError as exc:
            print(f"错误：{exc}")


def ask_sheet_selection(names):
    print("请输入要导入的工作表编号（多个用逗号分隔，如 1,3）；输入 all 表示批量导入全部工作表。")
    while True:
        raw = ask("选择")
        if raw.lower() == "all":
            return list(names)
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        if parts and all(p.isdigit() and 1 <= int(p) <= len(names) for p in parts):
            chosen = []
            for part in parts:
                name = names[int(part) - 1]
                if name not in chosen:
                    chosen.append(name)
            return chosen
        print(f"错误：请输入 1 到 {len(names)} 之间的编号，或输入 all。")


# ---------------------------------------------------------------- 1. data import

def import_workbook(session):
    path = ask_file_path("请输入Excel文件路径（.xlsx/.xls）")
    names = file_io.list_worksheets(path)
    print(f"该文件共包含 {len(names)} 个工作表：")
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    selected = ask_sheet_selection(names)
    sheets = file_io.read_worksheets(path, selected)
    session.load_sheets(path, sheets)
    for name, df in sheets.items():
        print(f"工作表 '{name}' 导入成功：{len(df)} 行，{df.shape[1]} 列。")
    print(f"当前工作表: {session.current_sheet}")


def show_metadata(session):
    df = session.require_df()
    print(f"当前工作表: {session.current_sheet}，记录数: {len(df)}，字段数: {df.shape[1]}")
    meta = analysis.get_field_metadata(df)
    if not meta:
        print("该工作表没有字段。")
        return
    table = pd.DataFrame(meta)
    table["dataType"] = table["dataType"].map(TYPE_LABELS)
    table["missingValueProportion"] = table["missingValueProportion"].map(lambda v: f"{v:.2%}")
    table["isCategorical"] = table["isCategorical"].map(lambda v: "是" if v else "否")
    table = table.rename(columns={
        "name": "字段名",
        "dataType": "数据类型",
        "missingValueProportion": "缺失比例",
        "distinctValueCount": "唯一值数",
        "isCategorical": "是否分类",
    })
    print(table.to_string(index=False))
    print("说明：文本字段不作为分类字段处理；数值字段唯一值不超过10个时视为分类字段。")


def preview_data(session):
    df = session.require_df()
    rows = ask_int("请输入预览行数", default=session.preview_rows, minimum=1, maximum=10000)
    session.preview_rows = rows
    print(f"前 {min(rows, len(df))} 行数据：")
    print_table(df, rows)


def switch_sheet(session):
    names = list(session.working_sheets.keys())
    if not names:
        raise ValueError("当前没有已导入的工作表")
    for index, name in enumerate(names, 1):
        marker = " (当前)" if name == session.current_sheet else ""
        print(f"  {index}. {name}{marker}")
    index = ask_int("请输入要切换的工作表编号", minimum=1, maximum=len(names))
    session.current_sheet = names[index - 1]
    print(f"已切换到工作表: {session.current_sheet}")


def restore_data(session):
    session.restore_current()
    print(f"工作表 '{session.current_sheet}' 已恢复为原始数据。")


def menu_import(session):
    options = {
        "1": "导入Excel文件（选择工作表）",
        "2": "查看字段元数据",
        "3": "数据预览",
        "4": "切换当前工作表",
        "5": "恢复当前工作表为原始数据",
        "0": "返回主菜单",
    }
    while True:
        show_menu("数据导入", options)
        choice = ask_choice(options)
        if choice == "0":
            return
        if choice == "1":
            safe_run(session, "数据导入", lambda: import_workbook(session))
        elif choice == "2":
            safe_run(session, "元数据解析", lambda: show_metadata(session))
        elif choice == "3":
            safe_run(session, "数据预览", lambda: preview_data(session))
        elif choice == "4":
            safe_run(session, "切换工作表", lambda: switch_sheet(session))
        elif choice == "5":
            safe_run(session, "恢复原始数据", lambda: restore_data(session))


# ---------------------------------------------------------------- 2. data format operations

def run_transform(session):
    df = session.require_df()
    direction = {"1": "行转列（按关键字段聚合值字段）", "2": "列转行（按逗号逐行拆分）"}
    show_menu("行列转换方向", direction)
    choice = ask_choice(direction)
    key = ask_column(df, "请输入聚合关键字段名称或编号")
    value = ask_column(df, "请输入值字段名称或编号")
    prefix = ask("请输入前缀文本（可留空）", allow_empty=True)
    suffix = ask("请输入后缀文本（可留空）", allow_empty=True)
    if choice == "1":
        delimiters = {"1": ("逗号 ,", ","), "2": ("分号 ;", ";"), "3": ("竖线 |", "|"),
                      "4": ("空格", " "), "5": ("换行符", "\n")}
        show_menu("分隔符选择", {k: v[0] for k, v in delimiters.items()})
        delimiter = delimiters[ask_choice(
            {k: v[0] for k, v in delimiters.items()})][1]
        connector = ask("请输入中间连接符（可留空）", allow_empty=True)
        result = dp.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    else:
        marks = {"1": "单引号 '", "2": "双引号 \"", "3": "不加文本标记"}
        show_menu("文本标记方式", marks)
        mark = {"1": "single", "2": "double", "3": "none"}[ask_choice(marks)]
        result = dp.column_to_row(df, key, value, prefix, suffix, mark)
    session.set_current_df(result)
    print(f"转换完成，结果共 {len(result)} 行。")
    print_table(result, session.preview_rows)


def run_enum_replace(session):
    df = session.require_df()
    column = ask_column(df, "请输入要替换的字段名称或编号")
    uniques = df[column].dropna().unique()[:20]
    print("部分取值: " + ", ".join(str(u) for u in uniques))
    mapping = ask_mapping()
    result = dp.replace_enum_values(df, column, mapping)
    changed = int((result[column].astype(str) != df[column].astype(str)).sum())
    session.set_current_df(result)
    session.formatting_rules.append({"op": "enum", "column": column, "mapping": mapping})
    print(f"枚举值替换完成，共修改 {changed} 条记录。")


def run_number_format(session):
    df = session.require_df()
    column = ask_column(df, "请输入要格式化的数值字段名称或编号", numeric_only=True)
    decimals = ask_int("请输入小数位数", default=2, minimum=0, maximum=15)
    formats = {"1": "小数格式", "2": "百分比格式", "3": "科学计数法"}
    show_menu("数值格式", formats)
    number_format = {"1": "decimal", "2": "percent", "3": "scientific"}[ask_choice(formats)]
    result = dp.format_numeric(df, column, decimals, number_format)
    session.set_current_df(result)
    session.formatting_rules.append({"op": "number", "column": column,
                                     "decimals": decimals, "number_format": number_format})
    print(f"数值格式化完成，字段 '{column}' 已按 {formats[{'decimal': '1', 'percent': '2', 'scientific': '3'}[number_format]]} 处理。")


def run_date_standardize(session):
    df = session.require_df()
    column = ask_column(df, "请输入日期字段名称或编号")
    formats = {"1": "ISO 8601 日期（YYYY-MM-DD）", "2": "ISO 8601 日期时间（YYYY-MM-DDTHH:MM:SS）"}
    show_menu("日期格式", formats)
    date_format = {"1": "iso_date", "2": "iso_datetime"}[ask_choice(formats)]
    result = dp.standardize_dates(df, column, date_format)
    session.set_current_df(result)
    session.formatting_rules.append({"op": "date", "column": column, "date_format": date_format})
    print("日期标准化完成（无法解析的值保持原样）。")


def run_string_process(session):
    df = session.require_df()
    column = ask_column(df, "请输入字符串字段名称或编号")
    modes = {"1": "转大写", "2": "转小写", "3": "首字母大写", "4": "去除所有空格",
             "5": "过滤特殊字符"}
    show_menu("字符串处理方式", modes)
    mode = {"1": "upper", "2": "lower", "3": "title", "4": "remove_spaces",
            "5": "filter_special"}[ask_choice(modes)]
    result = dp.process_strings(df, column, mode)
    session.set_current_df(result)
    session.formatting_rules.append({"op": "string", "column": column, "mode": mode})
    print("字符串处理完成。")


def menu_format(session):
    options = {
        "1": "行列转换",
        "2": "枚举值替换",
        "3": "数值格式化",
        "4": "日期标准化",
        "5": "字符串处理",
        "0": "返回主菜单",
    }
    while True:
        show_menu("数据格式操作", options)
        choice = ask_choice(options)
        if choice == "0":
            return
        if choice == "1":
            safe_run(session, "行列转换", lambda: run_transform(session))
        elif choice == "2":
            safe_run(session, "枚举值替换", lambda: run_enum_replace(session))
        elif choice == "3":
            safe_run(session, "数值格式化", lambda: run_number_format(session))
        elif choice == "4":
            safe_run(session, "日期标准化", lambda: run_date_standardize(session))
        elif choice == "5":
            safe_run(session, "字符串处理", lambda: run_string_process(session))


# ---------------------------------------------------------------- 3. data cleaning

def run_missing_stats(session):
    df = session.require_df()
    stats = dp.missing_record_statistics(df)
    print(f"记录总数: {stats['total_records']}")
    print(f"含缺失值的记录数: {stats['records_with_missing']}")
    print(f"完整记录数: {stats['complete_records']}")
    print(f"含缺失值记录占比: {stats['missing_record_proportion']:.2%}")


def run_delete_missing(session):
    df = session.require_df()
    raw = ask("请输入用于判断缺失的字段（多个用逗号分隔，留空表示所有字段）", allow_empty=True)
    columns = None
    if raw:
        columns = [token.strip() for token in raw.split(",") if token.strip()]
        for column in columns:
            if column not in df.columns:
                raise ValueError(f"字段 '{column}' 不存在")
    before = len(df)
    result = dp.delete_missing_values(df, columns)
    session.set_current_df(result)
    print(f"已删除 {before - len(result)} 条含缺失值的记录，剩余 {len(result)} 条。")


def run_fill_missing(session):
    df = session.require_df()
    column = ask_column(df, "请输入要填充的数值字段名称或编号", numeric_only=True)
    methods = {"1": "均值", "2": "中位数", "3": "众数", "4": "自定义值"}
    show_menu("填充方式", methods)
    choice = ask_choice(methods)
    if choice == "4":
        value = ask("请输入自定义填充值（数值）")
        method = f"custom:{value}"
    else:
        method = {"1": "mean", "2": "median", "3": "mode"}[choice]
    result = dp.handle_missing_values_fill(df, column, method)
    filled = int(df[column].isna().sum() - result[column].isna().sum())
    session.set_current_df(result)
    print(f"已填充 {filled} 个缺失值。")


def run_iqr_detect(session):
    df = session.require_df()
    column = ask_column(df, "请输入数值字段名称或编号", numeric_only=True)
    lower, upper = analysis.iqr_bounds(df[column])
    outliers = analysis.detect_outliers_iqr(df, column)
    text = (f"字段 '{column}' IQR异常值检测\n"
            f"下界: {lower:.4f}  上界: {upper:.4f}\n"
            f"异常记录数: {len(outliers)}\n"
            f"{outliers.head(50).to_string()}")
    print(text)
    offer_save(session, "IQR异常值检测", text)


def run_outlier_handle(session):
    df = session.require_df()
    column = ask_column(df, "请输入数值字段名称或编号", numeric_only=True)
    methods = {"1": "标记异常值（新增标记列）", "2": "截断替换为IQR边界值",
               "3": "替换为缺失值"}
    show_menu("异常值处理方式", methods)
    mode = {"1": "mark", "2": "cap", "3": "nan"}[ask_choice(methods)]
    result = dp.handle_outliers(df, column, mode)
    session.set_current_df(result)
    print("异常值处理完成。")


def run_zscore(session):
    df = session.require_df()
    column = ask_column(df, "请输入数值字段名称或编号", numeric_only=True)
    threshold = ask_float("请输入Z-score阈值", default=3.0, minimum=0.0)
    result = dp.zscore_normalize(df, column, threshold)
    session.set_current_df(result)
    flagged = int(result[f"{column}_zscore_outlier"].sum())
    print(f"Z-score标准化完成，新增列 '{column}_zscore'，|z| > {threshold} 的记录共 {flagged} 条。")


def menu_clean(session):
    options = {
        "1": "缺失值统计",
        "2": "删除缺失值记录",
        "3": "缺失值填充（数值字段）",
        "4": "IQR异常值检测",
        "5": "异常值处理（标记/截断/置空）",
        "6": "Z-score标准化",
        "0": "返回主菜单",
    }
    while True:
        show_menu("数据内容清洗", options)
        choice = ask_choice(options)
        if choice == "0":
            return
        actions = {
            "1": ("缺失值统计", run_missing_stats),
            "2": ("删除缺失值", run_delete_missing),
            "3": ("缺失值填充", run_fill_missing),
            "4": ("IQR异常值检测", run_iqr_detect),
            "5": ("异常值处理", run_outlier_handle),
            "6": ("Z-score标准化", run_zscore),
        }
        name, action = actions[choice]
        safe_run(session, name, lambda action=action: action(session))


# ---------------------------------------------------------------- 4. statistics

def run_descriptive(session):
    df = session.require_df()
    column = ask_column(df, "请输入要统计的字段名称或编号")
    stats = analysis.get_descriptive_stats(df, column)
    text = format_descriptive(column, stats)
    print(text)
    offer_save(session, "描述性统计", text)


def run_frequency(session):
    df = session.require_df()
    column = ask_column(df, "请输入数值字段名称或编号", numeric_only=True)
    methods = {"1": "等宽分箱", "2": "等频分箱"}
    show_menu("分箱方式", methods)
    choice = ask_choice(methods)
    method = {"1": "equal_width", "2": "equal_frequency"}[choice]
    bins = ask_int("请输入分箱数量", default=10, minimum=2, maximum=1000)
    dist = analysis.frequency_distribution(df, column, method, bins)
    table = dist.rename(columns={"lowerBound": "区间下限", "upperBound": "区间上限",
                                 "count": "频数"})
    text = (f"字段 '{column}' 频数分布（{methods[choice]}，{bins} 箱）\n"
            f"{table.to_string(index=False)}")
    print(text)
    offer_save(session, "频数分布", text)


def run_correlation(session):
    df = session.require_df()
    columns = ask_column_list(df, "请输入至少2个数值字段（逗号分隔）", numeric_only=True,
                              min_count=2)
    methods = {"1": "Pearson", "2": "Spearman"}
    show_menu("相关系数方法", methods)
    method = {"1": "pearson", "2": "spearman"}[ask_choice(methods)]
    matrix = analysis.correlation_matrix(df, columns, method)
    text = f"{methods[{'pearson': '1', 'spearman': '2'}[method]]} 相关系数矩阵\n" + matrix.round(4).to_string()
    print(text)
    offer_save(session, "相关系数", text)


def run_metadata_view(session):
    show_metadata(session)


def menu_stats(session):
    options = {
        "1": "字段元数据概览",
        "2": "描述性统计",
        "3": "数值字段频数分布",
        "4": "字段相关系数",
        "0": "返回主菜单",
    }
    while True:
        show_menu("统计分析", options)
        choice = ask_choice(options)
        if choice == "0":
            return
        actions = {
            "1": ("字段元数据概览", run_metadata_view),
            "2": ("描述性统计", run_descriptive),
            "3": ("频数分布", run_frequency),
            "4": ("相关系数", run_correlation),
        }
        name, action = actions[choice]
        safe_run(session, name, lambda action=action: action(session))


# ---------------------------------------------------------------- 5. splitting and export

def run_split_export(session):
    df = session.require_df()
    column = ask_column(df, "请输入拆分字段（分类字段）名称或编号")
    source = df
    if session.formatting_rules and ask_yes_no("是否应用已配置的格式化规则（将基于原始数据导出）？"):
        source = dp.apply_formatting_rules(session.raw_sheets[session.current_sheet],
                                           session.formatting_rules)
    if column not in source.columns:
        raise ValueError(f"字段 '{column}' 在待导出数据中不存在")
    modes = {"1": "单个Excel文件，每个取值对应一个工作表",
             "2": "多个独立Excel文件，每个取值对应一个文件"}
    show_menu("导出方式", modes)
    mode = {"1": "single", "2": "separate"}[ask_choice(modes)]
    output_dir = ask("请输入输出目录（留空默认为 output）", allow_empty=True) or "output"
    base_name = ask("请输入输出文件名（不含扩展名，留空默认为 split_result）",
                    allow_empty=True) or "split_result"
    partitions = exporter.split_by_field(source, column)
    paths, info = exporter.export_partitions_excel(partitions, output_dir, base_name, mode)
    print("拆分结果（工作表名 / 记录数）：")
    for item in info:
        print(f"  {item['sheetName']} / {item['rowCount']}")
    print("已生成文件：")
    for path in paths:
        print(f"  {os.path.abspath(path)}")


def run_csv_export(session):
    scopes = {"1": "仅当前工作表", "2": "所有已导入工作表"}
    show_menu("导出范围", scopes)
    if ask_choice(scopes) == "1":
        sheets = {session.current_sheet: session.require_df()}
    else:
        sheets = dict(session.working_sheets)
    delimiters = {"1": ("逗号 ,", ","), "2": ("分号 ;", ";"), "3": ("制表符", "\t"),
                  "4": ("竖线 |", "|")}
    show_menu("CSV分隔符", {k: v[0] for k, v in delimiters.items()})
    delimiter = delimiters[ask_choice({k: v[0] for k, v in delimiters.items()})][1]
    encoding = ask("请输入文件编码（留空默认为 utf-8-sig）", allow_empty=True) or "utf-8-sig"
    exporter.validate_encoding(encoding)
    output_dir = ask("请输入输出目录（留空默认为 output）", allow_empty=True) or "output"
    paths = exporter.batch_export_csv(sheets, output_dir, delimiter, encoding)
    print("已导出 CSV 文件：")
    for path in paths:
        print(f"  {os.path.abspath(path)}")


def menu_export(session):
    options = {
        "1": "按分类字段拆分并导出Excel",
        "2": "批量导出CSV",
        "0": "返回主菜单",
    }
    while True:
        show_menu("数据拆分与导出", options)
        choice = ask_choice(options)
        if choice == "0":
            return
        if choice == "1":
            safe_run(session, "数据拆分导出Excel", lambda: run_split_export(session))
        elif choice == "2":
            safe_run(session, "批量导出CSV", lambda: run_csv_export(session))


# ---------------------------------------------------------------- 6. history and results

def view_history(session):
    if not session.history:
        print("暂无本次会话的操作历史。")
        return
    print(f"{'时间':<22}{'操作类型':<16}{'状态'}")
    for entry in session.history:
        print(f"{entry.timestamp:<22}{entry.operationType:<16}{entry.status}")


def view_saved_results(session):
    names = session.list_saved_results()
    if not names:
        print("暂无已保存的分析结果。")
        return
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")


def load_saved_result(session):
    names = session.list_saved_results()
    if not names:
        raise ValueError("暂无已保存的分析结果")
    view_saved_results(session)
    index = ask_int("请输入要加载的结果编号", minimum=1, maximum=len(names))
    print(session.load_result(names[index - 1]))


def view_history_file(session):
    path = os.path.join(session.result_dir, "history.json")
    if not os.path.isfile(path):
        raise ValueError("尚无已保存的历史记录文件")
    with open(path, encoding="utf-8") as handle:
        entries = json.load(handle)
    print(f"{'时间':<22}{'操作类型':<16}{'状态'}")
    for entry in entries:
        print(f"{entry.get('timestamp', ''):<22}{entry.get('operationType', ''):<16}"
              f"{entry.get('status', '')}")


def menu_history(session):
    options = {
        "1": "查看本次会话操作历史",
        "2": "查看已保存的分析结果列表",
        "3": "加载并显示已保存的分析结果",
        "4": "保存当前操作历史到文件",
        "5": "查看已保存的历史记录文件",
        "0": "返回主菜单",
    }
    while True:
        show_menu("历史记录与结果", options)
        choice = ask_choice(options)
        if choice == "0":
            return
        if choice == "1":
            safe_run(session, "查看操作历史", lambda: view_history(session))
        elif choice == "2":
            safe_run(session, "查看已保存结果", lambda: view_saved_results(session))
        elif choice == "3":
            safe_run(session, "加载分析结果", lambda: load_saved_result(session))
        elif choice == "4":
            path = session.save_history()
            print(f"操作历史已保存至: {path}")
        elif choice == "5":
            safe_run(session, "查看历史记录文件", lambda: view_history_file(session))


# ---------------------------------------------------------------- main loop

HANDLERS = {
    "1": menu_import,
    "2": menu_format,
    "3": menu_clean,
    "4": menu_stats,
    "5": menu_export,
    "6": menu_history,
}


def main():
    session = Session()
    print("欢迎使用命令行数据预处理与分析工具")
    print("提示：在任意功能菜单中输入 g+编号（如 g3）可直接切换到对应功能。")
    pending = None
    try:
        while True:
            try:
                if pending is None:
                    show_menu("主菜单", MAIN_MENU)
                    choice = ask_choice(MAIN_MENU, "请输入功能编号: ")
                else:
                    choice = pending
                    pending = None
                if choice == "0":
                    break
                HANDLERS[choice](session)
            except MenuSwitch as switch:
                pending = None if switch.target == "0" else switch.target
    except (EOFError, KeyboardInterrupt):
        print("\n输入结束，程序退出。")
    finally:
        if session.history:
            try:
                path = session.save_history()
                print(f"操作历史已保存至: {path}")
            except OSError:
                print("警告：无法保存操作历史文件。")
    print("感谢使用，再见！")
