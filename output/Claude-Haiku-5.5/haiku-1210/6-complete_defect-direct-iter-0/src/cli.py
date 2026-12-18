"""命令行交互界面模块：菜单导航、参数校验与各功能操作。"""

import json
import os
import re

import pandas as pd

from . import analysis, cleaning, data_io, data_processor, splitter, transform
from .state import AppState

EXCEL_EXTENSIONS = (".xlsx", ".xls")
MAPPING_EXTENSIONS = data_processor.MAPPING_FILE_EXTENSIONS
JSON_EXTENSIONS = (".json",)
SWITCH_PATTERN = re.compile(r"([1-6])\.(\d+)")

DELIMITER_CHOICES = [
    (",", "逗号 ,"),
    (";", "分号 ;"),
    ("|", "竖线 |"),
    (" ", "空格"),
    ("\n", "换行"),
    ("custom", "自定义分隔符"),
]
FILL_CHOICES = [
    ("mean", "均值填充(仅数值字段)"),
    ("median", "中位数填充(仅数值字段)"),
    ("mode", "众数填充"),
    ("zero", "填充为 0(仅数值字段)"),
    ("ffill", "前向填充"),
    ("bfill", "后向填充"),
]
NUMERIC_FORMAT_CHOICES = [
    ("decimal", "普通小数(保留指定位数)"),
    ("percent", "百分比(如 12.35%)"),
    ("scientific", "科学计数法(如 1.23e+04)"),
]
OUTLIER_METHOD_CHOICES = [
    ("median", "替换为非异常值的中位数"),
    ("clip", "截断至 IQR 上下界"),
    ("null", "替换为空值"),
]
DISTRIBUTION_CHOICES = [("width", "等宽分箱"), ("frequency", "等频分箱")]
CORRELATION_CHOICES = [("pearson", "Pearson 相关系数"), ("spearman", "Spearman 秩相关系数")]
ROW_RULE_CHOICES = [("any", "任一指定字段缺失即删除"), ("all", "所有指定字段均缺失才删除")]
MARK_CHOICES = [("none", "无标记"), ("single", "单引号 '"), ("double", '双引号 "')]


class BackToMain(BaseException):
    """用户输入 m，返回主菜单。"""


class QuitApp(BaseException):
    """用户输入 q，退出程序。"""


class SwitchTo(BaseException):
    """用户输入 组号.功能号，直接切换到其他功能。"""

    def __init__(self, group, item):
        super().__init__(group, item)
        self.group = group
        self.item = item


# ---------------------------------------------------------------- 输入工具

def _read(prompt):
    text = input(prompt).strip()
    lowered = text.lower()
    if lowered == "m":
        raise BackToMain()
    if lowered == "q":
        raise QuitApp()
    return text


def ask_int(prompt, min_value, max_value, default=None):
    while True:
        text = _read(prompt)
        if text == "" and default is not None:
            return default
        try:
            value = int(text)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value <= value <= max_value:
            return value
        print(f"输入超出范围：请输入 {min_value} 至 {max_value} 之间的整数。")


def ask_text(prompt, default=None, required=False):
    while True:
        text = _read(prompt)
        if text:
            return text
        if default is not None:
            return default
        if not required:
            return ""
        print("输入不能为空，请重新输入。")


def ask_yes_no(prompt, default=False):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        text = _read(f"{prompt} {hint}: ").lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_option(title, options):
    """options 为 (值, 说明) 列表，返回用户选中的值。"""
    print(title)
    for index, (_, label) in enumerate(options, 1):
        print(f"  {index}. {label}")
    index = ask_int("请输入选项编号：", 1, len(options))
    return options[index - 1][0]


def ask_existing_file(prompt, extensions):
    while True:
        path = _read(prompt).strip('"').strip("'")
        if not path:
            print("路径不能为空，请重新输入。")
            continue
        if not os.path.isfile(path):
            print(f"文件不存在：{path}")
            continue
        if os.path.splitext(path)[1].lower() not in extensions:
            print("文件格式不支持，允许的格式：" + "、".join(extensions))
            continue
        return path


def _resolve_tokens(text, candidates):
    """解析逗号分隔的编号或名称，返回 (选中列表, 错误信息)。"""
    tokens = [t.strip() for t in re.split(r"[,，]", text) if t.strip()]
    if not tokens:
        return None, "请至少输入一个选项。"
    labels = [str(c) for c in candidates]
    selected = []
    for token in tokens:
        if token in labels:
            name = candidates[labels.index(token)]
        elif token.isdigit() and 1 <= int(token) <= len(candidates):
            name = candidates[int(token) - 1]
        else:
            return None, f"无效选项：{token}"
        if name not in selected:
            selected.append(name)
    return selected, None


def ask_columns(df, prompt, numeric_only=False, single=False, allow_all=False,
                min_count=1, exclude=None):
    """交互选择字段，返回字段名列表；无可选字段时返回 None。"""
    exclude = set(exclude or [])
    candidates = [c for c in df.columns
                  if c not in exclude and (not numeric_only or data_io.as_numeric(df[c]) is not None)]
    if not candidates:
        print("当前没有可选字段。")
        return None
    print("可选字段：")
    for index, column in enumerate(candidates, 1):
        print(f"  {index}. {column}")
    hint = "（可输入编号或字段名，多个用逗号分隔"
    hint += "，输入 all 表示全部）" if allow_all else "）"
    while True:
        text = _read(prompt + hint + "：")
        if allow_all and text.lower() == "all":
            selected = list(candidates)
        else:
            selected, error = _resolve_tokens(text, candidates)
            if error:
                print(f"{error} 请重新输入。")
                continue
        if single and len(selected) != 1:
            print("只能选择一个字段，请重新输入。")
            continue
        if len(selected) < min_count:
            print(f"至少需要选择 {min_count} 个字段，请重新输入。")
            continue
        return selected


def ask_column(df, prompt, numeric_only=False, exclude=None):
    columns = ask_columns(df, prompt, numeric_only=numeric_only, single=True, exclude=exclude)
    return columns[0] if columns else None


def ask_delimiter():
    choice = ask_option("请选择分隔符：", DELIMITER_CHOICES)
    if choice == "custom":
        return ask_text("请输入自定义分隔符：", required=True)
    return choice


def _label_of(choices, value):
    for key, label in choices:
        if key == value:
            return label
    return str(value)


def _has_format_rules(config):
    return any(config.get(key) for key in ("mapping", "numeric", "date", "string"))


def describe_format_config(config):
    lines = []
    if config.get("mapping"):
        rule = config["mapping"]
        lines.append(f"枚举值替换：字段 {rule['column']}，映射 {len(rule['table'])} 条")
    if config.get("numeric"):
        rule = config["numeric"]
        lines.append(f"数值格式化：{'、'.join(rule['columns'])}，小数位 {rule['decimals']}，"
                     f"方式 {_label_of(NUMERIC_FORMAT_CHOICES, rule['mode'])}")
    if config.get("date"):
        rule = config["date"]
        lines.append(f"日期标准化：{'、'.join(rule['columns'])}，格式 {rule['format']}")
    if config.get("string"):
        rule = config["string"]
        lines.append(f"字符串处理：{'、'.join(rule['columns'])}，方式 "
                     f"{_label_of(data_processor.STRING_MODE_CHOICES, rule['mode'])}")
    return lines or ["（未配置任何格式规则）"]


def print_df(df, limit=50):
    if df is None or df.empty:
        print("（结果为空）")
        return
    print(df.head(limit).to_string(index=False))
    if len(df) > limit:
        print(f"... 共 {len(df)} 行，仅显示前 {limit} 行")


def _fmt(value):
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def _print_obj(obj, indent=0):
    pad = "  " * indent
    if isinstance(obj, dict):
        for key, value in obj.items():
            if isinstance(value, dict):
                print(f"{pad}{key}:")
                _print_obj(value, indent + 1)
            else:
                print(f"{pad}{key}: {_fmt(value)}")
    else:
        print(f"{pad}{_fmt(obj)}")


def _require_df(state):
    df = state.current_df
    if df is None:
        print("请先在【1. 数据导入】中导入数据。")
    return df


def _commit(state, new_df, operation, summary):
    """将结果设为当前工作数据并记录历史。"""
    state.set_working(new_df)
    state.add_history(operation, summary, new_df)
    print(f"操作完成，当前数据共 {len(new_df)} 行、{len(new_df.columns)} 列。")


def _apply_transform_result(state, result, operation, summary):
    print(f"\n转换结果（共 {len(result)} 行）：")
    print_df(result)
    if ask_yes_no("是否将结果设为当前工作数据？", True):
        state.set_working(result)
    state.add_history(operation, summary, result)


# ---------------------------------------------------------------- 1. 数据导入

def action_import(state):
    path = ask_existing_file("请输入 Excel 文件路径(.xlsx/.xls)：", EXCEL_EXTENSIONS)
    try:
        sheets = data_io.list_sheets(path)
    except data_io.DataImportError as exc:
        print(f"错误：{exc}")
        return
    if not sheets:
        print("该文件不包含任何工作表。")
        return
    print(f"检测到 {len(sheets)} 个工作表：")
    for index, name in enumerate(sheets, 1):
        print(f"  {index}. {name}")
    mode = ask_option("请选择导入方式：", [("single", "导入单个工作表"),
                                           ("multi", "批量导入多个工作表")])
    if mode == "single":
        index = ask_int(f"请输入工作表编号(1-{len(sheets)})：", 1, len(sheets))
        names = [sheets[index - 1]]
    else:
        names = _ask_sheet_selection(sheets)
    try:
        loaded = data_io.load_sheets(path, names)
    except data_io.DataImportError as exc:
        print(f"错误：{exc}")
        return
    state.load_workbook(path, loaded)
    if len(names) > 1:
        state.current_sheet = ask_option("请选择当前工作表：", [(n, n) for n in names])
    df = state.current_df
    print(f"成功导入 {len(names)} 个工作表，当前工作表：{state.current_sheet}")
    print(data_io.build_metadata(df).to_string(index=False))
    state.add_history("数据导入", f"文件 {os.path.basename(path)}，工作表：{', '.join(map(str, names))}")


def _ask_sheet_selection(sheets):
    while True:
        text = _read("请输入要导入的工作表编号或名称(逗号分隔，输入 all 表示全部)：")
        if text.lower() == "all":
            return list(sheets)
        selected, error = _resolve_tokens(text, sheets)
        if error:
            print(f"{error} 请重新输入。")
            continue
        return selected


def action_metadata(state):
    df = _require_df(state)
    if df is None:
        return
    print(f"数据规模：{len(df)} 行 × {len(df.columns)} 列")
    print(data_io.build_metadata(df).to_string(index=False))


def action_preview(state):
    df = _require_df(state)
    if df is None:
        return
    n = ask_int(f"请输入预览行数(1-1000，默认 {state.preview_rows})：", 1, 1000,
                default=state.preview_rows)
    state.preview_rows = n
    print_df(data_io.preview(df, n), n)


def action_switch_sheet(state):
    names = list(state.working.keys())
    if len(names) <= 1:
        print("当前仅有一个工作表。")
        return
    state.current_sheet = ask_option("请选择工作表：", [(n, n) for n in names])
    print(f"当前工作表已切换为：{state.current_sheet}")


def action_reset(state):
    if state.current_sheet is None:
        print("尚未导入数据。")
        return
    state.reset_current()
    print(f"已恢复工作表 {state.current_sheet} 的原始数据。")
    state.add_history("恢复原始数据", f"工作表 {state.current_sheet}")


# ---------------------------------------------------------------- 2. 数据格式操作

def action_row_to_column(state):
    df = _require_df(state)
    if df is None:
        return
    keys = ask_columns(df, "请选择聚合关键字段：")
    if not keys:
        return
    values = ask_columns(df, "请选择值字段：", single=True, exclude=keys)
    if not values:
        return
    delimiter = ask_delimiter()
    connector = ask_text("请输入连接符(可留空)：", default="")
    prefix = ask_text("请输入值的前缀(可留空)：", default="")
    suffix = ask_text("请输入值的后缀(可留空)：", default="")
    try:
        result = transform.row_to_column(df, keys, values[0], delimiter, connector, prefix, suffix)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    summary = (f"行转列：关键字段 {', '.join(map(str, keys))}，值字段 {values[0]}，"
               f"分隔符 {delimiter!r}，连接符 {connector!r}")
    _apply_transform_result(state, result, "行转列", summary)


def action_column_to_row(state):
    df = _require_df(state)
    if df is None:
        return
    columns = ask_columns(df, "请选择需要转换为行文本的字段：")
    if not columns:
        return
    delimiter = ask_delimiter()
    with_header = ask_yes_no("每个值前是否加入字段名与连接符？", True)
    connector = ask_text("请输入字段名与值之间的连接符(默认 =)：", default="=") if with_header else None
    prefix = ask_text("请输入值的前缀(可留空)：", default="")
    suffix = ask_text("请输入值的后缀(可留空)：", default="")
    mark = ask_option("请选择文本标记方式：", MARK_CHOICES)
    try:
        result = transform.column_to_row(df, columns, delimiter, connector, prefix, suffix, mark)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    summary = (f"列转行：字段 {', '.join(map(str, columns))}，分隔符 {delimiter!r}，"
               f"标记 {_label_of(MARK_CHOICES, mark)}")
    _apply_transform_result(state, result, "列转行", summary)


def action_map_values(state):
    df = _require_df(state)
    if df is None:
        return
    path = ask_existing_file("请输入映射表文件路径(第一列为原值，第二列为新值)：", MAPPING_EXTENSIONS)
    try:
        table = data_processor.load_mapping_file(path)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    column = ask_column(df, "请选择需要替换的字段：")
    if column is None:
        return
    try:
        result = data_processor.map_values(df, column, table)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    changed = int((result[column].astype(str) != df[column].astype(str)).sum())
    print(f"共替换 {changed} 处取值，映射规则 {len(table)} 条。")
    _commit(state, result, "枚举值替换", f"字段 {column}，替换 {changed} 处")


def action_numeric_format(state):
    df = _require_df(state)
    if df is None:
        return
    columns = ask_columns(df, "请选择需要格式化的数值字段：", numeric_only=True)
    if not columns:
        return
    decimals = ask_int("请输入小数位数(0-10，默认 2)：", 0, 10, default=2)
    mode = ask_option("请选择数值格式：", NUMERIC_FORMAT_CHOICES)
    result = df
    done = []
    for column in columns:
        try:
            result = data_processor.format_numeric(result, column, decimals, mode)
            done.append(column)
        except ValueError as exc:
            print(f"字段 {column} 格式化失败：{exc}")
    if done:
        _commit(state, result, "数值格式化",
                f"字段 {', '.join(map(str, done))}，小数位 {decimals}，"
                f"方式 {_label_of(NUMERIC_FORMAT_CHOICES, mode)}")


def action_date_format(state):
    df = _require_df(state)
    if df is None:
        return
    columns = ask_columns(df, "请选择日期字段：")
    if not columns:
        return
    date_format = ask_option("请选择目标日期格式：", data_processor.DATE_FORMAT_CHOICES)
    result = df
    done = []
    for column in columns:
        try:
            result = data_processor.standardize_dates(result, column, date_format)
            done.append(column)
        except ValueError as exc:
            print(f"字段 {column} 标准化失败：{exc}")
    if done:
        _commit(state, result, "日期标准化", f"字段 {', '.join(map(str, done))}，格式 {date_format}")


def action_string_process(state):
    df = _require_df(state)
    if df is None:
        return
    columns = ask_columns(df, "请选择字符串字段：")
    if not columns:
        return
    mode = ask_option("请选择字符串处理方式：", data_processor.STRING_MODE_CHOICES)
    result = df
    for column in columns:
        result = data_processor.process_strings(result, column, mode)
    _commit(state, result, "字符串处理",
            f"字段 {', '.join(map(str, columns))}，方式 {_label_of(data_processor.STRING_MODE_CHOICES, mode)}")


def action_config_export_rules(state):
    df = _require_df(state)
    if df is None:
        return
    print("请配置导出时需应用的格式规则（回答否则跳过该规则；本次配置将覆盖之前的规则）。")
    config = data_processor.new_format_config()
    if ask_yes_no("是否配置枚举值替换规则？", False):
        path = ask_existing_file("请输入映射表文件路径：", MAPPING_EXTENSIONS)
        try:
            table = data_processor.load_mapping_file(path)
            column = ask_column(df, "请选择需要替换的字段：")
            if column:
                config["mapping"] = {"column": column, "table": table}
        except ValueError as exc:
            print(f"错误：{exc}")
    if ask_yes_no("是否配置数值格式化规则？", False):
        columns = ask_columns(df, "请选择数值字段：", numeric_only=True)
        if columns:
            decimals = ask_int("请输入小数位数(0-10，默认 2)：", 0, 10, default=2)
            mode = ask_option("请选择数值格式：", NUMERIC_FORMAT_CHOICES)
            config["numeric"] = {"columns": columns, "decimals": decimals, "mode": mode}
    if ask_yes_no("是否配置日期标准化规则？", False):
        columns = ask_columns(df, "请选择日期字段：")
        if columns:
            date_format = ask_option("请选择目标日期格式：", data_processor.DATE_FORMAT_CHOICES)
            config["date"] = {"columns": columns, "format": date_format}
    if ask_yes_no("是否配置字符串处理规则？", False):
        columns = ask_columns(df, "请选择字符串字段：")
        if columns:
            mode = ask_option("请选择字符串处理方式：", data_processor.STRING_MODE_CHOICES)
            config["string"] = {"columns": columns, "mode": mode}
    state.format_config = config
    lines = describe_format_config(config)
    print("当前导出格式规则：")
    for line in lines:
        print(f"  - {line}")
    state.add_history("配置导出格式规则", "；".join(lines))


# ---------------------------------------------------------------- 3. 数据内容清洗

def action_missing_stats(state):
    df = _require_df(state)
    if df is None:
        return
    field_df, record_df = cleaning.missing_summary(df)
    print("字段维度缺失统计：")
    print(field_df.to_string(index=False))
    print("\n记录维度缺失统计：")
    print(record_df.to_string(index=False))
    state.add_history("缺失值统计", f"记录数 {len(df)}，字段数 {len(df.columns)}", field_df)


def action_delete_missing(state):
    df = _require_df(state)
    if df is None:
        return
    mode = ask_option("请选择删除方式：", [("rows", "删除含缺失值的记录"),
                                           ("columns", "删除缺失率超过阈值的字段")])
    if mode == "rows":
        columns = ask_columns(df, "请选择参与判断的字段：", allow_all=True)
        if not columns:
            return
        how = ask_option("请选择判断规则：", ROW_RULE_CHOICES)
        try:
            result = cleaning.delete_missing_rows(df, columns, how)
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        removed = len(df) - len(result)
        print(f"已删除 {removed} 条记录。")
        _commit(state, result, "删除缺失值", f"删除记录 {removed} 条")
    else:
        threshold = ask_int("请输入缺失率阈值(0-100，单位 %，默认 50)：", 0, 100, default=50)
        try:
            result, dropped = cleaning.drop_high_missing_columns(df, threshold / 100)
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        print(f"已删除字段：{'、'.join(map(str, dropped)) if dropped else '无'}")
        _commit(state, result, "删除缺失字段", f"阈值 {threshold}%，删除字段 {len(dropped)} 个")


def action_fill_missing(state):
    df = _require_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要填充的字段：")
    if column is None:
        return
    method = ask_option("请选择填充方式：", FILL_CHOICES)
    try:
        result = data_processor.handle_missing_values_fill(df, column, method)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    filled = int(df[column].isna().sum() - result[column].isna().sum())
    print(f"已填充 {filled} 个缺失值。")
    _commit(state, result, "缺失值填充", f"字段 {column}，方式 {_label_of(FILL_CHOICES, method)}，填充 {filled} 个")


def action_iqr_detect(state):
    df = _require_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    if column is None:
        return
    try:
        series = analysis.numeric_column(df, column)
        q1, q3, lower, upper = analysis.iqr_bounds(series)
        outliers = analysis.detect_outliers_iqr(df, column)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    print(f"Q1={q1:.4f}  Q3={q3:.4f}  IQR={q3 - q1:.4f}  下界={lower:.4f}  上界={upper:.4f}")
    print(f"检测到异常值 {len(outliers)} 条：")
    print_df(outliers)
    state.add_history("IQR异常值检测", f"字段 {column}，异常值 {len(outliers)} 条", outliers)


def action_mark_outliers(state):
    df = _require_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    if column is None:
        return
    try:
        result = cleaning.mark_outliers(df, column)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    flag = f"{column}_异常标记"
    print(f"已新增标记列 {flag}，异常值 {int(result[flag].sum())} 条。")
    _commit(state, result, "异常值标记", f"字段 {column}，标记列 {flag}")


def action_replace_outliers(state):
    df = _require_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    if column is None:
        return
    method = ask_option("请选择异常值处理方式：", OUTLIER_METHOD_CHOICES)
    try:
        result, count = cleaning.replace_outliers(df, column, method)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    print(f"已处理异常值 {count} 条。")
    _commit(state, result, "异常值处理", f"字段 {column}，方式 {_label_of(OUTLIER_METHOD_CHOICES, method)}，处理 {count} 条")


def action_zscore(state):
    df = _require_df(state)
    if df is None:
        return
    columns = ask_columns(df, "请选择需要标准化的数值字段：", numeric_only=True)
    if not columns:
        return
    result = df
    created = []
    for column in columns:
        try:
            result = cleaning.zscore_normalize(result, column)
            created.append(f"{column}_zscore")
        except ValueError as exc:
            print(f"字段 {column} 标准化失败：{exc}")
    if created:
        print("已新增标准化列：" + "、".join(created))
        _commit(state, result, "Z-score标准化", f"新增列 {', '.join(created)}")


# ---------------------------------------------------------------- 4. 统计分析

def action_descriptive(state):
    df = _require_df(state)
    if df is None:
        return
    columns = ask_columns(df, "请选择需要统计的字段：", allow_all=True)
    if not columns:
        return
    all_stats = {}
    for column in columns:
        try:
            stats = analysis.get_descriptive_stats(df, column)
        except ValueError as exc:
            print(f"字段 {column} 统计失败：{exc}")
            continue
        all_stats[str(column)] = stats
        kind = "数值型" if "mean" in stats else "分类型"
        print(f"\n【{column}】({kind})")
        _print_obj(stats, 1)
    if all_stats:
        state.add_history("描述性统计", f"统计字段：{', '.join(all_stats)}", all_stats)


def action_distribution(state):
    df = _require_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    if column is None:
        return
    bins = ask_int("请输入分箱数(2-100，默认 10)：", 2, 100, default=10)
    method = ask_option("请选择分箱方式：", DISTRIBUTION_CHOICES)
    try:
        table = analysis.frequency_distribution(df, column, bins, method)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    print_df(table, 100)
    state.add_history("频数分布", f"字段 {column}，{bins} 个分箱，方式 {method}", table)


def action_correlation(state):
    df = _require_df(state)
    if df is None:
        return
    columns = ask_columns(df, "请选择数值字段(至少两个)：", numeric_only=True,
                          allow_all=True, min_count=2)
    if not columns:
        return
    method = ask_option("请选择相关系数方法：", CORRELATION_CHOICES)
    try:
        corr = analysis.correlation_matrix(df, columns, method)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    print(corr.round(4).to_string())
    state.add_history("相关系数分析", f"方法 {method}，字段 {', '.join(map(str, columns))}", corr)


# ---------------------------------------------------------------- 5. 数据拆分与导出

def action_split_export(state):
    df = _require_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择拆分依据的分类字段：")
    if column is None:
        return
    output_dir = ask_text("请输入输出目录(默认 output_split)：", default="output_split")
    apply_rules = ask_yes_no("导出时是否应用已配置的格式规则？", False)
    config = state.format_config if (apply_rules and _has_format_rules(state.format_config)) else None
    if apply_rules and config is None:
        print("提示：尚未配置格式规则，将按原始数值导出。")
    try:
        paths = splitter.export_split_files(df, column, output_dir, config)
    except (ValueError, OSError) as exc:
        print(f"错误：{exc}")
        return
    print(f"已导出 {len(paths)} 个文件到：{os.path.abspath(output_dir)}")
    for path in paths:
        print(f"  - {os.path.basename(path)}")
    state.add_history("数据拆分导出", f"字段 {column}，生成 {len(paths)} 个文件，目录 {output_dir}")


def action_export_current(state):
    df = _require_df(state)
    if df is None:
        return
    path = ask_text("请输入导出文件路径(默认 output.xlsx)：", default="output.xlsx")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    sheet = ask_text("请输入工作表名称(默认使用当前工作表名)：",
                     default=str(state.current_sheet or "Sheet1"))
    apply_rules = ask_yes_no("导出时是否应用已配置的格式规则？", False)
    config = state.format_config if (apply_rules and _has_format_rules(state.format_config)) else None
    try:
        splitter.export_dataframe(df, path, sheet, config)
    except (ValueError, OSError) as exc:
        print(f"错误：{exc}")
        return
    print(f"已导出到：{os.path.abspath(path)}")
    state.add_history("导出当前数据", f"文件 {path}，工作表 {sheet}")


# ---------------------------------------------------------------- 6. 操作历史

def action_history_list(state):
    if not state.history:
        print("暂无操作历史。")
        return
    print(f"{'编号':<6}{'时间':<22}{'操作':<18}摘要")
    for index, record in enumerate(state.history, 1):
        print(f"{index:<6}{record['time']:<22}{record['operation']:<18}{record['summary']}")


def _ask_history_index(state):
    if not state.history:
        print("暂无操作历史。")
        return None
    return ask_int(f"请输入记录编号(1-{len(state.history)})：", 1, len(state.history)) - 1


def action_history_detail(state):
    index = _ask_history_index(state)
    if index is None:
        return
    record = state.history[index]
    print(f"时间：{record['time']}")
    print(f"操作：{record['operation']}")
    print(f"摘要：{record['summary']}")
    result = record["result"]
    if isinstance(result, pd.DataFrame):
        print("结果（表格）：")
        print_df(result, 100)
    elif isinstance(result, dict):
        print("结果：")
        _print_obj(result, 1)
    elif result is not None:
        print(f"结果：{result}")


def action_history_save(state):
    if not state.history:
        print("暂无操作历史可保存。")
        return
    path = ask_text("请输入保存路径(默认 history.json)：", default="history.json")
    if not path.lower().endswith(".json"):
        path += ".json"
    try:
        state.save_history(path)
    except OSError as exc:
        print(f"保存失败：{exc}")
        return
    print(f"历史记录已保存到：{os.path.abspath(path)}")


def action_history_load(state):
    path = ask_existing_file("请输入历史文件路径(.json)：", JSON_EXTENSIONS)
    append = ask_yes_no("是否追加到当前历史？(否则替换当前历史)", True)
    try:
        count = state.load_history(path, append)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"加载失败：{exc}")
        return
    print(f"已加载 {count} 条历史记录。")


def action_history_export(state):
    index = _ask_history_index(state)
    if index is None:
        return
    result = state.history[index]["result"]
    if not isinstance(result, pd.DataFrame):
        print("该记录不包含表格结果，无法导出为 Excel。")
        return
    path = ask_text("请输入导出文件路径(默认 history_result.xlsx)：", default=f"history_result_{index + 1}.xlsx")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    try:
        splitter.export_dataframe(result, path, "结果")
    except (ValueError, OSError) as exc:
        print(f"导出失败：{exc}")
        return
    print(f"结果已导出到：{os.path.abspath(path)}")


# ---------------------------------------------------------------- 菜单系统

MENUS = {
    "1": ("数据导入", [
        ("导入 Excel 文件(单表/批量)", action_import),
        ("查看数据元数据", action_metadata),
        ("数据预览", action_preview),
        ("切换工作表", action_switch_sheet),
        ("恢复原始数据", action_reset),
    ]),
    "2": ("数据格式操作", [
        ("行列转换：行转列", action_row_to_column),
        ("行列转换：列转行(逐行模式)", action_column_to_row),
        ("枚举值替换", action_map_values),
        ("数值格式化", action_numeric_format),
        ("日期标准化", action_date_format),
        ("字符串处理", action_string_process),
        ("配置导出格式规则", action_config_export_rules),
    ]),
    "3": ("数据内容清洗", [
        ("缺失值统计", action_missing_stats),
        ("删除缺失值", action_delete_missing),
        ("缺失值填充", action_fill_missing),
        ("IQR 异常值检测", action_iqr_detect),
        ("异常值标记", action_mark_outliers),
        ("异常值处理", action_replace_outliers),
        ("Z-score 标准化", action_zscore),
    ]),
    "4": ("统计分析", [
        ("描述性统计", action_descriptive),
        ("数据分布分析(频数分布)", action_distribution),
        ("相关系数分析", action_correlation),
    ]),
    "5": ("数据拆分与导出", [
        ("按分类字段拆分并导出多个 Excel", action_split_export),
        ("导出当前数据为 Excel", action_export_current),
    ]),
    "6": ("操作历史", [
        ("查看历史记录列表", action_history_list),
        ("查看历史记录详情", action_history_detail),
        ("保存历史记录(JSON)", action_history_save),
        ("加载历史记录(JSON)", action_history_load),
        ("导出历史结果为 Excel", action_history_export),
    ]),
}


def _run_item(state, items, index):
    if index < 1 or index > len(items):
        print("功能编号超出范围，请重新选择。")
        return
    label, handler = items[index - 1]
    print(f"\n--- {label} ---")
    try:
        handler(state)
    except EOFError:
        raise
    except Exception as exc:  # 捕获未预期错误，给出中文提示而不崩溃
        print(f"操作失败：{exc}")


def run_group(state, key, first_item=None):
    """运行某个功能组的子菜单。返回时表示回到主菜单。"""
    title, items = MENUS[key]
    if first_item is not None:
        _run_item(state, items, first_item)
    while True:
        print(f"\n【{key}. {title}】")
        for index, (label, _) in enumerate(items, 1):
            print(f"  {index}. {label}")
        print("  0. 返回主菜单")
        text = _read("请选择功能编号(可输入 组号.功能号 直接切换，例如 3.2)：")
        if text == "0":
            return
        match = SWITCH_PATTERN.fullmatch(text)
        if match:
            raise SwitchTo(match.group(1), int(match.group(2)))
        if text.isdigit():
            _run_item(state, items, int(text))
            continue
        print("输入无效：请输入菜单中的功能编号。")


def _print_main_menu():
    print("\n==================== 主菜单 ====================")
    for key, (title, _) in MENUS.items():
        print(f"  {key}. {title}")
    print("  0. 退出程序")
    print("================================================")


def main_loop(state):
    target, first = None, None
    while True:
        try:
            if target is None:
                _print_main_menu()
                text = _read("请选择功能编号(可输入 组号.功能号 直接切换，例如 2.3)：")
                if text == "0":
                    return
                if text in MENUS:
                    target, first = text, None
                else:
                    match = SWITCH_PATTERN.fullmatch(text)
                    if not match:
                        print("输入无效：请输入主菜单中的功能编号。")
                        continue
                    target, first = match.group(1), int(match.group(2))
            run_group(state, target, first)
            target, first = None, None
        except SwitchTo as switch:
            target, first = switch.group, switch.item
        except BackToMain:
            target, first = None, None
        except QuitApp:
            return


def run():
    state = AppState()
    print("=" * 50)
    print("        数据预处理与分析命令行工具")
    print("  随时输入 m 返回主菜单，输入 q 退出程序。")
    print("=" * 50)
    try:
        main_loop(state)
    except (KeyboardInterrupt, EOFError):
        print("\n检测到中断，程序即将退出。")
    print("再见！")
