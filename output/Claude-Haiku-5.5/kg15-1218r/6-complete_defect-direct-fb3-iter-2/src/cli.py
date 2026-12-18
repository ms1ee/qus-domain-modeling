"""命令行交互界面：菜单系统、输入校验与功能调度。"""
from __future__ import annotations

import os
import re

import pandas as pd

from . import analysis, data_loader, data_processor, exporter
from .history import HistoryManager, HistoryError

BACK = "back"
SWITCH = "switch"
MAX_SHOW_ROWS = 50

MODULES = [
    ("import", "数据导入"),
    ("format", "数据格式操作"),
    ("clean", "数据内容清洗"),
    ("stats", "统计分析"),
    ("export", "数据拆分与导出"),
    ("history", "历史记录管理"),
]

DELIMITER_OPTIONS = [
    ("逗号 ,", ","),
    ("分号 ;", ";"),
    ("换行符", "\n"),
    ("空格", " "),
    ("顿号 、", "、"),
    ("自定义", None),
]
QUOTE_OPTIONS = [
    ("不加引号", "none"),
    ("单引号 '", "single"),
    ("双引号 \"", "double"),
]
DATE_FORMAT_OPTIONS = [
    ("YYYY-MM-DD", "%Y-%m-%d"),
    ("YYYY/MM/DD", "%Y/%m/%d"),
    ("YYYY年MM月DD日", "%Y年%m月%d日"),
    ("YYYYMMDD", "%Y%m%d"),
    ("自定义格式", None),
]
STRING_MODE_OPTIONS = [
    ("转大写", "upper"),
    ("转小写", "lower"),
    ("首字母大写", "title"),
    ("去除首尾空格", "trim"),
    ("去除所有空格", "remove_space"),
    ("过滤特殊字符", "remove_special"),
]
NUMERIC_MODE_OPTIONS = [
    ("保留小数位", "decimal"),
    ("百分比", "percent"),
    ("科学计数法", "scientific"),
]
FILL_OPTIONS = [
    ("均值（数值型）", "mean"),
    ("中位数（数值型）", "median"),
    ("众数", "mode"),
    ("填充0（数值型）", "zero"),
    ("向前填充", "ffill"),
    ("向后填充", "bfill"),
]
OUTLIER_OPTIONS = [
    ("仅标记异常值", "mark"),
    ("删除异常行", "remove"),
    ("截断到IQR边界", "clip"),
    ("替换为中位数", "median"),
]
DELETE_OPTIONS = [
    ("任一字段缺失即删除该记录", "any"),
    ("所有字段均缺失才删除该记录", "all"),
]
CORR_METHOD_OPTIONS = [("Pearson", "pearson"), ("Spearman", "spearman")]
BIN_METHOD_OPTIONS = [("等宽分箱", "width"), ("等频分箱", "frequency")]


# ---------------------------------------------------------------------------
# 应用状态
# ---------------------------------------------------------------------------

class AppState:
    def __init__(self):
        self.file_path = None
        self.sheet_names = []
        self.loaded = {}
        self.current_sheet = None
        self.df = None
        self.preview_rows = 5
        self.format_rules = []
        self.history = HistoryManager()

    def require_df(self):
        if self.df is None:
            print("请先在“数据导入”中导入数据。")
            return False
        return True


# ---------------------------------------------------------------------------
# 输入与校验工具
# ---------------------------------------------------------------------------

def ask(prompt):
    return input(prompt).strip()


def select_option(title, options, back_label="返回主菜单", allow_switch=True):
    """显示菜单并返回选中的索引（int），或 BACK / SWITCH。"""
    print(f"\n==== {title} ====")
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    print(f"  0. {back_label}")
    if allow_switch:
        print("  t. 直接切换到其他功能模块")
    while True:
        raw = ask("请输入编号: ").lower()
        if raw == "0":
            return BACK
        if raw == "t" and allow_switch:
            return SWITCH
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print("输入无效：请输入菜单中列出的编号。")


def ask_choice(title, options):
    """从 (显示名, 值) 列表中选择，返回对应的值（值可能为 None）。"""
    print(f"-- {title} --")
    for i, (label, _) in enumerate(options, 1):
        print(f"  {i}. {label}")
    while True:
        raw = ask("请输入编号: ")
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][1]
        print("输入无效：请输入列表中的编号。")


def ask_int(prompt, min_value=None, max_value=None, default=None):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：不能大于 {max_value}。")
            continue
        return value


def ask_text(prompt, allow_empty=False, default=None):
    while True:
        raw = ask(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_yes_no(prompt):
    while True:
        raw = ask(prompt).lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def _clean_path(raw):
    return raw.strip().strip('"').strip("'")


def ask_excel_path(prompt):
    """询问Excel文件路径并校验。"""
    while True:
        raw = _clean_path(ask(prompt))
        try:
            data_loader.validate_file_path(raw)
            return raw
        except data_loader.DataLoadError as exc:
            print(f"输入无效：{exc}")


def ask_mapping_path(prompt):
    """询问映射表文件路径（支持 xlsx/xls/csv）。"""
    while True:
        raw = _clean_path(ask(prompt))
        if not os.path.isfile(raw):
            print("输入无效：文件不存在。")
            continue
        if os.path.splitext(raw)[1].lower() not in (".xlsx", ".xls", ".csv"):
            print("输入无效：映射表仅支持 .xlsx / .xls / .csv 格式。")
            continue
        return raw


def ask_columns(df, prompt, numeric=False, multi=False, allow_empty=False):
    """询问字段（支持编号或字段名，多个用逗号分隔），始终返回列表。"""
    cols = list(df.columns)
    lookup = {str(c): c for c in cols}
    print("可选字段:")
    for i, c in enumerate(cols, 1):
        tag = "数值型" if pd.api.types.is_numeric_dtype(df[c]) else "非数值型"
        print(f"  {i}. {c} ({tag})")
    while True:
        raw = ask(prompt)
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        if not tokens:
            if allow_empty:
                return []
            print("输入不能为空，请重新输入。")
            continue
        if not multi and len(tokens) > 1:
            print("输入无效：此处只能选择一个字段。")
            continue
        chosen = []
        error = None
        for t in tokens:
            if t in lookup:
                c = lookup[t]
            elif t.isdigit() and 1 <= int(t) <= len(cols):
                c = cols[int(t) - 1]
            else:
                error = f"字段不存在: {t}"
                break
            if numeric and not pd.api.types.is_numeric_dtype(df[c]):
                error = f"字段 '{c}' 不是数值型字段，请重新选择。"
                break
            if c not in chosen:
                chosen.append(c)
        if error:
            print(f"输入无效：{error}")
            continue
        return chosen


def ask_delimiter(label):
    value = ask_choice(f"请选择{label}", DELIMITER_OPTIONS)
    if value is None:
        custom = ask_text("请输入自定义分隔符（输入 \\n 表示换行）: ")
        return custom.replace("\\n", "\n")
    return value


def ask_sheet_names(state):
    """询问要导入的工作表，支持编号/名称、逗号分隔与 all。"""
    print("可用工作表:")
    for i, n in enumerate(state.sheet_names, 1):
        print(f"  {i}. {n}")
    while True:
        raw = ask("请输入工作表编号或名称（逗号分隔，输入 all 表示全部）: ")
        if raw.lower() == "all":
            return list(state.sheet_names)
        names = []
        error = None
        for t in re.split(r"[,，]", raw):
            t = t.strip()
            if not t:
                continue
            if t in state.sheet_names:
                name = t
            elif t.isdigit() and 1 <= int(t) <= len(state.sheet_names):
                name = state.sheet_names[int(t) - 1]
            else:
                error = f"工作表不存在: {t}"
                break
            if name not in names:
                names.append(name)
        if error:
            print(f"输入无效：{error}")
            continue
        if not names:
            print("输入无效：未选择任何工作表。")
            continue
        return names


def show_df(df, limit=MAX_SHOW_ROWS):
    if df is None:
        print("（无数据）")
        return
    if len(df) > limit:
        print(df.head(limit).to_string(index=False))
        print(f"... 仅显示前 {limit} 行，共 {len(df)} 行")
    else:
        print(df.to_string(index=False))


def _format_value(v):
    if isinstance(v, float):
        return "NaN" if pd.isna(v) else f"{v:.6f}"
    return str(v)


def print_obj(obj, indent=0):
    pad = " " * indent
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, dict):
                print(f"{pad}{k}:")
                print_obj(v, indent + 2)
            elif isinstance(v, pd.DataFrame):
                print(f"{pad}{k}:")
                show_df(v)
            else:
                print(f"{pad}{k}: {_format_value(v)}")
    elif isinstance(obj, pd.DataFrame):
        show_df(obj)
    else:
        print(pad + _format_value(obj))


def commit_result(state, operation, new_df, summary):
    """展示处理结果，记录历史，并询问是否替换当前工作数据。"""
    print(f"\n[{operation}] {summary}")
    show_df(new_df)
    state.history.add(operation, summary, new_df)
    if ask_yes_no("是否将该结果设为当前工作数据？(y/n): "):
        state.df = new_df.reset_index(drop=True)
        print("已更新当前工作数据。")
    else:
        print("未修改当前工作数据（结果已记录到历史）。")


def maybe_save_rule(state, rule):
    """询问是否将该格式化操作加入导出格式化规则。"""
    if ask_yes_no("是否将该操作加入导出时的格式化规则？(y/n): "):
        state.format_rules.append(rule)
        print(f"已加入格式化规则，当前共 {len(state.format_rules)} 条。")


def switch_module():
    """直接切换到其他功能模块。"""
    print("\n==== 切换功能模块 ====")
    for i, (_, label) in enumerate(MODULES, 1):
        print(f"  {i}. {label}")
    print("  0. 返回主菜单")
    while True:
        raw = ask("请输入编号: ")
        if raw == "0":
            return "main"
        if raw.isdigit() and 1 <= int(raw) <= len(MODULES):
            return MODULES[int(raw) - 1][0]
        print("输入无效：请输入列表中的编号。")


def run_menu(state, title, actions):
    """通用子菜单循环。返回下一步目标模块关键字。"""
    while True:
        choice = select_option(title, [label for label, _ in actions])
        if choice == BACK:
            return "main"
        if choice == SWITCH:
            return switch_module()
        func = actions[choice][1]
        try:
            func(state)
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")


# ---------------------------------------------------------------------------
# 数据导入
# ---------------------------------------------------------------------------

def act_open_file(state):
    path = ask_excel_path("请输入Excel文件路径(.xlsx/.xls): ")
    sheets = data_loader.list_sheets(path)
    state.file_path = path
    state.sheet_names = sheets
    state.loaded = {}
    state.df = None
    state.current_sheet = None
    print(f"文件识别成功，共 {len(sheets)} 个工作表:")
    for i, name in enumerate(sheets, 1):
        print(f"  {i}. {name}")


def act_import_sheets(state):
    if not state.file_path:
        print("请先执行“打开Excel文件并识别工作表”。")
        return
    names = ask_sheet_names(state)
    loaded = data_loader.load_sheets(state.file_path, names)
    state.loaded.update(loaded)
    state.current_sheet = names[0]
    state.df = state.loaded[names[0]].copy()
    for n in names:
        df = loaded[n]
        print(f"已导入工作表 '{n}'：{len(df)} 行 × {df.shape[1]} 列")
    print(f"当前工作表: {state.current_sheet}")


def act_switch_sheet(state):
    if not state.loaded:
        print("尚未导入任何工作表。")
        return
    name = ask_choice("请选择当前工作表", [(n, n) for n in state.loaded])
    state.current_sheet = name
    state.df = state.loaded[name].copy()
    print(f"当前工作表已切换为: {name}")


def act_metadata(state):
    if not state.require_df():
        return
    meta = data_loader.get_metadata(state.df)
    print(f"\n工作表 '{state.current_sheet}' 元数据：")
    print(meta.to_string(index=False))


def act_preview(state):
    if not state.require_df():
        return
    n = ask_int(f"请输入预览行数(默认 {state.preview_rows}): ", 1, None,
                default=state.preview_rows)
    show_df(data_loader.preview_data(state.df, n), limit=n)


def act_set_preview(state):
    state.preview_rows = ask_int("请输入默认预览行数(1-1000): ", 1, 1000)
    print(f"默认预览行数已设置为 {state.preview_rows}。")


def menu_import(state):
    return run_menu(state, "数据导入", [
        ("打开Excel文件并识别工作表", act_open_file),
        ("导入指定工作表（支持多选，输入all批量导入）", act_import_sheets),
        ("切换当前工作表", act_switch_sheet),
        ("查看数据元数据", act_metadata),
        ("数据预览", act_preview),
        ("设置默认预览行数", act_set_preview),
    ])


# ---------------------------------------------------------------------------
# 数据格式操作
# ---------------------------------------------------------------------------

def act_row_to_column(state):
    if not state.require_df():
        return
    df = state.df
    key = ask_columns(df, "请选择聚合关键字段（编号或字段名）: ")[0]
    values = [v for v in ask_columns(df, "请选择值字段（多个用逗号分隔）: ", multi=True) if v != key]
    if not values:
        print("值字段不能为空，且不能仅为聚合关键字段。")
        return
    delimiter = ask_delimiter("记录之间的分隔符")
    connector = ask_text("字段之间的连接符（直接回车表示无）: ", allow_empty=True)
    prefix = ask_text("每个值的前缀（直接回车表示无）: ", allow_empty=True)
    suffix = ask_text("每个值的后缀（直接回车表示无）: ", allow_empty=True)
    result = data_processor.row_to_column(df, key, values, delimiter=delimiter,
                                          prefix=prefix, suffix=suffix,
                                          connector=connector)
    commit_result(state, "行转列", result,
                  f"聚合键={key}, 值字段={values}, 分隔符={delimiter!r}")


def act_column_to_row_join(state):
    if not state.require_df():
        return
    df = state.df
    values = ask_columns(df, "请选择需要合并的字段（多个用逗号分隔）: ", multi=True)
    delimiter = ask_delimiter("字段之间的分隔符")
    quote = ask_choice("请选择文本标记方式", QUOTE_OPTIONS)
    prefix = ask_text("每个值的前缀（直接回车表示无）: ", allow_empty=True)
    suffix = ask_text("每个值的后缀（直接回车表示无）: ", allow_empty=True)
    result = data_processor.column_to_row_join(df, values, delimiter=delimiter,
                                               prefix=prefix, suffix=suffix,
                                               quote=quote)
    commit_result(state, "列转行(逐行合并)", result,
                  f"字段={values}, 分隔符={delimiter!r}, 文本标记={quote}")


def act_column_to_row_melt(state):
    if not state.require_df():
        return
    df = state.df
    ids = ask_columns(df, "请选择标识字段（多个用逗号分隔，直接回车跳过）: ",
                      multi=True, allow_empty=True)
    values = [v for v in ask_columns(df, "请选择需要转为行的字段（多个用逗号分隔）: ",
                                     multi=True) if v not in ids]
    if not values:
        print("需要转换的字段不能为空。")
        return
    result = data_processor.column_to_row_melt(df, ids, values)
    commit_result(state, "列转行(逐列展开)", result,
                  f"标识字段={ids}, 转换字段={values}")


def act_enum_replace(state):
    if not state.require_df():
        return
    df = state.df
    column = ask_columns(df, "请选择需要替换枚举值的字段: ")[0]
    path = ask_mapping_path("请输入映射表路径(首列原值、次列新值，首行为表头): ")
    mapping = data_processor.load_mapping_file(path)
    print(f"已读取映射关系 {len(mapping)} 条。")
    result = data_processor.replace_enum(df, column, mapping)
    commit_result(state, "枚举值替换", result, f"字段={column}, 映射表={path}")
    maybe_save_rule(state, {"type": "enum", "column": column, "mapping": mapping})


def act_numeric_format(state):
    if not state.require_df():
        return
    df = state.df
    column = ask_columns(df, "请选择需要格式化的数值字段: ", numeric=True)[0]
    mode = ask_choice("请选择数值格式化方式", NUMERIC_MODE_OPTIONS)
    decimals = ask_int("请输入小数位数(0-10，默认2): ", 0, 10, default=2)
    result = data_processor.format_numeric(df, column, mode, decimals)
    commit_result(state, "数值格式化", result,
                  f"字段={column}, 方式={mode}, 小数位={decimals}")
    maybe_save_rule(state, {"type": "numeric", "column": column,
                            "mode": mode, "decimals": decimals})


def act_date_format(state):
    if not state.require_df():
        return
    df = state.df
    column = ask_columns(df, "请选择需要标准化的日期字段: ")[0]
    fmt = ask_choice("请选择日期输出格式", DATE_FORMAT_OPTIONS)
    if fmt is None:
        fmt = ask_text("请输入自定义日期格式（如 %Y-%m-%d）: ")
    result = data_processor.standardize_dates(df, column, fmt)
    commit_result(state, "日期标准化", result, f"字段={column}, 格式={fmt}")
    maybe_save_rule(state, {"type": "date", "column": column, "format": fmt})


def act_string_process(state):
    if not state.require_df():
        return
    df = state.df
    column = ask_columns(df, "请选择需要处理的文本字段: ")[0]
    mode = ask_choice("请选择字符串处理方式", STRING_MODE_OPTIONS)
    result = data_processor.process_strings(df, column, mode)
    commit_result(state, "字符串处理", result, f"字段={column}, 模式={mode}")
    maybe_save_rule(state, {"type": "string", "column": column, "mode": mode})


def menu_format(state):
    return run_menu(state, "数据格式操作", [
        ("行转列（按关键字段聚合）", act_row_to_column),
        ("列转行（逐行合并，支持文本标记）", act_column_to_row_join),
        ("列转行（逐列展开为字段/值）", act_column_to_row_melt),
        ("枚举值替换（使用映射表）", act_enum_replace),
        ("数值格式化（小数位/百分比/科学计数法）", act_numeric_format),
        ("日期标准化", act_date_format),
        ("字符串处理（大小写/空格/特殊字符）", act_string_process),
    ])


# ---------------------------------------------------------------------------
# 数据内容清洗
# ---------------------------------------------------------------------------

def act_missing_stats(state):
    if not state.require_df():
        return
    df = state.df
    by_field = data_processor.missing_by_field(df)
    by_record = data_processor.missing_by_record(df)
    print("\n按字段统计缺失值：")
    show_df(by_field)
    print(f"\n按记录统计缺失值：总记录数 {len(df)}，存在缺失的记录数 {len(by_record)}")
    if len(by_record):
        show_df(by_record)
    state.history.add("缺失值统计", f"总记录 {len(df)}，缺失记录 {len(by_record)}", by_field)


def act_delete_missing(state):
    if not state.require_df():
        return
    df = state.df
    how = ask_choice("请选择删除方式", DELETE_OPTIONS)
    subset = ask_columns(df, "请选择参与判断的字段（多个用逗号分隔，直接回车表示全部字段）: ",
                         multi=True, allow_empty=True)
    result = data_processor.delete_missing(df, how=how, subset=subset or None)
    print(f"删除前 {len(df)} 行，删除后 {len(result)} 行。")
    commit_result(state, "删除缺失值", result,
                  f"方式={how}, 字段={subset or '全部'}")


def act_fill_missing(state):
    if not state.require_df():
        return
    df = state.df
    column = ask_columns(df, "请选择需要填充的字段: ")[0]
    method = ask_choice("请选择填充方法", FILL_OPTIONS)
    result = data_processor.handle_missing_values_fill(df, column, method)
    commit_result(state, "填充缺失值", result, f"字段={column}, 方法={method}")


def act_iqr_detect(state):
    if not state.require_df():
        return
    df = state.df
    column = ask_columns(df, "请选择需要检测异常值的数值字段: ", numeric=True)[0]
    lower, upper, q1, q3 = analysis.iqr_bounds(df[column])
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"\nQ1={q1:.4f}, Q3={q3:.4f}, 下界={lower:.4f}, 上界={upper:.4f}")
    print(f"检测到异常值 {len(outliers)} 条：")
    show_df(outliers)
    state.history.add("IQR异常值检测",
                      f"字段={column}, 异常值数量={len(outliers)}", outliers)


def act_outlier_handle(state):
    if not state.require_df():
        return
    df = state.df
    column = ask_columns(df, "请选择需要处理异常值的数值字段: ", numeric=True)[0]
    action = ask_choice("请选择异常值处理方式", OUTLIER_OPTIONS)
    result = data_processor.handle_outliers(df, column, action)
    commit_result(state, "异常值处理", result, f"字段={column}, 方式={action}")


def act_zscore(state):
    if not state.require_df():
        return
    df = state.df
    column = ask_columns(df, "请选择需要Z-score标准化的数值字段: ", numeric=True)[0]
    result = data_processor.zscore_normalize(df, column)
    commit_result(state, "Z-score标准化", result,
                  f"字段={column}, 新增列={column}_zscore")


def menu_clean(state):
    return run_menu(state, "数据内容清洗", [
        ("缺失值统计（按字段与记录）", act_missing_stats),
        ("删除缺失值", act_delete_missing),
        ("填充缺失值", act_fill_missing),
        ("IQR异常值检测", act_iqr_detect),
        ("异常值处理（标记/删除/截断/替换）", act_outlier_handle),
        ("Z-score标准化", act_zscore),
    ])


# ---------------------------------------------------------------------------
# 统计分析
# ---------------------------------------------------------------------------

def act_descriptive(state):
    if not state.require_df():
        return
    df = state.df
    column = ask_columns(df, "请选择需要统计的字段: ")[0]
    stats = analysis.get_descriptive_stats(df, column)
    print(f"\n字段 '{column}' 描述性统计：")
    print_obj(stats)
    state.history.add("描述性统计", f"字段={column}", stats)


def act_frequency(state):
    if not state.require_df():
        return
    df = state.df
    column = ask_columns(df, "请选择数值字段: ", numeric=True)[0]
    bins = ask_int("请输入分箱数量(默认10): ", 1, 200, default=10)
    method = ask_choice("请选择分箱方式", BIN_METHOD_OPTIONS)
    table = analysis.frequency_distribution(df, column, bins, method)
    print(f"\n字段 '{column}' 频数分布：")
    show_df(table)
    state.history.add("频数分布", f"字段={column}, 分箱数={bins}, 方式={method}", table)


def act_correlation(state):
    if not state.require_df():
        return
    df = state.df
    cols = ask_columns(df, "请选择两个及以上数值字段（逗号分隔）: ", numeric=True, multi=True)
    if len(cols) < 2:
        print("输入无效：至少需要选择两个数值字段。")
        return
    method = ask_choice("请选择相关系数方法", CORR_METHOD_OPTIONS)
    matrix = analysis.correlation_matrix(df, cols, method)
    print(f"\n相关系数矩阵（{method}）：")
    print(matrix.round(4).to_string())
    state.history.add("相关系数分析", f"字段={cols}, 方法={method}", matrix)


def menu_stats(state):
    return run_menu(state, "统计分析", [
        ("描述性统计", act_descriptive),
        ("数值字段频数分布（等宽/等频分箱）", act_frequency),
        ("字段相关系数（Pearson/Spearman）", act_correlation),
    ])


# ---------------------------------------------------------------------------
# 数据拆分与导出
# ---------------------------------------------------------------------------

def act_split_preview(state):
    if not state.require_df():
        return
    df = state.df
    field = ask_columns(df, "请选择拆分依据的分类字段: ")[0]
    groups = exporter.split_by_field(df, field)
    print(f"\n按字段 '{field}' 拆分，共 {len(groups)} 组：")
    for name, sub in groups.items():
        print(f"  工作表 '{name}': {len(sub)} 行")


def act_export_split(state):
    if not state.require_df():
        return
    df = state.df
    field = ask_columns(df, "请选择拆分依据的分类字段: ")[0]
    output_dir = ask_text("请输入输出目录(默认 ./输出结果): ", allow_empty=True,
                          default="./输出结果")
    base_name = ask_text("请输入文件名前缀(默认 拆分结果): ", allow_empty=True,
                         default="拆分结果")
    apply_rules = False
    if state.format_rules:
        apply_rules = ask_yes_no(
            f"导出时是否应用已配置的 {len(state.format_rules)} 条格式化规则？(y/n): ")
    rules = state.format_rules if apply_rules else None
    paths = exporter.export_split(df, field, output_dir, base_name, rules=rules)
    print(f"导出完成，共生成 {len(paths)} 个文件：")
    for p in paths:
        print(f"  {p}")
    state.history.add("数据拆分导出",
                      f"字段={field}, 文件数={len(paths)}, 应用格式规则={apply_rules}",
                      pd.DataFrame({"文件路径": paths}))


def act_view_rules(state):
    if not state.format_rules:
        print("当前没有已配置的格式化规则。")
        return
    print("当前格式化规则：")
    for i, rule in enumerate(state.format_rules, 1):
        detail = {k: v for k, v in rule.items() if k not in ("mapping",)}
        if "mapping" in rule:
            detail["mapping"] = f"{len(rule['mapping'])} 条映射"
        print(f"  {i}. {detail}")
    if ask_yes_no("是否清空所有格式化规则？(y/n): "):
        state.format_rules = []
        print("已清空格式化规则。")


def menu_export(state):
    return run_menu(state, "数据拆分与导出", [
        ("按字段拆分预览", act_split_preview),
        ("按字段拆分并导出为独立Excel文件", act_export_split),
        ("查看 / 清空格式化规则", act_view_rules),
    ])


# ---------------------------------------------------------------------------
# 历史记录管理
# ---------------------------------------------------------------------------

def act_history_list(state):
    brief = state.history.brief()
    if not brief:
        print("暂无历史记录。")
        return
    print(pd.DataFrame(brief).to_string(index=False))


def act_history_detail(state):
    if len(state.history) == 0:
        print("暂无历史记录。")
        return
    idx = ask_int(f"请输入历史序号(1-{len(state.history)}): ", 1, len(state.history))
    rec = state.history.get(idx)
    print(f"\n序号 {rec['序号']} | {rec['时间']} | {rec['操作']} | {rec['摘要']}")
    result = rec["结果"]
    if result is None:
        print("（无结果内容）")
    elif isinstance(result, pd.DataFrame):
        show_df(result)
    elif isinstance(result, dict):
        print_obj(result)
    else:
        print(result)


def act_history_save(state):
    path = ask_text("请输入保存路径(默认 history.json): ", default="history.json")
    count = state.history.save(path)
    print(f"已保存 {count} 条历史记录到 {os.path.abspath(path)}")


def act_history_load(state):
    path = ask_text("请输入历史记录文件路径: ")
    try:
        count = state.history.load(path)
    except HistoryError as exc:
        print(f"加载失败：{exc}")
        return
    print(f"已加载 {count} 条历史记录。")


def act_history_clear(state):
    if ask_yes_no("确认清空所有历史记录？(y/n): "):
        state.history.clear()
        print("历史记录已清空。")


def menu_history(state):
    return run_menu(state, "历史记录管理", [
        ("查看历史记录列表", act_history_list),
        ("查看某条历史结果详情", act_history_detail),
        ("保存历史记录到文件", act_history_save),
        ("从文件加载历史记录", act_history_load),
        ("清空历史记录", act_history_clear),
    ])


# ---------------------------------------------------------------------------
# 主菜单与程序入口
# ---------------------------------------------------------------------------

def menu_main(state):
    labels = [label for _, label in MODULES]
    choice = select_option("主菜单", labels, back_label="退出程序", allow_switch=False)
    if choice == BACK:
        return "exit"
    return MODULES[choice][0]


MENU_FUNCS = {
    "import": menu_import,
    "format": menu_format,
    "clean": menu_clean,
    "stats": menu_stats,
    "export": menu_export,
    "history": menu_history,
}


def main():
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具。")
    target = "main"
    try:
        while target != "exit":
            if target == "main":
                target = menu_main(state)
            else:
                target = MENU_FUNCS[target](state)
    except (EOFError, KeyboardInterrupt):
        print("\n程序已退出。")
        return
    print("感谢使用，再见！")
