"""Interactive command-line interface with Chinese prompts."""
import os
import re

import pandas as pd

from . import analysis, data_io, data_processor as dp, exporter
from .state import SessionState


class JumpTo(Exception):
    """Raised by ask() to switch to another menu immediately."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


HINT = ("提示：输入 m 返回主菜单，h 查看历史，q 退出程序，"
        "g1~g5 直接切换功能（g1导入 g2格式 g3清洗 g4统计 g5导出）。")
MODULE_SHORTCUTS = {"g1": "import", "g2": "format", "g3": "clean",
                    "g4": "stats", "g5": "export"}

DELIMITER_OPTIONS = [("逗号 ,", ","), ("分号 ;", ";"), ("竖线 |", "|"),
                     ("空格", " "), ("制表符", "\t"), ("换行符", "\n")]
QUOTE_OPTIONS = [("不加标记", "none"), ("单引号 '", "single"), ('双引号 "', "double")]
MISSING_OPTIONS = [("均值填充", "mean"), ("中位数填充", "median"), ("众数填充", "mode"),
                   ("填充为0", "zero"), ("前向填充", "ffill"), ("后向填充", "bfill")]
NUMBER_OPTIONS = [("保留小数位", "decimal"), ("百分比格式", "percent"),
                  ("科学计数法", "scientific")]
DATE_OPTIONS = [("%Y-%m-%d（如 2024-01-31）", "%Y-%m-%d"),
                ("%Y/%m/%d（如 2024/01/31）", "%Y/%m/%d"),
                ("%Y年%m月%d日（如 2024年01月31日）", "%Y年%m月%d日"),
                ("%Y%m%d（如 20240131）", "%Y%m%d")]
STRING_OPTIONS = [("转大写", "upper"), ("转小写", "lower"), ("首字母大写", "title"),
                  ("去除首尾空格", "strip"), ("去除所有空格", "remove_spaces"),
                  ("过滤特殊字符", "filter_special")]
OUTLIER_OPTIONS = [("标记异常值（新增标记列）", "mark"), ("截断至IQR边界", "cap"),
                   ("替换为中位数", "median")]
DROP_SCOPE_OPTIONS = [("所有字段", "all"), ("仅所选字段", "selected")]
DROP_HOW_OPTIONS = [("含有任一缺失值即删除（any）", "any"),
                    ("全部为缺失才删除（all）", "all")]
DISTRIBUTION_OPTIONS = [("等宽分箱", "width"), ("等频分箱", "frequency")]
CORRELATION_OPTIONS = [("Pearson（线性相关）", "pearson"),
                       ("Spearman（秩相关）", "spearman")]


# ---------------------------------------------------------------- input helpers

def ask(prompt):
    """Read a line; global commands raise JumpTo to switch menus."""
    raw = input(prompt).strip()
    command = raw.lower()
    if command == "m":
        raise JumpTo("main")
    if command == "h":
        raise JumpTo("history")
    if command == "q":
        raise JumpTo("quit")
    if command in MODULE_SHORTCUTS:
        raise JumpTo(MODULE_SHORTCUTS[command])
    return raw


def ask_text(prompt, default=""):
    raw = ask(prompt)
    return raw if raw else default


def ask_nonempty(prompt):
    while True:
        value = ask(prompt)
        if value:
            return value
        print("输入不能为空，请重新输入。")


def ask_int(prompt, minimum=None, maximum=None, default=None):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("请输入有效的整数。")
            continue
        if (minimum is not None and value < minimum) or \
                (maximum is not None and value > maximum):
            print(f"请输入 {minimum} 到 {maximum} 之间的整数。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    suffix = "(Y/n)" if default else "(y/N)"
    while True:
        raw = ask(f"{prompt} {suffix}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_index_list(prompt, count):
    """Ask for several 1-based indices separated by commas; return 0-based unique list."""
    while True:
        raw = ask(prompt)
        parts = [p for p in re.split(r"[,，\s]+", raw) if p]
        if not parts:
            print("请至少输入一个编号。")
            continue
        try:
            numbers = [int(p) for p in parts]
        except ValueError:
            print("编号必须为整数，请重新输入。")
            continue
        if any(n < 1 or n > count for n in numbers):
            print(f"编号必须在 1 到 {count} 之间。")
            continue
        result = []
        for n in numbers:
            if n - 1 not in result:
                result.append(n - 1)
        return result


def show_menu(title, items, back_label="返回上一级"):
    print(f"\n========== {title} ==========")
    for i, label in enumerate(items, 1):
        print(f"  {i}. {label}")
    print(f"  0. {back_label}")
    print(HINT)
    return ask_int("请输入功能编号: ", 0, len(items))


def choose_option(title, options):
    """Show (label, value) options and return the selected value."""
    print(f"\n{title}")
    for i, (label, _) in enumerate(options, 1):
        print(f"  {i}. {label}")
    index = ask_int("请选择编号: ", 1, len(options))
    return options[index - 1][1]


def _eligible_columns(df, numeric_only):
    cols = list(df.columns)
    if numeric_only:
        cols = [c for c in cols if pd.api.types.is_numeric_dtype(df[c])]
    if not cols:
        raise ValueError("没有符合条件的字段。")
    return cols


def select_column(df, prompt="请选择字段编号: ", numeric_only=False):
    cols = _eligible_columns(df, numeric_only)
    print("可选字段：")
    for i, col in enumerate(cols, 1):
        label = data_io.TYPE_LABELS[data_io.infer_column_type(df[col])]
        print(f"  {i}. {col}  [{label}]")
    index = ask_int(prompt, 1, len(cols))
    return cols[index - 1]


def select_columns(df, prompt, numeric_only=False, min_count=1):
    cols = _eligible_columns(df, numeric_only)
    print("可选字段：")
    for i, col in enumerate(cols, 1):
        print(f"  {i}. {col}")
    while True:
        indices = ask_index_list(prompt + "（多个用逗号分隔）: ", len(cols))
        if len(indices) < min_count:
            print(f"至少需要选择 {min_count} 个字段。")
            continue
        return [cols[i] for i in indices]


def require_data(state):
    if not state.has_data():
        print("尚未加载数据，请先执行“数据导入”。")
        return False
    return True


def offer_result(state, df, operation, detail, set_working=False):
    """Preview a result table, optionally adopt it and/or save it as Excel, then log it."""
    print("结果预览（前10行）:")
    print(df.head(10).to_string(index=False))
    print(f"共 {len(df)} 行")
    if set_working and ask_yes_no("是否将该结果设为当前工作数据？", True):
        state.set_dataframe(df)
        print("已更新当前工作数据。")
    path = None
    if ask_yes_no("是否将结果保存为Excel文件？", False):
        name = ask_text(f"请输入结果名称（默认：{operation}）: ", operation)
        path = state.save_result(df, name)
        print(f"已保存：{path}")
    state.log(operation, detail, path)


def add_format_rule(state, rule):
    sample = dp.apply_format_rules(state.current_df.head(10), [rule])
    print("规则效果预览（前5行）:")
    print(sample.head(5).to_string(index=False))
    if ask_yes_no("确认添加该格式规则（导出时生效）？", True):
        state.format_rules.append(rule)
        state.log("添加格式规则", dp.describe_rule(rule))
        print("规则已添加。")
    else:
        print("已取消添加。")


# ---------------------------------------------------------------- dispatch helpers

def run_safely(handler, state):
    try:
        handler(state)
    except (JumpTo, EOFError):
        raise
    except Exception as exc:
        print(f"操作失败：{exc}")


def run_menu(state, title, items, handlers):
    while True:
        choice = show_menu(title, items)
        if choice == 0:
            return "main"
        run_safely(handlers[choice - 1], state)


# ---------------------------------------------------------------- data import

def action_import_file(state):
    path = data_io.validate_file_path(ask_nonempty("请输入Excel文件路径(.xlsx/.xls): "))
    sheets = data_io.list_sheets(path)
    print(f"该文件共有 {len(sheets)} 个工作表：")
    for i, name in enumerate(sheets, 1):
        print(f"  {i}. {name}")
    print("  1 - 选择单个工作表；2 - 选择多个工作表；3 - 批量导入全部工作表")
    mode = ask_int("请选择导入方式: ", 1, 3)
    if mode == 1:
        chosen = [sheets[ask_int("请输入工作表编号: ", 1, len(sheets)) - 1]]
    elif mode == 2:
        chosen = [sheets[i] for i in ask_index_list("请输入多个工作表编号: ", len(sheets))]
    else:
        chosen = list(sheets)
    datasets = data_io.load_sheets(path, chosen)
    state.load_datasets(path, datasets)
    df = state.current_df
    print(f"已导入 {len(chosen)} 个工作表，当前工作表：{state.active_sheet}")
    print(f"当前数据形状：{df.shape[0]} 行 × {df.shape[1]} 列")
    state.log("数据导入", f"文件: {path}; 工作表: {', '.join(map(str, chosen))}")


def action_switch_sheet(state):
    if not state.datasets:
        print("尚未导入任何工作表。")
        return
    names = list(state.datasets.keys())
    print("已导入的工作表：")
    for i, name in enumerate(names, 1):
        marker = "（当前）" if name == state.active_sheet else ""
        print(f"  {i}. {name}{marker}")
    index = ask_int("请选择工作表编号: ", 1, len(names))
    if not ask_yes_no("切换工作表将丢弃当前工作数据中的未导出修改，是否继续？", False):
        print("已取消。")
        return
    state.activate_sheet(names[index - 1])
    state.log("切换工作表", state.active_sheet)
    print(f"已切换到工作表：{state.active_sheet}")


def action_metadata(state):
    if not require_data(state):
        return
    df = state.current_df
    print(f"数据形状：{df.shape[0]} 行 × {df.shape[1]} 列")
    print(data_io.get_metadata(df).to_string(index=False))
    state.log("查看元信息", f"形状 {df.shape}")


def action_preview(state):
    if not require_data(state):
        return
    rows = ask_int("请输入预览行数(1-1000，默认5): ", 1, 1000, default=5)
    print(data_io.preview_data(state.current_df, rows).to_string())


# ---------------------------------------------------------------- format operations

def action_row_to_column(state):
    if not require_data(state):
        return
    df = state.current_df
    key = select_column(df, "请选择聚合键字段编号: ")
    values = select_columns(df, "请选择值字段编号")
    delimiter = choose_option("请选择分隔符（不同记录之间使用）", DELIMITER_OPTIONS)
    connector = ask_text("请输入值字段之间的连接符（可留空）: ")
    prefix = ask_text("请输入前缀文本（可留空）: ")
    suffix = ask_text("请输入后缀文本（可留空）: ")
    result = dp.row_to_column(df, key, values, delimiter, connector, prefix, suffix)
    detail = f"键: {key}; 值字段: {', '.join(map(str, values))}"
    offer_result(state, result, "行转列", detail, set_working=True)


def action_column_to_row(state):
    if not require_data(state):
        return
    df = state.current_df
    columns = select_columns(df, "请选择要转换的字段编号")
    delimiter = choose_option("请选择分隔符", DELIMITER_OPTIONS)
    connector = ask_text("请输入字段名与值之间的连接符（默认 =）: ", "=")
    prefix = ask_text("请输入前缀文本（可留空）: ")
    suffix = ask_text("请输入后缀文本（可留空）: ")
    quote = choose_option("请选择文本标记方式", QUOTE_OPTIONS)
    result = dp.column_to_row(df, columns, delimiter, connector, prefix, suffix, quote)
    detail = f"字段: {', '.join(map(str, columns))}; 标记: {quote}"
    offer_result(state, result, "列转行", detail, set_working=True)


def action_enum_replace(state):
    if not require_data(state):
        return
    column = select_column(state.current_df, "请选择需替换的字段编号: ")
    path = ask_nonempty("请输入映射文件路径(第一列原值，第二列新值，支持 xlsx/xls/csv): ")
    mapping = dp.load_mapping_table(path.strip('"'))
    print(f"已读取映射关系 {len(mapping)} 条。")
    rule = {"kind": "enum", "column": column, "mapping": mapping, "source": path}
    add_format_rule(state, rule)


def action_number_format(state):
    if not require_data(state):
        return
    column = select_column(state.current_df, "请选择数值字段编号: ", numeric_only=True)
    mode = choose_option("请选择数值格式化方式", NUMBER_OPTIONS)
    decimals = ask_int("请输入小数位数(0-10，默认2): ", 0, 10, default=2)
    rule = {"kind": "number", "column": column, "mode": mode, "decimals": decimals}
    add_format_rule(state, rule)


def action_date_standardize(state):
    if not require_data(state):
        return
    column = select_column(state.current_df, "请选择日期字段编号: ")
    fmt = choose_option("请选择目标日期格式", DATE_OPTIONS + [("自定义格式", "custom")])
    if fmt == "custom":
        fmt = ask_nonempty("请输入 strftime 格式（如 %Y-%m-%d）: ")
    try:
        import datetime as _dt
        _dt.datetime(2024, 1, 31).strftime(fmt)
    except ValueError:
        print("日期格式无效，请重新配置。")
        return
    rule = {"kind": "date", "column": column, "format": fmt}
    add_format_rule(state, rule)


def action_string_process(state):
    if not require_data(state):
        return
    column = select_column(state.current_df, "请选择字符串字段编号: ")
    mode = choose_option("请选择字符串处理方式", STRING_OPTIONS)
    rule = {"kind": "string", "column": column, "mode": mode}
    add_format_rule(state, rule)


def action_manage_rules(state):
    if not state.format_rules:
        print("当前没有已配置的格式规则。")
        return
    for i, rule in enumerate(state.format_rules, 1):
        print(f"  {i}. {dp.describe_rule(rule)}")
    print("  1. 删除指定规则    2. 清空全部规则    0. 返回")
    choice = ask_int("请选择操作: ", 0, 2)
    if choice == 1:
        index = ask_int("请输入要删除的规则编号: ", 1, len(state.format_rules))
        removed = state.format_rules.pop(index - 1)
        state.log("删除格式规则", dp.describe_rule(removed))
        print("规则已删除。")
    elif choice == 2:
        if ask_yes_no("确认清空全部格式规则？", False):
            state.format_rules.clear()
            state.log("清空格式规则", "")
            print("所有格式规则已清空。")


# ---------------------------------------------------------------- data cleaning

def action_missing_stats(state):
    if not require_data(state):
        return
    field_table, records = dp.missing_statistics(state.current_df)
    field_table["缺失比例"] = field_table["缺失比例"].map(lambda x: f"{x:.2%}")
    print("按字段统计：")
    print(field_table.to_string(index=False))
    print("按记录统计：")
    print(f"  总记录数：{records['总记录数']}")
    print(f"  含缺失值记录数：{records['含缺失值记录数']}")
    print(f"  含缺失值记录比例：{records['含缺失值记录比例']:.2%}")
    state.log("缺失值统计", f"记录数 {records['总记录数']}")


def action_drop_missing(state):
    if not require_data(state):
        return
    df = state.current_df
    scope = choose_option("请选择参与判断的字段范围", DROP_SCOPE_OPTIONS)
    how = choose_option("请选择删除条件", DROP_HOW_OPTIONS)
    columns = None
    if scope == "selected":
        columns = select_columns(df, "请选择参与判断的字段编号")
    new_df = dp.drop_missing(df, how=how, columns=columns)
    removed = len(df) - len(new_df)
    print(f"将删除 {removed} 行，剩余 {len(new_df)} 行。")
    if removed == 0 or not ask_yes_no("确认执行删除？", True):
        print("已取消。")
        return
    state.set_dataframe(new_df)
    state.log("删除缺失值", f"范围 {scope}; 条件 {how}; 删除 {removed} 行")
    print("删除完成。")


def action_fill_missing(state):
    if not require_data(state):
        return
    df = state.current_df
    column = select_column(df, "请选择需要填充的字段编号: ")
    method = choose_option("请选择填充方式", MISSING_OPTIONS)
    before = int(df[column].isna().sum())
    new_df = dp.handle_missing_values_fill(df, column, method)
    filled = before - int(new_df[column].isna().sum())
    state.set_dataframe(new_df)
    state.log("填充缺失值", f"字段 {column}; 方式 {method}; 填充 {filled} 个")
    print(f"已填充 {filled} 个缺失值。")


def action_outlier_detect(state):
    if not require_data(state):
        return
    df = state.current_df
    column = select_column(df, "请选择数值字段编号: ", numeric_only=True)
    lower, upper = analysis.iqr_bounds(df[column])
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"IQR 下界：{lower:.4f}    上界：{upper:.4f}")
    print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / len(df):.2%}）")
    if not outliers.empty:
        print(outliers.head(10).to_string())
    path = None
    if not outliers.empty and ask_yes_no("是否保存异常值明细？", False):
        path = state.save_result(outliers, f"异常值_{column}")
        print(f"已保存：{path}")
    state.log("IQR异常值检测", f"字段 {column}; 异常值 {len(outliers)} 条", path)


def action_outlier_handle(state):
    if not require_data(state):
        return
    df = state.current_df
    column = select_column(df, "请选择数值字段编号: ", numeric_only=True)
    action = choose_option("请选择异常值处理方式", OUTLIER_OPTIONS)
    new_df = dp.handle_outliers(df, column, action)
    state.set_dataframe(new_df)
    state.log("异常值处理", f"字段 {column}; 方式 {action}")
    print("异常值处理完成。")


def action_zscore(state):
    if not require_data(state):
        return
    df = state.current_df
    column = select_column(df, "请选择数值字段编号: ", numeric_only=True)
    new_df = dp.zscore_normalize(df, column)
    state.set_dataframe(new_df)
    state.log("Z-score标准化", f"字段 {column}; 新增列 {column}_zscore")
    print(f"已新增列：{column}_zscore")


def action_undo(state):
    if state.undo():
        state.log("撤销上一步操作", "")
        print("已撤销上一步操作。")
    else:
        print("没有可撤销的操作。")


# ---------------------------------------------------------------- statistics

def action_descriptive(state):
    if not require_data(state):
        return
    df = state.current_df
    column = select_column(df, "请选择字段编号: ")
    stats = analysis.get_descriptive_stats(df, column)
    if "mean" in stats:
        print(f"字段“{column}”（数值型）描述性统计：")
        print(f"  均值：{stats['mean']:.4f}")
        print(f"  中位数：{stats['median']:.4f}")
        print(f"  标准差：{stats['std']:.4f}")
        print(f"  极差：{stats['range']:.4f}")
        q = stats["quartiles"]
        print(f"  四分位数：25% = {q['25%']:.4f}，75% = {q['75%']:.4f}")
    else:
        keys = list(stats["counts"].keys())
        table = pd.DataFrame({
            "取值": keys,
            "频数": [stats["counts"][k] for k in keys],
            "频率": [f"{stats['frequencies'][k]:.2%}" for k in keys],
        })
        print(f"字段“{column}”（分类型）描述性统计：")
        print(table.to_string(index=False))
        print(f"  众数：{stats['mode']}")
        print(f"  唯一值数量：{stats['unique_count']}")
    state.log("描述性统计", f"字段 {column}")


def action_distribution(state):
    if not require_data(state):
        return
    df = state.current_df
    column = select_column(df, "请选择数值字段编号: ", numeric_only=True)
    method = choose_option("请选择分箱方式", DISTRIBUTION_OPTIONS)
    bins = ask_int("请输入分箱数量(2-100，默认10): ", 2, 100, default=10)
    table = analysis.frequency_distribution(df[column], bins, method)
    print(table.to_string(index=False))
    path = None
    if ask_yes_no("是否保存该频数分布表？", False):
        path = state.save_result(table, f"频数分布_{column}")
        print(f"已保存：{path}")
    state.log("频数分布", f"字段 {column}; 方式 {method}; 分箱 {bins}", path)


def action_correlation(state):
    if not require_data(state):
        return
    df = state.current_df
    columns = select_columns(df, "请选择参与计算的数值字段编号", numeric_only=True, min_count=2)
    method = choose_option("请选择相关系数方法", CORRELATION_OPTIONS)
    corr = analysis.correlation_matrix(df, columns, method)
    print(corr.round(4).to_string())
    path = None
    if ask_yes_no("是否保存相关系数矩阵？", False):
        path = state.save_result(corr.reset_index(), f"相关系数_{method}")
        print(f"已保存：{path}")
    state.log("相关系数计算", f"方法 {method}; 字段 {', '.join(map(str, columns))}", path)


# ---------------------------------------------------------------- split & export

def action_split_export(state):
    if not require_data(state):
        return
    df = state.current_df
    column = select_column(df, "请选择作为拆分依据的分类字段编号: ")
    group_count = int(df[column].nunique(dropna=False))
    print(f"该字段共有 {group_count} 个取值，将生成 {group_count} 个独立Excel文件。")
    if group_count > 200 and not ask_yes_no("取值数量较多，是否继续？", False):
        print("已取消。")
        return
    default_dir = os.path.join(state.output_dir, "split")
    output_dir = ask_text(f"请输入输出目录（默认 {default_dir}）: ", default_dir)
    prefix = ask_text("请输入文件名前缀（可留空）: ")
    rules = None
    if state.format_rules and ask_yes_no("是否应用已配置的格式规则？", True):
        rules = list(state.format_rules)
    results = exporter.export_split_excel(df, column, output_dir, prefix, rules)
    for item in results:
        note = "（工作表名已按规则调整）" if item["renamed"] else ""
        print(f"  {item['file']} | 工作表：{item['sheet']} | {item['rows']} 行{note}")
    state.log("数据拆分导出", f"字段 {column}; 文件 {len(results)} 个; 目录 {output_dir}",
              output_dir)
    print(f"共导出 {len(results)} 个文件。")


def action_export_current(state):
    if not require_data(state):
        return
    default_path = os.path.join(state.output_dir, "export.xlsx")
    path = ask_text(f"请输入导出文件路径（默认 {default_path}）: ", default_path)
    rules = None
    if state.format_rules and ask_yes_no("是否应用已配置的格式规则？", True):
        rules = list(state.format_rules)
    saved = exporter.export_dataframe(state.current_df, path, rules)
    print(f"已导出：{saved}")
    state.log("导出当前数据", f"形状 {state.current_df.shape}", saved)


# ---------------------------------------------------------------- history

def action_view_history(state):
    if not state.history:
        print("暂无历史记录。")
        return
    table = pd.DataFrame([{
        "编号": h.get("id"),
        "时间": h.get("time"),
        "操作": h.get("operation"),
        "详情": h.get("detail"),
        "结果文件": h.get("result_file") or "-",
    } for h in state.history])
    print(table.to_string(index=False))


def action_history_detail(state):
    if not state.history:
        print("暂无历史记录。")
        return
    index = ask_int("请输入历史记录编号: ", 1, len(state.history))
    entry = state.history[index - 1]
    for key, value in entry.items():
        print(f"  {key}: {value}")


def action_save_current(state):
    if not require_data(state):
        return
    name = ask_text("请输入结果名称（默认：当前数据）: ", "当前数据")
    path = state.save_result(state.current_df, name)
    print(f"已保存：{path}")
    state.log("保存当前数据为结果", f"名称 {name}; 形状 {state.current_df.shape}", path)


def action_load_result(state):
    candidates = [h for h in state.history
                  if h.get("result_file") and os.path.isfile(h["result_file"])]
    if not candidates:
        print("没有可加载的历史结果文件。")
        return
    for i, h in enumerate(candidates, 1):
        print(f"  {i}. [{h.get('time')}] {h.get('operation')} - {h.get('result_file')}")
    index = ask_int("请选择要加载的结果编号: ", 1, len(candidates))
    entry = candidates[index - 1]
    df = pd.read_excel(entry["result_file"])
    if not ask_yes_no("加载后将替换当前工作数据，是否继续？", True):
        print("已取消。")
        return
    state.set_dataframe(df)
    state.log("加载历史结果", entry["result_file"])
    print(f"已加载为当前数据，形状：{df.shape[0]} 行 × {df.shape[1]} 列")


# ---------------------------------------------------------------- menus

def main_menu(state):
    items = ["数据导入", "数据格式操作", "数据内容清洗", "统计分析",
             "数据拆分与导出", "历史记录"]
    choice = show_menu("主菜单", items, back_label="退出程序")
    if choice == 0:
        return "quit"
    return ["import", "format", "clean", "stats", "export", "history"][choice - 1]


def import_menu(state):
    return run_menu(
        state, "数据导入",
        ["导入Excel文件", "切换当前工作表", "查看数据元信息", "数据预览"],
        [action_import_file, action_switch_sheet, action_metadata, action_preview])


def format_menu(state):
    return run_menu(
        state, "数据格式操作",
        ["行转列（聚合）", "列转行（逐行模式）", "枚举值替换", "数值格式化",
         "日期标准化", "字符串处理", "查看/管理格式规则"],
        [action_row_to_column, action_column_to_row, action_enum_replace,
         action_number_format, action_date_standardize, action_string_process,
         action_manage_rules])


def clean_menu(state):
    return run_menu(
        state, "数据内容清洗",
        ["缺失值统计", "删除缺失值", "填充缺失值", "IQR异常值检测",
         "异常值处理", "Z-score标准化", "撤销上一步操作"],
        [action_missing_stats, action_drop_missing, action_fill_missing,
         action_outlier_detect, action_outlier_handle, action_zscore, action_undo])


def stats_menu(state):
    return run_menu(
        state, "统计分析",
        ["描述性统计", "频数分布（分箱）", "相关系数矩阵"],
        [action_descriptive, action_distribution, action_correlation])


def export_menu(state):
    return run_menu(
        state, "数据拆分与导出",
        ["按分类字段拆分并导出", "导出当前数据为Excel"],
        [action_split_export, action_export_current])


def history_menu(state):
    return run_menu(
        state, "历史记录",
        ["查看历史记录", "查看历史记录详情", "保存当前数据为历史结果",
         "加载历史结果为当前数据"],
        [action_view_history, action_history_detail, action_save_current,
         action_load_result])


MODULE_FUNCS = {
    "main": main_menu,
    "import": import_menu,
    "format": format_menu,
    "clean": clean_menu,
    "stats": stats_menu,
    "export": export_menu,
    "history": history_menu,
}


def run(output_dir="outputs"):
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 50)
    state = SessionState(output_dir)
    print("欢迎使用命令行数据预处理与分析工具！")
    target = "main"
    while target != "quit":
        try:
            target = MODULE_FUNCS[target](state)
        except JumpTo as jump:
            target = jump.target
        except (KeyboardInterrupt, EOFError):
            print("\n程序已退出。")
            break
    print("感谢使用，再见！")
