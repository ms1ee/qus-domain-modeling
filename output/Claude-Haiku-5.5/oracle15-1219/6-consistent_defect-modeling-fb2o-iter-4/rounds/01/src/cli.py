"""命令行交互界面：菜单导航、输入校验与各功能操作流程。"""

import codecs
import datetime as dt
import json
import os

import pandas as pd

from . import analysis, data_io
from . import data_processor as dp
from .session import ALL_MENUS, MAIN_MENU, Session

SEP = "=" * 60

DELIMITER_OPTIONS = {"1": ",", "2": ";", "3": "|", "4": "\t", "5": " "}
DELIMITER_LABELS = {"1": "逗号 ,", "2": "分号 ;", "3": "竖线 |", "4": "制表符", "5": "空格"}
MARKING_OPTIONS = {"1": "none", "2": "single", "3": "double"}
MARKING_LABELS = {"1": "不加标记", "2": "单引号 '", "3": "双引号 \""}
CASE_OPTIONS = {"1": "none", "2": "upper", "3": "lower", "4": "title"}
CASE_LABELS = {"1": "不转换", "2": "全部大写", "3": "全部小写", "4": "首字母大写"}


class JumpTo(Exception):
    """用户输入 #编号 时抛出，用于直接跳转到其他主功能。"""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


# ---------------------------------------------------------------------------
# 基础输入工具
# ---------------------------------------------------------------------------

def ask(prompt=""):
    try:
        return input(prompt).strip()
    except EOFError:
        raise SystemExit("\n输入已结束，程序退出。")


def ask_raw(prompt=""):
    """读取原始输入（保留首尾空格，用于连接符等）。"""
    try:
        return input(prompt)
    except EOFError:
        raise SystemExit("\n输入已结束，程序退出。")


def print_title(title):
    print("\n" + SEP)
    print(f" {title}")
    print(SEP)


def choose(title, options, allow_back=True):
    """显示菜单并返回所选编号；allow_back 时输入 m 返回（返回 None）。"""
    print_title(title)
    for key, label in options.items():
        print(f"  {key}. {label}")
    if allow_back:
        print("  m. 返回主菜单")
    print(f"  提示：输入 #编号（#1 ~ #{len(ALL_MENUS)}）可直接跳转到其他功能")
    while True:
        selection = ask("请输入选项: ").lower()
        if selection.startswith("#"):
            number = selection[1:]
            if number.isdigit() and 1 <= int(number) <= len(ALL_MENUS):
                raise JumpTo(ALL_MENUS[int(number) - 1].function_code)
            print(f"跳转编号无效，请输入 #1 至 #{len(ALL_MENUS)} 之间的数字。")
            continue
        if allow_back and selection == "m":
            return None
        if selection in options:
            return selection
        print("输入无效，请从菜单中选择有效选项。")


def run_menu(title, options, actions):
    """通用子菜单循环：执行所选动作，并捕获校验错误后继续显示菜单。"""
    while True:
        selection = choose(title, options)
        if selection is None:
            return
        try:
            actions[selection]()
        except (ValueError, OSError, KeyError, TypeError) as exc:
            print(f"操作失败：{exc}")


def ask_option(prompt, options):
    print(prompt)
    for key, label in options.items():
        print(f"  {key}. {label}")
    while True:
        selection = ask("请选择: ")
        if selection in options:
            return selection
        print("输入无效，请输入列表中的编号。")


def ask_int(prompt, default=None, minimum=None, maximum=None):
    suffix = f"（默认 {default}）" if default is not None else ""
    while True:
        text = ask(f"{prompt}{suffix}：")
        if text == "" and default is not None:
            return default
        try:
            value = int(text)
        except ValueError:
            print("请输入整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"数值不能小于 {minimum}。")
            continue
        if maximum is not None and value > maximum:
            print(f"数值不能大于 {maximum}。")
            continue
        return value


def ask_float(prompt, default=None, minimum=None):
    suffix = f"（默认 {default}）" if default is not None else ""
    while True:
        text = ask(f"{prompt}{suffix}：")
        if text == "" and default is not None:
            return default
        try:
            value = float(text)
        except ValueError:
            print("请输入数字。")
            continue
        if minimum is not None and value < minimum:
            print(f"数值不能小于 {minimum}。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    hint = "Y/n" if default else "y/N"
    while True:
        text = ask(f"{prompt} ({hint})：").lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_encoding():
    while True:
        text = ask("编码（默认 utf-8-sig）：") or "utf-8-sig"
        try:
            codecs.lookup(text)
            return text
        except LookupError:
            print("不支持的编码，请重新输入（例如 utf-8、utf-8-sig、gbk）。")


def ask_column(df, prompt, numeric=False):
    columns = [c for c in df.columns if (not numeric or analysis.is_numeric_column(df[c]))]
    if not columns:
        print("没有符合条件的字段。")
        return None
    print("可选字段：")
    for index, column in enumerate(columns, 1):
        print(f"  {index}. {column}")
    while True:
        text = ask(f"{prompt}（输入编号或字段名，回车取消）：")
        if text == "":
            return None
        if text.isdigit() and 1 <= int(text) <= len(columns):
            return columns[int(text) - 1]
        for column in columns:
            if str(column) == text:
                return column
        print("字段无效，请重新输入。")


def ask_columns(df, prompt):
    columns = list(df.columns)
    print("可选字段：")
    for index, column in enumerate(columns, 1):
        print(f"  {index}. {column}")
    names = {str(c): c for c in columns}
    while True:
        text = ask(f"{prompt}（多个字段用逗号分隔，输入编号或名称，回车取消）：")
        if text == "":
            return None
        chosen = []
        valid = True
        for token in text.replace("，", ",").split(","):
            token = token.strip()
            if token.isdigit() and 1 <= int(token) <= len(columns):
                chosen.append(columns[int(token) - 1])
            elif token in names:
                chosen.append(names[token])
            else:
                print(f"字段无效：{token}")
                valid = False
                break
        if valid and chosen:
            return list(dict.fromkeys(chosen))


def require_data(session):
    df = session.current_df
    if df is None:
        print("请先在【数据导入】中导入数据并选择当前工作表。")
        return None
    return df


def print_df(df):
    print(df.to_string())


def save_result(session, operation_type, df):
    if ask_yes_no("是否将结果保存到历史记录？", default=True):
        path = session.record_operation(operation_type, df)
        print(f"结果已保存：{path}")


def now_stamp():
    return dt.datetime.now().strftime("%Y%m%d_%H%M%S")


def format_value(value):
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def print_stats(column, stats):
    print(f"\n字段：{column}")
    for key, value in stats.items():
        if isinstance(value, dict):
            print(f"  {key}:")
            for sub_key, sub_value in value.items():
                print(f"    {sub_key}: {format_value(sub_value)}")
        else:
            print(f"  {key}: {format_value(value)}")


# ---------------------------------------------------------------------------
# 数据导入
# ---------------------------------------------------------------------------

def select_sheet(session):
    names = list(session.sheets)
    if not names:
        print("尚未导入任何数据。")
        return
    print("工作表列表：")
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    while True:
        text = ask("请输入要使用的工作表编号或名称（回车取消）：")
        if text == "":
            return
        if text.isdigit() and 1 <= int(text) <= len(names):
            target = names[int(text) - 1]
            break
        if text in names:
            target = text
            break
        print("工作表无效，请重新输入。")
    session.current_sheet = target
    print(f"当前工作表已切换为：{target}")


def import_file(session, batch):
    path = ask("请输入 Excel 文件路径（.xlsx/.xls）：").strip('"').strip("'")
    if not path:
        print("文件路径不能为空。")
        return
    try:
        sheets = data_io.read_workbook(path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"导入失败：{exc}")
        return
    session.workbook_path = os.path.abspath(path)
    session.original_sheets = {name: df.copy() for name, df in sheets.items()}
    session.sheets = {name: df.copy() for name, df in sheets.items()}
    print(f"共识别到 {len(sheets)} 个工作表：")
    for index, (name, df) in enumerate(sheets.items(), 1):
        print(f"  {index}. {name}（{len(df)} 行 × {df.shape[1]} 列）")
    if batch:
        session.current_sheet = next(iter(sheets))
        print(f"已批量导入全部工作表，当前工作表为：{session.current_sheet}")
    else:
        select_sheet(session)


def list_sheets(session):
    if not session.sheets:
        print("尚未导入任何数据。")
        return
    for name, df in session.sheets.items():
        marker = " (当前)" if name == session.current_sheet else ""
        print(f"  {name}{marker}：{len(df)} 行 × {df.shape[1]} 列")


def show_metadata(session):
    df = require_data(session)
    if df is None:
        return
    print(data_io.field_metadata(df).to_string(index=False))
    stats = data_io.missing_record_stats(df)
    print(f"记录总数：{stats['total']}，含缺失值记录数：{stats['with_missing']}"
          f"（占比 {stats['ratio']:.2%}）")


def preview(session):
    df = require_data(session)
    if df is None:
        return
    rows = ask_int("请输入预览行数", default=session.preview_rows, minimum=1)
    print_df(df.head(rows))


def set_preview_rows(session):
    session.preview_rows = ask_int("请输入默认预览行数", default=session.preview_rows,
                                   minimum=1, maximum=10000)
    print(f"预览行数已设置为 {session.preview_rows}。")


def menu_import(session):
    options = {
        "1": "导入 Excel 文件并选择当前工作表",
        "2": "批量导入（加载全部工作表）",
        "3": "切换当前工作表",
        "4": "查看工作表列表",
        "5": "查看字段元数据与缺失统计",
        "6": "数据预览",
        "7": "设置预览行数",
    }
    actions = {
        "1": lambda: import_file(session, batch=False),
        "2": lambda: import_file(session, batch=True),
        "3": lambda: select_sheet(session),
        "4": lambda: list_sheets(session),
        "5": lambda: show_metadata(session),
        "6": lambda: preview(session),
        "7": lambda: set_preview_rows(session),
    }
    run_menu("数据导入", options, actions)


# ---------------------------------------------------------------------------
# 数据格式操作
# ---------------------------------------------------------------------------

def do_row_to_column(session):
    df = require_data(session)
    if df is None:
        return
    key_col = ask_column(df, "请选择聚合键字段")
    if key_col is None:
        return
    value_col = ask_column(df, "请选择值字段")
    if value_col is None:
        return
    choice = ask_option("请选择分隔符", DELIMITER_LABELS)
    delimiter = DELIMITER_OPTIONS[choice]
    connector = ask_raw("中间连接符（可留空）：")
    prefix = ask_raw("前缀文本（可留空）：")
    suffix = ask_raw("后缀文本（可留空）：")
    result = dp.row_to_column(df, key_col, value_col, delimiter=delimiter,
                              connector=connector, prefix=prefix, suffix=suffix)
    print_df(result.head(session.preview_rows))
    save_result(session, "行转列", result)


def do_column_to_row(session):
    df = require_data(session)
    if df is None:
        return
    columns = ask_columns(df, "请选择需要合并的字段（按顺序）")
    if not columns:
        return
    marking = MARKING_OPTIONS[ask_option("请选择文本标记方式", MARKING_LABELS)]
    connector = ask_raw("中间连接符（可留空）：")
    prefix = ask_raw("前缀文本（可留空）：")
    suffix = ask_raw("后缀文本（可留空）：")
    result = dp.column_to_row(df, columns, marking=marking, connector=connector,
                              prefix=prefix, suffix=suffix)
    print_df(result.head(session.preview_rows))
    save_result(session, "列转行", result)


def do_value_mapping(session):
    df = require_data(session)
    if df is None:
        return
    column = ask_column(df, "请选择需要映射的字段")
    if column is None:
        return
    text = ask("请输入映射关系（格式：原值=新值，多组用逗号分隔）：")
    mapping = dp.parse_mapping_text(text)
    preview_df = dp.apply_value_mapping(df[[column]], column, mapping)
    print("映射预览：")
    print_df(preview_df.head(session.preview_rows))
    if ask_yes_no("是否保存为导出时的格式化规则？", default=True):
        rules = session.format_config["mappings"].setdefault(column, {})
        rules.update(mapping)
        print("映射规则已保存。")


def do_numeric_format(session):
    df = require_data(session)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段（规则将应用于全部数值字段）", numeric=True)
    if column is None:
        return
    decimals = ask_int("小数位数", default=2, minimum=0, maximum=15)
    choice = ask_option("格式类型", {"1": "普通小数", "2": "百分比", "3": "科学计数法"})
    rule = {"decimal_places": decimals, "percentage": choice == "2", "scientific": choice == "3"}
    preview_df = dp.format_numeric(df[[column]], column, **rule)
    print("格式化预览：")
    print_df(preview_df.head(session.preview_rows))
    if ask_yes_no("是否保存为导出时的格式化规则？", default=True):
        session.format_config["numeric"] = rule
        print("数值格式化规则已保存。")


def do_date_format(session):
    df = require_data(session)
    if df is None:
        return
    column = ask_column(df, "请选择日期字段")
    if column is None:
        return
    if analysis.field_type(df[column]) != "日期":
        print("所选字段不是可识别的日期类型。")
        return
    choice = ask_option("ISO 8601 输出格式", {"1": "日期 YYYY-MM-DD", "2": "日期时间 YYYY-MM-DDTHH:MM:SS"})
    fmt = "date" if choice == "1" else "datetime"
    preview_df = dp.standardize_dates(df[[column]], column, fmt)
    print("日期标准化预览：")
    print_df(preview_df.head(session.preview_rows))
    if ask_yes_no("是否保存为导出时的格式化规则（应用于全部日期字段）？", default=True):
        session.format_config["date_format"] = fmt
        print("日期格式化规则已保存。")


def do_string_format(session):
    df = require_data(session)
    if df is None:
        return
    column = ask_column(df, "请选择文本字段")
    if column is None:
        return
    if analysis.field_type(df[column]) != "文本":
        print("所选字段不是文本字段。")
        return
    case = CASE_OPTIONS[ask_option("大小写转换", CASE_LABELS)]
    remove_spaces = ask_yes_no("是否去除空格？", default=False)
    filter_special = ask_yes_no("是否过滤特殊字符？", default=False)
    rule = {"case": case, "remove_spaces": remove_spaces, "filter_special": filter_special}
    preview_df = dp.process_string_column(df[[column]], column, **rule)
    print("字符串处理预览：")
    print_df(preview_df.head(session.preview_rows))
    if ask_yes_no("是否保存为导出时的格式化规则（应用于全部文本字段）？", default=True):
        session.format_config["string"] = rule
        print("字符串处理规则已保存。")


def show_format_config(session):
    print(json.dumps(session.format_config, ensure_ascii=False, indent=2))


def clear_format_config(session):
    if ask_yes_no("确认清除全部格式化规则？"):
        session.format_config = {"numeric": None, "date_format": None, "string": None, "mappings": {}}
        print("格式化规则已清除。")


def menu_format(session):
    options = {
        "1": "行转列（按聚合键合并值）",
        "2": "列转行（逐行生成逗号分隔文本）",
        "3": "枚举值替换（原值=新值）",
        "4": "数值格式化（小数位 / 百分比 / 科学计数法）",
        "5": "日期标准化（ISO 8601）",
        "6": "字符串处理（大小写 / 去空格 / 过滤特殊字符）",
        "7": "查看当前格式化规则",
        "8": "清除格式化规则",
    }
    actions = {
        "1": lambda: do_row_to_column(session),
        "2": lambda: do_column_to_row(session),
        "3": lambda: do_value_mapping(session),
        "4": lambda: do_numeric_format(session),
        "5": lambda: do_date_format(session),
        "6": lambda: do_string_format(session),
        "7": lambda: show_format_config(session),
        "8": lambda: clear_format_config(session),
    }
    run_menu("数据格式操作", options, actions)


# ---------------------------------------------------------------------------
# 数据内容清洗
# ---------------------------------------------------------------------------

def clean_missing_stats(session):
    df = require_data(session)
    if df is None:
        return
    stats = data_io.missing_record_stats(df)
    print(f"记录总数：{stats['total']}")
    print(f"含缺失值的记录数：{stats['with_missing']}")
    print(f"含缺失值记录占比：{stats['ratio']:.2%}")


def clean_delete_missing(session):
    df = require_data(session)
    if df is None:
        return
    scope = ask_option("删除范围", {"1": "所有字段中含缺失值的记录", "2": "指定字段中含缺失值的记录"})
    columns = None
    if scope == "2":
        columns = ask_columns(df, "请选择字段")
        if not columns:
            return
    result = dp.delete_missing_rows(df, columns)
    print(f"将删除 {len(df) - len(result)} 条记录，剩余 {len(result)} 条。")
    if ask_yes_no("确认执行删除？"):
        session.set_current_df(result)
        print("删除完成。")


def clean_fill_missing(session):
    df = require_data(session)
    if df is None:
        return
    column = ask_column(df, "请选择需要填充的数值字段", numeric=True)
    if column is None:
        return
    choice = ask_option("填充方式", {"1": "均值", "2": "中位数", "3": "众数", "4": "自定义数值"})
    if choice == "4":
        raw = ask("请输入自定义填充值：")
        method = f"custom={raw}"
    else:
        method = {"1": "mean", "2": "median", "3": "mode"}[choice]
    missing_count = int(df[column].isna().sum())
    result = dp.handle_missing_values_fill(df, column, method)
    print(f"该字段共有 {missing_count} 个缺失值待填充。")
    if ask_yes_no("是否应用到当前数据？", default=True):
        session.set_current_df(result)
        print("缺失值填充完成。")


def clean_iqr_outliers(session):
    df = require_data(session)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段", numeric=True)
    if column is None:
        return
    lower, upper, q1, q3 = analysis.iqr_bounds(df, column)
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"Q1={q1:.4f}  Q3={q3:.4f}  下界={lower:.4f}  上界={upper:.4f}")
    print(f"检测到异常记录 {len(outliers)} 条（占 {len(outliers) / max(len(df), 1):.2%}）")
    if len(outliers):
        print_df(outliers.head(session.preview_rows))
        save_result(session, "IQR异常值记录", outliers)


def clean_zscore(session):
    df = require_data(session)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段", numeric=True)
    if column is None:
        return
    threshold = ask_float("请输入 Z-score 阈值（大于 0）", default=3.0, minimum=0.0)
    result = dp.zscore_transform(df, column, threshold)
    flagged = result[result[f"{column}_Z异常"]]
    print(f"|Z| > {threshold} 的异常记录共 {len(flagged)} 条。")
    print("Z-score 结果预览：")
    print_df(result[[column, f"{column}_Z分数", f"{column}_Z异常"]].head(session.preview_rows))
    if ask_yes_no("是否将 Z-score 结果应用到当前数据？"):
        session.set_current_df(result)
        print("Z-score 标准化结果已应用。")
    if len(flagged) and ask_yes_no("是否保存异常记录结果？"):
        save_result(session, "Z-score异常记录", flagged)


def clean_outlier_handling(session):
    df = require_data(session)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段", numeric=True)
    if column is None:
        return
    choice = ask_option("异常值处理方式", {
        "1": "标记（新增异常标记列）",
        "2": "截断至 IQR 边界",
        "3": "置为缺失值",
    })
    action = {"1": "mark", "2": "clip", "3": "nan"}[choice]
    result = dp.mark_outliers_iqr(df, column, action)
    print_df(result[[column] + [c for c in result.columns if c.endswith("_IQR异常")]]
             .head(session.preview_rows))
    if ask_yes_no("是否应用到当前数据？"):
        session.set_current_df(result)
        print("异常值处理完成。")


def clean_restore(session):
    if session.current_df is None:
        print("请先导入数据。")
        return
    if ask_yes_no("确认恢复当前工作表为原始数据（已做的清洗将丢失）？"):
        session.restore_current_sheet()
        print("已恢复为原始数据。")


def menu_clean(session):
    options = {
        "1": "缺失值统计（按记录维度）",
        "2": "删除含缺失值的记录",
        "3": "缺失值填充（仅数值字段）",
        "4": "IQR 异常值检测",
        "5": "Z-score 标准化与异常检测",
        "6": "异常值处理（标记 / 截断 / 置空）",
        "7": "恢复当前工作表为原始数据",
    }
    actions = {
        "1": lambda: clean_missing_stats(session),
        "2": lambda: clean_delete_missing(session),
        "3": lambda: clean_fill_missing(session),
        "4": lambda: clean_iqr_outliers(session),
        "5": lambda: clean_zscore(session),
        "6": lambda: clean_outlier_handling(session),
        "7": lambda: clean_restore(session),
    }
    run_menu("数据内容清洗", options, actions)


# ---------------------------------------------------------------------------
# 统计分析
# ---------------------------------------------------------------------------

def stat_single(session):
    df = require_data(session)
    if df is None:
        return
    column = ask_column(df, "请选择字段")
    if column is None:
        return
    print_stats(column, analysis.get_descriptive_stats(df, column))


def stat_all(session):
    df = require_data(session)
    if df is None:
        return
    for column in df.columns:
        try:
            print_stats(column, analysis.get_descriptive_stats(df, column))
        except ValueError as exc:
            print(f"\n字段：{column}  统计失败：{exc}")


def stat_frequency(session):
    df = require_data(session)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段", numeric=True)
    if column is None:
        return
    choice = ask_option("分箱方式", {"1": "等宽分箱", "2": "等频分箱"})
    method = "equal_width" if choice == "1" else "equal_frequency"
    bins = ask_int("分箱数量", default=10, minimum=2, maximum=200)
    result = analysis.frequency_distribution(df, column, method, bins)
    print_df(result)
    save_result(session, "频数分布", result)


def stat_correlation(session):
    df = require_data(session)
    if df is None:
        return
    choice = ask_option("相关系数方法", {"1": "Pearson", "2": "Spearman"})
    method = "pearson" if choice == "1" else "spearman"
    matrix = analysis.correlation_matrix(df, method).round(4)
    print_df(matrix)
    save_result(session, "相关系数", matrix.reset_index().rename(columns={"index": "字段"}))


def menu_stats(session):
    options = {
        "1": "描述性统计（单个字段）",
        "2": "描述性统计（全部字段）",
        "3": "数值字段频数分布（等宽 / 等频）",
        "4": "字段间相关系数（Pearson / Spearman）",
    }
    actions = {
        "1": lambda: stat_single(session),
        "2": lambda: stat_all(session),
        "3": lambda: stat_frequency(session),
        "4": lambda: stat_correlation(session),
    }
    run_menu("统计分析", options, actions)


# ---------------------------------------------------------------------------
# 数据拆分与导出
# ---------------------------------------------------------------------------

def export_split(session):
    df = require_data(session)
    if df is None:
        return
    column = ask_column(df, "请选择分类字段（拆分依据）")
    if column is None:
        return
    if analysis.is_numeric_column(df[column]) and not analysis.is_categorical(df[column]):
        print("提示：该字段为数值字段且取值较多，将生成大量文件。")
    groups = data_io.split_by_field(df, column)
    if not groups:
        print("该字段没有有效取值，无法拆分。")
        return
    names = list(groups)
    shown = "、".join(names[:20]) + (" ..." if len(names) > 20 else "")
    print(f"将按 {column} 拆分为 {len(groups)} 个文件：{shown}")
    if not ask_yes_no("确认导出？", default=True):
        return
    apply_fmt = ask_yes_no("是否应用已保存的格式化规则？", default=False)
    formatter = (lambda d: dp.apply_formatting(d, session.format_config)) if apply_fmt else None
    directory = os.path.join(session.output_dir, f"split_{now_stamp()}")
    base = os.path.splitext(os.path.basename(session.workbook_path or "data"))[0]
    paths = data_io.write_split_workbooks(groups, directory, base, formatter=formatter)
    print(f"已生成 {len(paths)} 个文件，目录：{os.path.abspath(directory)}")


def export_excel(session):
    df = require_data(session)
    if df is None:
        return
    default_path = os.path.join(session.output_dir, f"export_{now_stamp()}.xlsx")
    path = ask(f"请输入导出文件路径（默认 {default_path}）：") or default_path
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    apply_fmt = ask_yes_no("是否应用已保存的格式化规则？", default=False)
    output = dp.apply_formatting(df, session.format_config) if apply_fmt else df
    saved = data_io.export_excel(output, path)
    print(f"导出完成：{saved}")


def export_csv_batch(session):
    if not session.sheets:
        print("尚未导入任何数据。")
        return
    choice = ask_option("CSV 分隔符", DELIMITER_LABELS)
    delimiter = DELIMITER_OPTIONS[choice]
    encoding = ask_encoding()
    apply_fmt = ask_yes_no("是否应用已保存的格式化规则？", default=False)
    formatter = (lambda d: dp.apply_formatting(d, session.format_config)) if apply_fmt else None
    directory = os.path.join(session.output_dir, f"csv_{now_stamp()}")
    paths = data_io.write_csv_batch(session.sheets, directory, delimiter=delimiter,
                                    encoding=encoding, formatter=formatter)
    print(f"已批量导出 {len(paths)} 个 CSV 文件，目录：{os.path.abspath(directory)}")


def menu_export(session):
    options = {
        "1": "按分类字段拆分，每类输出一个独立 Excel 文件",
        "2": "导出当前数据为 Excel 文件",
        "3": "批量导出 CSV（所有工作表，指定分隔符与编码）",
    }
    actions = {
        "1": lambda: export_split(session),
        "2": lambda: export_excel(session),
        "3": lambda: export_csv_batch(session),
    }
    run_menu("数据拆分与导出", options, actions)


# ---------------------------------------------------------------------------
# 历史记录与结果
# ---------------------------------------------------------------------------

def history_view(session):
    if not session.history:
        print("暂无历史记录。")
        return
    for index, entry in enumerate(session.history, 1):
        print(f"  {index}. [{entry.timestamp}] {entry.operation_type}  ->  {entry.result_path}")


def history_load(session):
    if not session.history:
        print("暂无历史记录。")
        return
    history_view(session)
    index = ask_int("请输入要加载的记录编号", minimum=1, maximum=len(session.history))
    entry = session.history[index - 1]
    if not os.path.exists(entry.result_path):
        print("结果文件不存在，可能已被移动或删除。")
        return
    df = pd.read_excel(entry.result_path)
    name = f"历史结果_{index}"
    session.sheets[name] = df
    session.original_sheets[name] = df.copy()
    session.current_sheet = name
    print(f"已加载为当前工作表：{name}（{len(df)} 行 × {df.shape[1]} 列）")
    print_df(df.head(session.preview_rows))


def history_save_current(session):
    df = require_data(session)
    if df is None:
        return
    path = session.record_operation("当前数据保存", df)
    print(f"已保存：{path}")


def menu_history(session):
    options = {
        "1": "查看操作历史记录",
        "2": "加载历史结果并预览",
        "3": "将当前工作数据保存为结果（记录历史）",
    }
    actions = {
        "1": lambda: history_view(session),
        "2": lambda: history_load(session),
        "3": lambda: history_save_current(session),
    }
    run_menu("历史记录与结果", options, actions)


# ---------------------------------------------------------------------------
# 程序主循环
# ---------------------------------------------------------------------------

HANDLERS = {
    "IMPORT": menu_import,
    "FORMAT": menu_format,
    "CLEAN": menu_clean,
    "STATS": menu_stats,
    "EXPORT": menu_export,
    "HISTORY": menu_history,
}


def run():
    session = Session()
    print("欢迎使用命令行数据预处理与分析工具。")
    print(f"会话开始时间：{session.start_time:%Y-%m-%d %H:%M:%S}")
    main_options = {str(i): item.label for i, item in enumerate(ALL_MENUS, 1)}
    main_options["0"] = "退出程序"
    pending = None
    try:
        while True:
            try:
                if pending is not None:
                    code, pending = pending, None
                else:
                    selection = choose("主菜单", main_options, allow_back=False)
                    if selection == "0":
                        break
                    code = ALL_MENUS[int(selection) - 1].function_code
                session.current_menu = code
                HANDLERS[code](session)
            except JumpTo as jump:
                pending = jump.code
    except KeyboardInterrupt:
        print("\n检测到中断操作，程序退出。")
    print("程序已退出。")
