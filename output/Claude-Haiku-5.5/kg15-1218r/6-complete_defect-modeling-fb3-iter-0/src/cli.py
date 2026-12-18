"""Interactive command-line interface for the data preprocessing and analysis tool."""
import os
import re

import pandas as pd

import analysis
import data_import
import data_processor
import formatting
import splitting
import transform
from session import ToolSession

MENU_ITEMS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史记录"),
]
MENU_KEYS = [key for key, _ in MENU_ITEMS]
SWITCH_PATTERN = re.compile(r"^/([0-6])$")
DISPLAY_ROWS = 50

DELIMITER_OPTIONS = [
    ("逗号 ( , )", ","),
    ("分号 ( ; )", ";"),
    ("竖线 ( | )", "|"),
    ("空格", " "),
    ("换行", "\n"),
    ("自定义", None),
]
TEXT_MARK_OPTIONS = [
    ("不加标记", "none"),
    ("单引号 ( ' )", "single"),
    ("双引号 ( \" )", "double"),
]
DATE_FORMAT_OPTIONS = [
    ("2024-01-31", "%Y-%m-%d"),
    ("2024/01/31", "%Y/%m/%d"),
    ("2024年01月31日", "%Y年%m月%d日"),
    ("20240131", "%Y%m%d"),
    ("自定义格式", None),
]
NUMBER_FORMAT_OPTIONS = [
    ("普通小数", "fixed"),
    ("百分比", "percent"),
    ("科学计数法", "scientific"),
]
STRING_MODE_OPTIONS = [
    ("转大写", "upper"),
    ("转小写", "lower"),
    ("首字母大写", "title"),
    ("去除首尾空格", "strip"),
    ("去除所有空格", "remove_spaces"),
    ("过滤特殊字符", "filter_special"),
]


class SwitchRequest(BaseException):
    """Raised when the user types /<key> to jump directly to another function."""

    def __init__(self, key):
        super().__init__(key)
        self.key = key


class OperationCancelled(Exception):
    """Raised when the user cancels an operation."""


# ---------------------------------------------------------------- input helpers

def ask(prompt, keep_spaces=False):
    """Read one line; handles the /<key> direct-switch command."""
    raw = input(prompt)
    stripped = raw.strip()
    match = SWITCH_PATTERN.match(stripped)
    if match:
        raise SwitchRequest(match.group(1))
    return raw if keep_spaces else stripped


def ask_choice(prompt, options):
    while True:
        raw = ask(prompt)
        if raw in options:
            return raw
        print(f"输入无效，请从 {'、'.join(options)} 中选择。")


def ask_int(prompt, min_value=None, max_value=None, default=None):
    while True:
        suffix = f"（默认 {default}）" if default is not None else ""
        raw = ask(f"{prompt}{suffix}: ")
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt, min_value=0.0, max_value=1.0):
    while True:
        raw = ask(f"{prompt}: ")
        try:
            value = float(raw)
        except ValueError:
            print("请输入有效的数值。")
            continue
        if value < min_value or value > max_value:
            print(f"输入值必须在 {min_value} 到 {max_value} 之间。")
            continue
        return value


def ask_text(prompt, default="", allow_empty=False, keep_spaces=False):
    while True:
        suffix = f"（默认 {default}）" if default else ""
        raw = ask(f"{prompt}{suffix}: ", keep_spaces=keep_spaces)
        if raw == "":
            if default:
                return default
            if allow_empty:
                return ""
            print("输入不能为空。")
            continue
        return raw


def ask_yes_no(prompt, default=False):
    hint = "[y/n]"
    while True:
        raw = ask(f"{prompt} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_path(prompt, must_exist=True):
    while True:
        raw = ask(f"{prompt}（直接回车取消）: ").strip('"').strip("'")
        if raw == "":
            raise OperationCancelled()
        if must_exist and not os.path.exists(raw):
            print("路径不存在，请重新输入。")
            continue
        return raw


def ask_option(title, options):
    """Show numbered options and return the value of the chosen one."""
    print(title)
    for index, (label, _) in enumerate(options, 1):
        print(f"  {index}. {label}")
    position = ask_int("请选择编号", 1, len(options))
    return options[position - 1][1]


def _resolve(options, token):
    if token.isdigit() and 1 <= int(token) <= len(options):
        return options[int(token) - 1]
    if token in options:
        return token
    return None


def _print_fields(df):
    for index, column in enumerate(df.columns, 1):
        kind = data_import.infer_field_type(df[column])
        print(f"  {index}. {column} [{data_import.FIELD_TYPE_LABELS[kind]}]")


def ask_column(df, prompt="请选择字段", kind=None):
    """Ask for one field by number or name, optionally restricted to a field type."""
    columns = list(df.columns)
    _print_fields(df)
    while True:
        raw = ask(f"{prompt}（编号或字段名）: ")
        column = _resolve(columns, raw)
        if column is None:
            print("字段不存在，请重新输入。")
            continue
        if kind and data_import.infer_field_type(df[column]) != kind:
            print(f"该字段不是{data_import.FIELD_TYPE_LABELS[kind]}字段，请重新选择。")
            continue
        return column


def ask_columns(df, prompt="请选择字段"):
    """Ask for several fields separated by commas."""
    columns = list(df.columns)
    _print_fields(df)
    while True:
        raw = ask(f"{prompt}（多个用逗号分隔，编号或字段名）: ")
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        selected = []
        valid = True
        for token in tokens:
            column = _resolve(columns, token)
            if column is None:
                print(f"字段不存在: {token}")
                valid = False
                break
            if column not in selected:
                selected.append(column)
        if valid and selected:
            return selected
        if valid:
            print("请至少选择一个字段。")


def ask_sheet_selection(session):
    sheets = session.sheet_names
    for index, name in enumerate(sheets, 1):
        print(f"  {index}. {name}")
    while True:
        raw = ask("请输入要导入的工作表编号或名称（多个用逗号分隔）: ")
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        selected = []
        valid = True
        for token in tokens:
            name = _resolve(sheets, token)
            if name is None:
                print(f"工作表不存在: {token}")
                valid = False
                break
            if name not in selected:
                selected.append(name)
        if valid and selected:
            return selected
        if valid:
            print("请至少选择一个工作表。")


def ask_delimiter():
    value = ask_option("请选择分隔符:", DELIMITER_OPTIONS)
    if value is None:
        return ask_text("请输入自定义分隔符", keep_spaces=True)
    return value


def print_table(df, index=False):
    if df is None or df.empty:
        print("（无数据）")
        return
    print(df.head(DISPLAY_ROWS).to_string(index=index))
    if len(df) > DISPLAY_ROWS:
        print(f"... 共 {len(df)} 行，仅显示前 {DISPLAY_ROWS} 行")


def require_active(session):
    df = session.active_df()
    if df is None:
        raise ValueError("当前没有可用数据集，请先在【数据导入】中导入数据")
    return df


def require_workbook(session):
    if not session.workbook_path:
        raise ValueError("请先在【数据导入】中选择 Excel 文件")


def offer_save(session, df, base_name, result_type, index=False):
    """Ask whether to save a result as an Excel file; returns the path or ''."""
    if not ask_yes_no("是否将结果保存为 Excel 文件?", default=False):
        return ""
    path = session.save_table(df, base_name, result_type, index=index)
    print(f"结果已保存: {path}")
    return path


def run_operation(session, op_type, func):
    """Run an operation, print a Chinese status message and record it in history."""
    try:
        result = func()
    except OperationCancelled:
        print("已取消当前操作。")
        return None
    except Exception as exc:  # noqa: BLE001 - report any failure to the user
        print(f"操作失败: {exc}")
        session.history.add(op_type, "失败")
        return None
    session.history.add(op_type, "成功", result or "")
    print("操作完成。")
    return result


def run_menu(session, title, actions):
    options = ["0"] + [str(i) for i in range(1, len(actions) + 1)]
    while True:
        print(f"\n--- {title} ---")
        for index, (label, _) in enumerate(actions, 1):
            print(f"  {index}. {label}")
        print("  0. 返回主菜单")
        choice = ask_choice("请选择操作编号: ", options)
        if choice == "0":
            return
        label, handler = actions[int(choice) - 1]
        run_operation(session, label, lambda h=handler: h(session))


# ---------------------------------------------------------------- 1. data import

def menu_import(session):
    run_menu(session, "数据导入", [
        ("选择 Excel 文件并识别工作表", op_select_file),
        ("选择指定工作表导入", op_import_selected),
        ("批量导入全部工作表", op_import_all),
        ("切换当前数据集", op_switch_dataset),
        ("查看数据元数据", op_metadata),
        ("数据预览", op_preview),
    ])


def op_select_file(session):
    path = ask_path("请输入 Excel 文件路径")
    data_import.validate_excel_path(path)
    sheets = data_import.list_sheets(path)
    session.set_workbook(path, sheets)
    print(f"已识别 {len(sheets)} 个工作表:")
    for index, name in enumerate(sheets, 1):
        print(f"  {index}. {name}")
    return None


def _import_sheets(session, names):
    data = data_import.read_sheets(session.workbook_path, names)
    first = None
    for name in names:
        actual = session.add_dataset(name, data[name], make_active=False)
        if first is None:
            first = actual
    session.active_name = first
    print(f"已导入 {len(names)} 个工作表，当前数据集: {first}")
    for name in names:
        print(f"  {name}: {data[name].shape[0]} 行 x {data[name].shape[1]} 列")


def op_import_selected(session):
    require_workbook(session)
    names = ask_sheet_selection(session)
    _import_sheets(session, names)
    return None


def op_import_all(session):
    require_workbook(session)
    _import_sheets(session, list(session.sheet_names))
    return None


def op_switch_dataset(session):
    names = list(session.datasets)
    if not names:
        raise ValueError("当前没有已导入的数据集")
    for index, name in enumerate(names, 1):
        marker = "  (当前)" if name == session.active_name else ""
        print(f"  {index}. {name}{marker}")
    position = ask_int("请选择数据集编号", 1, len(names))
    session.active_name = names[position - 1]
    print(f"当前数据集已切换为: {session.active_name}")
    return None


def op_metadata(session):
    df = require_active(session)
    print_table(data_import.build_metadata(df))
    print(f"整体缺失值比例: {data_import.overall_missing_ratio(df):.2%}")
    return None


def op_preview(session):
    df = require_active(session)
    rows = ask_int("请输入预览行数", 1, 1000, default=10)
    print_table(data_import.preview(df, rows))
    return None


# ---------------------------------------------------------------- 2. format operations

def menu_format(session):
    run_menu(session, "数据格式操作", [
        ("行列转换（行转列 / 列转行）", op_transform),
        ("枚举值替换（映射表）", op_enum_replace),
        ("数值格式化", op_number_format),
        ("日期标准化", op_date_format),
        ("字符串处理", op_string_process),
        ("配置导出用格式化规则", op_configure_rule),
    ])


def op_transform(session):
    df = require_active(session)
    mode = ask_option("请选择转换方式:", [
        ("行转列（按聚合键合并值列）", "row"),
        ("列转行（逐行模式，文本拼接）", "column"),
    ])
    delimiter = ask_delimiter()
    connector = ask_text("请输入中间连接符（可留空）", allow_empty=True, keep_spaces=True)
    prefix = ask_text("请输入前缀文本（可留空）", allow_empty=True, keep_spaces=True)
    suffix = ask_text("请输入后缀文本（可留空）", allow_empty=True, keep_spaces=True)
    if mode == "row":
        key = ask_column(df, "请选择聚合键字段")
        value = ask_column(df, "请选择值字段")
        result = transform.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
        base = f"{session.active_name}_行转列"
    else:
        columns = ask_columns(df, "请选择参与转换的字段")
        text_mark = ask_option("请选择文本标记方式:", TEXT_MARK_OPTIONS)
        result = transform.column_to_row(df, columns, delimiter, connector, prefix, suffix, text_mark)
        base = f"{session.active_name}_列转行"
    name = session.add_dataset(base, result)
    print(f"转换结果已生成数据集: {name}")
    print_table(result)
    return offer_save(session, result, name, "行列转换")


def op_enum_replace(session):
    df = require_active(session)
    path = ask_path("请输入映射表文件路径（csv/xlsx，第一列为原值，第二列为新值）")
    mapping = formatting.load_mapping_table(path)
    column = ask_column(df, "请选择要替换的字段")
    session.set_active_df(formatting.replace_enum_values(df, column, mapping))
    print(f"映射表共 {len(mapping)} 条有效记录，字段 {column} 替换完成。")
    return None


def op_number_format(session):
    df = require_active(session)
    column = ask_column(df, "请选择数值字段", kind="numerical")
    decimals = ask_int("请输入小数位数", 0, 10, default=2)
    number_format = ask_option("请选择数值格式:", NUMBER_FORMAT_OPTIONS)
    session.set_active_df(formatting.format_numeric(df, column, decimals, number_format))
    print(f"字段 {column} 数值格式化完成。")
    return None


def op_date_format(session):
    df = require_active(session)
    column = ask_column(df, "请选择日期字段", kind="date")
    date_format = ask_option("请选择目标日期格式:", DATE_FORMAT_OPTIONS)
    if date_format is None:
        date_format = ask_text("请输入日期格式（如 %Y-%m-%d）")
    session.set_active_df(formatting.standardize_dates(df, column, date_format))
    print(f"字段 {column} 日期标准化完成。")
    return None


def op_string_process(session):
    df = require_active(session)
    column = ask_column(df, "请选择文本字段", kind="categorical")
    mode = ask_option("请选择字符串处理方式:", STRING_MODE_OPTIONS)
    session.set_active_df(formatting.process_strings(df, column, mode))
    print(f"字段 {column} 字符串处理完成。")
    return None


def op_configure_rule(session):
    df = require_active(session)
    print("配置的格式化规则将在【数据拆分与导出】中按需应用。")
    rule = {"columns": None, "decimal_places": None, "number_format": None,
            "date_format": None, "string_mode": None}
    if ask_yes_no("是否限定应用的字段", default=False):
        rule["columns"] = ask_columns(df, "请选择应用规则的字段")
    if ask_yes_no("是否设置数值格式"):
        rule["decimal_places"] = ask_int("请输入小数位数", 0, 10, default=2)
        rule["number_format"] = ask_option("请选择数值格式:", NUMBER_FORMAT_OPTIONS)
    if ask_yes_no("是否设置日期格式"):
        date_format = ask_option("请选择日期格式:", DATE_FORMAT_OPTIONS)
        if date_format is None:
            date_format = ask_text("请输入日期格式（如 %Y-%m-%d）")
        rule["date_format"] = date_format
    if ask_yes_no("是否设置字符串处理"):
        rule["string_mode"] = ask_option("请选择字符串处理方式:", STRING_MODE_OPTIONS)
    session.formatting_rule = rule
    print("格式化规则已保存到当前会话。")
    return None


# ---------------------------------------------------------------- 3. data cleaning

def menu_clean(session):
    run_menu(session, "数据内容清洗", [
        ("缺失值统计（字段/记录维度）", op_missing_stats),
        ("删除缺失值", op_drop_missing),
        ("缺失值填充", op_fill_missing),
        ("IQR 异常值检测", op_iqr_detect),
        ("异常值处理（标记/替换/删除）", op_outlier_handle),
        ("Z-score 标准化", op_zscore),
    ])


def op_missing_stats(session):
    df = require_active(session)
    by_field, by_record = data_processor.missing_statistics(df)
    summary = data_processor.missing_summary(df)
    print(f"缺失单元格: {summary['missing_cells']} / {summary['total_cells']} "
          f"（{summary['missing_cell_ratio']:.2%}）")
    print(f"含缺失值的记录: {summary['records_with_missing']} / {summary['records']} "
          f"（{summary['missing_record_ratio']:.2%}）")
    print("\n按字段统计:")
    print_table(by_field)
    print("\n按记录统计（仅显示含缺失值的记录）:")
    if by_record.empty:
        print("（无缺失记录）")
    else:
        print_table(by_record)
    return offer_save(session, by_field, f"{session.active_name}_缺失值统计", "缺失值统计")


def op_drop_missing(session):
    df = require_active(session)
    mode = ask_option("请选择删除方式:", [
        ("删除含缺失值的记录（全部字段）", "rows_all"),
        ("删除指定字段存在缺失的记录", "rows_subset"),
        ("删除缺失率超过阈值的字段", "columns"),
    ])
    if mode == "rows_all":
        new_df = data_processor.drop_missing_rows(df)
    elif mode == "rows_subset":
        columns = ask_columns(df, "请选择判断缺失的字段")
        new_df = data_processor.drop_missing_rows(df, columns)
    else:
        threshold = ask_float("请输入缺失率阈值（0-1，如 0.3 表示 30%）", 0.0, 1.0)
        new_df = data_processor.drop_missing_columns(df, threshold)
    session.set_active_df(new_df)
    print(f"处理前: {df.shape[0]} 行 x {df.shape[1]} 列；处理后: {new_df.shape[0]} 行 x {new_df.shape[1]} 列")
    return None


def op_fill_missing(session):
    df = require_active(session)
    column = ask_column(df, "请选择需要填充的字段")
    method = ask_option("请选择填充方式:", [
        ("均值（数值型）", "mean"),
        ("中位数（数值型）", "median"),
        ("众数", "mode"),
        ("填充为 0", "zero"),
        ("前向填充", "ffill"),
        ("后向填充", "bfill"),
    ])
    before = int(df[column].isna().sum())
    new_df = data_processor.handle_missing_values_fill(df, column, method)
    session.set_active_df(new_df)
    print(f"字段 {column} 共填充 {before - int(new_df[column].isna().sum())} 个缺失值。")
    return None


def op_iqr_detect(session):
    df = require_active(session)
    column = ask_column(df, "请选择数值字段", kind="numerical")
    lower, upper = analysis.iqr_bounds(df, column)
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"IQR 边界: 下界 {lower:.4f}，上界 {upper:.4f}")
    print(f"检测到异常记录 {len(outliers)} 条")
    print_table(outliers)
    return offer_save(session, outliers, f"{session.active_name}_{column}_IQR异常值", "IQR异常检测")


def op_outlier_handle(session):
    df = require_active(session)
    column = ask_column(df, "请选择数值字段", kind="numerical")
    handling = ask_option("请选择异常值处理方式:", [
        ("标记异常值（新增标记列）", "mark"),
        ("替换为 IQR 边界值", "replace"),
        ("删除异常记录", "remove"),
    ])
    new_df = data_processor.handle_outliers(df, column, handling)
    session.set_active_df(new_df)
    print(f"异常值处理完成，当前数据 {new_df.shape[0]} 行 x {new_df.shape[1]} 列。")
    return None


def op_zscore(session):
    df = require_active(session)
    column = ask_column(df, "请选择数值字段", kind="numerical")
    new_df = data_processor.zscore_normalize(df, column)
    session.set_active_df(new_df)
    print_table(new_df[[column, f"{column}_Z标准化"]])
    return None


# ---------------------------------------------------------------- 4. statistics

def menu_stats(session):
    run_menu(session, "统计分析", [
        ("描述性统计", op_descriptive),
        ("频数分布（等宽/等频分箱）", op_frequency),
        ("相关系数矩阵（Pearson/Spearman）", op_correlation),
    ])


def op_descriptive(session):
    df = require_active(session)
    column = ask_column(df, "请选择字段")
    stats = analysis.get_descriptive_stats(df, column)
    if "quartiles" in stats:
        rows = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差", stats["std"]),
            ("极差", stats["range"]),
            ("25% 分位数（Q1）", stats["quartiles"]["25%"]),
            ("75% 分位数（Q3）", stats["quartiles"]["75%"]),
        ]
        result = pd.DataFrame(rows, columns=["指标", "数值"])
        print_table(result)
    else:
        print(f"众数: {stats['mode']}    唯一值个数: {stats['unique_count']}")
        keys = list(stats["counts"].keys())
        result = pd.DataFrame({
            "取值": [str(k) for k in keys],
            "频数": [stats["counts"][k] for k in keys],
            "频率": [round(stats["frequencies"][k], 4) for k in keys],
        })
        print_table(result)
    return offer_save(session, result, f"{session.active_name}_{column}_描述统计", "描述性统计")


def op_frequency(session):
    df = require_active(session)
    column = ask_column(df, "请选择数值字段", kind="numerical")
    method = ask_option("请选择分箱方式:", [
        ("等宽分箱", "equal_width"),
        ("等频分箱", "equal_frequency"),
    ])
    bins = ask_int("请输入分箱数量", 1, 1000, default=10)
    distribution = analysis.frequency_distribution(df, column, method, bins)
    print_table(distribution)
    return offer_save(session, distribution, f"{session.active_name}_{column}_频数分布", "频数分布")


def op_correlation(session):
    df = require_active(session)
    method = ask_option("请选择相关系数方法:", [("Pearson", "pearson"), ("Spearman", "spearman")])
    matrix = analysis.correlation_matrix(df, method)
    print(matrix.round(4).to_string())
    result = matrix.rename_axis("字段").reset_index()
    return offer_save(session, result, f"{session.active_name}_相关系数_{method}", "相关系数")


# ---------------------------------------------------------------- 5. split & export

def menu_split(session):
    run_menu(session, "数据拆分与导出", [
        ("按分类字段拆分并导出 Excel 文件", op_split_export),
        ("预览拆分结果（各取值行数）", op_preview_split),
    ])


def op_preview_split(session):
    df = require_active(session)
    field = ask_column(df, "请选择拆分字段", kind="categorical")
    groups = splitting.split_by_field(df, field)
    print(f"共拆分为 {len(groups)} 个数据集:")
    for label, subset in groups.items():
        print(f"  {label}: {len(subset)} 行")
    return None


def op_split_export(session):
    df = require_active(session)
    field = ask_column(df, "请选择拆分字段", kind="categorical")
    groups = splitting.split_by_field(df, field)
    print(f"将拆分为 {len(groups)} 个独立 Excel 文件，工作表名称取自字段取值。")
    rule = None
    if session.formatting_rule and ask_yes_no("是否应用已配置的格式化规则", default=True):
        rule = session.formatting_rule
    out_dir = ask_text("请输入输出目录（直接回车使用默认目录）", default=session.output_dir)
    paths = splitting.export_split(df, field, out_dir, session.active_name, rule)
    for path in paths:
        session.register_result("拆分导出", path)
        print(f"  已导出: {path}")
    return os.path.abspath(out_dir)


# ---------------------------------------------------------------- 6. history

def menu_history(session):
    run_menu(session, "操作历史与结果管理", [
        ("查看操作历史", op_view_history),
        ("保存操作历史（JSON）", op_save_history),
        ("加载操作历史（JSON）", op_load_history),
        ("查看已保存的分析结果", op_list_results),
        ("加载历史结果文件到数据集", op_load_result),
    ])


def op_view_history(session):
    entries = session.history.entries
    if not entries:
        print("暂无操作记录。")
        return None
    for index, entry in enumerate(entries, 1):
        extra = f"  -> {entry.result_path}" if entry.result_path else ""
        print(f"  {index}. [{entry.timestamp}] {entry.operation_type} - {entry.status}{extra}")
    return None


def op_save_history(session):
    default_path = os.path.join(session.output_dir, "history.json")
    path = ask_text("请输入保存路径", default=default_path)
    session.history.save(path)
    print(f"操作历史已保存: {path}")
    return path


def op_load_history(session):
    path = ask_path("请输入历史记录 JSON 文件路径")
    count = session.history.load(path)
    print(f"已加载 {count} 条历史记录。")
    return None


def op_list_results(session):
    if not session.results:
        print("暂无已保存的分析结果。")
        return None
    for index, record in enumerate(session.results, 1):
        print(f"  {index}. [{record.created_at}] {record.result_type} -> {record.saved_file_path}")
    return None


def op_load_result(session):
    path = ask_path("请输入已保存的 Excel 结果文件路径")
    if not path.lower().endswith(".xlsx"):
        raise ValueError("结果文件应为 .xlsx 格式")
    df = pd.read_excel(path, engine="openpyxl")
    name = session.add_dataset(os.path.splitext(os.path.basename(path))[0], df)
    print(f"已加载为数据集: {name}（{df.shape[0]} 行 x {df.shape[1]} 列）")
    return None


# ---------------------------------------------------------------- main loop

def dispatch(key, session):
    handlers = {
        "1": menu_import,
        "2": menu_format,
        "3": menu_clean,
        "4": menu_stats,
        "5": menu_split,
        "6": menu_history,
    }
    handlers[key](session)


def print_main_menu():
    print("\n====== 命令行数据预处理与分析工具 ======")
    for key, label in MENU_ITEMS:
        print(f"  {key}. {label}")
    print("  0. 退出程序")
    print("提示：在任意子菜单输入 /编号（如 /4）可直接切换到对应功能。")


def run_cli():
    session = ToolSession()
    print("欢迎使用命令行数据预处理与分析工具。")
    pending = None
    while True:
        try:
            if pending is None:
                print_main_menu()
                choice = ask_choice("请选择功能编号: ", ["0"] + MENU_KEYS)
            else:
                choice = pending
                pending = None
            if choice == "0":
                print("感谢使用，再见！")
                return
            dispatch(choice, session)
        except SwitchRequest as request:
            pending = request.key
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            return
