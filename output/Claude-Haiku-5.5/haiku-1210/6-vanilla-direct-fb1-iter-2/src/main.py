"""命令行入口：交互式数据预处理与分析工具（中文界面）。

运行方式：python src/main.py
"""

import os
from functools import partial

import pandas as pd

import analysis
import data_processor as dp
import exporter
import io_handler
from history import HistoryManager


class BackToMain(Exception):
    """用户输入 /m，返回主菜单。"""


class QuitApp(Exception):
    """用户输入 /q，退出程序。"""


class AppState:
    """保存程序运行期间的状态。"""

    def __init__(self):
        self.file_path = None
        self.sheets = {}
        self.active_sheet = None
        self.df = None
        self.preview_rows = 10
        self.format_rules = []
        self.history = HistoryManager()

    def set_active_df(self, df):
        self.df = df
        if self.active_sheet is not None:
            self.sheets[self.active_sheet] = df


APP = None

DELIMITER_OPTIONS = {
    "1": ("auto", "自动识别（逗号/分号/空格/制表符）"),
    "2": (",", "逗号 ,"),
    "3": (";", "分号 ;"),
    "4": (" ", "空格"),
    "5": ("\t", "制表符"),
}
QUOTE_OPTIONS = {
    "1": ("none", "不加文本标记"),
    "2": ("single", "单引号 'text'"),
    "3": ("double", '双引号 "text"'),
}
COLUMN_TO_ROW_MODE_OPTIONS = {
    "1": ("explode", "逐行拆分（每个值生成一行）"),
    "2": ("join", "行内合并（单元格内用连接符合并）"),
}
ROW_TO_COLUMN_AGG_OPTIONS = {
    "1": ("first", "保留首个值"),
    "2": ("sum", "求和"),
    "3": ("mean", "平均值"),
    "4": ("count", "计数"),
    "5": ("join", "连接合并"),
}
NUMERIC_MODE_OPTIONS = {
    "1": ("decimal", "保留小数位（普通小数）"),
    "2": ("percent", "百分比（×100 并加 %）"),
    "3": ("scientific", "科学计数法"),
}
DATE_FORMAT_OPTIONS = {
    "1": ("ISO", "ISO 8601（YYYY-MM-DD）"),
    "2": ("custom", "自定义格式"),
}
STRING_MODE_OPTIONS = {
    "1": ("upper", "转大写"),
    "2": ("lower", "转小写"),
    "3": ("title", "首字母大写"),
    "4": ("remove_spaces", "去除空格"),
    "5": ("filter_special", "过滤特殊字符"),
}
MISSING_METHOD_OPTIONS = {
    "1": ("drop", "删除缺失记录"),
    "2": ("mean", "均值填充（仅数值型）"),
    "3": ("median", "中位数填充（仅数值型）"),
    "4": ("mode", "众数填充"),
    "5": ("custom", "自定义值填充"),
}
OUTLIER_METHOD_OPTIONS = {
    "1": ("mark", "仅标记异常值（新增标记列）"),
    "2": ("clip", "边界截断（替换为 IQR 边界）"),
    "3": ("median", "替换为中位数"),
}
BIN_METHOD_OPTIONS = {
    "1": ("width", "等宽分箱"),
    "2": ("freq", "等频分箱"),
}
CORR_METHOD_OPTIONS = {
    "1": ("pearson", "Pearson"),
    "2": ("spearman", "Spearman"),
}
CSV_DELIMITER_OPTIONS = {
    "1": (",", "逗号"),
    "2": (";", "分号"),
    "3": ("\t", "制表符"),
}
ENCODING_OPTIONS = {
    "1": ("utf-8-sig", "UTF-8（带 BOM，便于 Excel 识别）"),
    "2": ("utf-8", "UTF-8"),
    "3": ("gbk", "GBK"),
}


# ---------------------------------------------------------------------------
# 输入与校验工具
# ---------------------------------------------------------------------------

def ask(prompt, keep_space=False):
    """读取用户输入，处理全局命令 /m /q /h。"""
    while True:
        raw = input(prompt)
        command = raw.strip().lower()
        if command == "/m":
            raise BackToMain()
        if command == "/q":
            raise QuitApp()
        if command == "/h":
            show_history_summary(APP.history)
            continue
        return raw if keep_space else raw.strip()


def ask_int(prompt, min_value=None, max_value=None, default=None):
    while True:
        text = ask(prompt)
        if text == "" and default is not None:
            return default
        try:
            value = int(text)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：请输入不小于 {min_value} 的整数。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：请输入不大于 {max_value} 的整数。")
            continue
        return value


def ask_float(prompt, default=None):
    while True:
        text = ask(prompt)
        if text == "" and default is not None:
            return default
        try:
            value = float(text)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if value <= 0:
            print("输入无效：数值必须大于 0。")
            continue
        return value


def ask_yes_no(prompt):
    while True:
        text = ask(f"{prompt}（y/n）：").lower()
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_choice(title, options):
    """从编号选项中选择，返回选项的值。"""
    print(f"{title}：")
    for key, (_, label) in options.items():
        print(f"  {key}. {label}")
    while True:
        text = ask("请输入编号：")
        if text in options:
            return options[text][0]
        print("输入无效：请输入列出的编号。")


def resolve_option(text, options):
    """将输入解析为编号或名称对应的选项，无效返回 None。"""
    if text.isdigit() and 1 <= int(text) <= len(options):
        return options[int(text) - 1]
    if text in options:
        return text
    return None


def _candidate_columns(df, numeric=False):
    return [c for c in df.columns
            if not numeric or pd.api.types.is_numeric_dtype(df[c])]


def ask_column(df, prompt="请选择字段：", numeric=False, exclude=()):
    """选择单个字段，返回字段名；无可选字段时返回 None。"""
    candidates = [c for c in _candidate_columns(df, numeric) if c not in exclude]
    if not candidates:
        print("提示：当前数据中没有符合条件的字段。")
        return None
    print("可选字段：")
    for index, column in enumerate(candidates, 1):
        print(f"  {index}. {column}  [{io_handler.infer_column_type(df[column])}]")
    lookup = {str(c): c for c in candidates}
    while True:
        text = ask(prompt)
        if text.isdigit() and 1 <= int(text) <= len(candidates):
            return candidates[int(text) - 1]
        if text in lookup:
            return lookup[text]
        print("输入无效：请输入字段编号或字段名称。")


def ask_columns(df, prompt, numeric=False, allow_empty=False):
    """选择多个字段（逗号分隔），返回字段名列表。"""
    candidates = _candidate_columns(df, numeric)
    if not candidates:
        print("提示：当前数据中没有符合条件的字段。")
        return []
    print("可选字段：")
    for index, column in enumerate(candidates, 1):
        print(f"  {index}. {column}  [{io_handler.infer_column_type(df[column])}]")
    lookup = {str(c): c for c in candidates}
    while True:
        text = ask(prompt)
        if text == "" and allow_empty:
            return []
        tokens = [t.strip() for t in text.split(",") if t.strip()]
        selected = []
        valid = True
        for token in tokens:
            if token.isdigit() and 1 <= int(token) <= len(candidates):
                column = candidates[int(token) - 1]
            elif token in lookup:
                column = lookup[token]
            else:
                valid = False
                break
            if column not in selected:
                selected.append(column)
        if valid and selected:
            return selected
        print("输入无效：请输入有效的字段编号或名称，多个字段用逗号分隔。")


def require_data(state):
    if state.df is None:
        print("提示：请先在「数据导入与元数据解析」中导入 Excel 数据。")
        return False
    return True


def print_preview(state, df):
    rows = min(state.preview_rows, len(df))
    print(f"数据预览（前 {rows} 行）：")
    print(df.head(state.preview_rows).to_string())


def commit_result(state, operation, summary, new_df):
    state.set_active_df(new_df)
    state.history.add(operation, summary, new_df)
    print(f"操作完成：{summary}")
    print(f"当前数据共 {len(new_df)} 行、{new_df.shape[1]} 列。")
    print_preview(state, new_df)


def count_changed(before, after):
    return int((before.astype(str) != after.astype(str)).sum())


def label_of(options, value):
    for _, (option_value, label) in options.items():
        if option_value == value:
            return label
    return str(value)


def describe_delimiter(delimiter):
    names = {None: "未检测到明显分隔符", ",": "逗号", ";": "分号",
             " ": "空格", "\t": "制表符"}
    return names.get(delimiter, repr(delimiter))


def describe_rule(rule):
    kind = rule["type"]
    column = rule["column"]
    if kind == "numeric":
        return (f"字段 {column}：数值格式化（{label_of(NUMERIC_MODE_OPTIONS, rule['mode'])}，"
                f"小数位 {rule['decimals']}）")
    if kind == "date":
        return f"字段 {column}：日期标准化（格式 {rule['format']}）"
    if kind == "string":
        return f"字段 {column}：字符串处理（{label_of(STRING_MODE_OPTIONS, rule['mode'])}）"
    if kind == "mapping":
        return f"字段 {column}：枚举值替换（{len(rule['mapping'])} 条映射）"
    return f"字段 {column}：{kind}"


def show_history_summary(history):
    records = history.list_records()
    if not records:
        print("暂无操作历史记录。")
        return
    print("操作历史：")
    for index, record in enumerate(records, 1):
        print(f"  {index}. [{record['时间']}] {record['操作']} - {record['摘要']}")


def run_menu(title, options, handlers):
    """通用菜单循环。若 handlers 中没有 "0"，则 "0" 表示返回上一级。"""
    while True:
        print(f"\n===== {title} =====")
        for key, label in options:
            print(f"  {key}. {label}")
        if "0" not in handlers:
            print("  0. 返回上一级菜单")
        print("（提示：输入 /m 返回主菜单，/q 退出程序，/h 查看历史摘要）")
        choice = ask("请输入功能编号：")
        if choice == "0" and "0" not in handlers:
            return
        handler = handlers.get(choice)
        if handler is None:
            print("输入无效：请输入菜单中列出的编号。")
            continue
        try:
            handler()
        except (BackToMain, QuitApp, KeyboardInterrupt, EOFError):
            raise
        except Exception as exc:
            print(f"操作出错：{exc}")


def ask_output_path(prompt, default_name, extension):
    path = ask(prompt).strip('"') or default_name
    if not path.lower().endswith(extension):
        path += extension
    directory = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(directory):
        print(f"输出目录不存在：{directory}")
        return None
    if os.path.exists(path) and not ask_yes_no("目标文件已存在，是否覆盖"):
        return None
    return path


def ask_apply_rules(state):
    if not state.format_rules:
        return None
    print(f"当前已配置 {len(state.format_rules)} 条格式规则。")
    if ask_yes_no("是否在导出时应用这些格式规则"):
        return exporter.make_formatter(state.format_rules)
    return None


# ---------------------------------------------------------------------------
# 格式规则收集
# ---------------------------------------------------------------------------

def collect_numeric_rule(df):
    column = ask_column(df, "请选择数值型字段：", numeric=True)
    if column is None:
        return None
    mode = ask_choice("请选择数值格式类型", NUMERIC_MODE_OPTIONS)
    decimals = ask_int("请输入小数位数（0-10，默认 2）：", 0, 10, default=2)
    return {"type": "numeric", "column": column, "mode": mode, "decimals": decimals}


def collect_date_rule(df):
    column = ask_column(df, "请选择日期字段：")
    if column is None:
        return None
    choice = ask_choice("请选择日期输出格式", DATE_FORMAT_OPTIONS)
    if choice == "ISO":
        date_format = "ISO"
    else:
        while True:
            date_format = ask("请输入自定义日期格式（如 %Y/%m/%d、%d-%b-%Y）：")
            if "%" in date_format:
                break
            print("输入无效：自定义格式需包含 % 格式符。")
    return {"type": "date", "column": column, "format": date_format}


def collect_string_rule(df):
    column = ask_column(df, "请选择字符串字段：")
    if column is None:
        return None
    mode = ask_choice("请选择字符串处理方式", STRING_MODE_OPTIONS)
    return {"type": "string", "column": column, "mode": mode}


def collect_mapping_rule(df):
    while True:
        path = ask("请输入映射文件路径（.xlsx/.xls/.csv，第一列原值、第二列新值）：").strip('"')
        try:
            mapping = dp.load_mapping_file(path)
            break
        except (OSError, ValueError, KeyError) as exc:
            print(f"映射文件读取失败：{exc}")
            if not ask_yes_no("是否重新输入路径"):
                return None
    if not mapping:
        print("提示：映射表为空。")
        return None
    column = ask_column(df, "请选择需要替换枚举值的字段：")
    if column is None:
        return None
    return {"type": "mapping", "column": column, "mapping": mapping}


def add_rule(state, collector):
    if not require_data(state):
        return
    rule = collector(state.df)
    if rule is None:
        return
    state.format_rules.append(rule)
    print("已添加格式规则：" + describe_rule(rule))


def apply_rule_now(state, rule, operation):
    try:
        new_df = dp.apply_format_rules(state.df, [rule])
    except (ValueError, KeyError, TypeError) as exc:
        print(f"处理失败：{exc}")
        return
    commit_result(state, operation, describe_rule(rule), new_df)


# ---------------------------------------------------------------------------
# 数据导入
# ---------------------------------------------------------------------------

def action_load_file(state):
    path = ask("请输入 Excel 文件路径（.xlsx 或 .xls）：").strip('"')
    try:
        sheets = io_handler.list_sheets(path)
    except (OSError, ValueError, ImportError) as exc:
        print(f"文件读取失败：{exc}")
        return
    if not sheets:
        print("该文件中没有工作表。")
        return
    print(f"共发现 {len(sheets)} 个工作表：")
    for index, name in enumerate(sheets, 1):
        print(f"  {index}. {name}")
    print("提示：输入编号或名称导入单个工作表；输入 all 批量导入全部工作表。")
    while True:
        text = ask("请选择工作表：")
        if text.lower() == "all":
            selected = list(sheets)
            break
        target = resolve_option(text, sheets)
        if target is not None:
            selected = [target]
            break
        print("输入无效：请输入列出的工作表编号或名称，或输入 all。")
    try:
        loaded = io_handler.load_sheets(path, selected)
    except (OSError, ValueError, ImportError) as exc:
        print(f"数据读取失败：{exc}")
        return
    state.file_path = path
    state.sheets = loaded
    state.active_sheet = selected[0]
    state.df = loaded[selected[0]]
    state.history.add("数据导入", f"文件 {os.path.basename(path)}，工作表 {', '.join(selected)}")
    print(f"导入成功：共导入 {len(selected)} 个工作表，当前工作表为「{state.active_sheet}」。")
    print_preview(state, state.df)


def action_show_metadata(state):
    if not require_data(state):
        return
    meta = io_handler.build_metadata(state.df)
    print(f"工作表：{state.active_sheet}  行数：{len(state.df)}  列数：{state.df.shape[1]}")
    print(meta.to_string(index=False))
    state.history.add("元数据解析", f"工作表 {state.active_sheet} 元数据", meta)


def action_preview(state):
    if not require_data(state):
        return
    n = ask_int(f"请输入预览行数（直接回车使用当前值 {state.preview_rows}）：",
                1, None, default=state.preview_rows)
    print(state.df.head(n).to_string())


def action_set_preview_rows(state):
    state.preview_rows = ask_int(f"请输入默认预览行数（1-1000，当前 {state.preview_rows}）：",
                                 1, 1000, default=state.preview_rows)
    print(f"默认预览行数已设置为 {state.preview_rows}。")


def action_switch_sheet(state):
    if not state.sheets:
        print("提示：尚未导入工作表。")
        return
    names = list(state.sheets.keys())
    print("已导入的工作表：")
    for index, name in enumerate(names, 1):
        marker = "  (当前)" if name == state.active_sheet else ""
        print(f"  {index}. {name}{marker}")
    while True:
        target = resolve_option(ask("请输入要切换的工作表编号或名称："), names)
        if target is not None:
            break
        print("输入无效：请输入列出的工作表编号或名称。")
    if target == state.active_sheet:
        print("已是当前工作表。")
        return
    state.sheets[state.active_sheet] = state.df
    state.active_sheet = target
    state.df = state.sheets[target]
    print(f"已切换到工作表「{target}」。")
    print_preview(state, state.df)


# ---------------------------------------------------------------------------
# 数据格式操作
# ---------------------------------------------------------------------------

def action_row_to_column(state):
    if not require_data(state):
        return
    df = state.df
    keys = ask_columns(df, "请选择聚合关键字段（可多选，用逗号分隔）：")
    if not keys:
        return
    pivot = ask_column(df, "请选择作为新列标题来源的字段（列字段）：", exclude=keys)
    if pivot is None:
        return
    value = ask_column(df, "请选择取值字段（值字段）：", exclude=keys + [pivot])
    if value is None:
        return
    agg = ask_choice("请选择聚合方式", ROW_TO_COLUMN_AGG_OPTIONS)
    connector = ", "
    if agg == "join":
        connector = ask("请输入连接符（直接回车使用默认值 \", \"）：", keep_space=True)
        if connector == "":
            connector = ", "
    try:
        result = dp.row_to_column(df, keys, pivot, value, aggfunc=agg, connector=connector)
    except (ValueError, KeyError, TypeError) as exc:
        print(f"转换失败：{exc}")
        return
    commit_result(state, "行转列",
                  f"聚合键 {keys}，列字段 {pivot}，值字段 {value}，聚合方式 {agg}", result)


def action_column_to_row(state):
    if not require_data(state):
        return
    df = state.df
    column = ask_column(df, "请选择需要拆分的字段：")
    if column is None:
        return
    detected = dp.detect_delimiter(df[column])
    print(f"自动识别的分隔符：{describe_delimiter(detected)}")
    delimiter = ask_choice("请选择分隔符", DELIMITER_OPTIONS)
    mode = ask_choice("请选择转换模式", COLUMN_TO_ROW_MODE_OPTIONS)
    prefix = ask("请输入前缀文本（可留空）：", keep_space=True)
    suffix = ask("请输入后缀文本（可留空）：", keep_space=True)
    quote = ask_choice("请选择文本标记方式", QUOTE_OPTIONS)
    connector = ", "
    if mode == "join":
        connector = ask("请输入中间连接符（直接回车使用默认值 \", \"）：", keep_space=True)
        if connector == "":
            connector = ", "
    try:
        result = dp.column_to_row(df, column, delimiter, prefix, suffix, quote,
                                  mode, connector)
    except (ValueError, KeyError) as exc:
        print(f"转换失败：{exc}")
        return
    commit_result(state, "列转行",
                  f"字段 {column}，分隔符 {describe_delimiter(delimiter)}，模式 {mode}，"
                  f"标记 {label_of(QUOTE_OPTIONS, quote)}", result)


def action_enum_replace(state):
    if not require_data(state):
        return
    rule = collect_mapping_rule(state.df)
    if rule is None:
        return
    new_df = dp.replace_enum(state.df, rule["column"], rule["mapping"])
    changed = count_changed(state.df[rule["column"]], new_df[rule["column"]])
    commit_result(state, "枚举值替换",
                  f"字段 {rule['column']}，映射 {len(rule['mapping'])} 条，替换 {changed} 处",
                  new_df)


def action_numeric_format(state):
    if not require_data(state):
        return
    rule = collect_numeric_rule(state.df)
    if rule is not None:
        apply_rule_now(state, rule, "数值格式化")


def action_date_standardize(state):
    if not require_data(state):
        return
    rule = collect_date_rule(state.df)
    if rule is not None:
        apply_rule_now(state, rule, "日期标准化")


def action_string_process(state):
    if not require_data(state):
        return
    rule = collect_string_rule(state.df)
    if rule is not None:
        apply_rule_now(state, rule, "字符串处理")


def action_show_rules(state):
    if not state.format_rules:
        print("暂无格式规则。")
        return
    print("当前格式规则：")
    for index, rule in enumerate(state.format_rules, 1):
        print(f"  {index}. {describe_rule(rule)}")


def action_clear_rules(state):
    state.format_rules.clear()
    print("已清空所有格式规则。")


def menu_rules(state):
    run_menu("导出格式规则管理", [
        ("1", "查看当前格式规则"),
        ("2", "添加数值格式化规则"),
        ("3", "添加日期标准化规则"),
        ("4", "添加字符串处理规则"),
        ("5", "添加枚举值替换规则"),
        ("6", "清空所有格式规则"),
    ], {
        "1": partial(action_show_rules, state),
        "2": partial(add_rule, state, collect_numeric_rule),
        "3": partial(add_rule, state, collect_date_rule),
        "4": partial(add_rule, state, collect_string_rule),
        "5": partial(add_rule, state, collect_mapping_rule),
        "6": partial(action_clear_rules, state),
    })


def menu_format(state):
    run_menu("数据格式操作", [
        ("1", "行转列（长表转宽表）"),
        ("2", "列转行（分隔符拆分，逐行或行内合并）"),
        ("3", "枚举值替换"),
        ("4", "数值格式化"),
        ("5", "日期标准化"),
        ("6", "字符串处理"),
        ("7", "导出格式规则管理"),
    ], {
        "1": partial(action_row_to_column, state),
        "2": partial(action_column_to_row, state),
        "3": partial(action_enum_replace, state),
        "4": partial(action_numeric_format, state),
        "5": partial(action_date_standardize, state),
        "6": partial(action_string_process, state),
        "7": partial(menu_rules, state),
    })


# ---------------------------------------------------------------------------
# 数据清洗
# ---------------------------------------------------------------------------

def action_missing_stats(state):
    if not require_data(state):
        return
    df = state.df
    field_table = dp.missing_by_field(df)
    record_table = dp.missing_by_record(df)
    print("字段维度缺失统计：")
    print(field_table.to_string(index=False))
    print(f"记录维度：共 {len(record_table)} 条记录存在缺失值（总记录 {len(df)} 条）。")
    if not record_table.empty:
        print(record_table.head(state.preview_rows).to_string(index=False))
    state.history.add("缺失值统计",
                      f"共 {len(df)} 条记录，{len(record_table)} 条存在缺失值",
                      field_table)


def action_fill_missing(state):
    if not require_data(state):
        return
    df = state.df
    column = ask_column(df, "请选择需要处理缺失值的字段：")
    if column is None:
        return
    missing = int(df[column].isna().sum())
    print(f"该字段共有缺失值 {missing} 个。")
    if missing == 0:
        print("该字段无缺失值，无需处理。")
        return
    method = ask_choice("请选择缺失值处理方式", MISSING_METHOD_OPTIONS)
    if method == "custom":
        value = ask("请输入自定义填充值：", keep_space=False)
        if value == "":
            print("输入无效：自定义填充值不能为空。")
            return
        method = "custom:" + value
    try:
        new_df = dp.handle_missing_values_fill(df, column, method)
    except (ValueError, KeyError) as exc:
        print(f"处理失败：{exc}")
        return
    commit_result(state, "缺失值处理", f"字段 {column}，方法 {method}", new_df)


def action_iqr(state):
    if not require_data(state):
        return
    df = state.df
    column = ask_column(df, "请选择数值型字段：", numeric=True)
    if column is None:
        return
    try:
        lower, upper = analysis.iqr_bounds(df[column])
        outliers = analysis.detect_outliers_iqr(df, column)
    except (ValueError, KeyError) as exc:
        print(f"检测失败：{exc}")
        return
    print(f"IQR 下界：{lower:.4f}，上界：{upper:.4f}，异常值数量：{len(outliers)}")
    if not outliers.empty:
        print(outliers.head(state.preview_rows).to_string())
    state.history.add("IQR异常检测",
                      f"字段 {column}，下界 {lower:.4f}，上界 {upper:.4f}，异常 {len(outliers)} 个",
                      outliers)


def action_zscore(state):
    if not require_data(state):
        return
    df = state.df
    column = ask_column(df, "请选择数值型字段：", numeric=True)
    if column is None:
        return
    threshold = ask_float("请输入 Z-score 阈值（大于 0，默认 3）：", default=3.0)
    try:
        new_df = dp.zscore_normalize(df, column, threshold)
    except (ValueError, KeyError) as exc:
        print(f"处理失败：{exc}")
        return
    flagged = int(new_df[f"{column}_zscore_outlier"].sum())
    commit_result(state, "Z-score标准化",
                  f"字段 {column}，阈值 {threshold}，标记异常 {flagged} 条", new_df)


def action_handle_outliers(state):
    if not require_data(state):
        return
    df = state.df
    column = ask_column(df, "请选择数值型字段：", numeric=True)
    if column is None:
        return
    method = ask_choice("请选择异常值处理方式", OUTLIER_METHOD_OPTIONS)
    try:
        new_df = dp.handle_outliers(df, column, method)
    except (ValueError, KeyError) as exc:
        print(f"处理失败：{exc}")
        return
    commit_result(state, "异常值处理", f"字段 {column}，方式 {method}", new_df)


def menu_clean(state):
    run_menu("数据内容清洗", [
        ("1", "缺失值统计（字段与记录维度）"),
        ("2", "缺失值处理（删除/填充）"),
        ("3", "IQR 异常值检测"),
        ("4", "Z-score 标准化与异常标记"),
        ("5", "异常值处理（标记/截断/替换）"),
    ], {
        "1": partial(action_missing_stats, state),
        "2": partial(action_fill_missing, state),
        "3": partial(action_iqr, state),
        "4": partial(action_zscore, state),
        "5": partial(action_handle_outliers, state),
    })


# ---------------------------------------------------------------------------
# 统计分析
# ---------------------------------------------------------------------------

def action_descriptive(state):
    if not require_data(state):
        return
    df = state.df
    column = ask_column(df, "请选择需要统计的字段：")
    if column is None:
        return
    stats = analysis.get_descriptive_stats(df, column)
    print(f"字段「{column}」描述统计：")
    if "mean" in stats:
        print(f"  均值：{stats['mean']:.4f}")
        print(f"  中位数：{stats['median']:.4f}")
        print(f"  标准差：{stats['std']:.4f}")
        print(f"  极差：{stats['range']:.4f}")
        print(f"  25% 分位数：{stats['quartiles']['25%']:.4f}")
        print(f"  75% 分位数：{stats['quartiles']['75%']:.4f}")
    else:
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [round(stats["frequencies"][k], 4) for k in stats["counts"]],
        })
        print(table.to_string(index=False))
        print(f"  众数：{stats['mode']}")
        print(f"  唯一值数量：{stats['unique_count']}")
    state.history.add("描述统计", f"字段 {column}", stats)


def action_distribution(state):
    if not require_data(state):
        return
    df = state.df
    column = ask_column(df, "请选择数值型字段：", numeric=True)
    if column is None:
        return
    method = ask_choice("请选择分箱方式", BIN_METHOD_OPTIONS)
    bins = ask_int("请输入分箱数（1-100，默认 10）：", 1, 100, default=10)
    try:
        table = analysis.frequency_distribution(df, column, bins, method)
    except (ValueError, KeyError) as exc:
        print(f"分析失败：{exc}")
        return
    print(table.to_string(index=False))
    state.history.add("频数分布", f"字段 {column}，{label_of(BIN_METHOD_OPTIONS, method)}，{bins} 组", table)


def action_correlation(state):
    if not require_data(state):
        return
    df = state.df
    method = ask_choice("请选择相关系数方法", CORR_METHOD_OPTIONS)
    columns = ask_columns(df, "请选择参与计算的数值字段（逗号分隔，直接回车使用全部数值字段）：",
                          numeric=True, allow_empty=True)
    try:
        matrix = analysis.correlation_matrix(df, columns or None, method)
    except (ValueError, KeyError) as exc:
        print(f"计算失败：{exc}")
        return
    print(matrix.to_string())
    state.history.add("相关系数", f"方法 {method}", matrix)


def menu_stats(state):
    run_menu("统计分析", [
        ("1", "描述统计"),
        ("2", "数值字段频数分布"),
        ("3", "字段间相关系数"),
    ], {
        "1": partial(action_descriptive, state),
        "2": partial(action_distribution, state),
        "3": partial(action_correlation, state),
    })


# ---------------------------------------------------------------------------
# 拆分与导出
# ---------------------------------------------------------------------------

def action_split_export_excel(state):
    if not require_data(state):
        return
    df = state.df
    column = ask_column(df, "请选择用于拆分的分类字段：")
    if column is None:
        return
    try:
        groups, renamed = exporter.split_by_column(df, column)
    except KeyError as exc:
        print(f"拆分失败：{exc}")
        return
    print(f"按字段「{column}」拆分为 {len(groups)} 个工作表。")
    for label, name in renamed:
        print(f"提示：字段值 '{label}' 含非法字符或名称重复，工作表名称已调整为 '{name}'。")
    formatter = ask_apply_rules(state)
    path = ask_output_path("请输入导出 Excel 路径（默认 split_output.xlsx）：",
                           "split_output.xlsx", ".xlsx")
    if path is None:
        return
    try:
        exporter.export_split_excel(groups, path, formatter)
    except (OSError, ValueError, KeyError) as exc:
        print(f"导出失败：{exc}")
        return
    state.history.add("拆分导出Excel", f"字段 {column}，{len(groups)} 个工作表，文件 {path}")
    print(f"导出成功：{os.path.abspath(path)}")


def action_export_csv(state):
    if not require_data(state):
        return
    df = state.df
    if ask_yes_no("是否按分类字段拆分为多个 CSV 文件"):
        column = ask_column(df, "请选择拆分字段：")
        if column is None:
            return
        groups, renamed = exporter.split_by_column(df, column)
        for label, name in renamed:
            print(f"提示：字段值 '{label}' 已调整文件名为 '{name}'。")
    else:
        groups = {"导出数据": df}
    delimiter = ask_choice("请选择 CSV 分隔符", CSV_DELIMITER_OPTIONS)
    encoding = ask_choice("请选择文件编码", ENCODING_OPTIONS)
    directory = ask("请输入导出目录（默认 csv_output）：").strip('"') or "csv_output"
    formatter = ask_apply_rules(state)
    if formatter is not None:
        groups = {name: formatter(frame) for name, frame in groups.items()}
    try:
        paths = exporter.export_split_csv(groups, directory, delimiter, encoding)
    except (OSError, ValueError, KeyError) as exc:
        print(f"导出失败：{exc}")
        return
    state.history.add("批量导出CSV", f"{len(paths)} 个文件，目录 {directory}")
    print(f"导出成功，共 {len(paths)} 个文件，目录：{os.path.abspath(directory)}")


def action_export_excel(state):
    if not require_data(state):
        return
    formatter = ask_apply_rules(state)
    path = ask_output_path("请输入导出 Excel 路径（默认 data_output.xlsx）：",
                           "data_output.xlsx", ".xlsx")
    if path is None:
        return
    try:
        exporter.export_split_excel({"数据": state.df}, path, formatter)
    except (OSError, ValueError, KeyError) as exc:
        print(f"导出失败：{exc}")
        return
    state.history.add("导出Excel", f"文件 {path}")
    print(f"导出成功：{os.path.abspath(path)}")


def menu_export(state):
    run_menu("数据拆分与导出", [
        ("1", "按分类字段拆分并导出为 Excel（多工作表）"),
        ("2", "批量导出 CSV（可拆分，需指定分隔符与编码）"),
        ("3", "导出当前数据为 Excel 文件"),
    ], {
        "1": partial(action_split_export_excel, state),
        "2": partial(action_export_csv, state),
        "3": partial(action_export_excel, state),
    })


# ---------------------------------------------------------------------------
# 历史记录
# ---------------------------------------------------------------------------

def action_history_list(state):
    show_history_summary(state.history)


def action_history_view(state):
    records = state.history.list_records()
    if not records:
        print("暂无操作历史记录。")
        return
    index = ask_int(f"请输入要查看的记录编号（1-{len(records)}）：", 1, len(records))
    print(state.history.describe(index - 1))


def action_history_save(state):
    path = ask("请输入保存路径（默认 history.json）：").strip('"') or "history.json"
    try:
        count = state.history.save(path)
    except OSError as exc:
        print(f"保存失败：{exc}")
        return
    print(f"已保存 {count} 条历史记录到 {os.path.abspath(path)}")


def action_history_load(state):
    path = ask("请输入历史记录文件路径：").strip('"')
    if not os.path.isfile(path):
        print("文件不存在，请检查路径。")
        return
    try:
        count = state.history.load(path)
    except (OSError, ValueError) as exc:
        print(f"加载失败：{exc}")
        return
    print(f"已加载 {count} 条历史记录。")


def action_history_export(state):
    records = state.history.list_records()
    if not records:
        print("暂无操作历史记录。")
        return
    index = ask_int(f"请输入要导出的记录编号（1-{len(records)}）：", 1, len(records))
    result = state.history.get_result(index - 1)
    if not isinstance(result, pd.DataFrame):
        print("该记录的结果不是表格数据，无法导出为 Excel。")
        return
    path = ask_output_path("请输入导出 Excel 路径（默认 history_result.xlsx）：",
                           "history_result.xlsx", ".xlsx")
    if path is None:
        return
    try:
        exporter.export_split_excel({"历史结果": result}, path)
    except (OSError, ValueError) as exc:
        print(f"导出失败：{exc}")
        return
    print(f"导出成功：{os.path.abspath(path)}")


def menu_history(state):
    run_menu("操作历史记录", [
        ("1", "列出历史记录"),
        ("2", "查看某条记录详情"),
        ("3", "保存历史记录到文件"),
        ("4", "从文件加载历史记录"),
        ("5", "导出某条记录的表格结果为 Excel"),
    ], {
        "1": partial(action_history_list, state),
        "2": partial(action_history_view, state),
        "3": partial(action_history_save, state),
        "4": partial(action_history_load, state),
        "5": partial(action_history_export, state),
    })


# ---------------------------------------------------------------------------
# 数据导入菜单与主程序
# ---------------------------------------------------------------------------

def menu_import(state):
    run_menu("数据导入与元数据解析", [
        ("1", "导入 Excel 文件（单个或批量工作表）"),
        ("2", "查看数据元数据"),
        ("3", "数据预览"),
        ("4", "切换当前工作表"),
        ("5", "设置默认预览行数"),
    ], {
        "1": partial(action_load_file, state),
        "2": partial(action_show_metadata, state),
        "3": partial(action_preview, state),
        "4": partial(action_switch_sheet, state),
        "5": partial(action_set_preview_rows, state),
    })


def _quit():
    raise QuitApp()


MAIN_OPTIONS = [
    ("1", "数据导入与元数据解析"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史记录"),
    ("0", "退出程序"),
]


def main():
    global APP
    state = AppState()
    APP = state
    print("欢迎使用命令行数据预处理与分析工具")
    print("提示：在任意输入提示下，输入 /m 返回主菜单，/q 退出程序，/h 查看历史摘要。")
    handlers = {
        "1": partial(menu_import, state),
        "2": partial(menu_format, state),
        "3": partial(menu_clean, state),
        "4": partial(menu_stats, state),
        "5": partial(menu_export, state),
        "6": partial(menu_history, state),
        "0": _quit,
    }
    try:
        while True:
            try:
                run_menu("主菜单", MAIN_OPTIONS, handlers)
            except BackToMain:
                print("已返回主菜单。")
    except QuitApp:
        print("感谢使用，再见！")
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
