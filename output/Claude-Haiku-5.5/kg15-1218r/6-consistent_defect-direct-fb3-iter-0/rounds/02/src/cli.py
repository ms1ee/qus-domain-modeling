"""Interactive command-line interface with menus, input validation and Chinese prompts."""

import math

import pandas as pd

from . import analysis, data_io, data_processor as dp, exporter
from .session import Session

DELIMITER_OPTIONS = {
    "1": ("逗号 ,", ","),
    "2": ("分号 ;", ";"),
    "3": ("空格", " "),
    "4": ("竖线 |", "|"),
    "5": ("自定义", None),
}
QUOTE_OPTIONS = {
    "1": ("不标记", "none"),
    "2": ("单引号 '", "single"),
    "3": ("双引号 \"", "double"),
}
DATE_OPTIONS = {
    "1": ("日期 YYYY-MM-DD", "date"),
    "2": ("日期时间 YYYY-MM-DDTHH:MM:SS", "datetime"),
}
NUMERIC_OPTIONS = {
    "1": ("固定小数位", "fixed"),
    "2": ("百分比", "percent"),
    "3": ("科学计数法", "scientific"),
}
STRING_OPTIONS = {
    "1": ("转大写", "upper"),
    "2": ("转小写", "lower"),
    "3": ("首字母大写", "title"),
    "4": ("去除首尾空格", "strip"),
    "5": ("去除所有空格", "remove_spaces"),
    "6": ("过滤特殊字符", "filter_special"),
}
FILL_OPTIONS = {
    "1": ("均值", "mean"),
    "2": ("中位数", "median"),
    "3": ("众数", "mode"),
    "4": ("自定义数值", "custom"),
}
DISTRIBUTION_OPTIONS = {
    "1": ("等宽分箱", "width"),
    "2": ("等频分箱", "frequency"),
}
CORRELATION_OPTIONS = {
    "1": ("Pearson", "pearson"),
    "2": ("Spearman", "spearman"),
}
OUTLIER_METHOD_OPTIONS = {
    "1": ("IQR 四分位距法", "iqr"),
    "2": ("Z-score 法", "zscore"),
}
OUTLIER_ACTION_OPTIONS = {
    "1": ("标记异常值（新增标记列）", "mark"),
    "2": ("替换异常值（截断至边界）", "replace"),
}
ZSCORE_ACTION_OPTIONS = {
    "1": ("检测异常值", "detect"),
    "2": ("Z-score 标准化（新增列）", "normalize"),
}
ENCODING_OPTIONS = {
    "1": ("UTF-8 (带BOM，Excel友好)", "utf-8-sig"),
    "2": ("UTF-8", "utf-8"),
    "3": ("GBK", "gbk"),
}
SCOPE_OPTIONS = {
    "1": ("当前工作表数据", "current"),
    "2": ("所有已导入工作表", "all"),
}


class ReturnToMain(Exception):
    """Raised when the user enters 'm' inside a submenu to jump back to the main menu."""


# ---------------------------------------------------------------- input helpers

def prompt(text):
    try:
        return input(text).strip()
    except EOFError:
        print()
        raise SystemExit(0)


def ask_nonempty(text):
    while True:
        raw = prompt(text)
        if raw:
            return raw
        print("输入不能为空，请重新输入。")


def ask_number(text, cast=int, default=None, minimum=None, maximum=None, exclusive_min=False):
    type_name = "整数" if cast is int else "数字"
    while True:
        raw = prompt(text)
        if raw == "" and default is not None:
            return default
        try:
            value = cast(raw)
        except ValueError:
            print(f"输入无效：请输入{type_name}。")
            continue
        if cast is float and not math.isfinite(value):
            print("输入无效：请输入有限的数字。")
            continue
        if minimum is not None:
            if exclusive_min and value <= minimum:
                print(f"输入无效：数值必须大于 {minimum}。")
                continue
            if not exclusive_min and value < minimum:
                print(f"输入无效：数值不能小于 {minimum}。")
                continue
        if maximum is not None and value > maximum:
            print(f"输入无效：数值不能大于 {maximum}。")
            continue
        return value


def ask_yes_no(text, default=None):
    hint = ""
    if default is True:
        hint = " (默认 y)"
    elif default is False:
        hint = " (默认 n)"
    while True:
        raw = prompt(f"{text}{hint} [y/n]: ").lower()
        if raw == "" and default is not None:
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_option(title, options):
    """Show numbered options and return the value of the chosen one."""
    print(title)
    for key, (label, _) in options.items():
        print(f"  {key}. {label}")
    while True:
        raw = prompt("请输入编号: ")
        if raw in options:
            return options[raw][1]
        print("输入无效：请输入列表中的编号。")


def ask_menu(title, options):
    """Show a menu and return the selected key. Entering 'm' returns to the main menu."""
    print(f"\n--- {title} ---")
    for key, label in options.items():
        print(f"  {key}. {label}")
    print("  (输入 m 直接返回主菜单)")
    while True:
        raw = prompt("请选择功能编号: ")
        if raw.lower() == "m":
            raise ReturnToMain()
        if raw in options:
            return raw
        print("输入无效：请输入菜单中的编号。")


def ask_delimiter():
    value = ask_option("请选择分隔符:", DELIMITER_OPTIONS)
    if value is None:
        return ask_nonempty("请输入自定义分隔符: ")
    return value


def require_data(session):
    if not session.has_data():
        print("请先在【数据导入】中导入数据。")
        return False
    return True


def _is_numeric(series):
    return analysis.is_numeric_series(series)


def show_columns(columns):
    for index, column in enumerate(columns, 1):
        print(f"  {index}. {column}")


def _resolve_column(raw, columns):
    for column in columns:
        if str(column) == raw:
            return column
    if raw.isdigit() and 1 <= int(raw) <= len(columns):
        return columns[int(raw) - 1]
    return None


def ask_column(df, text, numeric_only=False):
    columns = [c for c in df.columns if not numeric_only or _is_numeric(df[c])]
    if not columns:
        raise ValueError("当前数据没有符合条件的字段。")
    show_columns(columns)
    while True:
        raw = prompt(text)
        column = _resolve_column(raw, columns)
        if column is not None:
            return column
        print("输入无效：请输入列表中的字段编号或字段名。")


def resolve_columns(raw, df):
    """Resolve comma-separated field names/indices; raises ValueError with Chinese message."""
    columns = list(df.columns)
    result = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        column = _resolve_column(part, columns)
        if column is None:
            raise ValueError(f"字段 '{part}' 不存在。")
        if column not in result:
            result.append(column)
    if not result:
        raise ValueError("未选择任何字段。")
    return result


def ask_columns(df, text):
    show_columns(list(df.columns))
    while True:
        raw = prompt(text)
        try:
            return resolve_columns(raw, df)
        except ValueError as exc:
            print(f"输入无效：{exc}")


def print_nested(data, indent=0):
    for key, value in data.items():
        pad = "  " * indent
        if isinstance(value, dict):
            print(f"{pad}{key}:")
            print_nested(value, indent + 1)
        elif isinstance(value, float):
            print(f"{pad}{key}: {value:.4f}")
        else:
            print(f"{pad}{key}: {value}")


def apply_transform(session, result, operation, summary):
    """Preview a transformed table and, on confirmation, make it the working data."""
    print("结果预览（前10行）:")
    print(result.head(10).to_string(index=False))
    print(f"结果共 {len(result)} 行，{len(result.columns)} 列。")
    if ask_yes_no("是否将该结果设为当前数据？", default=True):
        session.df = result.reset_index(drop=True)
        session.record(operation, summary, result)
        print("已更新当前数据。")
    else:
        print("已取消，当前数据保持不变。")


def add_format_rule(session, rule):
    """Preview a formatting rule and store it for use during export."""
    description = dp.describe_rule(rule)
    preview = dp.apply_rules(session.df, [rule])
    print("格式化预览（前10行）:")
    print(preview.head(10).to_string(index=False))
    if ask_yes_no("是否保存该格式化规则（导出时可应用）？", default=True):
        session.rules.append(rule)
        session.record("格式化规则", description)
        print("规则已保存。")
    else:
        print("已取消。")


def export_source(session):
    """Return the data to export, applying the configured formatting rules if requested."""
    if session.rules and ask_yes_no("是否应用已配置的格式化规则到导出数据？", default=True):
        return dp.apply_rules(session.df, session.rules)
    return session.df.copy()


# ---------------------------------------------------------------- data import

def menu_import(session):
    options = {
        "1": "导入 Excel 文件（选择单个/多个/全部工作表）",
        "2": "查看数据元数据",
        "3": "数据预览",
        "4": "切换当前工作表",
        "5": "恢复当前工作表原始数据",
        "0": "返回主菜单",
    }
    while True:
        choice = ask_menu("数据导入", options)
        if choice == "0":
            return
        if choice == "1":
            import_file(session)
        elif choice == "2":
            if require_data(session):
                print(data_io.metadata(session.df).to_string(index=False))
                print(f"共 {len(session.df)} 行，{len(session.df.columns)} 列。")
        elif choice == "3":
            if require_data(session):
                n = ask_number("请输入预览行数（默认 10）: ", default=10, minimum=1)
                print(data_io.preview(session.df, n).to_string(index=False))
        elif choice == "4":
            switch_sheet(session)
        elif choice == "5":
            if require_data(session):
                session.restore_original()
                print("已恢复当前工作表的原始数据。")


def parse_sheet_selection(raw, names):
    if raw.lower() == "all":
        return list(names)
    selected = []
    for part in raw.split(","):
        part = part.strip()
        if not part.isdigit() or not (1 <= int(part) <= len(names)):
            raise ValueError(f"工作表编号 '{part}' 无效。")
        name = names[int(part) - 1]
        if name not in selected:
            selected.append(name)
    if not selected:
        raise ValueError("未选择任何工作表。")
    return selected


def import_file(session):
    path = ask_nonempty("请输入 Excel 文件路径（.xlsx/.xls）: ").strip('"').strip("'")
    try:
        names = data_io.list_sheets(path)
    except (FileNotFoundError, ValueError, ImportError) as exc:
        print(f"导入失败：{exc}")
        return
    print(f"共发现 {len(names)} 个工作表:")
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    while True:
        raw = ask_nonempty("请选择工作表编号（单个如 1，多个如 1,3，全部输入 all）: ")
        try:
            selected = parse_sheet_selection(raw, names)
            break
        except ValueError as exc:
            print(f"输入无效：{exc}")
    sheets = data_io.read_sheets(path, selected)
    session.load_sheets(path, sheets)
    print(f"已导入 {len(selected)} 个工作表，当前工作表: {session.active_sheet}")
    print(f"当前数据共 {len(session.df)} 行，{len(session.df.columns)} 列。")
    session.record("数据导入", f"文件 {path}，工作表 {', '.join(selected)}")


def switch_sheet(session):
    if not session.has_data():
        print("请先导入数据。")
        return
    names = list(session.sheets.keys())
    if len(names) <= 1:
        print("当前仅导入了一个工作表。")
        return
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    while True:
        raw = ask_nonempty("请选择工作表编号: ")
        if raw.isdigit() and 1 <= int(raw) <= len(names):
            session.activate_sheet(names[int(raw) - 1])
            print(f"已切换到工作表: {session.active_sheet}")
            return
        print("输入无效：请输入列表中的编号。")


# ---------------------------------------------------------------- format operations

def menu_format(session):
    options = {
        "1": "行转列（按键聚合合并值）",
        "2": "列转行（逐行模式，逗号分隔）",
        "3": "枚举值替换（key=value 映射）",
        "4": "数值格式化（小数位/百分比/科学计数法）",
        "5": "日期标准化（ISO 8601）",
        "6": "字符串处理（大小写/空格/特殊字符）",
        "7": "查看已配置的格式化规则",
        "8": "清空格式化规则",
        "0": "返回主菜单",
    }
    while True:
        choice = ask_menu("数据格式操作", options)
        if choice == "0":
            return
        if choice == "7":
            if not session.rules:
                print("尚未配置格式化规则。")
            for index, rule in enumerate(session.rules, 1):
                print(f"  {index}. {dp.describe_rule(rule)}")
            continue
        if choice == "8":
            session.rules = []
            print("已清空格式化规则。")
            continue
        if not require_data(session):
            continue
        try:
            if choice == "1":
                row_to_column_flow(session)
            elif choice == "2":
                column_to_row_flow(session)
            elif choice == "3":
                mapping_flow(session)
            elif choice == "4":
                numeric_flow(session)
            elif choice == "5":
                date_flow(session)
            elif choice == "6":
                string_flow(session)
        except ValueError as exc:
            print(f"操作失败：{exc}")


def row_to_column_flow(session):
    df = session.df
    key = ask_column(df, "请选择聚合键字段（编号或名称）: ")
    value = ask_column(df, "请选择需要合并的值字段（编号或名称）: ")
    delimiter = ask_delimiter()
    connector = prompt("请输入中间连接符（回车默认 ':'）: ") or ":"
    prefix = prompt("值的前缀文本（可留空）: ")
    suffix = prompt("值的后缀文本（可留空）: ")
    result = dp.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    summary = f"行转列: 键={key}, 值={value}, 分隔符={delimiter!r}, 结果 {len(result)} 行"
    apply_transform(session, result, "行转列", summary)


def column_to_row_flow(session):
    df = session.df
    columns = ask_columns(df, "请选择需要转换的字段（多个用逗号分隔，如 1,2,3）: ")
    connector = prompt("字段名与值之间的连接符（回车默认 '='）: ") or "="
    include_names = ask_yes_no("输出时是否包含字段名？", default=False)
    quote = ask_option("请选择文本标记方式:", QUOTE_OPTIONS)
    prefix = prompt("每个元素的前缀文本（可留空）: ")
    suffix = prompt("每个元素的后缀文本（可留空）: ")
    output = prompt("输出列名（回车默认 row_text）: ") or "row_text"
    result = dp.column_to_row(df, columns, connector, include_names, quote, prefix, suffix, output)
    names = ", ".join(str(c) for c in columns)
    summary = f"列转行: 字段={names}, 标记={quote}, 分隔符=逗号"
    apply_transform(session, result, "列转行", summary)


def mapping_flow(session):
    column = ask_column(session.df, "请选择需要替换的枚举字段（编号或名称）: ")
    while True:
        text = ask_nonempty("请输入映射关系（格式 原值=新值，多个用分号分隔）: ")
        try:
            mapping = dp.parse_mapping_text(text)
            break
        except ValueError as exc:
            print(f"输入无效：{exc}")
    rule = {"type": "mapping", "column": column, "mapping": mapping}
    add_format_rule(session, rule)


def numeric_flow(session):
    column = ask_column(session.df, "请选择数值字段（编号或名称）: ", numeric_only=True)
    mode = ask_option("请选择数值格式:", NUMERIC_OPTIONS)
    decimals = ask_number("请输入小数位数（默认 2）: ", default=2, minimum=0, maximum=15)
    rule = {"type": "numeric", "column": column, "mode": mode, "decimals": decimals}
    add_format_rule(session, rule)


def date_flow(session):
    column = ask_column(session.df, "请选择日期字段（编号或名称）: ")
    fmt = ask_option("请选择日期格式:", DATE_OPTIONS)
    rule = {"type": "date", "column": column, "fmt": fmt}
    add_format_rule(session, rule)


def string_flow(session):
    column = ask_column(session.df, "请选择文本字段（编号或名称）: ")
    mode = ask_option("请选择字符串处理方式:", STRING_OPTIONS)
    rule = {"type": "string", "column": column, "mode": mode}
    add_format_rule(session, rule)


# ---------------------------------------------------------------- data cleaning

def menu_clean(session):
    options = {
        "1": "缺失值统计（按记录）",
        "2": "删除含缺失值的记录",
        "3": "缺失值填充（仅数值字段）",
        "4": "异常值检测（IQR 四分位距法）",
        "5": "Z-score 检测 / 标准化",
        "6": "异常值处理（标记或替换）",
        "0": "返回主菜单",
    }
    while True:
        choice = ask_menu("数据内容清洗", options)
        if choice == "0":
            return
        if not require_data(session):
            continue
        try:
            if choice == "1":
                missing_stats_flow(session)
            elif choice == "2":
                delete_missing_flow(session)
            elif choice == "3":
                fill_missing_flow(session)
            elif choice == "4":
                iqr_flow(session)
            elif choice == "5":
                zscore_flow(session)
            elif choice == "6":
                outlier_handle_flow(session)
        except ValueError as exc:
            print(f"操作失败：{exc}")


def missing_stats_flow(session):
    stats = dp.missing_statistics(session.df)
    print(f"总记录数: {stats['total_rows']}")
    print(f"含缺失值记录数: {stats['rows_with_missing']}")
    print(f"完整记录数: {stats['complete_rows']}")
    print(f"缺失记录占比: {stats['missing_ratio']:.2%}")
    summary = f"缺失记录 {stats['rows_with_missing']}/{stats['total_rows']}"
    session.record("缺失值统计", summary)


def delete_missing_flow(session):
    df = session.df
    raw = prompt("指定检查的字段（多个用逗号分隔，回车表示全部字段）: ")
    columns = resolve_columns(raw, df) if raw else None
    result = dp.drop_missing_rows(df, columns)
    removed = len(df) - len(result)
    summary = f"删除缺失记录 {removed} 行"
    print(summary)
    apply_transform(session, result, "删除缺失值", summary)


def fill_missing_flow(session):
    df = session.df
    column = ask_column(df, "请选择需要填充的数值字段（编号或名称）: ", numeric_only=True)
    method = ask_option("请选择填充方式:", FILL_OPTIONS)
    if method == "custom":
        value = ask_number("请输入自定义填充数值: ", cast=float)
        method = f"custom:{value}"
    missing_count = int(df[column].isna().sum())
    result = dp.handle_missing_values_fill(df, column, method)
    summary = f"字段 {column} 使用 {method} 填充 {missing_count} 个缺失值"
    print(summary)
    apply_transform(session, result, "缺失值填充", summary)


def iqr_flow(session):
    df = session.df
    column = ask_column(df, "请选择数值字段（编号或名称）: ", numeric_only=True)
    lower, upper = analysis.outlier_bounds(analysis.require_numeric(df, column), "iqr")
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"IQR 边界: 下界 {lower:.4f}，上界 {upper:.4f}")
    print(f"异常值记录数: {len(outliers)}")
    if not outliers.empty:
        print(outliers.head(10).to_string(index=False))
    session.record("IQR异常值检测", f"字段 {column}，异常值 {len(outliers)} 条", outliers if len(outliers) else None)


def zscore_flow(session):
    df = session.df
    column = ask_column(df, "请选择数值字段（编号或名称）: ", numeric_only=True)
    threshold = ask_number("请输入 Z-score 阈值（默认 3.0）: ", cast=float, default=3.0,
                           minimum=0, exclusive_min=True)
    action = ask_option("请选择处理方式:", ZSCORE_ACTION_OPTIONS)
    if action == "detect":
        outliers = analysis.detect_outliers_zscore(df, column, threshold)
        print(f"|Z| > {threshold} 的异常值记录数: {len(outliers)}")
        if not outliers.empty:
            print(outliers.head(10).to_string(index=False))
        session.record("Z-score异常值检测", f"字段 {column}，阈值 {threshold}，异常值 {len(outliers)} 条",
                       outliers if len(outliers) else None)
    else:
        result = analysis.zscore_normalize(df, column)
        summary = f"Z-score 标准化字段 {column}，新增列 {column}_zscore"
        apply_transform(session, result, "Z-score标准化", summary)


def outlier_handle_flow(session):
    df = session.df
    column = ask_column(df, "请选择数值字段（编号或名称）: ", numeric_only=True)
    method = ask_option("请选择检测方法:", OUTLIER_METHOD_OPTIONS)
    threshold = 3.0
    if method == "zscore":
        threshold = ask_number("请输入 Z-score 阈值（默认 3.0）: ", cast=float, default=3.0,
                               minimum=0, exclusive_min=True)
    action = ask_option("请选择异常值处理方式:", OUTLIER_ACTION_OPTIONS)
    count = int(analysis.outlier_mask(df, column, method, threshold).sum())
    result = dp.handle_outliers(df, column, action, method, threshold)
    summary = f"字段 {column}，方法 {method}，{action}，异常值 {count} 个"
    apply_transform(session, result, "异常值处理", summary)


# ---------------------------------------------------------------- statistical analysis

def menu_analysis(session):
    options = {
        "1": "描述性统计",
        "2": "数值字段频数分布（等宽/等频分箱）",
        "3": "相关系数矩阵（Pearson/Spearman）",
        "0": "返回主菜单",
    }
    while True:
        choice = ask_menu("统计分析", options)
        if choice == "0":
            return
        if not require_data(session):
            continue
        try:
            if choice == "1":
                descriptive_flow(session)
            elif choice == "2":
                distribution_flow(session)
            elif choice == "3":
                correlation_flow(session)
        except ValueError as exc:
            print(f"分析失败：{exc}")


def descriptive_flow(session):
    df = session.df
    column = ask_column(df, "请选择需要统计的字段（编号或名称）: ")
    stats = analysis.get_descriptive_stats(df, column)
    print(f"字段 {column} 的描述性统计:")
    print_nested(stats, 1)
    session.record("描述性统计", f"字段 {column}")


def distribution_flow(session):
    df = session.df
    column = ask_column(df, "请选择数值字段（编号或名称）: ", numeric_only=True)
    method = ask_option("请选择分箱方式:", DISTRIBUTION_OPTIONS)
    bins = ask_number("请输入分箱数（默认 10）: ", default=10, minimum=2)
    table = analysis.frequency_distribution(df, column, bins, method)
    print(table.to_string(index=False))
    session.record("频数分布", f"字段 {column}，{method}，{bins} 箱", table)


def correlation_flow(session):
    df = session.df
    method = ask_option("请选择相关系数方法:", CORRELATION_OPTIONS)
    matrix = analysis.correlation_matrix(df, method)
    print(matrix.round(4).to_string())
    session.record("相关系数", f"方法 {method}，字段数 {len(matrix.columns)}", matrix.reset_index())


# ---------------------------------------------------------------- splitting and export

def menu_export(session):
    options = {
        "1": "按分类字段拆分，导出为独立 Excel 文件",
        "2": "批量导出 CSV",
        "0": "返回主菜单",
    }
    while True:
        choice = ask_menu("数据拆分与导出", options)
        if choice == "0":
            return
        if not require_data(session):
            continue
        try:
            if choice == "1":
                split_export_flow(session)
            elif choice == "2":
                csv_export_flow(session)
        except (ValueError, OSError) as exc:
            print(f"导出失败：{exc}")


def split_export_flow(session):
    column = ask_column(session.df, "请选择拆分依据字段（编号或名称）: ")
    out_dir = prompt("请输入输出目录（回车默认 output/split）: ") or "output/split"
    data = export_source(session)
    results = exporter.export_split_excel(data, column, out_dir)
    print(f"共导出 {len(results)} 个 Excel 文件:")
    for path, sheet_name, original in results:
        note = "" if sheet_name == str(original) else "（工作表名已调整为合法名称）"
        print(f"  {path}  工作表: {sheet_name} {note}")
    session.record("拆分导出Excel", f"字段 {column}，导出 {len(results)} 个文件，目录 {out_dir}")


def csv_export_flow(session):
    scope = ask_option("请选择导出范围:", SCOPE_OPTIONS)
    delimiter = ask_delimiter()
    encoding = ask_option("请选择编码:", ENCODING_OPTIONS)
    out_dir = prompt("请输入输出目录（回车默认 output/csv）: ") or "output/csv"
    if scope == "current":
        frames = {session.active_sheet or "data": export_source(session)}
    else:
        frames = {name: df.copy() for name, df in session.sheets.items()}
    paths = exporter.export_csv_files(frames, out_dir, delimiter, encoding)
    for path in paths:
        print(f"  已导出: {path}")
    session.record("批量导出CSV", f"{len(paths)} 个文件，分隔符 {delimiter!r}，编码 {encoding}")


# ---------------------------------------------------------------- history

def menu_history(session):
    options = {
        "1": "查看操作历史",
        "2": "保存历史及结果到目录",
        "3": "从目录加载历史并载入某条结果为当前数据",
        "0": "返回主菜单",
    }
    while True:
        choice = ask_menu("历史记录", options)
        if choice == "0":
            return
        try:
            if choice == "1":
                session.show_history()
            elif choice == "2":
                directory = prompt("请输入保存目录（回车默认 history_output）: ") or "history_output"
                saved = session.save_history(directory)
                print(f"历史记录已保存到 {directory}，结果文件 {saved} 个。")
            elif choice == "3":
                load_history_flow(session)
        except (ValueError, OSError) as exc:
            print(f"操作失败：{exc}")


def load_history_flow(session):
    directory = ask_nonempty("请输入历史记录目录: ")
    count = session.load_history(directory)
    print(f"已加载 {count} 条历史记录。")
    session.show_history()
    if count == 0:
        return
    entry_id = ask_number("请输入要载入为当前数据的记录编号（回车取消）: ", default=0,
                          minimum=0, maximum=count)
    if entry_id == 0:
        return
    result = session.load_result(entry_id)
    session.df = result.reset_index(drop=True)
    print(f"已将记录 {entry_id} 的结果载入为当前数据（{len(session.df)} 行）。")


# ---------------------------------------------------------------- main loop

MAIN_OPTIONS = {
    "1": ("数据导入", menu_import),
    "2": ("数据格式操作", menu_format),
    "3": ("数据内容清洗", menu_clean),
    "4": ("统计分析", menu_analysis),
    "5": ("数据拆分与导出", menu_export),
    "6": ("历史记录", menu_history),
    "0": ("退出", None),
}


def main():
    session = Session()
    print("=== 命令行数据预处理与分析工具 ===")
    print("提示：子菜单中输入 m 可直接返回主菜单。")
    while True:
        print("\n主菜单:")
        for key, (label, _) in MAIN_OPTIONS.items():
            print(f"  {key}. {label}")
        choice = prompt("请选择功能编号: ")
        if choice not in MAIN_OPTIONS:
            print("输入无效：请输入主菜单中的编号。")
            continue
        if choice == "0":
            if ask_yes_no("确认退出程序吗？", default=False):
                print("再见！")
                break
            continue
        handler = MAIN_OPTIONS[choice][1]
        try:
            handler(session)
        except ReturnToMain:
            continue
        except Exception as exc:  # keep the interactive session alive
            print(f"操作失败：{exc}")
