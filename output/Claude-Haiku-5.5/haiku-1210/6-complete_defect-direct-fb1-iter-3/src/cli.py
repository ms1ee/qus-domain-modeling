"""命令行交互界面：菜单导航、输入校验与各功能入口。"""
import datetime
import os
import re

import pandas as pd

from .analysis import (
    compute_iqr_bounds,
    correlation_matrix,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
)
from .data_io import TYPE_LABELS, get_metadata, infer_column_type, list_sheet_names, normalize_path
from .data_processor import (
    add_zscore_column,
    apply_format_rules,
    column_to_row,
    delete_missing_rows,
    describe_rule,
    handle_missing_values_fill,
    handle_outliers,
    load_mapping_file,
    missing_value_statistics,
    row_to_column,
)
from .exporter import export_dataframe, export_split
from .session import Session
from .utils import parse_index_list

DELIMITER_OPTIONS = {
    "1": (",", "逗号 ,"),
    "2": (";", "分号 ;"),
    "3": ("|", "竖线 |"),
    "4": (" ", "空格"),
    "5": ("\n", "换行符"),
}
QUOTE_OPTIONS = {
    "1": ("none", "不加标记"),
    "2": ("single", "单引号 'xxx'"),
    "3": ("double", '双引号 "xxx"'),
}
DATE_FORMAT_OPTIONS = {
    "1": ("%Y-%m-%d", "YYYY-MM-DD（如 2024-01-31）"),
    "2": ("%Y/%m/%d", "YYYY/MM/DD（如 2024/01/31）"),
    "3": ("%Y年%m月%d日", "YYYY年MM月DD日（如 2024年01月31日）"),
    "4": ("%Y%m%d", "YYYYMMDD（如 20240131）"),
}
STRING_OPTIONS = {
    "1": ("upper", "转大写"),
    "2": ("lower", "转小写"),
    "3": ("title", "首字母大写"),
    "4": ("strip", "去除首尾空格"),
    "5": ("remove_spaces", "去除所有空格"),
    "6": ("filter_special", "过滤特殊字符（保留字母、数字、汉字、下划线）"),
}
NUMERIC_OPTIONS = {
    "1": ("decimal", "小数位格式化"),
    "2": ("percent", "百分比（如 12.35%）"),
    "3": ("scientific", "科学计数法（如 1.23e+04）"),
}
FILL_OPTIONS = {
    "1": ("mean", "均值（仅数值型）"),
    "2": ("median", "中位数（仅数值型）"),
    "3": ("mode", "众数"),
    "4": ("ffill", "前值填充"),
    "5": ("bfill", "后值填充"),
    "6": ("zero", "填充为0"),
}
OUTLIER_OPTIONS = {
    "1": ("mark", "标记异常值（新增异常标记列）"),
    "2": ("delete", "删除异常值记录"),
    "3": ("clip", "截尾（替换为上下界）"),
    "4": ("median", "替换为非异常值中位数"),
    "5": ("mean", "替换为非异常值均值"),
}
BIN_OPTIONS = {"1": ("width", "等宽分箱"), "2": ("freq", "等频分箱")}
CORR_OPTIONS = {"1": ("pearson", "Pearson 相关系数"), "2": ("spearman", "Spearman 秩相关系数")}
DELETE_SCOPE_OPTIONS = {"1": ("all", "任一字段存在缺失即删除"), "2": ("some", "仅考虑指定字段")}

MAIN_MENU = [
    ("1", "数据导入与元数据"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "历史记录"),
]


class Jump(Exception):
    """在菜单之间直接跳转时抛出。target 为 0 表示主菜单。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class ExitApp(Exception):
    """退出程序。"""


# ---------------------------------------------------------------- 输入辅助

def ask(prompt):
    """读取用户输入并处理全局导航命令（:0 主菜单、:h 历史、:1~:6 跳转、:q 退出）。"""
    raw = input(prompt).strip()
    cmd = raw.lower()
    if cmd == ":q":
        raise ExitApp()
    if cmd in (":0", ":m"):
        raise Jump(0)
    if cmd == ":h":
        raise Jump(6)
    if len(cmd) == 2 and cmd[0] == ":" and cmd[1] in "123456":
        raise Jump(int(cmd[1]))
    return raw


def ask_int(prompt, low, high, default=None):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if low <= value <= high:
            return value
        print(f"输入无效：请输入 {low} 到 {high} 之间的整数。")


def ask_yes_no(prompt, default=None):
    hint = "y/n"
    if default is True:
        hint = "Y/n"
    elif default is False:
        hint = "y/N"
    while True:
        raw = ask(f"{prompt} ({hint}): ").lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        if raw == "" and default is not None:
            return default
        print("输入无效：请输入 y（是）或 n（否）。")


def ask_option(title, options):
    """展示选项列表并返回所选项的值。options: {编号: (值, 说明)}。"""
    print(title)
    for key, (_, label) in options.items():
        print(f"  {key}. {label}")
    while True:
        raw = ask("请输入编号：")
        if raw in options:
            return options[raw][0]
        print("输入无效：请输入列表中的编号。")


def _resolve_column(df, token):
    token = token.strip()
    cols = list(df.columns)
    if token.isdigit():
        index = int(token)
        if 1 <= index <= len(cols):
            return cols[index - 1]
        raise ValueError(f"字段编号超出范围（1-{len(cols)}）")
    for col in cols:
        if str(col) == token:
            return col
    raise ValueError(f"字段不存在：{token}")


def _type_ok(df, col, allowed_types):
    if not allowed_types:
        return True
    return infer_column_type(df[col]) in allowed_types


def _type_names(allowed_types):
    return "、".join(TYPE_LABELS[t] for t in allowed_types)


def show_columns(df):
    print("当前数据字段：")
    for index, col in enumerate(df.columns, start=1):
        print(f"  {index}. {col} [{TYPE_LABELS[infer_column_type(df[col])]}]")


def ask_column(df, prompt, allowed_types=None):
    show_columns(df)
    while True:
        raw = ask(prompt)
        try:
            col = _resolve_column(df, raw)
            if not _type_ok(df, col, allowed_types):
                raise ValueError(f"该操作仅支持{_type_names(allowed_types)}字段")
            return col
        except ValueError as exc:
            print(f"输入无效：{exc}，请重新输入。")


def ask_columns(df, prompt, allowed_types=None, min_count=1):
    show_columns(df)
    while True:
        raw = ask(prompt)
        tokens = [t for t in re.split(r"[,，]", raw) if t.strip()]
        try:
            chosen = []
            for token in tokens:
                col = _resolve_column(df, token)
                if not _type_ok(df, col, allowed_types):
                    raise ValueError(f"字段「{col}」不是{_type_names(allowed_types)}字段")
                if col not in chosen:
                    chosen.append(col)
            if len(chosen) < min_count:
                raise ValueError(f"至少需要选择 {min_count} 个字段")
            return chosen
        except ValueError as exc:
            print(f"输入无效：{exc}，请重新输入。")


def _need_data(session):
    if session.df is None:
        print("尚未导入数据，请先在【数据导入与元数据】中导入Excel文件。")
        return False
    return True


def _print_main_menu():
    print("\n==== 主菜单 ====")
    for key, label in MAIN_MENU:
        print(f"  {key}. {label}")
    print("  0. 退出程序")
    print("  提示：任意菜单输入 :0 返回主菜单，:h 查看历史，:1~:6 直接切换功能，:q 退出")


def _invoke(handler, session):
    """执行菜单动作；导航异常原样抛出，其他异常以中文提示展示，不中断程序。"""
    try:
        handler(session)
    except (Jump, ExitApp, EOFError):
        raise
    except Exception as exc:
        print(f"操作失败：{exc}")


def _submenu(title, options, handlers, session):
    while True:
        print(f"\n==== {title} ====")
        for key, label in options:
            print(f"  {key}. {label}")
        print("  0. 返回主菜单")
        print("  提示：:0 主菜单  :h 历史记录  :1~:6 直接切换功能  :q 退出程序")
        choice = ask("请选择操作：")
        if choice == "0":
            return
        if choice not in handlers:
            print("输入无效：请输入菜单中的编号。")
            continue
        _invoke(handlers[choice], session)


def _apply_result(session, operation, detail, result):
    """预览转换结果，并询问是否设为当前数据。"""
    print(f"\n处理结果（共 {len(result)} 行，预览前 {min(len(result), 20)} 行）：")
    print(result.head(20).to_string(index=False))
    if ask_yes_no("是否将该结果设为当前数据？", default=True):
        session.set_working_data(result, f"{operation}结果")
        session.record(operation, detail)
        print("已更新当前数据。")
    else:
        session.record(operation, f"{detail}（未替换当前数据）")
        print("未替换当前数据。")


def _add_rule(session, rule):
    preview = apply_format_rules(session.df, [rule])
    session.rules.append(rule)
    session.record("格式化规则", describe_rule(rule))
    print(f"已添加规则：{describe_rule(rule)}")
    print("规则效果预览：")
    print(preview[[rule["column"]]].head(session.preview_rows).to_string(index=False))
    print("提示：规则在导出时应用；如需立即作用于当前数据，请选择“将全部规则应用到当前数据”。")


# ---------------------------------------------------------------- 数据导入

def menu_import(session):
    _submenu(
        "数据导入与元数据",
        [
            ("1", "导入Excel文件（选择单个工作表）"),
            ("2", "批量导入Excel工作表（多选）"),
            ("3", "切换当前工作表"),
            ("4", "查看数据元数据"),
            ("5", "数据预览"),
        ],
        {
            "1": _import_single,
            "2": _import_batch,
            "3": _switch_sheet,
            "4": _show_metadata,
            "5": _preview_data,
        },
        session,
    )


def _import_single(session):
    _import_sheets(session, multi=False)


def _import_batch(session):
    _import_sheets(session, multi=True)


def _import_sheets(session, multi):
    path = normalize_path(ask("请输入Excel文件路径（.xlsx/.xls）："))
    names = list_sheet_names(path)
    if not names:
        print("该文件中没有工作表。")
        return
    print(f"\n文件共包含 {len(names)} 个工作表：")
    for index, name in enumerate(names, start=1):
        print(f"  {index}. {name}")
    if multi:
        raw = ask("请输入要导入的工作表编号（多个用逗号分隔，输入 all 导入全部）：")
        try:
            chosen = [names[i] for i in parse_index_list(raw, len(names))]
        except ValueError as exc:
            print(f"输入无效：{exc}")
            return
    else:
        index = ask_int(f"请输入要导入的工作表编号（1-{len(names)}）：", 1, len(names))
        chosen = [names[index - 1]]
    session.load_sheets(path, chosen)
    print(f"已导入 {len(chosen)} 个工作表，当前工作表：{session.current_sheet}，"
          f"共 {len(session.df)} 行、{session.df.shape[1]} 列。")


def _switch_sheet(session):
    if not session.workbook:
        print("尚未导入任何工作表。")
        return
    names = list(session.workbook.keys())
    print("已导入的工作表：")
    for index, name in enumerate(names, start=1):
        print(f"  {index}. {name}")
    index = ask_int(f"请输入要切换的工作表编号（1-{len(names)}）：", 1, len(names))
    session.set_current_sheet(names[index - 1])
    session.record("切换工作表", f"当前工作表：{names[index - 1]}")
    print(f"已切换到工作表：{names[index - 1]}")


def _show_metadata(session):
    if not _need_data(session):
        return
    df = session.df
    print(f"当前数据：{session.data_label}（{len(df)} 行 × {df.shape[1]} 列）")
    print(get_metadata(df).to_string(index=False))
    session.record("元数据查看", session.data_label)


def _preview_data(session):
    if not _need_data(session):
        return
    rows = ask_int(f"请输入预览行数（1-1000，回车默认 {session.preview_rows}）：", 1, 1000,
                   default=session.preview_rows)
    session.preview_rows = rows
    print(session.df.head(rows).to_string(index=False))


# ---------------------------------------------------------------- 数据格式操作

def menu_format(session):
    _submenu(
        "数据格式操作",
        [
            ("1", "行转列（按键字段聚合值）"),
            ("2", "列转行（逐行合并，支持文本标记）"),
            ("3", "枚举值替换（映射表）"),
            ("4", "数值格式化（小数位/百分比/科学计数法）"),
            ("5", "日期标准化"),
            ("6", "字符串处理"),
            ("7", "查看已配置的格式化规则"),
            ("8", "将全部规则应用到当前数据"),
            ("9", "清空格式化规则"),
        ],
        {
            "1": _row_to_column,
            "2": _column_to_row,
            "3": _enum_replace,
            "4": _numeric_format,
            "5": _date_standardize,
            "6": _string_process,
            "7": _show_rules,
            "8": _apply_all_rules,
            "9": _clear_rules,
        },
        session,
    )


def _row_to_column(session):
    if not _need_data(session):
        return
    df = session.df
    key = ask_column(df, "请选择聚合键字段（编号或名称）：")
    value = ask_column(df, "请选择值字段（编号或名称）：")
    delimiter = ask_option("请选择值之间的分隔符：", DELIMITER_OPTIONS)
    prefix = ask("请输入每个值的前缀文本（可留空）：")
    suffix = ask("请输入每个值的后缀文本（可留空）：")
    result = row_to_column(df, key, value, delimiter, prefix, suffix)
    _apply_result(session, "行转列",
                  f"聚合键={key}，值字段={value}，分隔符={delimiter!r}，前缀={prefix!r}，后缀={suffix!r}",
                  result)


def _column_to_row(session):
    if not _need_data(session):
        return
    df = session.df
    columns = ask_columns(df, "请选择要合并的字段（编号或名称，多个用逗号分隔）：", min_count=1)
    delimiter = ask_option("请选择字段之间的分隔符：", DELIMITER_OPTIONS)
    connector = ask("请输入字段名与值之间的连接符（回车默认 :）：") or ":"
    prefix = ask("请输入前缀文本（可留空）：")
    suffix = ask("请输入后缀文本（可留空）：")
    quote = ask_option("请选择文本标记模式：", QUOTE_OPTIONS)
    result = column_to_row(df, columns, delimiter, connector, prefix, suffix, quote)
    _apply_result(session, "列转行",
                  f"字段={columns}，分隔符={delimiter!r}，连接符={connector!r}，标记={quote}",
                  result)


def _enum_replace(session):
    if not _need_data(session):
        return
    col = ask_column(session.df, "请选择需要替换枚举值的字段：")
    path = normalize_path(ask("请输入映射表文件路径（第一行为表头，第一列原值，第二列新值；支持 .xlsx/.xls/.csv）："))
    mapping = load_mapping_file(path)
    print(f"已读取映射关系 {len(mapping)} 条。")
    _add_rule(session, {"type": "enum", "column": col, "mapping": mapping, "source": path})


def _numeric_format(session):
    if not _need_data(session):
        return
    col = ask_column(session.df, "请选择数值字段：", ("numerical",))
    mode = ask_option("请选择数值格式化方式：", NUMERIC_OPTIONS)
    decimals = ask_int("请输入小数位数（0-10，回车默认 2）：", 0, 10, default=2)
    _add_rule(session, {"type": "numeric", "column": col, "mode": mode, "decimals": decimals})


def _date_standardize(session):
    if not _need_data(session):
        return
    col = ask_column(session.df, "请选择日期字段（无法解析的值将保持原样）：")
    date_format = ask_option("请选择目标日期格式：", DATE_FORMAT_OPTIONS)
    _add_rule(session, {"type": "date", "column": col, "format": date_format})


def _string_process(session):
    if not _need_data(session):
        return
    col = ask_column(session.df, "请选择字符串字段：")
    mode = ask_option("请选择字符串处理方式：", STRING_OPTIONS)
    _add_rule(session, {"type": "string", "column": col, "mode": mode})


def _show_rules(session):
    if not session.rules:
        print("当前没有已配置的格式化规则。")
        return
    print("已配置的格式化规则：")
    for index, rule in enumerate(session.rules, start=1):
        print(f"  {index}. {describe_rule(rule)}")


def _apply_all_rules(session):
    if not _need_data(session):
        return
    if not session.rules:
        print("当前没有已配置的格式化规则。")
        return
    if not ask_yes_no(f"确认将 {len(session.rules)} 条规则应用到当前数据？", default=True):
        return
    count = len(session.rules)
    session.df = apply_format_rules(session.df, session.rules).reset_index(drop=True)
    session.rules = []
    session.record("应用格式化规则", f"应用 {count} 条规则到当前数据")
    print("规则已应用到当前数据，规则列表已清空。")


def _clear_rules(session):
    session.rules = []
    session.record("清空格式化规则", "清空全部已配置规则")
    print("已清空格式化规则。")


# ---------------------------------------------------------------- 数据清洗

def menu_clean(session):
    _submenu(
        "数据内容清洗",
        [
            ("1", "缺失值统计（字段与记录维度）"),
            ("2", "删除含缺失值的记录"),
            ("3", "缺失值填充"),
            ("4", "IQR异常值检测"),
            ("5", "异常值处理（标记/删除/截尾/替换）"),
            ("6", "Z-score标准化（新增标准化列）"),
        ],
        {
            "1": _missing_stats,
            "2": _delete_missing,
            "3": _fill_missing,
            "4": _iqr_detect,
            "5": _outlier_handle,
            "6": _zscore,
        },
        session,
    )


def _missing_stats(session):
    if not _need_data(session):
        return
    result = missing_value_statistics(session.df)
    print("\n【字段维度缺失统计】")
    print(result["fields"].to_string(index=False))
    print("\n【记录维度缺失统计】")
    print(f"总记录数：{result['total_records']}，含缺失值的记录数：{result['records_with_missing']}")
    print(result["records"].to_string(index=False))
    session.record("缺失值统计", f"含缺失记录 {result['records_with_missing']}/{result['total_records']}")


def _delete_missing(session):
    if not _need_data(session):
        return
    df = session.df
    scope = ask_option("请选择删除范围：", DELETE_SCOPE_OPTIONS)
    columns = None
    if scope == "some":
        columns = ask_columns(df, "请选择参与判断的字段（编号或名称，多个用逗号分隔）：")
    result = delete_missing_rows(df, columns)
    removed = len(df) - len(result)
    print(f"将删除含缺失值的记录 {removed} 条。")
    _apply_result(session, "删除缺失值记录", f"删除 {removed} 条记录，范围={scope}", result)


def _fill_missing(session):
    if not _need_data(session):
        return
    df = session.df
    col = ask_column(df, "请选择需要填充的字段：")
    method = ask_option("请选择填充方式：", FILL_OPTIONS)
    missing_before = int(df[col].isna().sum())
    result = handle_missing_values_fill(df, col, method)
    print(f"字段「{col}」原缺失 {missing_before} 个，填充后剩余缺失 {int(result[col].isna().sum())} 个。")
    _apply_result(session, "缺失值填充", f"字段={col}，方式={method}", result)


def _iqr_detect(session):
    if not _need_data(session):
        return
    df = session.df
    col = ask_column(df, "请选择数值字段：", ("numerical",))
    lower, upper = compute_iqr_bounds(df, col)
    outliers = detect_outliers_iqr(df, col)
    print(f"IQR 正常区间：[{lower:.4f}, {upper:.4f}]")
    ratio = len(outliers) / len(df) if len(df) else 0.0
    print(f"异常值数量：{len(outliers)}（占比 {ratio:.2%}）")
    if len(outliers):
        print("异常记录预览：")
        print(outliers.head(50).to_string())
    session.record("IQR异常值检测", f"字段={col}，异常值 {len(outliers)} 条")


def _outlier_handle(session):
    if not _need_data(session):
        return
    df = session.df
    col = ask_column(df, "请选择数值字段：", ("numerical",))
    action = ask_option("请选择异常值处理方式：", OUTLIER_OPTIONS)
    result = handle_outliers(df, col, action)
    _apply_result(session, "异常值处理", f"字段={col}，方式={action}", result)


def _zscore(session):
    if not _need_data(session):
        return
    col = ask_column(session.df, "请选择数值字段：", ("numerical",))
    result = add_zscore_column(session.df, col)
    _apply_result(session, "Z-score标准化", f"字段={col}", result)


# ---------------------------------------------------------------- 统计分析

def menu_analysis(session):
    _submenu(
        "统计分析",
        [
            ("1", "描述性统计"),
            ("2", "数值字段频数分布（等宽/等频分箱）"),
            ("3", "字段相关系数分析"),
        ],
        {
            "1": _descriptive,
            "2": _frequency,
            "3": _correlation,
        },
        session,
    )


def _stats_table(stats):
    if "mean" in stats:
        rows = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差", stats["std"]),
            ("极差", stats["range"]),
            ("25%分位数", stats["quartiles"]["25%"]),
            ("75%分位数", stats["quartiles"]["75%"]),
        ]
        return pd.DataFrame(rows, columns=["指标", "数值"])
    values = list(stats["counts"].keys())
    return pd.DataFrame({
        "取值": values,
        "频数": [stats["counts"][v] for v in values],
        "频率": [round(stats["frequencies"][v], 4) for v in values],
    })


def _descriptive(session):
    if not _need_data(session):
        return
    df = session.df
    col = ask_column(df, "请选择需要统计的字段：")
    stats = get_descriptive_stats(df, col)
    table = _stats_table(stats)
    if "mean" in stats:
        print(f"\n字段「{col}」数值型描述性统计：")
        print(table.to_string(index=False))
    else:
        print(f"\n字段「{col}」分类型统计：")
        print(table.to_string(index=False))
        print(f"众数：{stats['mode']}    唯一值数量：{stats['unique_count']}")
    session.record("描述性统计", f"字段={col}")
    if ask_yes_no("是否将该统计结果保存到结果集？", default=False):
        session.keep_result(f"描述统计_{col}", table, f"字段={col}")
        print("已存入结果集。")


def _frequency(session):
    if not _need_data(session):
        return
    df = session.df
    col = ask_column(df, "请选择数值字段：", ("numerical",))
    method = ask_option("请选择分箱方式：", BIN_OPTIONS)
    bins = ask_int("请输入分箱数量（2-100，回车默认 10）：", 2, 100, default=10)
    table = frequency_distribution(df, col, bins, method)
    print(f"\n字段「{col}」频数分布：")
    print(table.to_string(index=False))
    session.record("频数分布", f"字段={col}，方式={method}，分箱数={bins}")
    if ask_yes_no("是否将该分布表保存到结果集？", default=False):
        session.keep_result(f"频数分布_{col}", table, f"字段={col}")
        print("已存入结果集。")


def _correlation(session):
    if not _need_data(session):
        return
    df = session.df
    columns = ask_columns(df, "请选择至少两个数值字段（编号或名称，用逗号分隔）：", ("numerical",), min_count=2)
    method = ask_option("请选择相关系数方法：", CORR_OPTIONS)
    matrix = correlation_matrix(df, columns, method)
    print(f"\n相关系数矩阵（{method}）：")
    print(matrix.to_string())
    session.record("相关系数分析", f"字段={columns}，方法={method}")
    if ask_yes_no("是否将相关系数矩阵保存到结果集？", default=False):
        table = matrix.copy()
        table.insert(0, "字段", table.index)
        table = table.reset_index(drop=True)
        session.keep_result(f"相关系数_{method}", table, f"字段={columns}")
        print("已存入结果集。")


# ---------------------------------------------------------------- 拆分与导出

def menu_export(session):
    _submenu(
        "数据拆分与导出",
        [
            ("1", "按字段取值拆分并导出（每个取值一个Excel文件，工作表名为取值）"),
            ("2", "导出当前数据为Excel文件"),
        ],
        {
            "1": _split_export,
            "2": _export_current,
        },
        session,
    )


def _split_export(session):
    if not _need_data(session):
        return
    df = session.df
    col = ask_column(df, "请选择拆分字段（按该字段取值拆分）：")
    count = int(df[col].dropna().nunique())
    print(f"字段「{col}」共有 {count} 个有效取值。")
    if count == 0:
        print("该字段没有可用于拆分的有效取值。")
        return
    if count > 200 and not ask_yes_no(f"将生成 {count} 个文件，是否继续？", default=False):
        return
    default_dir = os.path.join(session.output_dir, "split")
    raw = ask(f"请输入输出目录（回车默认 {default_dir}）：")
    out_dir = normalize_path(raw) if raw else default_dir
    rules = None
    if session.rules and ask_yes_no(f"是否应用已配置的 {len(session.rules)} 条格式化规则？", default=True):
        rules = list(session.rules)
    paths = export_split(df, col, out_dir, rules)
    print(f"已导出 {len(paths)} 个文件：")
    for path in paths:
        print(f"  {path}")
    session.record("数据拆分导出", f"字段={col}，文件数={len(paths)}，目录={out_dir}")


def _export_current(session):
    if not _need_data(session):
        return
    default_path = os.path.join(session.output_dir, "export.xlsx")
    raw = ask(f"请输入导出文件路径（回车默认 {default_path}）：")
    path = normalize_path(raw) if raw else default_path
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    df = session.df
    if session.rules and ask_yes_no(f"是否应用已配置的 {len(session.rules)} 条格式化规则？", default=True):
        df = apply_format_rules(df, session.rules)
    export_dataframe(df, path, sheet_name="数据")
    print(f"已导出：{path}")
    session.record("数据导出", f"导出至 {path}")


# ---------------------------------------------------------------- 历史记录

def menu_history(session):
    _submenu(
        "历史记录",
        [
            ("1", "查看操作历史"),
            ("2", "保存当前数据为结果文件"),
            ("3", "保存结果集中的分析结果为文件"),
            ("4", "查看已保存的结果文件"),
            ("5", "加载已保存的结果文件为当前数据"),
            ("6", "保存操作历史到文件"),
            ("7", "从文件加载操作历史"),
        ],
        {
            "1": _show_history,
            "2": _save_current_result,
            "3": _save_memory_result,
            "4": _list_saved_results,
            "5": _load_saved_result,
            "6": _save_history,
            "7": _load_history,
        },
        session,
    )


def _show_history(session):
    if not session.history:
        print("暂无操作历史记录。")
        return
    table = pd.DataFrame(session.history)
    table = table.rename(columns={"time": "时间", "operation": "操作", "detail": "详情", "result": "结果名"})
    table.index = range(1, len(table) + 1)
    print(table.to_string())


def _save_current_result(session):
    if not _need_data(session):
        return
    default_name = "结果_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    raw = ask(f"请输入结果名称（回车默认 {default_name}）：")
    name = raw or default_name
    path = session.save_result(name, session.df)
    print(f"结果已保存：{path}")


def _save_memory_result(session):
    if not session.results:
        print("结果集为空，请先在统计分析中生成并保存结果。")
        return
    names = list(session.results.keys())
    for index, name in enumerate(names, start=1):
        print(f"  {index}. {name}")
    index = ask_int(f"请选择要保存的结果编号（1-{len(names)}）：", 1, len(names))
    name = names[index - 1]
    path = session.save_result(name, session.results[name])
    print(f"结果已保存：{path}")


def _list_saved_results(session):
    files = session.list_saved_results()
    if not files:
        print(f"结果目录中没有已保存的结果文件：{session.results_dir()}")
        return
    print(f"已保存的结果文件（{session.results_dir()}）：")
    for index, name in enumerate(files, start=1):
        print(f"  {index}. {name}")


def _load_saved_result(session):
    files = session.list_saved_results()
    if not files:
        print(f"结果目录中没有已保存的结果文件：{session.results_dir()}")
        return
    for index, name in enumerate(files, start=1):
        print(f"  {index}. {name}")
    index = ask_int(f"请选择要加载的结果文件编号（1-{len(files)}）：", 1, len(files))
    name, df = session.load_saved_result(files[index - 1])
    session.set_working_data(df, f"结果文件：{name}")
    session.record("加载结果文件", f"加载 {files[index - 1]} 为当前数据", name)
    print(f"已加载并设为当前数据，共 {len(df)} 行、{df.shape[1]} 列。")


def _save_history(session):
    path = session.save_history()
    print(f"操作历史已保存：{path}")


def _load_history(session):
    path = session.load_history()
    print(f"已从 {path} 加载 {len(session.history)} 条历史记录。")


# ---------------------------------------------------------------- 主循环

MENU_HANDLERS = {
    "1": menu_import,
    "2": menu_format,
    "3": menu_clean,
    "4": menu_analysis,
    "5": menu_export,
    "6": menu_history,
}


def run():
    """程序主入口：循环显示主菜单并分发到各功能模块。"""
    session = Session()
    print("欢迎使用命令行数据预处理与分析工具。")
    target = None
    try:
        while True:
            try:
                if target is None:
                    _print_main_menu()
                    choice = ask("请选择功能：")
                    if choice == "0":
                        break
                    if choice not in MENU_HANDLERS:
                        print("输入无效：请输入主菜单中的编号。")
                        continue
                    target = choice
                _invoke(MENU_HANDLERS[target], session)
                target = None
            except Jump as jump:
                target = str(jump.target) if jump.target else None
    except ExitApp:
        pass
    except (EOFError, KeyboardInterrupt):
        print()
    print("感谢使用，再见！")
