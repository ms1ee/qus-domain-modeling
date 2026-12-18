"""Interactive command-line interface with menu navigation, validation and state management."""

import os
import re
import sys

import pandas as pd

import analysis
import data_processor as dp
import excel_io
import exporter
from history import HistoryManager, load_result_from_file, save_result_to_file


MAX_DISPLAY_ROWS = 50

DELIMITERS = [
    ("逗号 ,", ","),
    ("分号 ;", ";"),
    ("竖线 |", "|"),
    ("空格", " "),
    ("制表符", "\t"),
    ("换行符", "\n"),
    ("自定义分隔符", None),
]
FILL_METHODS = [
    ("均值（仅数值型）", "mean"),
    ("中位数（仅数值型）", "median"),
    ("众数", "mode"),
    ("固定值 0（仅数值型）", "zero"),
    ("前向填充", "ffill"),
    ("后向填充", "bfill"),
]
STRING_MODES = [
    ("转为大写", "upper"),
    ("转为小写", "lower"),
    ("首字母大写", "title"),
    ("去除首尾空格", "trim"),
    ("去除所有空格", "remove_spaces"),
    ("过滤特殊字符（保留中英文、数字和空格）", "remove_special"),
]
NUMBER_MODES = [
    ("保留小数位数", "decimal"),
    ("百分比显示", "percent"),
    ("科学计数法", "scientific"),
]
DATE_FORMATS = [
    ("2024-01-31 (%Y-%m-%d)", "%Y-%m-%d"),
    ("2024/01/31 (%Y/%m/%d)", "%Y/%m/%d"),
    ("2024年01月31日 (%Y年%m月%d日)", "%Y年%m月%d日"),
    ("20240131 (%Y%m%d)", "%Y%m%d"),
    ("自定义格式", None),
]
QUOTE_MODES = [
    ("单引号 'value'", "single"),
    ("双引号 \"value\"", "double"),
    ("不加标记", "none"),
]
OUTLIER_ACTIONS = [
    ("标记异常值（新增异常标记列）", "mark"),
    ("截断至 IQR 上下界（替换）", "clip"),
    ("替换为中位数", "median"),
    ("删除异常值所在记录", "remove"),
]


class BackToMain(Exception):
    """User asked to return to the main menu."""


class NavigateTo(Exception):
    """User asked to jump directly to another top-level function."""

    def __init__(self, key):
        super().__init__(key)
        self.key = key


class CancelOperation(Exception):
    """Current operation is cancelled with a Chinese message."""


class Session:
    """Holds the application state."""

    def __init__(self):
        self.file_path = None
        self.sheets = {}
        self.current_name = ""
        self.df = None
        self.preview_rows = 5
        self.history = HistoryManager()
        self.format_rules = []


# ---------------------------------------------------------------------------
# Input helpers
# ---------------------------------------------------------------------------

def ask_raw(prompt):
    try:
        return input(prompt)
    except EOFError:
        print()
        print("检测到输入结束，程序退出。")
        sys.exit(0)


def check_navigation(text):
    """Handle global navigation commands: 'm' returns to main menu, 'g<n>' jumps to a function."""
    token = text.strip().lower()
    if token == "m":
        raise BackToMain()
    match = re.fullmatch(r"g([1-6])", token)
    if match:
        raise NavigateTo(match.group(1))


def ask_text(prompt, required=True):
    while True:
        text = ask_raw(prompt).strip()
        check_navigation(text)
        if text:
            return text
        if not required:
            return ""
        print("输入不能为空，请重新输入。")


def ask_int(prompt, minimum=None, maximum=None, default=None):
    while True:
        text = ask_raw(prompt).strip()
        check_navigation(text)
        if not text and default is not None:
            return default
        try:
            value = int(text)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"请输入不小于 {minimum} 的整数。")
            continue
        if maximum is not None and value > maximum:
            print(f"请输入不大于 {maximum} 的整数。")
            continue
        return value


def ask_yes_no(prompt, default=None):
    hint = ""
    if default is True:
        hint = "，默认 y"
    elif default is False:
        hint = "，默认 n"
    while True:
        text = ask_raw(f"{prompt} (y/n{hint}): ").strip().lower()
        check_navigation(text)
        if not text and default is not None:
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y 或 n。")


def pick(title, options):
    """Show a numbered menu and return the 0-based index of the chosen option."""
    print(f"\n--- {title} ---")
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    print("  0. 返回主菜单")
    while True:
        text = ask_raw("请输入编号: ").strip()
        check_navigation(text)
        if text == "0":
            raise BackToMain()
        if text.isdigit() and 1 <= int(text) <= len(options):
            return int(text) - 1
        print("输入无效，请输入列表中的有效编号。")


def choose(title, options):
    """Pick an option from a list of (label, value) pairs and return its value."""
    index = pick(title, [label for label, _ in options])
    return options[index][1]


def _candidate_columns(df, numeric_only):
    if not numeric_only:
        return list(df.columns)
    return [c for c in df.columns if analysis.is_numeric_column(df, c)]


def pick_column(df, prompt, numeric_only=False):
    columns = _candidate_columns(df, numeric_only)
    if not columns:
        raise CancelOperation("没有符合条件的字段")
    index = pick(prompt, [str(c) for c in columns])
    return columns[index]


def pick_columns(df, prompt, numeric_only=False, allow_empty=False):
    columns = _candidate_columns(df, numeric_only)
    if not columns:
        raise CancelOperation("没有符合条件的字段")
    print(f"\n--- {prompt} ---")
    for i, column in enumerate(columns, 1):
        print(f"  {i}. {column}")
    print("  0. 返回主菜单")
    hint = "，可直接回车跳过" if allow_empty else ""
    while True:
        text = ask_raw(f"请输入编号（多个用逗号分隔）{hint}: ").strip()
        check_navigation(text)
        if text == "0":
            raise BackToMain()
        if not text and allow_empty:
            return []
        parts = [p.strip() for p in re.split(r"[,，]", text) if p.strip()]
        if parts and all(p.isdigit() and 1 <= int(p) <= len(columns) for p in parts):
            chosen = []
            for p in parts:
                column = columns[int(p) - 1]
                if column not in chosen:
                    chosen.append(column)
            return chosen
        print("输入无效，请输入列表中有效的编号（多个用逗号分隔）。")


def choose_delimiter():
    value = choose("选择分隔符", DELIMITERS)
    if value is None:
        value = ask_text("请输入自定义分隔符: ")
    return value


def require_data(session):
    if session.df is None:
        print("尚未导入数据，请先在【数据导入】中导入 Excel 文件。")
        return False
    return True


def _error_text(exc):
    return str(exc.args[0]) if exc.args else str(exc)


def run_action(func, session, need_data=True):
    """Run one operation, converting expected errors into Chinese messages."""
    if need_data and not require_data(session):
        return
    try:
        func(session)
    except CancelOperation as exc:
        print(f"操作已取消: {_error_text(exc)}")
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
        print(f"操作失败: {_error_text(exc)}")


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------

def format_value(value):
    if isinstance(value, float):
        return f"{value:.6g}"
    return str(value)


def print_dict(data, indent=0):
    pad = "  " * indent
    for key, value in data.items():
        if isinstance(value, dict):
            print(f"{pad}{key}:")
            print_dict(value, indent + 1)
        elif isinstance(value, pd.DataFrame):
            print(f"{pad}{key}:")
            print(value.head(MAX_DISPLAY_ROWS).to_string())
        else:
            print(f"{pad}{key}: {format_value(value)}")


def show_result(result):
    if isinstance(result, pd.DataFrame):
        print(f"结果: {result.shape[0]} 行 × {result.shape[1]} 列")
        if len(result) > MAX_DISPLAY_ROWS:
            print(f"（仅显示前 {MAX_DISPLAY_ROWS} 行）")
        print(result.head(MAX_DISPLAY_ROWS).to_string())
    elif isinstance(result, dict):
        print_dict(result)
    else:
        print(result)


def finish_operation(session, name, params, result, replaceable=False,
                     replace_default=False, rule=None):
    """Show the result, record it in history, and optionally apply it / store a format rule."""
    show_result(result)
    session.history.add(name, params, result)
    print("已记录到历史记录。")
    if replaceable and isinstance(result, pd.DataFrame):
        if ask_yes_no("是否用该结果替换当前数据?", default=replace_default):
            session.df = result
            print("当前数据已更新。")
    if rule is not None:
        if ask_yes_no("是否将该格式化操作加入导出格式规则?", default=False):
            session.format_rules.append(rule)
            print(f"已加入格式规则，当前共 {len(session.format_rules)} 条。")


def describe_rule(rule):
    detail = {k: v for k, v in rule.items() if k not in ("type", "column")}
    return f"类型={rule.get('type')}, 字段={rule.get('column')}, 参数={detail}"


# ---------------------------------------------------------------------------
# 2.1 Data import
# ---------------------------------------------------------------------------

def import_menu(session):
    actions = [import_file, show_metadata, preview_data, switch_sheet, set_preview_rows]
    while True:
        idx = pick("数据导入", ["导入 Excel 文件", "查看数据元数据", "数据预览",
                                "切换工作表", "设置默认预览行数"])
        run_action(actions[idx], session, need_data=(idx in (1, 2, 3)))


def import_file(session):
    path = ask_text("请输入 Excel 文件路径(.xlsx/.xls): ").strip('"').strip("'")
    if not os.path.isfile(path):
        print("文件不存在，请检查路径。")
        return
    if os.path.splitext(path)[1].lower() not in excel_io.SUPPORTED_EXTENSIONS:
        print("仅支持 .xlsx 或 .xls 格式文件。")
        return
    try:
        names = excel_io.list_sheets(path)
    except RuntimeError as exc:
        print(exc)
        return
    except Exception as exc:
        print(f"读取文件失败: {exc}")
        return
    if not names:
        print("该文件不包含任何工作表。")
        return

    print(f"共识别到 {len(names)} 个工作表: " + ", ".join(str(n) for n in names))
    mode = pick("导入方式", ["导入单个工作表", "批量导入全部工作表"])
    try:
        if mode == 0:
            index = pick("选择工作表", [str(n) for n in names])
            name = names[index]
            df = excel_io.read_sheet(path, name)
            sheets = {name: df}
            current = str(name)
        else:
            sheets = excel_io.read_sheets(path, names)
            df = excel_io.combine_sheets(sheets)
            current = "全部工作表(合并)"
    except RuntimeError as exc:
        print(exc)
        return
    except Exception as exc:
        print(f"读取工作表失败: {exc}")
        return

    session.file_path = path
    session.sheets = sheets
    session.df = df
    session.current_name = current
    print(f"导入成功: {df.shape[0]} 行 × {df.shape[1]} 列")
    show_metadata(session)
    print(f"数据预览（前 {session.preview_rows} 行）:")
    print(excel_io.preview(df, session.preview_rows).to_string())


def show_metadata(session):
    meta = analysis.get_field_metadata(session.df)
    meta["缺失比例"] = (meta["缺失比例"] * 100).round(2).astype(str) + "%"
    print(f"\n当前数据: {session.current_name}  ({session.df.shape[0]} 行 × {session.df.shape[1]} 列)")
    print(meta.to_string(index=False))


def preview_data(session):
    n = ask_int("请输入预览行数: ", 1, 100000, default=session.preview_rows)
    print(excel_io.preview(session.df, n).to_string())


def switch_sheet(session):
    if not session.sheets:
        print("当前没有已导入的工作表。")
        return
    names = list(session.sheets.keys())
    index = pick("切换工作表", [str(n) for n in names])
    name = names[index]
    session.df = session.sheets[name]
    session.current_name = str(name)
    print(f"已切换到工作表: {name}")


def set_preview_rows(session):
    session.preview_rows = ask_int("请输入默认预览行数(1-1000): ", 1, 1000,
                                   default=session.preview_rows)
    print(f"默认预览行数已设置为 {session.preview_rows}。")


# ---------------------------------------------------------------------------
# 2.2 Data format operations
# ---------------------------------------------------------------------------

def format_menu(session):
    actions = [op_row_column_transform, op_enum_replace, op_number_format,
               op_date_standardize, op_string_process]
    while True:
        idx = pick("数据格式操作", ["行列转换", "枚举值替换", "数值格式化",
                                    "日期标准化", "字符串处理"])
        run_action(actions[idx], session)


def op_row_column_transform(session):
    mode = pick("行列转换方式", ["行转列（按键聚合，多行合并为一个单元格）",
                                  "列转行（多列展开为多行）",
                                  "逐行拼接（按行生成字符串，可加文本标记）"])
    if mode == 0:
        _row_to_column_flow(session)
    elif mode == 1:
        _column_to_row_flow(session)
    else:
        _rowwise_flow(session)


def _row_to_column_flow(session):
    df = session.df
    keys = pick_columns(df, "请选择聚合键字段")
    value_col = pick_column(df, "请选择值字段")
    label_col = None
    if ask_yes_no("是否使用某字段作为元素标签（如 科目:成绩）?", default=False):
        label_col = pick_column(df, "请选择标签字段")
    delimiter = choose_delimiter()
    connector = ask_text("请输入中间连接符（可直接回车留空）: ", required=False)
    prefix = ask_text("请输入前缀文本（可留空）: ", required=False)
    suffix = ask_text("请输入后缀文本（可留空）: ", required=False)
    result = dp.row_to_column(df, keys, value_col, label_col=label_col, delimiter=delimiter,
                              connector=connector, prefix=prefix, suffix=suffix)
    params = {"聚合键": keys, "值字段": value_col, "标签字段": label_col,
              "分隔符": repr(delimiter), "连接符": connector, "前缀": prefix, "后缀": suffix}
    finish_operation(session, "行转列", params, result, replaceable=True, replace_default=False)


def _column_to_row_flow(session):
    df = session.df
    id_cols = pick_columns(df, "请选择保留的标识字段", allow_empty=True)
    value_cols = pick_columns(df, "请选择需要展开的字段")
    var_name = ask_text("请输入字段名列名称（默认 字段，可回车）: ", required=False) or "字段"
    value_name = ask_text("请输入值列名称（默认 值，可回车）: ", required=False) or "值"
    result = dp.column_to_row(df, id_cols, value_cols, var_name, value_name)
    params = {"标识字段": id_cols, "展开字段": value_cols,
              "字段列名": var_name, "值列名": value_name}
    finish_operation(session, "列转行", params, result, replaceable=True, replace_default=False)


def _rowwise_flow(session):
    df = session.df
    columns = pick_columns(df, "请选择参与拼接的字段")
    new_col = ask_text("请输入新列名（默认 拼接结果，可回车）: ", required=False) or "拼接结果"
    delimiter = choose_delimiter()
    include_label = ask_yes_no("是否在每个值前加上字段名标签?", default=False)
    connector = ""
    if include_label:
        connector = ask_text("请输入字段名与值之间的连接符（可留空）: ", required=False)
    prefix = ask_text("请输入前缀文本（可留空）: ", required=False)
    suffix = ask_text("请输入后缀文本（可留空）: ", required=False)
    quote = choose("文本标记方式", QUOTE_MODES)
    result = dp.rowwise_concat(df, columns, new_col, delimiter=delimiter, connector=connector,
                               prefix=prefix, suffix=suffix, quote=quote,
                               include_label=include_label)
    params = {"字段": columns, "新列名": new_col, "分隔符": repr(delimiter),
              "标签": include_label, "连接符": connector, "前缀": prefix,
              "后缀": suffix, "文本标记": quote}
    finish_operation(session, "逐行拼接", params, result, replaceable=True, replace_default=False)


def _parse_mapping_text(text):
    mapping = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise CancelOperation(f"映射格式错误: '{part}'，应为 原值=新值")
        old, new = part.split("=", 1)
        mapping[old.strip()] = new.strip()
    return mapping


def op_enum_replace(session):
    df = session.df
    column = pick_column(df, "请选择需要替换枚举值的字段")
    source = pick("映射表来源", ["手动输入映射关系", "从文件读取映射表（csv/xlsx/json）"])
    if source == 0:
        print("请按 原值=新值 输入，多组之间用英文逗号分隔，例如: 男=M,女=F")
        mapping = _parse_mapping_text(ask_text("映射关系: "))
    else:
        path = ask_text("请输入映射文件路径: ").strip('"')
        mapping = dp.load_mapping_file(path)
    if not mapping:
        raise CancelOperation("映射表为空")
    result = dp.replace_enum(df, column, mapping)
    params = {"字段": column, "映射条数": len(mapping)}
    rule = {"type": "enum", "column": column, "mapping": mapping}
    finish_operation(session, "枚举值替换", params, result, replaceable=True,
                     replace_default=True, rule=rule)


def op_number_format(session):
    df = session.df
    column = pick_column(df, "请选择数值字段", numeric_only=True)
    mode = choose("数值格式", NUMBER_MODES)
    decimals = ask_int("请输入小数位数(0-10，默认 2): ", 0, 10, default=2)
    result = dp.format_numeric(df, column, mode, decimals)
    params = {"字段": column, "模式": mode, "小数位数": decimals}
    rule = {"type": "number", "column": column, "mode": mode, "decimals": decimals}
    finish_operation(session, "数值格式化", params, result, replaceable=True,
                     replace_default=False, rule=rule)


def op_date_standardize(session):
    df = session.df
    column = pick_column(df, "请选择日期字段")
    fmt = choose("目标日期格式", DATE_FORMATS)
    if fmt is None:
        fmt = ask_text("请输入日期格式（如 %d/%m/%Y）: ")
    result = dp.standardize_dates(df, column, fmt)
    params = {"字段": column, "格式": fmt}
    rule = {"type": "date", "column": column, "format": fmt}
    finish_operation(session, "日期标准化", params, result, replaceable=True,
                     replace_default=True, rule=rule)


def op_string_process(session):
    df = session.df
    column = pick_column(df, "请选择字符串字段")
    mode = choose("字符串处理方式", STRING_MODES)
    result = dp.process_strings(df, column, mode)
    params = {"字段": column, "模式": mode}
    rule = {"type": "string", "column": column, "mode": mode}
    finish_operation(session, "字符串处理", params, result, replaceable=True,
                     replace_default=True, rule=rule)


# ---------------------------------------------------------------------------
# 2.3 Data content cleaning
# ---------------------------------------------------------------------------

def clean_menu(session):
    actions = [op_missing_stats, op_delete_missing, op_fill_missing,
               op_iqr_detect, op_zscore, op_outlier_handle]
    while True:
        idx = pick("数据内容清洗", ["缺失值统计", "删除缺失值", "填充缺失值",
                                    "IQR 异常值检测", "Z-score 标准化", "异常值处理"])
        run_action(actions[idx], session)


def op_missing_stats(session):
    stats = dp.missing_value_stats(session.df)
    params = {"记录数": stats["total_records"]}
    finish_operation(session, "缺失值统计", params, stats)


def op_delete_missing(session):
    df = session.df
    mode = pick("删除方式", ["删除任一字段缺失的记录",
                            "删除所有字段均缺失的记录",
                            "仅依据指定字段删除缺失记录"])
    how = "all" if mode == 1 else "any"
    columns = pick_columns(df, "请选择判断缺失的字段") if mode == 2 else None
    result = dp.delete_missing_values(df, columns=columns, how=how)
    print(f"共删除 {len(df) - len(result)} 条记录。")
    params = {"方式": how, "字段": columns if columns else "全部"}
    finish_operation(session, "删除缺失值", params, result, replaceable=True, replace_default=True)


def op_fill_missing(session):
    df = session.df
    column = pick_column(df, "请选择需要填充的字段")
    method = choose("填充方法", FILL_METHODS)
    result = dp.handle_missing_values_fill(df, column, method)
    print(f"填充前缺失 {int(df[column].isna().sum())} 个，填充后缺失 {int(result[column].isna().sum())} 个。")
    params = {"字段": column, "方法": method}
    finish_operation(session, "填充缺失值", params, result, replaceable=True, replace_default=True)


def op_iqr_detect(session):
    df = session.df
    column = pick_column(df, "请选择数值字段", numeric_only=True)
    bounds = analysis.iqr_bounds(df, column)
    print(f"Q1={bounds['q1']:.4f}, Q3={bounds['q3']:.4f}, IQR={bounds['iqr']:.4f}, "
          f"下界={bounds['lower']:.4f}, 上界={bounds['upper']:.4f}")
    outliers = analysis.detect_outliers_iqr(df, column)
    ratio = len(outliers) / len(df) if len(df) else 0.0
    print(f"检测到异常值 {len(outliers)} 条（占比 {ratio:.2%}）。")
    params = {"字段": column}
    finish_operation(session, "IQR异常值检测", params, outliers)


def op_zscore(session):
    df = session.df
    column = pick_column(df, "请选择数值字段", numeric_only=True)
    default_name = f"{column}_zscore"
    new_column = ask_text(f"请输入新列名（默认 {default_name}，可回车）: ", required=False) or default_name
    result = dp.zscore_normalize(df, column, new_column)
    params = {"字段": column, "新列名": new_column}
    finish_operation(session, "Z-score标准化", params, result, replaceable=True, replace_default=True)


def op_outlier_handle(session):
    df = session.df
    column = pick_column(df, "请选择数值字段", numeric_only=True)
    action = choose("异常值处理方式", OUTLIER_ACTIONS)
    result = dp.handle_outliers(df, column, action)
    params = {"字段": column, "方式": action}
    finish_operation(session, "异常值处理", params, result, replaceable=True, replace_default=True)


# ---------------------------------------------------------------------------
# 2.4 Statistical analysis
# ---------------------------------------------------------------------------

def stats_menu(session):
    actions = [op_descriptive, op_frequency, op_correlation]
    while True:
        idx = pick("统计分析", ["描述性统计", "数据分布分析（频数分布）", "相关系数分析"])
        run_action(actions[idx], session)


def op_descriptive(session):
    column = pick_column(session.df, "请选择需要统计的字段")
    stats = analysis.get_descriptive_stats(session.df, column)
    finish_operation(session, "描述性统计", {"字段": column}, stats)


def op_frequency(session):
    df = session.df
    column = pick_column(df, "请选择数值字段", numeric_only=True)
    bins = ask_int("请输入分箱数(1-100，默认 10): ", 1, 100, default=10)
    method = choose("分箱方式", [("等宽分箱", "width"), ("等频分箱", "frequency")])
    table = analysis.frequency_distribution(df, column, bins, method)
    params = {"字段": column, "分箱数": bins, "方式": method}
    finish_operation(session, "频数分布", params, table)


def op_correlation(session):
    df = session.df
    columns = pick_columns(df, "请选择数值字段（至少两个）", numeric_only=True)
    if len(columns) < 2:
        raise CancelOperation("相关系数分析至少需要两个数值字段")
    method = choose("相关系数方法", [("Pearson（皮尔逊）", "pearson"),
                                     ("Spearman（斯皮尔曼秩相关）", "spearman")])
    matrix = analysis.correlation_matrix(df, columns, method)
    params = {"字段": columns, "方法": method}
    finish_operation(session, "相关系数分析", params, matrix)


# ---------------------------------------------------------------------------
# 2.5 Splitting and export
# ---------------------------------------------------------------------------

def export_menu(session):
    actions = [op_split_export, op_export_current, op_manage_rules]
    while True:
        idx = pick("数据拆分与导出", ["按字段值拆分并导出", "导出当前数据", "格式化规则管理"])
        if idx == 2:
            run_action(op_manage_rules, session, need_data=False)
        else:
            run_action(actions[idx], session)


def _choose_rules(session, prompt):
    if not session.format_rules:
        return None
    if ask_yes_no(f"{prompt}（已配置 {len(session.format_rules)} 条格式化规则）", default=True):
        return list(session.format_rules)
    return None


def _make_formatter(rules):
    if not rules:
        return None
    return lambda data: dp.apply_format_rules(data, rules)


def op_split_export(session):
    df = session.df
    column = pick_column(df, "请选择拆分依据字段")
    groups = exporter.split_by_column(df, column)
    print(f"字段 '{column}' 共有 {len(groups)} 个取值：")
    for key, part in groups.items():
        print(f"  {key}: {len(part)} 行")
    mode = choose("导出方式", [("每个取值输出一个独立 Excel 文件（工作表名为取值）", "files"),
                               ("所有取值输出到同一 Excel 文件的多个工作表", "sheets")])
    out_dir = ask_text("请输入输出目录（默认 ./output，可回车）: ", required=False) or "./output"
    rules = _choose_rules(session, "是否应用格式化规则导出?")
    paths = exporter.export_split(df, column, out_dir, mode, _make_formatter(rules))
    print("已生成文件:")
    for path in paths:
        print(f"  {os.path.abspath(path)}")
    params = {"拆分字段": column, "导出方式": mode, "输出目录": out_dir,
              "应用格式规则": bool(rules)}
    result = {"拆分字段": column, "分组数": len(groups), "输出文件": paths}
    session.history.add("数据拆分导出", params, result)
    print("已记录到历史记录。")


def op_export_current(session):
    path = ask_text("请输入保存路径（.xlsx 或 .csv）: ").strip('"')
    rules = _choose_rules(session, "是否应用格式化规则导出?")
    data = session.df
    if rules:
        data = dp.apply_format_rules(data, rules)
    saved = exporter.save_dataframe(data, path)
    print(f"已保存到: {os.path.abspath(saved)}")
    session.history.add("导出当前数据", {"路径": path, "应用格式规则": bool(rules)}, data)


def op_manage_rules(session):
    index = pick("格式化规则管理", ["查看当前规则", "清空所有规则"])
    if index == 0:
        if not session.format_rules:
            print("当前没有格式化规则。")
            return
        for i, rule in enumerate(session.format_rules, 1):
            print(f"  {i}. {describe_rule(rule)}")
    else:
        session.format_rules.clear()
        print("已清空所有格式化规则。")


# ---------------------------------------------------------------------------
# 2.6 History
# ---------------------------------------------------------------------------

def history_menu(session):
    actions = [hist_list, hist_view, hist_save, hist_load, hist_save_log]
    while True:
        idx = pick("历史记录", ["查看历史记录列表", "查看某条历史结果", "保存某条历史结果到文件",
                                "加载历史结果文件", "保存历史日志（JSON）"])
        run_action(actions[idx], session, need_data=False)


def _require_records(session):
    if not session.history.records():
        raise CancelOperation("暂无历史记录")


def hist_list(session):
    _require_records(session)
    print(pd.DataFrame(session.history.summary()).to_string(index=False))


def hist_view(session):
    _require_records(session)
    rid = ask_int("请输入历史记录编号: ", 1, len(session.history.records()))
    record = session.history.get(rid)
    print(f"--- 记录 {record.record_id} | {record.timestamp} | {record.operation} ---")
    show_result(record.result)


def hist_save(session):
    _require_records(session)
    rid = ask_int("请输入要保存的历史记录编号: ", 1, len(session.history.records()))
    path = ask_text("请输入保存路径（.xlsx/.csv/.json）: ").strip('"')
    session.history.save_result(rid, path)
    print(f"已保存到: {os.path.abspath(path)}")


def hist_load(session):
    path = ask_text("请输入要加载的结果文件路径（.xlsx/.csv/.json）: ").strip('"')
    result = load_result_from_file(path)
    show_result(result)
    if isinstance(result, pd.DataFrame) and ask_yes_no("是否将加载的数据设为当前数据?", default=False):
        session.df = result
        session.current_name = os.path.basename(path)
        print("当前数据已更新。")


def hist_save_log(session):
    path = ask_text("请输入历史日志保存路径（.json）: ").strip('"')
    session.history.save_log(path)
    print(f"历史日志已保存到: {os.path.abspath(path)}")


# ---------------------------------------------------------------------------
# Main menu and application loop
# ---------------------------------------------------------------------------

MAIN_ITEMS = [
    ("数据导入", import_menu),
    ("数据格式操作", format_menu),
    ("数据内容清洗", clean_menu),
    ("统计分析", stats_menu),
    ("数据拆分与导出", export_menu),
    ("历史记录", history_menu),
]


def main_menu(session):
    """Return the 0-based index of the selected function, or None to exit."""
    print("\n==================== 主菜单 ====================")
    for i, (name, _) in enumerate(MAIN_ITEMS, 1):
        print(f"  {i}. {name}")
    print("  0. 退出程序")
    if session.df is not None:
        print(f"当前数据: {session.current_name}（{session.df.shape[0]} 行 × {session.df.shape[1]} 列）")
    else:
        print("当前数据: 未导入")
    print("提示: 子菜单中输入 m 返回主菜单，输入 g1~g6 直接切换到对应功能。")
    while True:
        text = ask_raw("请选择功能编号: ").strip()
        if text == "0":
            return None
        if text.isdigit() and 1 <= int(text) <= len(MAIN_ITEMS):
            return int(text) - 1
        print("输入无效，请输入主菜单中的有效编号。")


def run(session):
    while True:
        index = main_menu(session)
        if index is None:
            print("程序已退出，再见！")
            return
        target = index
        while target is not None:
            try:
                MAIN_ITEMS[target][1](session)
                target = None
            except NavigateTo as nav:
                target = int(nav.key) - 1
            except BackToMain:
                target = None


def main():
    print("欢迎使用命令行数据预处理与分析工具")
    session = Session()
    try:
        run(session)
    except KeyboardInterrupt:
        print("\n检测到中断，程序已退出。")
