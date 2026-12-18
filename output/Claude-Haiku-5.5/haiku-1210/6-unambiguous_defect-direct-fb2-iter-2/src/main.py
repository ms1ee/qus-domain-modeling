"""Interactive command-line entry point of the data preprocessing and analysis tool."""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd  # noqa: E402

from analysis import (  # noqa: E402
    correlation_matrix,
    detect_outliers_iqr,
    detect_outliers_zscore,
    frequency_distribution,
    get_descriptive_stats,
    iqr_bounds,
    outlier_mask,
    zscore_normalize,
)
from data_io import (  # noqa: E402
    get_metadata,
    list_sheet_names,
    read_worksheets,
    validate_excel_path,
)
from data_processor import (  # noqa: E402
    FILL_METHODS,
    NUMERIC_FORMAT_MODES,
    apply_rule,
    column_to_row,
    delete_missing,
    describe_rule,
    handle_missing_values_fill,
    handle_outliers,
    load_mapping_file,
    missing_statistics,
    row_to_column,
    text_join,
)
from exporter import (  # noqa: E402
    export_csv_batch,
    export_excel,
    sanitize_sheet_name,
    split_by_column,
)
from state import HistoryManager, to_jsonable  # noqa: E402
from utils import (  # noqa: E402
    GLOBAL_COMMAND_HELP,
    ExitSignal,
    NavigationSignal,
    print_df,
    print_error,
    prompt_choice,
    prompt_column,
    prompt_columns,
    prompt_float,
    prompt_int,
    prompt_option,
    prompt_sheet_selection,
    prompt_text,
    prompt_yes_no,
    unescape,
)

MAIN_MENU = ["数据导入", "数据格式操作", "数据内容清洗", "统计分析", "数据拆分与导出", "历史记录"]
DELIMITER_OPTIONS = ["自动识别（逗号/分号/空格/Tab）", "逗号", "分号", "空格", "Tab"]
DELIMITER_VALUES = [None, ",", ";", " ", "\t"]
QUOTE_OPTIONS = ["不加引号", "双引号", "单引号", "按需加引号"]
QUOTE_VALUES = ["none", "double", "single", "as_needed"]
STRING_OPTIONS = ["转为大写", "转为小写", "首字母大写", "去除所有空格", "过滤特殊字符", "去除首尾空格并合并连续空格"]
STRING_VALUES = ["upper", "lower", "title", "remove_spaces", "filter_special", "trim"]
FILL_KEYS = list(FILL_METHODS.keys())


class Session:
    """Holds all state shared by menus: sheets, active sheet, rules and history."""

    def __init__(self):
        self.file_path = None
        self.sheets = {}
        self.current = None
        self.rules = []
        self.preview_rows = 10
        self.history = HistoryManager()

    @property
    def df(self):
        if self.current is None:
            return None
        return self.sheets.get(self.current)

    def set_working(self, name, df):
        self.sheets[name] = df
        self.current = name

    def replace_current(self, df):
        self.sheets[self.current] = df

    def unique_sheet_name(self, base):
        name = base
        index = 1
        while name in self.sheets:
            index += 1
            name = f"{base}_{index}"
        return name


def require_data(session):
    if session.df is None:
        print_error("当前没有可用数据，请先执行【数据导入】。")
        return False
    return True


def record(session, operation, description, result):
    index = session.history.add(operation, description, result)
    print(f"已记录到历史记录，序号 {index}。")


def show_result(result):
    if isinstance(result, pd.DataFrame):
        print_df(result, 20)
    elif isinstance(result, dict):
        print(json.dumps(to_jsonable(result), ensure_ascii=False, indent=2))
    else:
        print(result)


def _percent_frame(df, column):
    shown = df.copy()
    shown[column] = shown[column].map(lambda r: f"{r * 100:.2f}%")
    return shown


# ---------------------------------------------------------------- 1. data import

def menu_import(session):
    while True:
        choice = prompt_option("数据导入", [
            "选择Excel文件并导入（支持多工作表）",
            "预览当前数据",
            "查看数据元信息",
            "切换当前工作表",
        ])
        if choice == 0:
            return
        if choice == 1:
            _import_file(session)
        elif choice == 2:
            if require_data(session):
                session.preview_rows = prompt_int(
                    f"请输入预览行数 [默认{session.preview_rows}]: ",
                    default=session.preview_rows, minimum=1, maximum=1000)
                print_df(session.df, session.preview_rows)
        elif choice == 3:
            if require_data(session):
                print(get_metadata(session.df).to_string(index=False))
        elif choice == 4:
            if not session.sheets:
                print_error("当前没有已导入的工作表。")
                continue
            names = list(session.sheets)
            session.current = names[prompt_choice("可用数据表：", names)]
            print(f"当前工作表已切换为 '{session.current}'。")


def _import_file(session):
    path = prompt_text("请输入Excel文件路径（.xlsx/.xls）: ").strip('"').strip("'")
    error = validate_excel_path(path)
    if error:
        print_error(error)
        return
    try:
        names = list_sheet_names(path)
    except Exception as exc:
        print_error(f"读取工作簿失败：{exc}")
        return
    if not names:
        print_error("该文件不包含任何工作表。")
        return
    print(f"共发现 {len(names)} 个工作表。")
    selected = prompt_sheet_selection(names)
    try:
        sheets = read_worksheets(path, selected)
    except Exception as exc:
        print_error(f"读取工作表失败：{exc}")
        return
    session.sheets = sheets
    session.current = selected[0]
    session.file_path = path
    session.rules = []
    for name, df in sheets.items():
        print(f"工作表 '{name}'：{df.shape[0]} 行 × {df.shape[1]} 列")
    print(f"当前工作表：'{session.current}'")
    print_df(session.df, session.preview_rows)


# ---------------------------------------------------------------- 2. format operations

def _configure_rule(session, rule):
    df = session.df
    result = apply_rule(df, rule)
    col = rule["column"]
    print("格式化预览（原始值 / 格式化后）：")
    preview = pd.DataFrame({"原始值": df[col], "格式化后": result[col]})
    print_df(preview, session.preview_rows)
    print(describe_rule(rule))
    if prompt_yes_no("是否将该结果应用到当前数据?", default=True):
        session.replace_current(result)
        print("已应用到当前数据。")
    if prompt_yes_no("是否保存为导出格式规则?", default=False):
        session.rules.append(rule)
        print("已保存为导出格式规则。")


def _row_to_column_action(session):
    df = session.df
    key = prompt_column(df, "请选择聚合键字段（相同键的记录会被合并）")
    value_cols = prompt_columns(df, "请选择需要转换的值字段（逗号分隔）", exclude=[key])
    mode_idx = prompt_choice("转换方式：", ["展开为多列（字段_序号）", "连接为单列（使用连接符）"])
    mode = "expand" if mode_idx == 0 else "join"
    connector = prefix = suffix = ""
    if mode == "join":
        connector = unescape(prompt_text("连接符（默认 ,）: ", default=","))
        prefix = unescape(prompt_text("前缀（可留空）: ", allow_empty=True))
        suffix = unescape(prompt_text("后缀（可留空）: ", allow_empty=True))
    result = row_to_column(df, key, value_cols, mode, connector, prefix, suffix)
    name = session.unique_sheet_name(f"{session.current}_行转列")
    session.set_working(name, result)
    print(f"已生成新工作表 '{name}'。")
    print_df(result, session.preview_rows)
    record(session, "行转列", f"聚合键={key}，值字段={value_cols}，模式={mode}", result)


def _column_to_row_action(session):
    df = session.df
    column = prompt_column(df, "请选择需要转换的字段")
    mode_idx = prompt_choice("转换模式：", [
        "行拆分：按分隔符将单元格拆分为多行",
        "行内拼接：按行用连接符合并为一个字符串",
    ])
    if mode_idx == 0:
        delimiter = DELIMITER_VALUES[prompt_choice("分隔符：", DELIMITER_OPTIONS)]
        prefix = unescape(prompt_text("前缀（可留空）: ", allow_empty=True))
        suffix = unescape(prompt_text("后缀（可留空）: ", allow_empty=True))
        quote_mode = QUOTE_VALUES[prompt_choice("文本标记：", QUOTE_OPTIONS)]
        result = column_to_row(df, column, delimiter, prefix, suffix, quote_mode)
        name = session.unique_sheet_name(f"{session.current}_列转行")
        session.set_working(name, result)
        print(f"已生成新工作表 '{name}'，共 {len(result)} 行。")
        print_df(result, session.preview_rows)
        record(session, "列转行", f"字段={column}，行拆分", result)
    else:
        connector = unescape(prompt_text("连接符（默认 ,）: ", default=","))
        prefix = unescape(prompt_text("前缀（可留空）: ", allow_empty=True))
        suffix = unescape(prompt_text("后缀（可留空）: ", allow_empty=True))
        quote_mode = QUOTE_VALUES[prompt_choice("文本标记：", QUOTE_OPTIONS)]
        text = text_join(df, column, connector, prefix, suffix, quote_mode)
        print("拼接结果：")
        print(text)
        record(session, "列转行", f"字段={column}，行内拼接", text)


def _enum_action(session):
    path = prompt_text("请输入映射表文件路径（.xlsx/.xls/.csv，前两列为 原值,新值）: ").strip('"').strip("'")
    mapping = load_mapping_file(path)
    print(f"已读取映射关系 {len(mapping)} 条。")
    column = prompt_column(session.df, "请选择需要替换的字段")
    _configure_rule(session, {"type": "enum", "column": column, "params": {"mapping": mapping}})


def _numeric_format_action(session):
    column = prompt_column(session.df, "请选择数值型字段", numeric=True)
    mode = NUMERIC_FORMAT_MODES[prompt_choice("格式类型：", ["小数位数保留（四舍五入）", "百分比显示", "科学计数法"])]
    decimals = prompt_int("小数位数（0-10，默认2）: ", default=2, minimum=0, maximum=10)
    _configure_rule(session, {"type": "numeric", "column": column,
                              "params": {"decimals": decimals, "mode": mode}})


def _date_format_action(session):
    column = prompt_column(session.df, "请选择日期字段")
    idx = prompt_choice("日期格式：", [
        "ISO 8601 日期 (YYYY-MM-DD)",
        "ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)",
        "自定义格式（如 %Y/%m/%d）",
    ])
    if idx == 0:
        fmt = "ISO8601"
    elif idx == 1:
        fmt = "ISO8601_DATETIME"
    else:
        fmt = prompt_text("请输入自定义日期格式（strftime 格式）: ")
    _configure_rule(session, {"type": "date", "column": column, "params": {"fmt": fmt}})


def _string_action(session):
    column = prompt_column(session.df, "请选择字符串字段")
    mode = STRING_VALUES[prompt_choice("字符串处理模式：", STRING_OPTIONS)]
    _configure_rule(session, {"type": "string", "column": column, "params": {"mode": mode}})


def _manage_rules(session):
    if not session.rules:
        print("当前没有已配置的导出格式规则。")
        return
    for index, rule in enumerate(session.rules, start=1):
        print(f"  {index}. {describe_rule(rule)}")
    if prompt_yes_no("是否清空所有导出格式规则?", default=False):
        session.rules = []
        print("已清空导出格式规则。")


def menu_format(session):
    while True:
        choice = prompt_option("数据格式操作", [
            "行转列（聚合转换）",
            "列转行（行拆分或文本拼接）",
            "枚举值替换（映射表）",
            "数值格式化（小数位/百分比/科学计数法）",
            "日期标准化（ISO 8601/自定义）",
            "字符串处理（大小写/空格/特殊字符）",
            "查看或清空已配置的导出格式规则",
        ])
        if choice == 0:
            return
        if choice == 7:
            _manage_rules(session)
            continue
        if not require_data(session):
            continue
        handlers = {
            1: _row_to_column_action,
            2: _column_to_row_action,
            3: _enum_action,
            4: _numeric_format_action,
            5: _date_format_action,
            6: _string_action,
        }
        try:
            handlers[choice](session)
        except (ValueError, KeyError) as exc:
            print_error(str(exc))


# ---------------------------------------------------------------- 3. data cleaning

def _clean_missing_stats(session):
    field_df, record_df = missing_statistics(session.df)
    print("按字段统计：")
    print(_percent_frame(field_df, "缺失比例").to_string(index=False))
    print("按记录统计（缺失字段数分布）：")
    print(_percent_frame(record_df, "占比").to_string(index=False))
    record(session, "缺失值统计", "按字段与按记录统计", field_df)


def _clean_drop_missing(session):
    df = session.df
    columns = None
    if prompt_yes_no("是否仅针对指定字段删除缺失值?", default=False):
        columns = prompt_columns(df, "请选择字段（逗号分隔）")
    how = "any" if prompt_choice("删除规则：", [
        "任一指定字段缺失即删除该记录",
        "所有指定字段均缺失时才删除",
    ]) == 0 else "all"
    result = delete_missing(df, columns, how)
    print(f"删除前 {len(df)} 行，删除后 {len(result)} 行。")
    if len(result) == len(df):
        print("没有需要删除的记录。")
        return
    if prompt_yes_no("是否应用到当前数据?", default=True):
        session.replace_current(result)
        record(session, "删除缺失值", f"字段={columns or '全部'}，规则={how}", result)


def _clean_fill_missing(session):
    df = session.df
    column = prompt_column(df, "请选择需要填充的字段")
    labels = list(FILL_METHODS.values())
    method = FILL_KEYS[prompt_choice("填充方法：", labels)]
    before = int(df[column].isna().sum())
    result = handle_missing_values_fill(df, column, method)
    after = int(result[column].isna().sum())
    print(f"字段 '{column}' 缺失值由 {before} 个减少为 {after} 个。")
    if prompt_yes_no("是否应用到当前数据?", default=True):
        session.replace_current(result)
        record(session, "缺失值填充", f"字段={column}，方法={method}", result)


def _clean_iqr(session):
    df = session.df
    column = prompt_column(df, "请选择数值型字段", numeric=True)
    lower, upper = iqr_bounds(df, column)
    outliers = detect_outliers_iqr(df, column)
    print(f"IQR 边界：下界 {lower:.4f}，上界 {upper:.4f}")
    print(f"检测到异常记录 {len(outliers)} 条。")
    if len(outliers):
        print_df(outliers, session.preview_rows)
        record(session, "IQR异常检测", f"字段={column}", outliers)


def _clean_zscore(session):
    df = session.df
    column = prompt_column(df, "请选择数值型字段", numeric=True)
    threshold = prompt_float("请输入 Z-score 阈值（默认 3.0）: ", default=3.0, minimum=0.1)
    idx = prompt_choice("Z-score 操作：", ["生成 Z-score 标准化列（新增列）", "检测超出阈值的异常记录"])
    if idx == 0:
        result = zscore_normalize(df, column)
        print(f"已生成列 '{column}_zscore'。")
        print_df(result[[column, f"{column}_zscore"]], session.preview_rows)
        if prompt_yes_no("是否应用到当前数据?", default=True):
            session.replace_current(result)
            record(session, "Z-score标准化", f"字段={column}", result)
    else:
        outliers = detect_outliers_zscore(df, column, threshold)
        print(f"阈值 {threshold} 下检测到异常记录 {len(outliers)} 条。")
        if len(outliers):
            print_df(outliers, session.preview_rows)
            record(session, "Z-score异常检测", f"字段={column}，阈值={threshold}", outliers)


def _clean_outlier_handle(session):
    df = session.df
    column = prompt_column(df, "请选择数值型字段", numeric=True)
    method_idx = prompt_choice("异常检测方法：", ["IQR（四分位距）", "Z-score"])
    method = "iqr" if method_idx == 0 else "zscore"
    threshold = 3.0
    if method == "zscore":
        threshold = prompt_float("请输入 Z-score 阈值（默认 3.0）: ", default=3.0, minimum=0.1)
    action_idx = prompt_choice("处理方式：", [
        "标记异常值（新增标记列）",
        "替换为边界值（缩尾）",
        "删除异常记录",
    ])
    action = ["mark", "replace", "remove"][action_idx]
    count = int(outlier_mask(df, column, method, threshold=threshold).sum())
    result = handle_outliers(df, column, action, method=method, threshold=threshold)
    print(f"检测到异常值 {count} 个，已按“{['标记', '替换', '删除'][action_idx]}”方式处理。")
    if prompt_yes_no("是否应用到当前数据?", default=True):
        session.replace_current(result)
        record(session, "异常值处理", f"字段={column}，方法={method}，处理={action}", result)


def menu_clean(session):
    handlers = {
        1: _clean_missing_stats,
        2: _clean_drop_missing,
        3: _clean_fill_missing,
        4: _clean_iqr,
        5: _clean_zscore,
        6: _clean_outlier_handle,
    }
    while True:
        choice = prompt_option("数据内容清洗", [
            "缺失值统计（按字段/按记录）",
            "删除缺失值",
            "缺失值填充",
            "IQR 异常值检测",
            "Z-score 标准化与异常检测",
            "异常值处理（标记/替换/删除）",
        ])
        if choice == 0:
            return
        if not require_data(session):
            continue
        try:
            handlers[choice](session)
        except (ValueError, KeyError) as exc:
            print_error(str(exc))


# ---------------------------------------------------------------- 4. statistics

def _print_stats(stats):
    if "mean" in stats:
        rows = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差（样本）", stats["std"]),
            ("极差", stats["range"]),
            ("25% 分位数（Q1）", stats["quartiles"]["25%"]),
            ("75% 分位数（Q3）", stats["quartiles"]["75%"]),
        ]
        for name, value in rows:
            print(f"  {name}: {value:.4f}")
    else:
        counts = stats["counts"]
        freq = stats["frequencies"]
        table = pd.DataFrame({
            "取值": list(counts.keys()),
            "频数": list(counts.values()),
            "频率": [freq[k] for k in counts],
        })
        table["频率"] = table["频率"].map(lambda x: f"{x * 100:.2f}%")
        print(table.to_string(index=False))
        print(f"  众数: {stats['mode']}")
        print(f"  唯一值数量: {stats['unique_count']}")


def _stats_descriptive(session):
    column = prompt_column(session.df, "请选择需要统计的字段")
    stats = get_descriptive_stats(session.df, column)
    _print_stats(stats)
    record(session, "描述性统计", f"字段={column}", stats)


def _stats_distribution(session):
    column = prompt_column(session.df, "请选择数值型字段", numeric=True)
    bins = prompt_int("分箱数（2-100，默认10）: ", default=10, minimum=2, maximum=100)
    method = ["equal_width", "equal_frequency"][prompt_choice("分箱方式：", ["等宽分箱", "等频分箱"])]
    result = frequency_distribution(session.df, column, bins, method)
    print_df(result, 100)
    record(session, "频数分布", f"字段={column}，分箱={bins}，方式={method}", result)


def _stats_correlation(session):
    columns = prompt_columns(session.df, "请选择数值型字段（至少两个，逗号分隔）",
                             numeric=True, min_count=2)
    method = ["pearson", "spearman"][prompt_choice("相关系数方法：", ["Pearson", "Spearman"])]
    result = correlation_matrix(session.df, columns, method)
    print(result.round(4).to_string())
    record(session, "相关系数", f"字段={columns}，方法={method}", result.reset_index())


def menu_stats(session):
    handlers = {1: _stats_descriptive, 2: _stats_distribution, 3: _stats_correlation}
    while True:
        choice = prompt_option("统计分析", [
            "描述性统计（数值型/分类型）",
            "数据分布分析（频数分布）",
            "相关系数（Pearson/Spearman）",
        ])
        if choice == 0:
            return
        if not require_data(session):
            continue
        try:
            handlers[choice](session)
        except (ValueError, KeyError) as exc:
            print_error(str(exc))


# ---------------------------------------------------------------- 5. split & export

def _collect_groups(session):
    if prompt_yes_no("是否按字段值拆分数据?", default=True):
        column = prompt_column(session.df, "请选择拆分字段（分类型）")
        groups = split_by_column(session.df, column)
        print("拆分结果（工作表名称经过合法性处理）：")
        used = set()
        for key, part in groups.items():
            print(f"  {key} -> 工作表 '{sanitize_sheet_name(key, used)}'，{len(part)} 行")
        return groups
    return {session.current: session.df}


def _export_excel_action(session):
    groups = _collect_groups(session)
    mode = ["per_file", "single_workbook"][prompt_choice("Excel 导出方式：", [
        "每组单独输出一个 Excel 文件",
        "所有分组写入同一工作簿的不同工作表",
    ])]
    out_dir = prompt_text("请输入导出目录（默认 output）: ", default="output")
    rules = None
    if session.rules and prompt_yes_no("是否应用已配置的格式规则?", default=True):
        rules = session.rules
    paths = export_excel(groups, out_dir, mode, base_name=session.current or "拆分结果", rules=rules)
    print("导出完成：")
    for path in paths:
        print(f"  {os.path.abspath(path)}")


def _export_csv_action(session):
    groups = _collect_groups(session)
    out_dir = prompt_text("请输入导出目录（默认 output）: ", default="output")
    rules = None
    if session.rules and prompt_yes_no("是否应用已配置的格式规则?", default=True):
        rules = session.rules
    paths = export_csv_batch(groups, out_dir, rules=rules)
    print("导出完成：")
    for path in paths:
        print(f"  {os.path.abspath(path)}")


def menu_export(session):
    handlers = {1: _export_excel_action, 2: _export_csv_action}
    while True:
        choice = prompt_option("数据拆分与导出", [
            "导出为 Excel（每组独立文件或多工作表）",
            "批量导出为 CSV",
        ])
        if choice == 0:
            return
        if not require_data(session):
            continue
        try:
            handlers[choice](session)
        except (ValueError, KeyError, OSError) as exc:
            print_error(f"导出失败：{exc}")


# ---------------------------------------------------------------- 6. history

def menu_history(session):
    history = session.history
    while True:
        choice = prompt_option("历史记录", [
            "查看历史记录列表",
            "查看某条历史结果",
            "保存某条历史结果到文件",
            "加载历史结果文件",
        ])
        if choice == 0:
            return
        if choice == 1:
            if len(history) == 0:
                print("暂无历史记录。")
            else:
                print(history.summary_frame().to_string(index=False))
            continue
        if choice == 4:
            path = prompt_text("请输入要加载的文件路径（.csv/.xlsx/.txt/.json）: ").strip('"').strip("'")
            try:
                index = history.load(path)
            except Exception as exc:
                print_error(f"加载失败：{exc}")
                continue
            print(f"已加载为历史记录序号 {index}。")
            continue
        if len(history) == 0:
            print_error("暂无历史记录，请先执行分析或转换操作。")
            continue
        index = prompt_int(f"请输入历史序号（1-{len(history)}）: ", minimum=1, maximum=len(history))
        if choice == 2:
            print(f"【{history.get(index)['描述']}】")
            show_result(history.get(index)["结果"])
        else:
            path = prompt_text("请输入保存路径（扩展名 .csv/.xlsx/.txt/.json）: ").strip('"').strip("'")
            try:
                saved = history.save(index, path)
            except Exception as exc:
                print_error(f"保存失败：{exc}")
                continue
            print(f"已保存到：{os.path.abspath(saved)}")


# ---------------------------------------------------------------- main loop

MENU_HANDLERS = [menu_import, menu_format, menu_clean, menu_stats, menu_export, menu_history]


def run():
    session = Session()
    print("欢迎使用命令行数据预处理与分析工具。")
    print(GLOBAL_COMMAND_HELP)
    pending = None
    while True:
        try:
            if pending is None:
                choice = prompt_option("主菜单", MAIN_MENU, zero_label="退出程序")
            else:
                choice, pending = pending, None
            if choice == 0:
                break
            MENU_HANDLERS[choice - 1](session)
        except NavigationSignal as nav:
            if nav.target != "main":
                pending = nav.target
        except ExitSignal:
            break
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            break
        except Exception as exc:
            print_error(f"操作失败：{exc}")
    print("感谢使用，再见！")


if __name__ == "__main__":
    run()
