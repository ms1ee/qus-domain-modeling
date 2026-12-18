"""Interactive command-line interface and menu system."""
import math
import os
from functools import partial

from . import analysis, data_io, exporter
from . import data_processor as dp
from .state import HistoryManager

NAV_HINT = "（0 返回上级，m 返回主菜单，q 退出程序）"
NEED_DATA_HINT = "请先在【数据导入】中导入Excel数据。"

ROW_CONNECTORS = [("逗号 ,", ","), ("分号 ;", ";"), ("竖线 |", "|"), ("空格", " "), ("换行", "\n")]
QUOTE_OPTIONS = [("不加标记", "none"), ("单引号 'text'", "single"), ('双引号 "text"', "double")]
NUMERIC_FORMAT_OPTIONS = [("普通小数", "fixed"), ("百分比", "percent"), ("科学计数法", "scientific")]
DATE_OPTIONS = [
    ("ISO 8601 日期 (YYYY-MM-DD)", "date"),
    ("ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)", "datetime"),
]
STRING_OPTIONS = [
    ("转为大写", "upper"),
    ("转为小写", "lower"),
    ("首字母大写", "title"),
    ("去除所有空格", "strip_spaces"),
    ("过滤特殊字符", "filter_special"),
]
FILL_OPTIONS = [("均值", "mean"), ("中位数", "median"), ("众数", "mode"), ("自定义数值", "custom")]
DELETE_OPTIONS = [("任一字段缺失即删除 (any)", "any"), ("全部字段缺失才删除 (all)", "all")]
OUTLIER_OPTIONS = [("标记异常值（新增标记字段）", "mark"), ("替换为IQR边界值", "replace")]
BIN_OPTIONS = [("等宽分箱", "width"), ("等频分箱", "frequency")]
CORR_OPTIONS = [("Pearson", "pearson"), ("Spearman", "spearman")]
CSV_DELIMITER_OPTIONS = [("逗号 ,", ","), ("分号 ;", ";"), ("制表符", "\t"), ("竖线 |", "|")]
EXCEL_MODE_OPTIONS = [
    ("每个取值输出为独立Excel文件（工作表名为取值）", "separate"),
    ("所有取值输出到同一工作簿的不同工作表", "workbook"),
]


class BackToMain(Exception):
    """User asked to return to the main menu."""


class QuitApp(Exception):
    """User asked to quit the program."""


class Session:
    """Holds the state shared across all menus."""

    def __init__(self):
        self.file_path = None
        self.sheets = {}
        self.sheet_name = None
        self.df = None
        self.rules = []  # list of (description, callable(df) -> df)
        self.preview_rows = 10
        self.history = HistoryManager()

    def record(self, operation, summary, result=None):
        self.history.add(operation, summary, result)


# ------------------------------------------------------------ input helpers

def print_title(text):
    print("\n" + "=" * 60)
    print(text)
    print("=" * 60)


def read_input(prompt):
    """Read a stripped line; handles global commands q / m."""
    try:
        text = input(prompt).strip()
    except EOFError:
        raise QuitApp()
    lowered = text.lower()
    if lowered == "q":
        raise QuitApp()
    if lowered == "m":
        raise BackToMain()
    return text


def ask_choice(prompt, low, high):
    while True:
        text = read_input(prompt)
        if text.isdigit() and low <= int(text) <= high:
            return int(text)
        print(f"输入无效，请输入 {low} 到 {high} 之间的数字。")


def ask_int(prompt, minimum=None, maximum=None, default=None):
    while True:
        text = read_input(prompt)
        if text == "" and default is not None:
            return default
        try:
            value = int(text)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入值不能小于 {minimum}。")
            continue
        if maximum is not None and value > maximum:
            print(f"输入值不能大于 {maximum}。")
            continue
        return value


def ask_float(prompt, minimum=None, exclusive_min=False):
    while True:
        text = read_input(prompt)
        try:
            value = float(text)
        except ValueError:
            print("输入无效，请输入数字。")
            continue
        if math.isnan(value) or math.isinf(value):
            print("输入无效，请输入有限的数字。")
            continue
        if minimum is not None:
            if exclusive_min and value <= minimum:
                print(f"输入值必须大于 {minimum}。")
                continue
            if not exclusive_min and value < minimum:
                print(f"输入值不能小于 {minimum}。")
                continue
        return value


def ask_text(prompt, allow_empty=False):
    while True:
        text = read_input(prompt)
        if text or allow_empty:
            return text
        print("输入不能为空，请重新输入。")


def ask_yes_no(prompt):
    while True:
        text = read_input(prompt + "（y/n）：").lower()
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y 或 n。")


def choose_option(prompt, options):
    print(prompt)
    for i, (label, _) in enumerate(options, 1):
        print(f"  {i}. {label}")
    index = ask_choice("请输入编号：", 1, len(options))
    return options[index - 1][1]


def _candidates(df, numeric_only):
    return [c for c in df.columns if not numeric_only or analysis.is_numeric_column(df[c])]


def ask_column(df, prompt, numeric_only=False):
    candidates = _candidates(df, numeric_only)
    if not candidates:
        raise ValueError("没有符合条件的字段。")
    by_name = {str(c): c for c in candidates}
    print("可选字段：")
    for i, c in enumerate(candidates, 1):
        print(f"  {i}. {c}")
    while True:
        text = read_input(f"{prompt}（输入编号或字段名）：")
        if text.isdigit() and 1 <= int(text) <= len(candidates):
            return candidates[int(text) - 1]
        if text in by_name:
            return by_name[text]
        print("字段无效，请输入列表中的编号或字段名。")


def ask_columns(df, prompt, numeric_only=False):
    candidates = _candidates(df, numeric_only)
    if not candidates:
        raise ValueError("没有符合条件的字段。")
    by_name = {str(c): c for c in candidates}
    print("可选字段：")
    for i, c in enumerate(candidates, 1):
        print(f"  {i}. {c}")
    while True:
        text = read_input(f"{prompt}（多个用英文逗号分隔）：")
        items = [t.strip() for t in text.replace("，", ",").split(",") if t.strip()]
        selected = []
        valid = bool(items)
        for item in items:
            if item.isdigit() and 1 <= int(item) <= len(candidates):
                col = candidates[int(item) - 1]
            elif item in by_name:
                col = by_name[item]
            else:
                valid = False
                break
            if col not in selected:
                selected.append(col)
        if valid and selected:
            return selected
        print("字段输入无效，请输入列表中的编号或字段名（多个用逗号分隔）。")


def parse_mapping(text):
    """Parse 'a=b,c=d' into a dict."""
    mapping = {}
    for item in text.replace("，", ",").split(","):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError(f"映射项 '{item}' 格式错误，应为 原值=新值。")
        key, value = item.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"映射项 '{item}' 的原值不能为空。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射规则不能为空。")
    return mapping


def guarded(action, session):
    """Run an action, printing Chinese error messages instead of crashing."""
    try:
        action(session)
    except (BackToMain, QuitApp):
        raise
    except Exception as exc:
        print(f"操作失败：{exc}")


def run_menu(session, title, items):
    """Generic submenu loop. items: list of (label, handler, needs_data)."""
    while True:
        print_title(f"{title} {NAV_HINT}")
        for i, item in enumerate(items, 1):
            print(f"  {i}. {item[0]}")
        print("  0. 返回主菜单")
        choice = ask_choice("请选择操作：", 0, len(items))
        if choice == 0:
            return
        _, handler, needs_data = items[choice - 1]
        if needs_data and session.df is None:
            print(NEED_DATA_HINT)
            continue
        guarded(handler, session)


def print_stats(stats):
    for key, value in stats.items():
        if isinstance(value, dict):
            print(f"{key}:")
            for k, v in value.items():
                if key == "frequencies":
                    print(f"    {k}: {v:.2%}")
                else:
                    print(f"    {k}: {v}")
        else:
            print(f"{key}: {value}")


def commit(session, operation, summary, new_df, rule=None):
    """Replace the working DataFrame, record history and optionally register a format rule."""
    session.df = new_df.reset_index(drop=True)
    if rule is not None:
        session.rules.append((f"{operation}: {summary}", rule))
    session.record(operation, summary, session.df)
    print(f"操作完成：当前数据 {len(session.df)} 行 × {len(session.df.columns)} 列。")


def make_formatter(rules):
    def apply(df):
        for _, rule in rules:
            df = rule(df)
        return df
    return apply


# ------------------------------------------------------------ data import

def act_import(s):
    path = ask_text("请输入Excel文件路径（.xlsx/.xls）：").strip('"')
    if not data_io.is_supported_file(path):
        raise ValueError("文件不存在或格式不是 .xlsx/.xls。")
    names = data_io.list_sheet_names(path)
    print(f"检测到 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    text = ask_text("请输入要导入的工作表编号或名称（多个用逗号分隔，输入 all 导入全部）：")
    if text.lower() == "all":
        selected = list(names)
    else:
        selected = []
        for item in text.split(","):
            item = item.strip()
            if item.isdigit() and 1 <= int(item) <= len(names):
                selected.append(names[int(item) - 1])
            elif item in names:
                selected.append(item)
            else:
                raise ValueError(f"工作表 '{item}' 不存在。")
    sheets = data_io.read_workbook(path, selected)
    first = selected[0]
    s.file_path = path
    s.sheets = sheets
    s.sheet_name = first
    s.df = sheets[first].copy()
    s.rules = []
    s.record("数据导入", f"{os.path.basename(path)} 工作表：{', '.join(selected)}", s.df)
    print(f"导入成功，当前工作表：{first}（{len(s.df)} 行，{len(s.df.columns)} 列）")


def act_switch_sheet(s):
    names = list(s.sheets.keys())
    print("已导入的工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}" + ("  (当前)" if name == s.sheet_name else ""))
    index = ask_choice("请选择工作表编号：", 1, len(names))
    target = names[index - 1]
    s.sheets[s.sheet_name] = s.df
    s.sheet_name = target
    s.df = s.sheets[target].copy()
    print(f"已切换到工作表：{target}")


def act_metadata(s):
    print(data_io.column_metadata(s.df).to_string(index=False))


def act_preview(s):
    print(data_io.preview(s.df, s.preview_rows).to_string())


def act_set_preview(s):
    s.preview_rows = ask_int("请输入预览行数（默认10）：", 1, 1000, default=10)
    print(f"预览行数已设置为 {s.preview_rows}。")


def menu_import(s):
    run_menu(s, "数据导入", [
        ("导入Excel文件（单个或批量工作表）", act_import, False),
        ("切换当前工作表", act_switch_sheet, True),
        ("查看数据元数据", act_metadata, True),
        ("数据预览", act_preview, True),
        ("设置预览行数", act_set_preview, False),
    ])


# ------------------------------------------------------ format operations

def act_row_to_column(s):
    key = ask_column(s.df, "请选择聚合键字段")
    value = ask_column(s.df, "请选择需要聚合的值字段")
    connector = choose_option("请选择分隔连接符：", ROW_CONNECTORS)
    prefix = ask_text("请输入前缀文本（可留空）：", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可留空）：", allow_empty=True)
    result = dp.row_to_column(s.df, key, value, connector, prefix, suffix)
    commit(s, "行转列", f"键={key}, 值={value}, 连接符={connector!r}", result)


def act_column_to_row(s):
    column = ask_column(s.df, "请选择需要按逗号拆分为多行的字段")
    prefix = ask_text("请输入前缀文本（可留空）：", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可留空）：", allow_empty=True)
    quote = choose_option("请选择文本标记方式：", QUOTE_OPTIONS)
    result = dp.column_to_row(s.df, column, prefix, suffix, quote)
    commit(s, "列转行", f"字段={column}, 标记={quote}", result)


def act_replace_enum(s):
    column = ask_column(s.df, "请选择需要替换枚举值的字段")
    print("请输入映射规则，格式：原值=新值，多个用英文逗号分隔，例如 M=男,F=女")
    mapping = parse_mapping(ask_text("映射规则："))
    commit(s, "枚举值替换", f"{column}: {mapping}",
           dp.replace_enum(s.df, column, mapping),
           rule=partial(dp.replace_enum, column=column, mapping=mapping))


def act_format_numeric(s):
    column = ask_column(s.df, "请选择数值字段", numeric_only=True)
    decimals = ask_int("请输入小数位数（0-10，默认2）：", 0, 10, default=2)
    mode = choose_option("请选择数值格式：", NUMERIC_FORMAT_OPTIONS)
    commit(s, "数值格式化", f"{column}, 小数位={decimals}, 格式={mode}",
           dp.format_numeric(s.df, column, decimals, mode),
           rule=partial(dp.format_numeric, column=column, decimals=decimals, mode=mode))


def act_standardize_dates(s):
    column = ask_column(s.df, "请选择日期字段")
    fmt = choose_option("请选择日期格式：", DATE_OPTIONS)
    commit(s, "日期标准化", f"{column}, 格式={fmt}",
           dp.standardize_dates(s.df, column, fmt),
           rule=partial(dp.standardize_dates, column=column, fmt=fmt))


def act_string_process(s):
    column = ask_column(s.df, "请选择字段")
    mode = choose_option("请选择字符串处理模式：", STRING_OPTIONS)
    commit(s, "字符串处理", f"{column}, 模式={mode}",
           dp.string_process(s.df, column, mode),
           rule=partial(dp.string_process, column=column, mode=mode))


def menu_format(s):
    run_menu(s, "数据格式操作", [
        ("行转列（聚合）", act_row_to_column, True),
        ("列转行（逗号拆分为多行）", act_column_to_row, True),
        ("枚举值替换", act_replace_enum, True),
        ("数值格式化", act_format_numeric, True),
        ("日期标准化（ISO 8601）", act_standardize_dates, True),
        ("字符串处理", act_string_process, True),
    ])


# ------------------------------------------------------------- cleaning

def act_missing_stats(s):
    info = dp.missing_summary(s.df)
    print(f"总记录数：{info['total_records']}")
    print(f"含缺失值的记录数：{info['records_with_missing']}")
    print(f"完整记录数：{info['complete_records']}")
    print(f"含缺失值记录占比：{info['missing_ratio']:.2%}")
    s.record("缺失值统计", f"含缺失记录 {info['records_with_missing']} 条")


def act_delete_missing(s):
    how = choose_option("请选择删除规则：", DELETE_OPTIONS)
    result = dp.delete_missing(s.df, how)
    removed = len(s.df) - len(result)
    commit(s, "删除缺失值", f"规则={how}, 删除 {removed} 条记录", result)


def act_fill_missing(s):
    column = ask_column(s.df, "请选择需要填充的数值字段", numeric_only=True)
    method = choose_option("请选择填充方式：", FILL_OPTIONS)
    if method == "custom":
        value = ask_float("请输入自定义填充值：")
        method = f"custom:{value}"
    commit(s, "缺失值填充", f"{column} 使用 {method}",
           dp.handle_missing_values_fill(s.df, column, method))


def act_iqr(s):
    column = ask_column(s.df, "请选择数值字段进行IQR异常值检测", numeric_only=True)
    lower, upper = analysis.iqr_bounds(s.df[column])
    outliers = analysis.detect_outliers_iqr(s.df, column)
    print(f"IQR 下界：{lower:.4f}，上界：{upper:.4f}")
    print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / len(s.df):.2%}）")
    if len(outliers):
        print(outliers.head(s.preview_rows).to_string())
    s.record("IQR异常值检测", f"{column}: {len(outliers)} 个异常值")


def act_handle_outliers(s):
    column = ask_column(s.df, "请选择数值字段", numeric_only=True)
    action = choose_option("请选择异常值处理方式：", OUTLIER_OPTIONS)
    commit(s, "异常值处理", f"{column}, 方式={action}",
           dp.handle_outliers(s.df, column, action))


def act_zscore(s):
    column = ask_column(s.df, "请选择数值字段进行Z-score标准化", numeric_only=True)
    threshold = ask_float("请输入Z-score异常阈值（如 3）：", minimum=0, exclusive_min=True)
    result = analysis.zscore_normalize(s.df, column, threshold)
    flag = f"{column}_zscore_outlier"
    print(f"Z-score 异常值数量（|z| > {threshold}）：{int(result[flag].sum())}")
    commit(s, "Z-score标准化", f"{column}, 阈值={threshold}", result)


def menu_cleaning(s):
    run_menu(s, "数据内容清洗", [
        ("缺失值统计（记录维度）", act_missing_stats, True),
        ("删除缺失值记录", act_delete_missing, True),
        ("缺失值填充（数值字段）", act_fill_missing, True),
        ("IQR异常值检测", act_iqr, True),
        ("异常值处理（标记/替换）", act_handle_outliers, True),
        ("Z-score标准化与异常标记", act_zscore, True),
    ])


# ------------------------------------------------------------- statistics

def act_descriptive(s):
    scope = choose_option("请选择统计范围：", [("单个字段", "one"), ("全部字段", "all")])
    if scope == "one":
        columns = [ask_column(s.df, "请选择字段")]
    else:
        columns = list(s.df.columns)
    for col in columns:
        try:
            stats = analysis.get_descriptive_stats(s.df, col)
        except ValueError as exc:
            print(f"字段 {col}：{exc}")
            continue
        kind = "分类型" if "counts" in stats else "数值型"
        print_title(f"字段：{col}（{kind}）")
        print_stats(stats)
    s.record("描述性统计", f"范围={scope}, 字段数={len(columns)}")


def act_distribution(s):
    column = ask_column(s.df, "请选择数值字段", numeric_only=True)
    method = choose_option("请选择分箱方式：", BIN_OPTIONS)
    bins = ask_int("请输入分箱数（2-100，默认10）：", 2, 100, default=10)
    table = analysis.frequency_distribution(s.df, column, bins, method)
    print(table.to_string(index=False))
    s.record("频数分布", f"{column}, 方式={method}, 分箱数={bins}")


def act_correlation(s):
    columns = ask_columns(s.df, "请选择参与相关分析的数值字段（至少2个）", numeric_only=True)
    method = choose_option("请选择相关系数方法：", CORR_OPTIONS)
    matrix = analysis.correlation_matrix(s.df, columns, method)
    print(matrix.round(4).to_string())
    s.record("相关系数", f"{method}: {', '.join(map(str, columns))}")


def menu_statistics(s):
    run_menu(s, "统计分析", [
        ("描述性统计", act_descriptive, True),
        ("数值字段频数分布", act_distribution, True),
        ("相关系数分析", act_correlation, True),
    ])


# ------------------------------------------------------- split and export

def ask_split_groups(s):
    field = ask_column(s.df, "请选择拆分字段（分类字段）")
    if analysis.is_numeric_column(s.df[field]) and not analysis.is_categorical_column(s.df[field]):
        print("提示：该字段为数值型且取值较多，建议选择分类字段进行拆分。")
    groups = exporter.split_by_field(s.df, field)
    print(f"共拆分为 {len(groups)} 组：")
    for name, group in groups.items():
        print(f"  {name}: {len(group)} 行")
    return field, groups


def ask_apply_rules(s):
    if not s.rules:
        print("当前没有已配置的格式化规则，将不应用格式化。")
        return None
    print("已配置的格式化规则：")
    for desc, _ in s.rules:
        print(f"  - {desc}")
    if ask_yes_no("导出时是否应用以上格式化规则"):
        return make_formatter(s.rules)
    return None


def ask_output_dir():
    text = ask_text("请输入输出目录（默认 output，可留空）：", allow_empty=True).strip('"')
    return text or "output"


def act_split_preview(s):
    ask_split_groups(s)


def act_export_excel(s):
    field, groups = ask_split_groups(s)
    mode = choose_option("请选择Excel导出方式：", EXCEL_MODE_OPTIONS)
    formatter = ask_apply_rules(s)
    out_dir = ask_output_dir()
    if mode == "separate":
        paths = exporter.export_split_excel(groups, out_dir, formatter)
    else:
        path = os.path.join(out_dir, f"split_by_{exporter.sanitize_name(field, None, 60)}.xlsx")
        paths = [exporter.export_split_workbook(groups, path, formatter)]
    s.record("Excel导出", f"字段={field}, 方式={mode}, 文件数={len(paths)}")
    for p in paths:
        print(f"已导出：{p}")


def _ask_encoding():
    while True:
        text = ask_text("请输入CSV编码（默认 utf-8-sig，可留空）：", allow_empty=True) or "utf-8-sig"
        try:
            return exporter.validate_encoding(text)
        except ValueError as exc:
            print(f"{exc}，请重新输入。")


def act_export_csv(s):
    field, groups = ask_split_groups(s)
    delimiter = choose_option("请选择CSV分隔符：", CSV_DELIMITER_OPTIONS)
    encoding = _ask_encoding()
    formatter = ask_apply_rules(s)
    out_dir = ask_output_dir()
    paths = exporter.export_csv_groups(groups, out_dir, delimiter, encoding, formatter)
    s.record("CSV导出", f"字段={field}, 文件数={len(paths)}, 编码={encoding}")
    for p in paths:
        print(f"已导出：{p}")


def menu_export(s):
    run_menu(s, "数据拆分与导出", [
        ("按字段拆分预览", act_split_preview, True),
        ("导出为Excel", act_export_excel, True),
        ("批量导出为CSV", act_export_csv, True),
    ])


# ----------------------------------------------------------------- history

def act_history_list(s):
    s.history.display()


def act_history_view(s):
    rid = ask_int("请输入历史记录编号：", 1)
    df = s.history.load_result(rid)
    print(f"记录 {rid} 结果（{len(df)} 行 × {len(df.columns)} 列）：")
    print(data_io.preview(df, s.preview_rows).to_string())


def act_history_load(s):
    rid = ask_int("请输入要加载的历史记录编号：", 1)
    df = s.history.load_result(rid)
    s.df = df.copy()
    s.rules = []
    s.record("加载历史结果", f"记录 {rid}", s.df)
    print(f"已将历史记录 {rid} 加载为当前数据（{len(df)} 行，{len(df.columns)} 列）。")


def act_history_save(s):
    note = ask_text("请输入结果说明（可留空）：", allow_empty=True) or "当前结果"
    s.record("手动保存", note, s.df)
    print("当前结果已保存到历史记录。")


def act_history_export(s):
    rid = ask_int("请输入要导出的历史记录编号：", 1)
    df = s.history.load_result(rid)
    path = ask_text("请输入导出Excel文件路径（.xlsx）：").strip('"')
    if not path.lower().endswith(".xlsx"):
        raise ValueError("导出路径必须以 .xlsx 结尾。")
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    df.to_excel(path, index=False, engine="openpyxl")
    print(f"已导出到：{path}")


def menu_history(s):
    run_menu(s, "历史记录", [
        ("查看历史记录列表", act_history_list, False),
        ("查看历史结果预览", act_history_view, False),
        ("加载历史结果为当前数据", act_history_load, False),
        ("保存当前结果到历史", act_history_save, True),
        ("导出历史结果为Excel", act_history_export, False),
    ])


# -------------------------------------------------------------- main menu

def main_menu(session):
    handlers = {
        1: menu_import,
        2: menu_format,
        3: menu_cleaning,
        4: menu_statistics,
        5: menu_export,
        6: menu_history,
    }
    while True:
        print_title("主菜单（任意子菜单中输入 q 退出程序，m 返回主菜单）")
        print("  1. 数据导入")
        print("  2. 数据格式操作")
        print("  3. 数据内容清洗")
        print("  4. 统计分析")
        print("  5. 数据拆分与导出")
        print("  6. 历史记录")
        print("  0. 退出程序")
        choice = ask_choice("请选择功能：", 0, 6)
        if choice == 0:
            raise QuitApp()
        try:
            handlers[choice](session)
        except BackToMain:
            continue


def run():
    """Program entry point."""
    session = Session()
    print("欢迎使用命令行数据预处理与分析工具")
    while True:
        try:
            main_menu(session)
        except BackToMain:
            continue
        except QuitApp:
            print("再见！")
            return
