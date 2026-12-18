"""Interactive command-line interface: menus, prompts, state and command handlers."""
import json
import os

from analysis import (
    VALID_BINNING_METHODS,
    VALID_CORRELATION_METHODS,
    compute_correlation,
    compute_missing_statistics,
    detect_outliers_iqr,
    get_descriptive_stats,
    get_frequency_distribution,
    get_iqr_summary,
)
from data_processor import (
    CASE_STYLES,
    NUMERIC_FORMATS,
    QUALIFIER_MODES,
    STRING_MODES,
    FormattingRule,
    apply_formatting_rules,
    column_to_row,
    delete_missing_values,
    handle_missing_values_fill,
    load_mapping_table,
    mark_outliers_iqr,
    replace_outliers_iqr,
    replace_enum_values,
    format_numeric,
    row_to_column,
    standardize_dates,
    process_strings,
    zscore_normalize,
)
from excel_io import (
    SUPPORTED_EXTENSIONS,
    build_metadata_report,
    format_metadata_report,
    list_worksheets,
    load_worksheets,
    preview_rows,
)
from exporter import CSV_ENCODINGS, export_csv_batch, export_split_excel
from history import OperationHistory
from menu import MAIN_MENU
from validators import (
    ValidationResult,
    validate_choice,
    validate_column,
    validate_column_list,
    validate_date_format,
    validate_file_path,
    validate_float,
    validate_int,
    validate_output_dir,
    validate_sheet_selection,
    validate_text,
    validate_yes_no,
)

PREVIEW_DEFAULT = 5
MAPPING_EXTENSIONS = (".csv", ".xlsx", ".xls")
WORK_DIR = os.getcwd()
HISTORY_DIR = os.path.join(WORK_DIR, "output", "history")
EXPORT_DIR = os.path.join(WORK_DIR, "output", "export")
MAIN_KEYS = [item.commandKey for item in MAIN_MENU.items]


class BackToMain(Exception):
    """Raised when the user types 'm' to return to the main menu."""


class JumpTo(Exception):
    """Raised when the user types g<number> to switch directly to another main function."""

    def __init__(self, key: str):
        super().__init__(key)
        self.key = key


class AppState:
    def __init__(self):
        self.file_path = ""
        self.sheet_names = []
        self.datasets = {}
        self.current = None
        self.preview_rows = PREVIEW_DEFAULT
        self.rules = []
        self.history = OperationHistory(HISTORY_DIR)

    def current_df(self):
        if self.current is None or self.current not in self.datasets:
            print("尚未加载数据，请先执行【数据导入】。")
            return None
        return self.datasets[self.current]

    def add_dataset(self, name, df, make_current: bool = True) -> str:
        base = str(name)
        unique = base
        n = 2
        while unique in self.datasets:
            unique = f"{base}_{n}"
            n += 1
        self.datasets[unique] = df
        if make_current:
            self.current = unique
        return unique


# ---------------------------------------------------------------- prompt helpers

def ask(prompt: str, validator=None):
    """Read a validated input. Supports 'm' (main menu) and 'g<n>' (jump to main function n)."""
    while True:
        raw = input(prompt).strip()
        lowered = raw.lower()
        if lowered == "m":
            raise BackToMain()
        if lowered.startswith("g") and lowered[1:].isdigit():
            idx = int(lowered[1:])
            if 1 <= idx <= len(MAIN_KEYS):
                raise JumpTo(MAIN_KEYS[idx - 1])
            print("无效的主菜单编号。")
            continue
        if validator is None:
            return raw
        result = validator(raw)
        if result.isValid:
            return result.value
        print(result.chinesePrompt)


def ask_int(prompt, low=None, high=None, default=None):
    return ask(prompt, lambda t: validate_int(t, low, high, default))


def ask_float(prompt, low=None, high=None, default=None):
    return ask(prompt, lambda t: validate_float(t, low, high, default))


def ask_choice(prompt, choices, default=None):
    return ask(prompt, lambda t: validate_choice(t, choices, default))


def ask_text(prompt, allow_empty=False, default=None):
    return ask(prompt, lambda t: validate_text(t, allow_empty, default))


def ask_yes_no(prompt, default=False):
    return ask(prompt, lambda t: validate_yes_no(t, default))


def ask_dir(prompt, default):
    return ask(prompt, lambda t: validate_output_dir(t, default))


def ask_column(df, prompt):
    columns = list(df.columns)
    print("可选字段：" + "、".join(f"{i}.{c}" for i, c in enumerate(columns, 1)))
    return ask(prompt, lambda t: validate_column(t, columns))


def _optional_column(text, columns) -> ValidationResult:
    if not (text or "").strip():
        return ValidationResult(True, "", None)
    return validate_column(text, columns)


def _optional_column_list(text, columns) -> ValidationResult:
    if not (text or "").strip():
        return ValidationResult(True, "", None)
    return validate_column_list(text, columns)


def run_submenu(state, title, options):
    """Run a sub-menu. options: list of (label, handler(state))."""
    while True:
        print(f"\n--- {title} ---")
        for i, (label, _) in enumerate(options, 1):
            print(f"  {i}. {label}")
        print("  0. 返回主菜单（输入 g<编号> 可直接切换主功能，输入 m 返回主菜单）")
        choice = ask_int("请选择操作编号: ", 0, len(options))
        if choice == 0:
            return
        try:
            options[choice - 1][1](state)
        except (BackToMain, JumpTo):
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")


def _store(state, op_name, summary, df, suffix):
    name = state.add_dataset(f"{state.current}_{suffix}", df)
    state.history.record(op_name, summary, df)
    print(f"已生成新数据集 '{name}'：{len(df)} 行 × {df.shape[1]} 列。")
    return name


def _preview(df, n):
    print(preview_rows(df, n).to_string())


# ---------------------------------------------------------------- data import

def import_file(state):
    path = ask("请输入Excel文件路径（.xlsx/.xls）: ",
               lambda t: validate_file_path(t, SUPPORTED_EXTENSIONS))
    sheets = list_worksheets(path)
    state.file_path = path
    state.sheet_names = sheets
    print(f"文件 {os.path.basename(path)} 共包含 {len(sheets)} 个工作表：")
    for i, name in enumerate(sheets, 1):
        print(f"  {i}. {name}")
    load_selected_sheets(state)


def load_selected_sheets(state):
    if not state.file_path:
        print("请先执行【导入Excel文件】。")
        return
    selected = ask(
        "请选择工作表编号或名称（多个用逗号分隔，all表示全部，直接回车默认第一个）: ",
        lambda t: validate_sheet_selection(t, state.sheet_names),
    )
    frames = load_worksheets(state.file_path, selected)
    first = None
    for sheet, df in frames.items():
        name = state.add_dataset(sheet, df, make_current=first is None)
        if first is None:
            first = name
        print(f"已加载工作表 '{sheet}'：{len(df)} 行 × {df.shape[1]} 列（数据集名：{name}）")
    state.history.record("数据导入", f"工作表：{'、'.join(selected)}", frames[selected[0]])


def switch_dataset(state):
    if not state.datasets:
        print("尚无可用数据集。")
        return
    names = list(state.datasets)
    for i, name in enumerate(names, 1):
        mark = "（当前）" if name == state.current else ""
        print(f"  {i}. {name}{mark}")
    choice = ask_int("请选择数据集编号: ", 1, len(names))
    state.current = names[choice - 1]
    print(f"当前数据集已切换为 '{state.current}'。")


def show_metadata(state):
    df = state.current_df()
    if df is None:
        return
    print(format_metadata_report(build_metadata_report(df)))


def preview_data(state):
    df = state.current_df()
    if df is None:
        return
    n = ask_int(f"请输入预览行数 [默认 {state.preview_rows}]: ", 1, 1000, state.preview_rows)
    _preview(df, n)


def set_preview_rows(state):
    state.preview_rows = ask_int("请输入默认预览行数（1-1000）[默认 5]: ", 1, 1000, PREVIEW_DEFAULT)
    print(f"默认预览行数已设置为 {state.preview_rows}。")


# ---------------------------------------------------------------- format operations

def handle_row_to_column(state):
    df = state.current_df()
    if df is None:
        return
    key = ask_column(df, "请选择聚合键字段: ")
    value_cols = ask("请选择值字段（多个用逗号分隔）: ",
                     lambda t: validate_column_list(t, list(df.columns)))
    if key in value_cols:
        print("值字段不能包含聚合键字段，请重新操作。")
        return
    connector = ask_text("请输入中间连接符 [默认 _]: ", allow_empty=True, default="_")
    prefix = ask_text("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可留空）: ", allow_empty=True)
    result = row_to_column(df, key, value_cols, connector, prefix, suffix)
    _store(state, "行转列", f"聚合键={key}，值字段={value_cols}", result, "行转列")


def handle_column_to_row(state):
    df = state.current_df()
    if df is None:
        return
    column = ask_column(df, "请选择需要按分隔符展开的字段: ")
    delimiter = ask_choice("分隔符 auto(自动识别)/comma/semicolon/space/tab [默认 auto]: ",
                           ["auto", "comma", "semicolon", "space", "tab"], "auto")
    qualifier = ask_choice("文本标识模式 none/single/double/all [默认 none]: ",
                           list(QUALIFIER_MODES), "none")
    connector = ask_text("请输入中间连接符（用于位置列名）[默认 _]: ", allow_empty=True, default="_")
    prefix = ask_text("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可留空）: ", allow_empty=True)
    result = column_to_row(df, column, delimiter, qualifier, connector, prefix, suffix)
    _store(state, "列转行", f"字段={column}，分隔符={delimiter}，标识={qualifier}",
           result, "列转行")


def _add_rule(state, df, rule):
    preview = apply_formatting_rules(df.head(state.preview_rows), [rule])
    state.rules.append(rule)
    print(f"规则已加入待执行列表：{rule.describe()}")
    print("预览结果：")
    print(preview[[rule.column]].to_string(index=False))


def handle_enum_replace(state):
    df = state.current_df()
    if df is None:
        return
    column = ask_column(df, "请选择需要替换枚举值的字段: ")
    path = ask("请输入映射表路径（.csv/.xlsx，首行为表头，第一列原值，第二列新值）: ",
               lambda t: validate_file_path(t, MAPPING_EXTENSIONS))
    mapping = load_mapping_table(path)
    rule = FormattingRule(ruleType="enumReplacement", column=column,
                          mapping=mapping, mappingPath=path)
    _add_rule(state, df, rule)


def handle_numeric_format(state):
    df = state.current_df()
    if df is None:
        return
    column = ask_column(df, "请选择数值字段: ")
    fmt = ask_choice("数值格式 decimal(小数)/percentage(百分比)/scientific(科学计数法) [默认 decimal]: ",
                     list(NUMERIC_FORMATS), "decimal")
    places = ask_int("保留小数位数（0-10）[默认 2]: ", 0, 10, 2)
    rule = FormattingRule(ruleType="numericFormat", column=column,
                          decimalPlaces=places, numericFormat=fmt)
    _add_rule(state, df, rule)


def handle_date_format(state):
    df = state.current_df()
    if df is None:
        return
    column = ask_column(df, "请选择日期字段: ")
    fmt = ask("日期格式：直接回车为 ISO 8601（YYYY-MM-DD），或输入 strftime 格式如 %Y/%m/%d: ",
              lambda t: validate_date_format(t))
    rule = FormattingRule(ruleType="dateFormat", column=column, dateFormat=fmt)
    _add_rule(state, df, rule)


def handle_string_process(state):
    df = state.current_df()
    if df is None:
        return
    column = ask_column(df, "请选择字符串字段: ")
    mode = ask_choice("字符串处理模式 caseConversion(大小写)/spaceRemoval(去空格)/"
                      "specialCharFilter(特殊字符过滤) [默认 caseConversion]: ",
                      list(STRING_MODES), "caseConversion")
    style = "upper"
    if mode == "caseConversion":
        style = ask_choice("大小写方式 upper/lower/title [默认 upper]: ",
                           list(CASE_STYLES), "upper")
    rule = FormattingRule(ruleType="stringProcessing", column=column,
                          stringMode=mode, caseStyle=style)
    _add_rule(state, df, rule)


def apply_pending_rules(state):
    df = state.current_df()
    if df is None:
        return
    if not state.rules:
        print("当前没有待执行的格式化规则。")
        return
    count = len(state.rules)
    result = apply_formatting_rules(df, state.rules)
    state.rules = []
    _store(state, "应用格式化规则", f"规则数={count}", result, "格式化")


def show_pending_rules(state):
    if not state.rules:
        print("当前没有待执行的格式化规则。")
        return
    for i, rule in enumerate(state.rules, 1):
        print(f"  {i}. {rule.describe()}")


def clear_pending_rules(state):
    state.rules = []
    print("已清空待执行的格式化规则。")


# ---------------------------------------------------------------- cleaning

def show_missing_stats(state):
    df = state.current_df()
    if df is None:
        return
    stats = compute_missing_statistics(df)
    print("按字段统计：")
    print(stats["field"].to_string(index=False))
    rec = stats["record"]
    print(f"按记录统计：存在缺失值的记录 {rec['missingCount']} 条，"
          f"占比 {rec['missingRatio']:.2%}（共 {rec['totalRecords']} 条）")
    state.history.record("缺失值统计", f"存在缺失值的记录 {rec['missingCount']} 条")


def handle_delete_missing(state):
    df = state.current_df()
    if df is None:
        return
    cols = list(df.columns)
    subset_text = ask("请输入参与判断的字段（多个用逗号分隔，直接回车表示全部字段）: ",
                      lambda t: _optional_column_list(t, cols))
    how = ask_choice("删除规则 any(任一缺失即删除)/all(全部缺失才删除) [默认 any]: ",
                     ["any", "all"], "any")
    result = delete_missing_values(df, subset_text or None, how)
    print(f"已删除 {len(df) - len(result)} 条记录。")
    _store(state, "删除缺失值", f"字段={subset_text or '全部'}，规则={how}", result, "去缺失")


def handle_fill_missing(state):
    df = state.current_df()
    if df is None:
        return
    column = ask_column(df, "请选择需要填充的字段: ")
    method = ask_choice("填充方法 mean/median/mode/ffill/bfill/constant [默认 mode]: ",
                        ["mean", "median", "mode", "ffill", "bfill", "constant"], "mode")
    if method == "constant":
        value = ask_text("请输入固定填充值: ")
        method = f"constant:{value}"
    result = handle_missing_values_fill(df, column, method)
    _store(state, "填充缺失值", f"字段={column}，方法={method}", result, "填充")


def handle_iqr_detect(state):
    df = state.current_df()
    if df is None:
        return
    column = ask_column(df, "请选择数值字段: ")
    summary = get_iqr_summary(df, column)
    print(f"IQR下界：{summary['lowerBound']:.4f}    IQR上界：{summary['upperBound']:.4f}")
    print(f"异常值数量：{summary['outlierCount']}")
    outliers = detect_outliers_iqr(df, column)
    if len(outliers):
        print(outliers.head(state.preview_rows).to_string())
    state.history.record("IQR异常值检测", f"字段={column}，异常值数={summary['outlierCount']}")
    if len(outliers) and ask_yes_no("是否将异常值记录保存为新数据集? (y/n) [默认 n]: ", False):
        _store(state, "保存异常值记录", f"字段={column}", outliers, "异常值")


def handle_outlier_mark(state):
    df = state.current_df()
    if df is None:
        return
    column = ask_column(df, "请选择数值字段: ")
    result = mark_outliers_iqr(df, column)
    flagged = int(result[f"{column}_outlier"].sum())
    print(f"已标记 {flagged} 条异常值，标记列为 {column}_outlier。")
    _store(state, "异常值标记", f"字段={column}，异常值数={flagged}", result, "异常标记")


def handle_outlier_replace(state):
    df = state.current_df()
    if df is None:
        return
    column = ask_column(df, "请选择数值字段: ")
    strategy = ask_choice("替换策略 clip(截断到边界)/median(中位数)/missing(置为缺失) [默认 clip]: ",
                          ["clip", "median", "missing"], "clip")
    result = replace_outliers_iqr(df, column, strategy)
    _store(state, "异常值替换", f"字段={column}，策略={strategy}", result, "异常替换")


def handle_zscore(state):
    df = state.current_df()
    if df is None:
        return
    column = ask_column(df, "请选择数值字段: ")
    threshold = ask_float("请输入Z-score异常阈值（默认 3.0）: ", 1e-9, 100, 3.0)
    result = zscore_normalize(df, column, threshold)
    flagged = int(result[f"{column}_zscore_outlier"].sum())
    print(f"Z-score标准化完成，|z| > {threshold} 的记录共 {flagged} 条。")
    _store(state, "Z-score标准化", f"字段={column}，阈值={threshold}", result, "zscore")


# ---------------------------------------------------------------- statistics

def show_descriptive(state):
    df = state.current_df()
    if df is None:
        return
    column = ask_column(df, "请选择字段: ")
    stats = get_descriptive_stats(df, column)
    print(json.dumps(stats, ensure_ascii=False, indent=2, default=str))
    state.history.record("描述性统计", f"字段={column}")


def show_frequency(state):
    df = state.current_df()
    if df is None:
        return
    column = ask_column(df, "请选择数值字段: ")
    method = ask_choice("分箱方法 equalWidth(等宽)/equalFrequency(等频) [默认 equalWidth]: ",
                        list(VALID_BINNING_METHODS), "equalWidth")
    bins = ask_int("分箱数量（2-100）[默认 10]: ", 2, 100, 10)
    table = get_frequency_distribution(df, column, method, bins)
    print(table.to_string(index=False))
    state.history.record("频数分布", f"字段={column}，方法={method}，分箱={bins}", table)


def show_correlation(state):
    df = state.current_df()
    if df is None:
        return
    col_a = ask_column(df, "请选择第一个数值字段: ")
    col_b = ask_column(df, "请选择第二个数值字段: ")
    method = ask_choice("相关系数方法 pearson/spearman [默认 pearson]: ",
                        list(VALID_CORRELATION_METHODS), "pearson")
    value = compute_correlation(df, col_a, col_b, method)
    strength = abs(value)
    level = "弱" if strength < 0.3 else ("中等" if strength < 0.7 else "强")
    print(f"{method} 相关系数：{value:.4f}（相关性{level}）")
    state.history.record("相关系数", f"{col_a} 与 {col_b}，{method}={value:.4f}")


# ---------------------------------------------------------------- export

def handle_split_export(state):
    df = state.current_df()
    if df is None:
        return
    field = ask_column(df, "请选择用于拆分的分类字段: ")
    output_dir = ask_dir(f"请输入输出目录 [默认 {EXPORT_DIR}]: ", EXPORT_DIR)
    use_rules = ask_yes_no("是否应用已配置的格式化规则? (y/n) [默认 n]: ", False)
    rules = state.rules if (use_rules and state.rules) else None
    outputs = export_split_excel(df, field, output_dir, rules)
    print(f"共导出 {len(outputs)} 个Excel文件：")
    for out in outputs:
        print(f"  {out.filePath}（工作表：{out.sheetName}）")
    state.history.record("拆分导出Excel", f"字段={field}，文件数={len(outputs)}")


def handle_csv_export(state):
    df = state.current_df()
    if df is None:
        return
    scope = ask_choice("导出范围 current(当前数据集)/all(全部数据集) [默认 current]: ",
                       ["current", "all"], "current")
    if scope == "all":
        datasets = dict(state.datasets)
    else:
        datasets = {state.current: df}
    separator = ask_choice("分隔符 comma/semicolon/tab [默认 comma]: ",
                           ["comma", "semicolon", "tab"], "comma")
    encoding = ask_choice("编码 utf-8-sig/utf-8/gbk [默认 utf-8-sig]: ",
                          list(CSV_ENCODINGS), "utf-8-sig")
    split_field = ask("按字段拆分为多个CSV（直接回车不拆分）: ",
                      lambda t: _optional_column(t, list(df.columns))) or None
    use_rules = ask_yes_no("是否应用已配置的格式化规则? (y/n) [默认 n]: ", False)
    rules = state.rules if (use_rules and state.rules) else None
    output_dir = ask_dir(f"请输入输出目录 [默认 {EXPORT_DIR}]: ", EXPORT_DIR)
    outputs = export_csv_batch(datasets, output_dir, separator, encoding, rules, split_field)
    print(f"共导出 {len(outputs)} 个CSV文件：")
    for out in outputs:
        print(f"  {out.filePath}")
    state.history.record("批量导出CSV", f"数据集数={len(datasets)}，文件数={len(outputs)}")


# ---------------------------------------------------------------- history

def show_history(state):
    entries = state.history.entries
    if not entries:
        print("暂无操作历史。")
        return
    print(f"{'编号':<6}{'时间':<22}{'操作':<18}结果摘要")
    for e in entries:
        print(f"{e.index:<6}{e.timestamp:<22}{e.operationName:<18}{e.resultSummary}")


def load_history_result(state):
    entries = state.history.entries
    if not entries:
        print("暂无可加载的历史结果。")
        return
    idx = ask_int(f"请输入要加载的历史结果编号（1-{len(entries)}）: ", 1, len(entries))
    df = state.history.load_result(idx)
    name = state.add_dataset(f"历史结果_{idx}", df)
    print(f"已加载历史结果为数据集 '{name}'，{len(df)} 行 × {df.shape[1]} 列。")
    _preview(df, state.preview_rows)


def save_current_to_history(state):
    df = state.current_df()
    if df is None:
        return
    summary = ask_text(f"请输入结果摘要（可留空，默认使用数据集名称）: ", allow_empty=True)
    state.history.record("手动保存结果", summary or f"数据集 {state.current}", df)
    print("结果已保存到操作历史。")


def export_history_log(state):
    default_path = os.path.join(HISTORY_DIR, "history_log.json")
    path = ask_text(f"请输入日志文件路径 [默认 {default_path}]: ", allow_empty=True) or default_path
    saved = state.history.export_log(path)
    print(f"历史日志已导出到：{saved}")


# ---------------------------------------------------------------- menus

def menu_import(state):
    run_submenu(state, "数据导入", [
        ("导入Excel文件（自动识别工作表）", import_file),
        ("选择工作表导入（单个/多个/全部）", load_selected_sheets),
        ("切换当前数据集", switch_dataset),
        ("查看数据元数据报告", show_metadata),
        ("数据预览", preview_data),
        ("设置默认预览行数", set_preview_rows),
    ])


def menu_format(state):
    run_submenu(state, "数据格式操作", [
        ("行转列（聚合键 + 值字段）", handle_row_to_column),
        ("列转行（按分隔符逐行展开）", handle_column_to_row),
        ("枚举值替换（映射表）", handle_enum_replace),
        ("数值格式化（小数位/百分比/科学计数法）", handle_numeric_format),
        ("日期标准化（ISO 8601/自定义）", handle_date_format),
        ("字符串处理（大小写/去空格/特殊字符过滤）", handle_string_process),
        ("应用全部待执行的格式化规则", apply_pending_rules),
        ("查看待执行的格式化规则", show_pending_rules),
        ("清空待执行的格式化规则", clear_pending_rules),
    ])


def menu_clean(state):
    run_submenu(state, "数据内容清洗", [
        ("缺失值统计（字段/记录维度）", show_missing_stats),
        ("删除缺失值", handle_delete_missing),
        ("填充缺失值", handle_fill_missing),
        ("IQR异常值检测", handle_iqr_detect),
        ("异常值标记", handle_outlier_mark),
        ("异常值替换", handle_outlier_replace),
        ("Z-score标准化与异常标记", handle_zscore),
    ])


def menu_stats(state):
    run_submenu(state, "统计分析", [
        ("描述性统计", show_descriptive),
        ("频数分布（等宽/等频分箱）", show_frequency),
        ("相关系数（Pearson/Spearman）", show_correlation),
    ])


def menu_export(state):
    run_submenu(state, "数据拆分与导出", [
        ("按分类字段拆分并导出Excel（独立文件）", handle_split_export),
        ("批量导出CSV", handle_csv_export),
    ])


def menu_history(state):
    run_submenu(state, "操作历史", [
        ("查看操作历史记录", show_history),
        ("加载历史结果为当前数据集", load_history_result),
        ("保存当前结果到历史", save_current_to_history),
        ("导出历史日志（JSON）", export_history_log),
    ])


HANDLERS = {
    "import": menu_import,
    "format": menu_format,
    "clean": menu_clean,
    "stats": menu_stats,
    "export": menu_export,
    "history": menu_history,
}


def show_main_menu() -> str:
    print(MAIN_MENU.render(zero_label="退出程序"))
    print("提示：在任意子菜单中输入 g<编号> 可直接切换到对应主功能，输入 m 返回主菜单。")
    choice = ask_int("请选择功能编号: ", 0, len(MAIN_KEYS))
    return "exit" if choice == 0 else MAIN_KEYS[choice - 1]


def run_app():
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具。")
    pending = None
    while True:
        try:
            if pending is None:
                key = show_main_menu()
            else:
                key = pending
                pending = None
            if key == "exit":
                break
            HANDLERS[key](state)
        except JumpTo as jump:
            pending = jump.key
        except BackToMain:
            pending = None
        except (EOFError, KeyboardInterrupt):
            print("\n检测到退出信号。")
            break
        except Exception as exc:
            print(f"发生错误：{exc}")
    print("感谢使用，再见！")
