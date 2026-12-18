"""命令行交互界面：菜单导航、输入校验与会话状态管理。"""

import math
import os

import pandas as pd

import analysis
import data_io
import data_processor as dp
import splitter
from data_io import NUMERICAL, TYPE_LABELS, infer_field_type
from history import OperationHistory, load_result_workbook, save_result_workbook

MODULE_KEYS = ("1", "2", "3", "4", "5", "6")

MAIN_OPTIONS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史"),
    ("0", "退出程序"),
]


class Navigate(Exception):
    """用于在菜单之间直接跳转或返回主菜单、退出程序的控制异常。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class Session:
    """保存当前会话状态：导入的工作簿、当前工作表、工作数据与历史记录。"""

    def __init__(self):
        self.file_path = None
        self.worksheets = {}
        self.current_sheet = None
        self.df = None
        self.preview_rows = 10
        self.last_result = None
        self.formatting_rule = None
        self.output_dir = os.path.join(os.getcwd(), "output")
        self.history = OperationHistory()

    def set_df(self, df):
        self.df = df
        if self.current_sheet is not None:
            self.worksheets[self.current_sheet] = df


# ---------------------------------------------------------------- 输入工具

def ask(prompt):
    """读取一行输入，并处理以 / 开头的全局导航命令。"""
    try:
        raw = input(prompt)
    except EOFError:
        raise Navigate("quit")
    raw = raw.strip()
    if raw.startswith("/"):
        cmd = raw[1:].strip().lower()
        if cmd == "m":
            raise Navigate("main")
        if cmd == "q":
            raise Navigate("quit")
        if cmd == "h":
            raise Navigate("6")
        if cmd in MODULE_KEYS:
            raise Navigate(cmd)
        print("无效的导航命令。可用命令：/m 返回主菜单，/q 退出，/h 操作历史，/1 至 /6 直接切换功能。")
        return ask(prompt)
    return raw


def ask_until(prompt, parser):
    """反复提问直到 parser 通过校验；校验失败时给出中文提示。"""
    while True:
        raw = ask(prompt)
        try:
            return parser(raw)
        except ValueError as exc:
            print("输入无效：%s，请重新输入。" % exc)


def ask_int(prompt, minimum=None, maximum=None, default=None):
    def parser(raw):
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            raise ValueError("请输入整数")
        if minimum is not None and value < minimum:
            raise ValueError("不能小于 %d" % minimum)
        if maximum is not None and value > maximum:
            raise ValueError("不能大于 %d" % maximum)
        return value
    return ask_until(prompt, parser)


def ask_float(prompt, minimum=None, maximum=None, default=None):
    def parser(raw):
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            raise ValueError("请输入数字")
        if not math.isfinite(value):
            raise ValueError("请输入有限的数字")
        if minimum is not None and value < minimum:
            raise ValueError("不能小于 %s" % minimum)
        if maximum is not None and value > maximum:
            raise ValueError("不能大于 %s" % maximum)
        return value
    return ask_until(prompt, parser)


def ask_text(prompt, default=None, allow_empty=False):
    def parser(raw):
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            raise ValueError("输入不能为空")
        return raw
    return ask_until(prompt, parser)


def ask_file(prompt, extensions, allow_empty=False):
    def parser(raw):
        path = raw.strip('"').strip("'")
        if path == "":
            if allow_empty:
                return ""
            raise ValueError("路径不能为空")
        if not os.path.isfile(path):
            raise ValueError("文件不存在，请检查路径")
        ext = os.path.splitext(path)[1].lower()
        if ext not in extensions:
            raise ValueError("文件格式仅支持 %s" % " / ".join(extensions))
        return path
    return ask_until(prompt, parser)


def ask_choice(prompt, options):
    """显示选项列表并要求输入有效编号，返回选中的编号字符串。"""
    for key, label in options:
        print("  %s. %s" % (key, label))
    keys = {k for k, _ in options}

    def parser(raw):
        if raw not in keys:
            raise ValueError("请输入列表中的编号")
        return raw
    return ask_until(prompt, parser)


def ask_yes_no(prompt, default=False):
    def parser(raw):
        if raw == "":
            return default
        low = raw.lower()
        if low in ("y", "yes", "是"):
            return True
        if low in ("n", "no", "否"):
            return False
        raise ValueError("请输入 y（是）或 n（否）")
    return ask_until(prompt + " [y/n]：", parser)


def choose_columns(df, prompt, multi=False, allow_empty=False):
    """选择字段（支持编号或名称），多字段时用逗号分隔。"""
    cols = list(df.columns)
    print("可选字段：")
    for i, col in enumerate(cols, 1):
        print("  %d. %s" % (i, col))

    def resolve(token):
        if token in cols:
            return token
        if token.isdigit() and 1 <= int(token) <= len(cols):
            return cols[int(token) - 1]
        raise ValueError("字段“%s”不存在" % token)

    def parser(raw):
        if raw == "":
            if allow_empty:
                return [] if multi else None
            raise ValueError("请至少选择一个字段")
        if not multi:
            return resolve(raw)
        selected = []
        for token in raw.replace("，", ",").split(","):
            token = token.strip()
            if not token:
                continue
            name = resolve(token)
            if name not in selected:
                selected.append(name)
        if not selected:
            raise ValueError("请至少选择一个字段")
        return selected

    hint = "（多个字段用逗号分隔）" if multi else ""
    return ask_until(prompt + hint + "：", parser)


def show_frame(df, max_rows=50):
    if df is None or len(df) == 0:
        print("（无数据）")
        return
    print(df.head(max_rows).to_string(index=False))
    if len(df) > max_rows:
        print("...（共 %d 行，仅显示前 %d 行）" % (len(df), max_rows))


def need_data(session):
    if session.df is None:
        raise ValueError("尚未导入数据，请先执行【数据导入】")
    return session.df


def run_submenu(session, title, options, actions):
    """通用子菜单循环：选择 0 返回上级菜单。"""
    while True:
        print("\n========== %s ==========" % title)
        choice = ask_choice("请选择操作编号", options)
        if choice == "0":
            return
        try:
            actions[choice](session)
        except Navigate:
            raise
        except Exception as exc:
            print("操作失败：%s" % exc)


def offer_result(session, result, operation, replace_allowed=True):
    """展示操作结果，并询问是否设为当前数据或保存为 Excel。"""
    print("\n【%s】结果预览：" % operation)
    show_frame(result, session.preview_rows)
    session.last_result = result
    if replace_allowed and ask_yes_no("是否将该结果设为当前工作数据？", default=False):
        session.set_df(result)
        print("已更新当前工作数据。")
    path = ""
    if ask_yes_no("是否将该结果保存为 Excel 文件？", default=False):
        path = save_result_workbook(result, session.output_dir, operation)
        print("已保存至：%s" % path)
    session.history.add(operation, path)


def build_formatter(session):
    if not ask_yes_no("导出前是否应用已配置的格式化规则？", default=False):
        return None
    rule = session.formatting_rule or dp.FormattingRule()
    return lambda frame: dp.apply_formatting_rule(frame, rule)


# ---------------------------------------------------------------- 模块 1：数据导入

def module_import(session):
    options = [
        ("1", "导入 Excel 文件（选择一个或多个工作表）"),
        ("2", "切换当前工作表"),
        ("3", "查看数据元数据（字段名、数据类型、缺失率）"),
        ("4", "数据预览"),
        ("5", "设置预览行数"),
        ("0", "返回主菜单"),
    ]
    actions = {
        "1": action_import_file,
        "2": action_switch_sheet,
        "3": action_metadata,
        "4": action_preview,
        "5": action_set_preview_rows,
    }
    run_submenu(session, "数据导入", options, actions)


def action_import_file(session):
    path = ask_file("请输入 Excel 文件路径（.xlsx / .xls）：", data_io.SUPPORTED_EXTENSIONS)
    names = data_io.list_worksheets(path)
    print("该工作簿共 %d 个工作表：" % len(names))
    for i, name in enumerate(names, 1):
        print("  %d. %s" % (i, name))

    def parser(raw):
        if raw.lower() == "all":
            return list(names)
        selected = []
        for token in raw.replace("，", ",").split(","):
            token = token.strip()
            if not token:
                continue
            if token in names:
                name = token
            elif token.isdigit() and 1 <= int(token) <= len(names):
                name = names[int(token) - 1]
            else:
                raise ValueError("工作表“%s”不存在" % token)
            if name not in selected:
                selected.append(name)
        if not selected:
            raise ValueError("请至少选择一个工作表")
        return selected

    selected = ask_until("请输入工作表编号（多个用逗号分隔，all 表示全部）：", parser)
    session.worksheets = data_io.load_worksheets(path, selected)
    session.file_path = path
    session.current_sheet = selected[0]
    session.df = session.worksheets[selected[0]]
    session.last_result = None
    session.history.add("数据导入", path)
    rows, cols = session.df.shape
    print("导入成功：已导入 %d 个工作表，当前工作表“%s”（%d 行 × %d 列）。"
          % (len(selected), session.current_sheet, rows, cols))


def action_switch_sheet(session):
    if not session.worksheets:
        raise ValueError("尚未导入数据")
    names = list(session.worksheets)
    options = [(str(i), name) for i, name in enumerate(names, 1)]
    choice = ask_choice("请选择工作表编号：", options)
    session.current_sheet = names[int(choice) - 1]
    session.df = session.worksheets[session.current_sheet]
    session.last_result = None
    print("当前工作表已切换为“%s”。" % session.current_sheet)


def action_metadata(session):
    df = need_data(session)
    rows = []
    for meta in data_io.field_metadata(df):
        rows.append({
            "字段名": meta["name"],
            "数据类型": TYPE_LABELS[meta["dataType"]],
            "缺失数": meta["missingCount"],
            "缺失率(%)": round(meta["missingRate"] * 100, 2),
        })
    print("工作表：%s；行数：%d；列数：%d" % (session.current_sheet, len(df), df.shape[1]))
    print(pd.DataFrame(rows).to_string(index=False))


def action_preview(session):
    df = need_data(session)
    n = ask_int("请输入预览行数（回车使用当前设置 %d）：" % session.preview_rows,
                1, 1000, default=session.preview_rows)
    show_frame(data_io.preview(df, n), n)


def action_set_preview_rows(session):
    session.preview_rows = ask_int("请输入预览行数（1-1000，当前 %d）：" % session.preview_rows,
                                   1, 1000, default=session.preview_rows)
    print("预览行数已设置为 %d。" % session.preview_rows)


# ---------------------------------------------------------------- 模块 2：数据格式操作

def module_format(session):
    options = [
        ("1", "行转列（按聚合键合并值）"),
        ("2", "列转行（逐行模式，自动识别分隔符）"),
        ("3", "枚举值替换（使用映射表）"),
        ("4", "数值格式化（小数位 / 百分比 / 科学计数法）"),
        ("5", "日期标准化（ISO 8601 / 自定义格式）"),
        ("6", "字符串处理（大小写 / 去空格 / 过滤特殊字符）"),
        ("7", "应用综合格式化规则"),
        ("0", "返回主菜单"),
    ]
    actions = {
        "1": action_row_to_column,
        "2": action_column_to_row,
        "3": action_enum_replace,
        "4": action_number_format,
        "5": action_date_format,
        "6": action_string_process,
        "7": action_formatting_rule,
    }
    run_submenu(session, "数据格式操作", options, actions)


def action_row_to_column(session):
    df = need_data(session)
    keys = choose_columns(df, "请选择聚合键字段", multi=True)
    values = choose_columns(df, "请选择值字段", multi=True)
    connector = ask_text("请输入连接符（回车默认 \", \"）：", default=", ")
    prefix = ask_text("请输入前缀（回车跳过）：", default="")
    suffix = ask_text("请输入后缀（回车跳过）：", default="")
    result = dp.row_to_column(df, keys, values, connector, prefix, suffix)
    offer_result(session, result, "行转列")


def action_column_to_row(session):
    df = need_data(session)
    column = choose_columns(df, "请选择需要拆分的字段")
    delim_choice = ask_choice("请选择分隔符：", [
        ("1", "自动识别"), ("2", "逗号 ,"), ("3", "分号 ;"),
        ("4", "空格"), ("5", "制表符 Tab"),
    ])
    delimiter = {"1": None, "2": ",", "3": ";", "4": " ", "5": "\t"}[delim_choice]
    mark_choice = ask_choice("请选择文本标记方式：", [
        ("1", "不加标记"), ("2", "单引号 '"), ("3", "双引号 \""),
    ])
    text_mark = {"1": "none", "2": "single", "3": "double"}[mark_choice]
    prefix = ask_text("请输入前缀（回车跳过）：", default="")
    suffix = ask_text("请输入后缀（回车跳过）：", default="")
    result = dp.column_to_row(df, column, delimiter, prefix, suffix, text_mark)
    offer_result(session, result, "列转行")


def action_enum_replace(session):
    df = need_data(session)
    path = ask_file("请输入映射文件路径（csv / xlsx / xls，第一列原值，第二列新值）：",
                    (".csv", ".xlsx", ".xls"))
    mapping = dp.load_mapping_file(path)
    print("已加载映射记录 %d 条。" % len(mapping))
    column = choose_columns(df, "请选择需要替换的字段")
    result = dp.replace_enum_values(df, column, mapping)
    offer_result(session, result, "枚举值替换")


def action_number_format(session):
    df = need_data(session)
    column = choose_columns(df, "请选择数值字段")
    fmt_choice = ask_choice("请选择数值格式：", [
        ("1", "小数（保留指定位数）"), ("2", "百分比"), ("3", "科学计数法"),
    ])
    number_format = {"1": "decimal", "2": "percent", "3": "scientific"}[fmt_choice]
    places = ask_int("请输入小数位数（0-10，回车默认 2）：", 0, 10, default=2)
    result = dp.format_numeric_column(df, column, number_format, places)
    offer_result(session, result, "数值格式化")


def action_date_format(session):
    df = need_data(session)
    column = choose_columns(df, "请选择日期字段")
    choice = ask_choice("请选择日期格式：", [
        ("1", "ISO 8601（YYYY-MM-DD）"), ("2", "自定义格式（如 %Y/%m/%d）"),
    ])
    if choice == "1":
        date_format = "ISO"
    else:
        date_format = ask_text("请输入自定义日期格式（strftime 语法）：")
    result = dp.standardize_date_column(df, column, date_format)
    offer_result(session, result, "日期标准化")


def action_string_process(session):
    df = need_data(session)
    column = choose_columns(df, "请选择字符串字段")
    choice = ask_choice("请选择字符串处理方式：", [
        ("1", "转大写"), ("2", "转小写"), ("3", "首字母大写"),
        ("4", "去除空格"), ("5", "过滤特殊字符"),
    ])
    mode = {"1": "upper", "2": "lower", "3": "title",
            "4": "remove_spaces", "5": "filter_special"}[choice]
    result = dp.process_string_column(df, column, mode)
    offer_result(session, result, "字符串处理")


def action_formatting_rule(session):
    df = need_data(session)
    places = ask_int("请输入数值小数位数（0-10，回车默认 2）：", 0, 10, default=2)
    nf_choice = ask_choice("请选择数值格式：", [
        ("1", "小数"), ("2", "百分比"), ("3", "科学计数法"),
    ])
    number_format = {"1": "decimal", "2": "percent", "3": "scientific"}[nf_choice]
    dc = ask_choice("请选择日期格式：", [
        ("1", "ISO 8601（YYYY-MM-DD）"), ("2", "自定义格式"),
    ])
    date_format = "ISO" if dc == "1" else ask_text("请输入自定义日期格式：")
    sc = ask_choice("请选择字符串处理方式：", [
        ("1", "转大写"), ("2", "转小写"), ("3", "首字母大写"),
        ("4", "去除空格"), ("5", "过滤特殊字符"), ("6", "不处理"),
    ])
    string_mode = {"1": "upper", "2": "lower", "3": "title", "4": "remove_spaces",
                   "5": "filter_special", "6": "none"}[sc]
    mapping_path = ask_file("请输入枚举映射文件路径（可直接回车跳过）：",
                            (".csv", ".xlsx", ".xls"), allow_empty=True)
    mapping = dp.load_mapping_file(mapping_path) if mapping_path else None
    rule = dp.FormattingRule(places, number_format, date_format, string_mode, mapping)
    session.formatting_rule = rule
    print("综合格式化规则已保存，导出时可选择应用。")
    result = dp.apply_formatting_rule(df, rule)
    offer_result(session, result, "综合格式化")


# ---------------------------------------------------------------- 模块 3：数据内容清洗

def module_clean(session):
    options = [
        ("1", "缺失值统计（按字段与记录）"),
        ("2", "缺失值填充（均值 / 中位数 / 众数 / 自定义值）"),
        ("3", "删除含缺失值的记录"),
        ("4", "删除缺失率超过阈值的字段"),
        ("5", "异常值检测（IQR 四分位距法）"),
        ("6", "异常值处理（标记 / 替换 / 删除）"),
        ("7", "Z-score 标准化"),
        ("0", "返回主菜单"),
    ]
    actions = {
        "1": action_missing_stats,
        "2": action_fill_missing,
        "3": action_delete_missing_records,
        "4": action_delete_missing_fields,
        "5": action_iqr_detect,
        "6": action_outlier_handling,
        "7": action_zscore,
    }
    run_submenu(session, "数据内容清洗", options, actions)


def action_missing_stats(session):
    df = need_data(session)
    field_df, summary = dp.missing_statistics(df)
    print("【字段维度缺失统计】")
    print(field_df.to_string(index=False))
    print("\n【记录维度缺失统计】")
    for key, value in summary.items():
        print("  %s：%s" % (key, value))


def action_fill_missing(session):
    df = need_data(session)
    column = choose_columns(df, "请选择需要填充的字段")
    choice = ask_choice("请选择填充方式：", [
        ("1", "均值（仅数值型）"), ("2", "中位数（仅数值型）"),
        ("3", "众数"), ("4", "自定义值"),
    ])
    if choice == "4":
        method = ask_text("请输入自定义填充值：")
    else:
        method = {"1": "mean", "2": "median", "3": "mode"}[choice]
    result = dp.handle_missing_values_fill(df, column, method)
    session.set_df(result)
    remaining = int(result[column].isna().sum())
    print("字段“%s”缺失值已填充，剩余缺失数：%d。" % (column, remaining))
    session.history.add("缺失值填充")


def action_delete_missing_records(session):
    df = need_data(session)
    columns = choose_columns(df, "请选择判断缺失的字段（回车表示全部字段）",
                             multi=True, allow_empty=True)
    before = len(df)
    result = dp.delete_missing_records(df, columns if columns else None)
    session.set_df(result)
    print("已删除 %d 条含缺失值的记录，剩余 %d 条。" % (before - len(result), len(result)))
    session.history.add("删除缺失记录")


def action_delete_missing_fields(session):
    df = need_data(session)
    threshold = ask_float("请输入缺失率阈值（0-1，回车默认 1.0，即仅删除全部缺失的字段）：",
                          0, 1, default=1.0)
    before = df.shape[1]
    result = dp.delete_missing_fields(df, threshold)
    session.set_df(result)
    print("已删除 %d 个字段，剩余 %d 个字段。" % (before - result.shape[1], result.shape[1]))
    session.history.add("删除高缺失率字段")


def action_iqr_detect(session):
    df = need_data(session)
    column = choose_columns(df, "请选择数值字段")
    lower, upper = analysis.iqr_bounds(df, column)
    outliers = analysis.detect_outliers_iqr(df, column)
    print("IQR 下界：%.4f，上界：%.4f" % (lower, upper))
    print("异常值数量：%d（占比 %.2f%%）" % (len(outliers), len(outliers) / len(df) * 100))
    show_frame(outliers, session.preview_rows)
    session.history.add("异常值检测")


def action_outlier_handling(session):
    df = need_data(session)
    column = choose_columns(df, "请选择数值字段")
    m_choice = ask_choice("请选择检测方法：", [("1", "IQR 四分位距法"), ("2", "Z-score 方法")])
    method = "iqr" if m_choice == "1" else "zscore"
    threshold = None
    if method == "zscore":
        threshold = ask_float("请输入 Z-score 阈值（大于 0，常用 3）：", 0, default=3.0)
    h_choice = ask_choice("请选择处理方式：", [
        ("1", "标记异常值（新增标记列）"),
        ("2", "替换为中位数"),
        ("3", "删除异常记录"),
    ])
    mode = {"1": "mark", "2": "replace", "3": "delete"}[h_choice]
    result, count = analysis.apply_outlier_handling(df, column, method, mode, threshold)
    session.set_df(result)
    print("检测到异常值 %d 个，处理完成，当前数据共 %d 行。" % (count, len(result)))
    session.history.add("异常值处理")


def action_zscore(session):
    df = need_data(session)
    column = choose_columns(df, "请选择数值字段")
    threshold = ask_float("请输入判定异常的 Z-score 阈值（大于 0，回车默认 3）：", 0, default=3.0)
    threshold = analysis.validate_threshold(threshold)
    z = analysis.zscore_normalize(df, column)
    count = int((z.abs() > threshold).sum())
    new_column = column + "_Z标准化"
    result = df.copy()
    result[new_column] = z.round(6)
    show_frame(result[[column, new_column]], session.preview_rows)
    print("|Z| > %s 的记录数：%d" % (threshold, count))
    if ask_yes_no("是否将标准化结果设为当前工作数据？", default=False):
        session.set_df(result)
        print("已更新当前工作数据。")
    session.history.add("Z-score标准化")


# ---------------------------------------------------------------- 模块 4：统计分析

def module_stats(session):
    options = [
        ("1", "描述性统计"),
        ("2", "频数分布（等宽 / 等频分箱）"),
        ("3", "相关系数（Pearson / Spearman）"),
        ("0", "返回主菜单"),
    ]
    actions = {
        "1": action_descriptive,
        "2": action_frequency,
        "3": action_correlation,
    }
    run_submenu(session, "统计分析", options, actions)


def action_descriptive(session):
    df = need_data(session)
    column = choose_columns(df, "请选择字段")
    stats = analysis.get_descriptive_stats(df, column)
    if "mean" in stats:
        table = pd.DataFrame([
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差", stats["std"]),
            ("极差", stats["range"]),
            ("25% 分位数", stats["quartiles"]["25%"]),
            ("75% 分位数", stats["quartiles"]["75%"]),
        ], columns=["指标", "值"])
        print("\n【数值字段描述性统计：%s】" % column)
        print(table.to_string(index=False))
    else:
        keys = list(stats["counts"].keys())
        table = pd.DataFrame({
            "取值": keys,
            "频数": [stats["counts"][k] for k in keys],
            "频率": [stats["frequencies"][k] for k in keys],
        })
        print("\n【分类字段描述性统计：%s】" % column)
        show_frame(table, session.preview_rows * 5)
        print("众数：%s；唯一值个数：%d" % (stats["mode"], stats["unique_count"]))
    session.last_result = table
    session.history.add("描述性统计")


def action_frequency(session):
    df = need_data(session)
    column = choose_columns(df, "请选择数值字段")
    m_choice = ask_choice("请选择分箱方式：", [("1", "等宽分箱"), ("2", "等频分箱")])
    method = "width" if m_choice == "1" else "frequency"
    bins = ask_int("请输入分箱数（2-100，回车默认 10）：", 2, 100, default=10)
    table = analysis.frequency_distribution(df, column, method, bins)
    print("\n【频数分布：%s】" % column)
    show_frame(table, 200)
    session.last_result = table
    session.history.add("频数分布")


def action_correlation(session):
    df = need_data(session)
    columns = choose_columns(df, "请选择两个或以上数值字段", multi=True)
    if len(columns) < 2:
        raise ValueError("至少需要选择两个字段")
    m_choice = ask_choice("请选择相关系数方法：", [("1", "Pearson"), ("2", "Spearman")])
    method = "pearson" if m_choice == "1" else "spearman"
    if len(columns) == 2:
        coef = analysis.correlation_coefficient(df, columns[0], columns[1], method)
        print("%s 与 %s 的 %s 相关系数：%.4f" % (columns[0], columns[1], method, coef))
        result = pd.DataFrame({
            "字段A": [columns[0]],
            "字段B": [columns[1]],
            "方法": [method],
            "相关系数": [round(coef, 4)],
        })
    else:
        matrix = analysis.correlation_matrix(df, columns, method)
        print("\n【%s 相关系数矩阵】" % method)
        print(matrix.to_string())
        result = matrix.reset_index().rename(columns={"index": "字段"})
    session.last_result = result
    session.history.add("相关系数分析")


# ---------------------------------------------------------------- 模块 5：数据拆分与导出

def module_split(session):
    options = [
        ("1", "按分类字段拆分，导出为独立 Excel 文件"),
        ("2", "按分类字段拆分，批量导出 CSV 文件"),
        ("0", "返回主菜单"),
    ]
    actions = {
        "1": action_split_excel,
        "2": action_split_csv,
    }
    run_submenu(session, "数据拆分与导出", options, actions)


def _show_parts(parts):
    print("共拆分为 %d 个类别：" % len(parts))
    for key, part in parts.items():
        print("  %s：%d 行" % (key, len(part)))


def action_split_excel(session):
    df = need_data(session)
    field = choose_columns(df, "请选择分类字段")
    parts = splitter.split_by_field(df, field)
    _show_parts(parts)
    formatter = build_formatter(session)
    base = ask_text("请输入导出文件名前缀（回车使用当前工作表名）：",
                    default=session.current_sheet or "数据")
    paths = splitter.export_split_excel(parts, session.output_dir, base, formatter)
    for path in paths:
        session.history.add("数据拆分导出Excel", path)
    print("已导出 %d 个独立 Excel 文件，保存目录：%s" % (len(paths), session.output_dir))


def action_split_csv(session):
    df = need_data(session)
    field = choose_columns(df, "请选择分类字段")
    parts = splitter.split_by_field(df, field)
    _show_parts(parts)
    d_choice = ask_choice("请选择 CSV 分隔符：", [
        ("1", "逗号 ,"), ("2", "分号 ;"), ("3", "制表符 Tab"),
        ("4", "竖线 |"), ("5", "自定义（单个字符）"),
    ])
    if d_choice == "5":
        delimiter = ask_text("请输入单个字符的分隔符：")
    else:
        delimiter = {"1": ",", "2": ";", "3": "\t", "4": "|"}[d_choice]
    e_choice = ask_choice("请选择文件编码：", [
        ("1", "UTF-8（带 BOM，Excel 友好，推荐）"), ("2", "UTF-8"), ("3", "GBK"),
    ])
    encoding = {"1": "utf-8-sig", "2": "utf-8", "3": "gbk"}[e_choice]
    formatter = build_formatter(session)
    base = ask_text("请输入导出文件名前缀（回车使用当前工作表名）：",
                    default=session.current_sheet or "数据")
    paths = splitter.export_split_csv(parts, session.output_dir, base,
                                      delimiter, encoding, formatter)
    for path in paths:
        session.history.add("数据拆分导出CSV", path)
    print("已批量导出 %d 个 CSV 文件，保存目录：%s" % (len(paths), session.output_dir))


# ---------------------------------------------------------------- 模块 6：操作历史

def module_history(session):
    options = [
        ("1", "查看操作历史"),
        ("2", "保存当前结果为 Excel 文件"),
        ("3", "加载历史结果文件并展示"),
        ("4", "保存操作历史记录（JSON）"),
        ("5", "加载操作历史记录（JSON）"),
        ("0", "返回主菜单"),
    ]
    actions = {
        "1": action_view_history,
        "2": action_save_result,
        "3": action_load_result,
        "4": action_save_history,
        "5": action_load_history,
    }
    run_submenu(session, "操作历史", options, actions)


def action_view_history(session):
    print(session.history.format_table())


def action_save_result(session):
    data = session.last_result if session.last_result is not None else need_data(session)
    label = ask_text("请输入结果名称（回车默认 结果）：", default="结果")
    path = save_result_workbook(data, session.output_dir, label)
    session.history.add("保存结果", path)
    print("结果已保存至：%s" % path)


def action_load_result(session):
    path = ask_file("请输入结果文件路径（.xlsx / .xls）：", data_io.SUPPORTED_EXTENSIONS)
    data = load_result_workbook(path)
    session.last_result = data
    print("已加载结果文件，共 %d 行。" % len(data))
    show_frame(data, session.preview_rows)
    session.history.add("加载历史结果", path)


def action_save_history(session):
    default_path = os.path.join(session.output_dir, "history.json")
    path = ask_text("请输入保存路径（回车默认 %s）：" % default_path, default=default_path)
    session.history.save(path)
    print("操作历史已保存至：%s" % path)


def action_load_history(session):
    path = ask_file("请输入历史记录文件路径（.json）：", (".json",))
    loaded = OperationHistory.load(path)
    session.history.entries.extend(loaded.entries)
    print("已加载 %d 条历史记录（已追加到当前历史中）。" % len(loaded.entries))


# ---------------------------------------------------------------- 主程序

MODULES = {
    "1": module_import,
    "2": module_format,
    "3": module_clean,
    "4": module_stats,
    "5": module_split,
    "6": module_history,
}


def main():
    session = Session()
    pending = None
    print("=" * 50)
    print("  欢迎使用命令行数据预处理与分析工具")
    print("  提示：任意菜单输入 /m 返回主菜单，/q 退出，")
    print("        /1~/6 可直接切换到对应功能模块。")
    print("=" * 50)
    while True:
        try:
            if pending is None:
                print("\n========== 主菜单 ==========")
                key = ask_choice("请选择功能编号", MAIN_OPTIONS)
                if key == "0":
                    break
            else:
                key = pending
            pending = None
            MODULES[key](session)
        except Navigate as nav:
            if nav.target == "quit":
                break
            if nav.target in MODULES:
                pending = nav.target
        except KeyboardInterrupt:
            break
    print("感谢使用，再见！")
