"""Interactive command-line interface."""
import os
import re

import pandas as pd

from . import analysis
from . import data_processor as dp
from .data_io import (
    DataIOError,
    classify_column,
    get_metadata,
    is_numeric_series,
    list_sheets,
    read_sheets,
)
from .history import HistoryManager
from .splitter import export_split, split_by_column


# ---------------------------------------------------------------------------
# Navigation signals (BaseException so generic error handlers never swallow them)
# ---------------------------------------------------------------------------

class ControlFlow(BaseException):
    pass


class JumpRequest(ControlFlow):
    def __init__(self, target):
        super().__init__(target)
        self.target = target


class BackToMain(ControlFlow):
    pass


class ExitApp(ControlFlow):
    pass


class AppState:
    def __init__(self):
        self.file_path = None
        self.sheets = {}
        self.current_sheet = None
        self.df = None
        self.preview_rows = 5
        self.format_rules = []
        self.history = HistoryManager()

    def set_working(self, name, df):
        self.current_sheet = name
        self.df = df.copy()


# ---------------------------------------------------------------------------
# Input helpers
# ---------------------------------------------------------------------------

def read_input(prompt):
    """Read a line. Supports commands: :m main menu, :q quit, :1..:N jump to module."""
    while True:
        try:
            raw = input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            raise ExitApp()
        if not raw.startswith(":"):
            return raw
        cmd = raw[1:].strip().lower()
        if cmd == "q":
            raise ExitApp()
        if cmd == "m":
            raise BackToMain()
        if cmd.isdigit() and 1 <= int(cmd) <= len(MODULES):
            raise JumpRequest(int(cmd))
        print(f"无效的快捷指令。可用指令: :m 返回主菜单, :q 退出, :1~:{len(MODULES)} 直接进入对应功能。")


def ask_int(prompt, min_value=None, max_value=None, default=None):
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        if not re.fullmatch(r"[+-]?\d+", raw):
            print("输入无效，请输入整数。")
            continue
        value = int(raw)
        if (min_value is not None and value < min_value) or (max_value is not None and value > max_value):
            low = min_value if min_value is not None else "-∞"
            high = max_value if max_value is not None else "+∞"
            print(f"输入超出范围，请输入 {low} 至 {high} 之间的整数。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = read_input(f"{prompt} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y 或 n。")


def ask_choice(prompt, options, default=None):
    """options: list of (value, label). Returns the selected value."""
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}. {label}")
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        print(f"输入无效，请输入 1 至 {len(options)} 之间的编号。")


def ask_text(prompt, default=""):
    raw = read_input(prompt)
    return raw if raw != "" else default


def ask_path(prompt, must_exist=False):
    while True:
        raw = read_input(prompt).strip().strip('"').strip("'")
        if not raw:
            print("路径不能为空，请重新输入。")
            continue
        if must_exist and not os.path.isfile(raw):
            print("文件不存在，请检查路径后重新输入。")
            continue
        return raw


def resolve_column(raw, cols):
    if raw.isdigit() and 1 <= int(raw) <= len(cols):
        return cols[int(raw) - 1]
    if raw in cols:
        return raw
    return None


def print_columns(df):
    for i, col in enumerate(df.columns, 1):
        print(f"  {i}. {col} [{classify_column(df[col])}]")


def ask_column(state, prompt, numeric=False):
    df = state.df
    cols = list(df.columns)
    print_columns(df)
    while True:
        raw = read_input(prompt)
        name = resolve_column(raw, cols)
        if name is None:
            print("字段无效，请输入字段编号或名称。")
            continue
        if numeric and not is_numeric_series(df[name]):
            print(f"字段 '{name}' 不是数值型字段，请重新选择。")
            continue
        return name


def ask_columns(state, prompt, allow_empty=False):
    cols = list(state.df.columns)
    print_columns(state.df)
    while True:
        raw = read_input(prompt)
        if raw == "":
            if allow_empty:
                return []
            print("至少需要选择一个字段。")
            continue
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        if not tokens:
            print("输入无效，请重新选择字段。")
            continue
        names = []
        valid = True
        for token in tokens:
            name = resolve_column(token, cols)
            if name is None or name in names:
                print(f"字段 '{token}' 无效或重复，请重新输入。")
                valid = False
                break
            names.append(name)
        if valid:
            return names


def ask_sheet_selection(names):
    print("输入工作表编号或名称选择单个工作表；多个用逗号分隔；输入 all 批量导入全部。")
    while True:
        raw = read_input("请选择工作表: ")
        if raw.lower() == "all":
            return list(names)
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        if not tokens:
            print("请输入有效的工作表选择。")
            continue
        selected = []
        valid = True
        for token in tokens:
            if token.isdigit() and 1 <= int(token) <= len(names):
                name = names[int(token) - 1]
            elif token in names:
                name = token
            else:
                name = None
            if name is None or name in selected:
                print(f"工作表 '{token}' 无效或重复，请重新输入。")
                valid = False
                break
            selected.append(name)
        if valid:
            return selected


def print_df(df, title=None):
    if title:
        print(f"\n--- {title} ---")
    with pd.option_context("display.max_columns", None, "display.width", 200,
                           "display.max_colwidth", 30):
        print(df.to_string(index=False))


def require_data(state):
    if state.df is None:
        print("尚未导入数据，请先进入【数据导入】。")
        return False
    return True


def apply_working(state, new_df, operation, description):
    state.df = new_df.reset_index(drop=True)
    state.history.add_record(operation, description)
    print(f"操作完成，当前数据共 {len(state.df)} 行、{state.df.shape[1]} 列。")


def offer_rule(state, rule):
    if ask_yes_no("是否将该操作加入导出格式规则（拆分导出时自动应用）?"):
        state.format_rules.append(rule)
        print("已加入导出格式规则: " + dp.describe_rule(rule))


def offer_save(state, df, name, operation):
    if ask_yes_no("是否将结果保存为 Excel 文件?"):
        path = state.history.save_result(df, name)
        state.history.add_record(operation, f"保存结果: {name}", path)
        print(f"结果已保存至: {path}")
    else:
        state.history.add_record(operation, f"生成结果: {name}")


def offer_result(state, df, name, operation):
    if ask_yes_no("是否将该结果设为当前工作数据?", default=True):
        apply_working(state, df, operation, f"{operation}: {name}")
    offer_save(state, df, name, operation)


def run_submenu(title, items, state):
    """items: list of (label, handler(state))."""
    while True:
        print(f"\n==== {title} ====")
        for i, (label, _) in enumerate(items, 1):
            print(f"{i}. {label}")
        print("0. 返回上一级")
        raw = read_input("请选择操作编号: ")
        if raw == "0":
            return
        if not (raw.isdigit() and 1 <= int(raw) <= len(items)):
            print("输入无效，请输入菜单中的编号。")
            continue
        handler = items[int(raw) - 1][1]
        try:
            handler(state)
        except Exception as exc:  # control-flow signals are BaseException and pass through
            print(f"操作失败: {exc}")


# ---------------------------------------------------------------------------
# 2.1 Data import
# ---------------------------------------------------------------------------

def action_import_file(state):
    while True:
        path = ask_path("请输入Excel文件路径(.xlsx/.xls): ", must_exist=True)
        try:
            names = list_sheets(path)
            break
        except DataIOError as exc:
            print(f"{exc} 请重新输入。")
    print(f"检测到 {len(names)} 个工作表:")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    selected = ask_sheet_selection(names)
    sheets = read_sheets(path, selected)
    state.file_path = path
    state.sheets = sheets
    state.set_working(selected[0], sheets[selected[0]])
    for name in selected:
        df = sheets[name]
        print(f"  已导入 '{name}': {len(df)} 行 × {df.shape[1]} 列")
    print(f"当前工作表: {selected[0]}")
    state.history.add_record("数据导入", f"导入 {os.path.basename(path)}，工作表: {', '.join(selected)}")


def action_metadata(state):
    if not require_data(state):
        return
    meta = get_metadata(state.df).copy()
    meta["缺失比例"] = meta["缺失比例"].map(lambda x: f"{x:.2%}")
    print_df(meta, "数据元信息")


def action_preview(state):
    if not require_data(state):
        return
    n = ask_int(f"请输入预览行数(1-1000，回车默认{state.preview_rows}): ", 1, 1000,
                default=state.preview_rows)
    print_df(state.df.head(n), f"数据预览（前 {n} 行，共 {len(state.df)} 行）")


def action_switch_sheet(state):
    if len(state.sheets) <= 1:
        print("当前没有可切换的其他工作表。")
        return
    names = list(state.sheets)
    name = ask_choice("请选择工作表: ", [(n, n) for n in names])
    if name == state.current_sheet:
        print("已是当前工作表。")
        return
    if state.df is not None and not ask_yes_no("切换将丢弃当前工作表的未保存修改，是否继续?"):
        return
    state.set_working(name, state.sheets[name])
    print(f"已切换到工作表 '{name}'。")


def action_set_preview_rows(state):
    state.preview_rows = ask_int("请输入默认预览行数(1-1000): ", 1, 1000, default=state.preview_rows)
    print(f"默认预览行数已设置为 {state.preview_rows}。")


def action_save_working(state):
    if not require_data(state):
        return
    name = ask_text(f"请输入保存文件名(回车默认 {state.current_sheet or '数据'}): ",
                    default=state.current_sheet or "数据")
    path = state.history.save_result(state.df, name)
    state.history.add_record("保存数据", f"保存当前工作数据: {name}", path)
    print(f"已保存: {path}")


def menu_import(state):
    run_submenu("数据导入", [
        ("导入Excel文件（选择工作表或批量导入）", action_import_file),
        ("查看数据元信息", action_metadata),
        ("数据预览", action_preview),
        ("切换工作表", action_switch_sheet),
        ("设置预览行数", action_set_preview_rows),
        ("保存当前工作数据为Excel", action_save_working),
    ], state)


# ---------------------------------------------------------------------------
# 2.2 Data format operations
# ---------------------------------------------------------------------------

def action_map_values(state):
    if not require_data(state):
        return
    col = ask_column(state, "请选择需要替换的字段编号或名称: ")
    path = ask_path("请输入映射文件路径(.xlsx/.xls/.csv，第一列为原值，第二列为新值): ", must_exist=True)
    mapping = dp.load_mapping_file(path)
    print(f"已读取 {len(mapping)} 条映射规则。")
    keep = ask_yes_no("未在映射表中的值是否保留原值?", default=True)
    new_df = dp.map_enum_values(state.df, col, mapping, keep_unmapped=keep)
    apply_working(state, new_df, "枚举值替换", f"字段 {col}，映射 {len(mapping)} 条")
    offer_rule(state, {"op": "map", "column": col, "mapping": mapping, "keep_unmapped": keep})


def action_format_number(state):
    if not require_data(state):
        return
    col = ask_column(state, "请选择需要格式化的数值字段: ", numeric=True)
    mode = ask_choice("请选择数值格式化方式:", [
        ("decimal", "小数位数保留"),
        ("percent", "百分比显示"),
        ("scientific", "科学计数法"),
    ])
    decimals = ask_int("请输入小数位数(0-10，回车默认2): ", 0, 10, default=2)
    new_df = dp.format_numbers(state.df, col, decimals, mode)
    apply_working(state, new_df, "数值格式化", f"字段 {col}，{mode}，{decimals}位小数")
    offer_rule(state, {"op": "number", "column": col, "mode": mode, "decimals": decimals})


def action_date_format(state):
    if not require_data(state):
        return
    col = ask_column(state, "请选择日期字段: ")
    fmt = ask_choice("请选择目标日期格式:", [
        ("%Y-%m-%d", "2024-01-31"),
        ("%Y/%m/%d", "2024/01/31"),
        ("%Y年%m月%d日", "2024年01月31日"),
        ("%Y%m%d", "20240131"),
        ("%d/%m/%Y", "31/01/2024"),
    ])
    new_df = dp.standardize_dates(state.df, col, fmt)
    apply_working(state, new_df, "日期标准化", f"字段 {col}，格式 {fmt}")
    offer_rule(state, {"op": "date", "column": col, "format": fmt})


def action_string_process(state):
    if not require_data(state):
        return
    col = ask_column(state, "请选择需要处理的字段: ")
    mode = ask_choice("请选择字符串处理方式:", [
        ("upper", "转换为大写"),
        ("lower", "转换为小写"),
        ("title", "首字母大写"),
        ("strip", "去除首尾空格并压缩中间空格"),
        ("remove_spaces", "去除所有空格"),
        ("remove_special", "过滤特殊字符（保留字母、数字、汉字）"),
    ])
    new_df = dp.process_strings(state.df, col, mode)
    apply_working(state, new_df, "字符串处理", f"字段 {col}，方式 {mode}")
    offer_rule(state, {"op": "string", "column": col, "mode": mode})


def action_row_to_column(state):
    if not require_data(state):
        return
    key = ask_column(state, "请选择聚合键字段（相同键的行合并为一行）: ")
    value = ask_column(state, "请选择需要合并的值字段: ")
    if key == value:
        print("聚合键与值字段不能相同。")
        return
    delimiter = ask_text("请输入分隔符(回车默认 ','): ", default=",")
    prefix = ask_text("请输入前缀文本(可留空): ", default="")
    suffix = ask_text("请输入后缀文本(可留空): ", default="")
    result = dp.aggregate_rows_to_column(state.df, key, value, delimiter, prefix, suffix)
    print_df(result.head(50), f"行转列结果（共 {len(result)} 组）")
    offer_result(state, result, f"行转列_{key}_{value}", "行转列")


def action_column_to_row(state):
    if not require_data(state):
        return
    mode = ask_choice("请选择转换模式:", [
        ("melt", "列转行（多列转为“字段-值”多行）"),
        ("text", "行逐行文本转换（每行生成一段文本，可加文本标记）"),
    ])
    if mode == "melt":
        ids = ask_columns(state, "请选择保留的标识字段（逗号分隔，回车跳过）: ", allow_empty=True)
        vals = ask_columns(state, "请选择需要转为行的字段（逗号分隔）: ")
        if set(ids) & set(vals):
            print("标识字段与转换字段不能重复。")
            return
        result = dp.column_to_row_melt(state.df, ids, vals)
        print_df(result.head(50), f"列转行结果（共 {len(result)} 行）")
        offer_result(state, result, "列转行", "列转行")
    else:
        cols = ask_columns(state, "请选择参与转换的字段（逗号分隔）: ")
        delimiter = ask_text("请输入字段之间的分隔符(回车默认 ', '): ", default=", ")
        connector = ask_text("请输入字段名与值之间的连接符(回车默认 '='): ", default="=")
        prefix = ask_text("请输入值的前缀文本(可留空): ", default="")
        suffix = ask_text("请输入值的后缀文本(可留空): ", default="")
        quote = ask_choice("请选择文本标记方式:", [
            ("none", "不加标记"),
            ("single", "单引号 '"),
            ("double", '双引号 "'),
        ])
        result = dp.row_by_row_text(state.df, cols, delimiter, connector, prefix, suffix, quote)
        print_df(result.head(50), f"行逐行转换结果（共 {len(result)} 行）")
        offer_result(state, result, "行逐行文本转换", "行逐行文本转换")


def action_rules(state):
    if not state.format_rules:
        print("当前没有导出格式规则。")
        return
    for i, rule in enumerate(state.format_rules, 1):
        print(f"  {i}. {dp.describe_rule(rule)}")
    if ask_yes_no("是否清空全部导出格式规则?"):
        state.format_rules.clear()
        print("已清空导出格式规则。")


def menu_format(state):
    run_submenu("数据格式操作", [
        ("枚举值替换（映射表）", action_map_values),
        ("数值格式化（小数位/百分比/科学计数法）", action_format_number),
        ("日期标准化", action_date_format),
        ("字符串处理（大小写/空格/特殊字符）", action_string_process),
        ("行转列（按键聚合）", action_row_to_column),
        ("列转行 / 行逐行文本转换", action_column_to_row),
        ("查看或清空导出格式规则", action_rules),
    ], state)


# ---------------------------------------------------------------------------
# 2.3 Data content cleaning
# ---------------------------------------------------------------------------

def action_missing_stats(state):
    if not require_data(state):
        return
    field_df, summary = dp.missing_statistics(state.df)
    show = field_df.copy()
    show["缺失比例"] = show["缺失比例"].map(lambda x: f"{x:.2%}")
    print_df(show, "字段缺失统计")
    print("\n--- 记录缺失统计 ---")
    for key, value in summary.items():
        if "比例" in key:
            print(f"{key}: {value:.2%}")
        else:
            print(f"{key}: {value}")


def action_drop_missing(state):
    if not require_data(state):
        return
    mode = ask_choice("请选择删除范围:", [
        ("all", "任一字段缺失即删除整行（所有字段）"),
        ("some", "仅针对指定字段"),
    ])
    cols = None if mode == "all" else ask_columns(state, "请选择字段(逗号分隔): ")
    before = len(state.df)
    new_df = dp.delete_missing_rows(state.df, cols)
    apply_working(state, new_df, "删除缺失值", f"删除 {before - len(new_df)} 行")


def action_fill_missing(state):
    if not require_data(state):
        return
    col = ask_column(state, "请选择需要填充的字段: ")
    missing = int(state.df[col].isna().sum())
    print(f"该字段缺失 {missing} 个值。")
    if missing == 0:
        return
    method = ask_choice("请选择填充方式:", [
        ("mean", "均值（仅数值型）"),
        ("median", "中位数（仅数值型）"),
        ("mode", "众数"),
        ("zero", "填充为 0"),
        ("ffill", "前向填充"),
        ("bfill", "后向填充"),
    ])
    new_df = dp.handle_missing_values_fill(state.df, col, method)
    apply_working(state, new_df, "缺失值填充", f"字段 {col}，方式 {method}")


def action_detect_outliers(state):
    if not require_data(state):
        return
    col = ask_column(state, "请选择数值字段进行IQR异常检测: ", numeric=True)
    lower, upper = analysis.iqr_bounds(state.df[col])
    outliers = analysis.detect_outliers_iqr(state.df, col)
    total = max(len(state.df), 1)
    print(f"IQR 正常范围: [{lower:.4f}, {upper:.4f}]")
    print(f"检测到异常值 {len(outliers)} 条（占比 {len(outliers) / total:.2%}）")
    if len(outliers):
        print_df(outliers.head(20), "异常值记录（前20条）")
        offer_save(state, outliers, f"异常值_{col}", "IQR异常检测")


def action_handle_outliers(state):
    if not require_data(state):
        return
    col = ask_column(state, "请选择数值字段: ", numeric=True)
    action = ask_choice("请选择异常值处理方式:", [
        ("mark", "标记异常值（新增标记列）"),
        ("nan", "替换为空值"),
        ("median", "替换为正常值的中位数"),
        ("clip", "截断至IQR边界"),
    ])
    if action == "mark":
        new_df = dp.mark_outliers(state.df, col)
        count = int(new_df[dp.outlier_flag_column(col)].sum())
    else:
        new_df, count = dp.replace_outliers(state.df, col, action)
    apply_working(state, new_df, "异常值处理", f"字段 {col}，方式 {action}，涉及 {count} 条")


def action_zscore(state):
    if not require_data(state):
        return
    col = ask_column(state, "请选择数值字段进行Z-score标准化: ", numeric=True)
    new_df = dp.zscore_normalize(state.df, col)
    apply_working(state, new_df, "Z-score标准化", f"字段 {col} 生成列 {col}_zscore")


def menu_cleaning(state):
    run_submenu("数据内容清洗", [
        ("缺失值统计（字段与记录维度）", action_missing_stats),
        ("删除缺失值", action_drop_missing),
        ("缺失值填充", action_fill_missing),
        ("IQR异常值检测", action_detect_outliers),
        ("异常值处理（标记/替换）", action_handle_outliers),
        ("Z-score标准化", action_zscore),
    ], state)


# ---------------------------------------------------------------------------
# 2.4 Statistical analysis
# ---------------------------------------------------------------------------

def action_descriptive(state):
    if not require_data(state):
        return
    col = ask_column(state, "请选择需要统计的字段: ")
    stats = analysis.get_descriptive_stats(state.df, col)
    if "mean" in stats:
        q = stats["quartiles"]
        rows = [
            ("均值", round(stats["mean"], 4)),
            ("中位数", round(stats["median"], 4)),
            ("标准差", round(stats["std"], 4)),
            ("极差", round(stats["range"], 4)),
            ("25%分位数(Q1)", round(q["25%"], 4)),
            ("75%分位数(Q3)", round(q["75%"], 4)),
        ]
        print_df(pd.DataFrame(rows, columns=["指标", "数值"]), f"数值字段 '{col}' 描述性统计")
    else:
        counts = stats["counts"]
        freq = stats["frequencies"]
        table = pd.DataFrame({
            "取值": list(counts.keys()),
            "频数": list(counts.values()),
            "频率": [f"{freq[k]:.2%}" for k in counts],
        })
        print_df(table.head(50), f"分类字段 '{col}' 频数统计（共 {len(counts)} 个取值）")
        print(f"众数: {stats['mode']}")
        print(f"唯一值个数: {stats['unique_count']}")


def action_distribution(state):
    if not require_data(state):
        return
    col = ask_column(state, "请选择数值字段: ", numeric=True)
    method = ask_choice("请选择分箱方式:", [("width", "等宽分箱"), ("freq", "等频分箱")])
    bins = ask_int("请输入分箱数(2-100，回车默认10): ", 2, 100, default=10)
    table = analysis.frequency_distribution(state.df, col, bins, method)
    print_df(table, f"字段 '{col}' 频数分布")
    offer_save(state, table, f"频数分布_{col}", "频数分布")


def action_correlation(state):
    if not require_data(state):
        return
    method = ask_choice("请选择相关系数方法:", [
        ("pearson", "Pearson 线性相关系数"),
        ("spearman", "Spearman 秩相关系数"),
    ])
    matrix = analysis.correlation_matrix(state.df, method)
    table = matrix.reset_index().rename(columns={"index": "字段"})
    print_df(table, f"相关系数矩阵（{method}）")
    offer_save(state, table, f"相关系数_{method}", "相关系数计算")


def menu_analysis(state):
    run_submenu("统计分析", [
        ("描述性统计", action_descriptive),
        ("数据分布分析（频数分布表）", action_distribution),
        ("字段相关系数", action_correlation),
    ], state)


# ---------------------------------------------------------------------------
# 2.5 Data splitting and export
# ---------------------------------------------------------------------------

def action_split_preview(state):
    if not require_data(state):
        return
    col = ask_column(state, "请选择拆分字段: ")
    groups = split_by_column(state.df, col)
    rows = [{"取值": key, "记录数": len(sub)} for key, sub in groups.items()]
    print_df(pd.DataFrame(rows, columns=["取值", "记录数"]), f"字段 '{col}' 取值分布（共 {len(groups)} 类）")


def action_split_export(state):
    if not require_data(state):
        return
    col = ask_column(state, "请选择拆分字段: ")
    out_dir = ask_text("请输入输出目录(回车默认 output): ", default="output")
    rules = None
    if state.format_rules and ask_yes_no("是否应用已配置的格式导出规则?", default=True):
        rules = list(state.format_rules)
    files = export_split(state.df, col, out_dir, rules)
    for path in files:
        print(f"  已生成: {path}")
    state.history.add_record("数据拆分导出", f"按字段 {col} 拆分为 {len(files)} 个文件",
                             os.path.abspath(out_dir))
    print(f"共生成 {len(files)} 个Excel文件。")


def menu_split(state):
    run_submenu("数据拆分与导出", [
        ("查看拆分字段取值分布", action_split_preview),
        ("按字段拆分并导出Excel", action_split_export),
    ], state)


# ---------------------------------------------------------------------------
# History
# ---------------------------------------------------------------------------

def action_history_show(state):
    records = state.history.records
    if not records:
        print("暂无历史记录。")
        return
    print_df(pd.DataFrame(records), "操作历史")


def action_history_save(state):
    path = ask_text("请输入保存路径(回车默认 history.json): ", default="history.json")
    saved = state.history.save_history(path)
    print(f"历史记录已保存至: {saved}")


def action_history_load(state):
    path = ask_path("请输入历史记录JSON文件路径: ", must_exist=True)
    count = state.history.load_history(path)
    print(f"已加载 {count} 条历史记录。")


def action_history_view_result(state):
    path = ask_path("请输入历史结果Excel文件路径: ", must_exist=True)
    df = state.history.load_result(path)
    print_df(df.head(50), f"结果文件预览（共 {len(df)} 行）")
    if ask_yes_no("是否将该结果设为当前工作数据?"):
        state.df = df.reset_index(drop=True)
        state.current_sheet = os.path.splitext(os.path.basename(path))[0]
        state.history.add_record("加载历史结果", f"设为当前数据: {path}", path)
        print("已设为当前工作数据。")


def action_history_clear(state):
    if ask_yes_no("确定清空全部历史记录?"):
        state.history.clear()
        print("历史记录已清空。")


def menu_history(state):
    run_submenu("历史记录管理", [
        ("查看操作历史", action_history_show),
        ("保存历史记录（JSON）", action_history_save),
        ("加载历史记录（JSON）", action_history_load),
        ("查看/加载历史结果文件", action_history_view_result),
        ("清空历史记录", action_history_clear),
    ], state)


# ---------------------------------------------------------------------------
# Main menu and dispatch
# ---------------------------------------------------------------------------

MODULES = [
    ("数据导入", menu_import),
    ("数据格式操作", menu_format),
    ("数据内容清洗", menu_cleaning),
    ("统计分析", menu_analysis),
    ("数据拆分与导出", menu_split),
    ("历史记录管理", menu_history),
]


def print_main_menu():
    print("\n==== 命令行数据预处理与分析工具 ====")
    for i, (name, _) in enumerate(MODULES, 1):
        print(f"{i}. {name}")
    print("0. 退出程序")
    print(f"提示: 任意输入处可用 :m 返回主菜单, :q 退出, :1~:{len(MODULES)} 直接切换功能。")


def _main_loop(state):
    pending = None
    while True:
        if pending is None:
            print_main_menu()
            try:
                raw = read_input("请选择功能编号: ")
            except JumpRequest as jump:
                pending = jump.target
                continue
            except BackToMain:
                continue
            if raw == "0":
                print("感谢使用，再见！")
                return
            if not (raw.isdigit() and 1 <= int(raw) <= len(MODULES)):
                print("输入无效，请输入菜单中的编号。")
                continue
            pending = int(raw)
        try:
            MODULES[pending - 1][1](state)
            pending = None
        except JumpRequest as jump:
            pending = jump.target
        except BackToMain:
            pending = None


def run():
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具。")
    try:
        _main_loop(state)
    except ExitApp:
        print("感谢使用，再见！")
