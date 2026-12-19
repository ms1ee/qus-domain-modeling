"""Interactive command-line interface and menu system."""
import os
from datetime import datetime

import pandas as pd

import analysis
import data_import
import data_processor
import exporter
from state import AppState
from utils import (
    GLOBAL_HELP,
    NavigationRequest,
    QuitRequest,
    ask_choice,
    ask_column,
    ask_float,
    ask_index_list,
    ask_int,
    ask_multi_columns,
    ask_path,
    ask_text,
    ask_yes_no,
    print_error,
    run_menu,
    show_result,
)

MAIN_MENU = [
    (1, "数据导入"),
    (2, "数据格式操作"),
    (3, "数据内容清洗"),
    (4, "统计分析"),
    (5, "数据拆分与导出"),
    (6, "历史记录"),
]

DELIMITER_OPTIONS = [
    ("逗号 (,)", ","),
    ("分号 (;)", ";"),
    ("竖线 (|)", "|"),
    ("制表符 (Tab)", "\t"),
    ("空格", " "),
    ("换行符", "\n"),
    ("自定义", None),
]

NUMERIC_MODES = [
    ("小数位数（四舍五入）", "decimal"),
    ("百分比", "percent"),
    ("科学计数法", "scientific"),
]

DATE_FORMATS = [
    ("%Y-%m-%d", "2024-01-31"),
    ("%Y/%m/%d", "2024/01/31"),
    ("%Y年%m月%d日", "2024年01月31日"),
    ("%Y%m%d", "20240131"),
    ("%Y-%m", "2024-01"),
]

STRING_MODES = [
    ("转大写", "upper"),
    ("转小写", "lower"),
    ("首字母大写", "title"),
    ("去除首尾空格", "trim"),
    ("去除所有空格", "remove_space"),
    ("过滤特殊字符（保留字母、数字、汉字）", "filter_special"),
]


# ---------------------------------------------------------------- helpers

def commit_result(state, operation, summary, result, replace=False):
    """Show a result, record it in history and optionally make it the working data."""
    record_id = state.history.add(operation, summary, result)
    show_result(result)
    if replace and isinstance(result, pd.DataFrame):
        if ask_yes_no("是否将该结果设为当前工作数据？", default=True):
            state.df = result
            print("已更新当前工作数据。")
    print(f"已记录到历史记录，编号 {record_id}。")


def choose_delimiter():
    labels = [label for label, _ in DELIMITER_OPTIONS]
    index = ask_choice("请选择分隔符：", labels)
    value = DELIMITER_OPTIONS[index][1]
    if value is None:
        value = ask_text("请输入自定义分隔符：")
    return value


def describe_rule(rule):
    kind = rule["type"]
    col = rule["column"]
    if kind == "enum":
        return f"枚举值替换：字段 {col}，共 {len(rule['mapping'])} 条映射"
    if kind == "numeric":
        mode_label = dict((v, k) for k, v in NUMERIC_MODES).get(rule["mode"], rule["mode"])
        return f"数值格式化：字段 {col}，方式 {mode_label}，小数位 {rule['decimals']}"
    if kind == "date":
        return f"日期标准化：字段 {col}，格式 {rule['fmt']}"
    if kind == "string":
        mode_label = dict((v, k) for k, v in STRING_MODES).get(rule["mode"], rule["mode"])
        return f"字符串处理：字段 {col}，方式 {mode_label}"
    return str(rule)


def _preview_rule(state, rule):
    sample = data_processor.apply_format_rules(state.require_data().head(5), [rule])
    print("规则预览（前5行）：")
    show_result(sample[[rule["column"]]])


def _add_rule(state, rule):
    _preview_rule(state, rule)
    if ask_yes_no("是否添加该格式规则？", default=True):
        state.format_rules.append(rule)
        print(f"已添加规则：{describe_rule(rule)}")


# ---------------------------------------------------------------- 1. data import

def menu_import(state):
    run_menu("数据导入", [
        ("导入 Excel 文件（选择单个 / 多个 / 全部工作表）", lambda: action_import_file(state)),
        ("查看数据元数据", lambda: action_metadata(state)),
        ("数据预览（前 N 行）", lambda: action_preview(state)),
        ("切换当前工作表", lambda: action_switch_sheet(state)),
    ])


def action_import_file(state):
    path = ask_path("请输入 Excel 文件路径（.xlsx/.xls）：",
                    extensions=data_import.SUPPORTED_EXTENSIONS)
    names = data_import.list_sheet_names(path)
    print(f"共检测到 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    if len(names) == 1:
        selected = [names[0]]
    else:
        mode = ask_choice("请选择导入方式：", ["导入单个工作表", "导入多个工作表", "批量导入全部工作表"])
        if mode == 0:
            selected = [names[ask_choice("请选择工作表：", names)]]
        elif mode == 1:
            selected = [names[i] for i in ask_index_list("请输入工作表编号（逗号分隔，如 1,3）：", len(names))]
        else:
            selected = list(names)
    loaded = data_import.load_sheets(path, selected)
    state.file_path = path
    state.sheet_names = names
    state.loaded_sheets = loaded
    if len(selected) == 1:
        active = selected[0]
    else:
        active = selected[ask_choice("请选择当前工作表：", selected)]
    state.set_active_sheet(active)
    df = state.df
    print(f"导入完成：已导入 {len(loaded)} 个工作表，当前工作表「{active}」，"
          f"共 {len(df)} 行 {len(df.columns)} 列。")


def action_metadata(state):
    df = state.require_data()
    print(f"当前工作表：{state.active_sheet}")
    show_result(data_import.get_metadata(df))


def action_preview(state):
    df = state.require_data()
    state.preview_rows = ask_int("请输入预览行数（1-1000）：", 1, 1000, default=state.preview_rows)
    show_result(data_import.preview_data(df, state.preview_rows))


def action_switch_sheet(state):
    if not state.loaded_sheets:
        raise ValueError("尚未导入数据。")
    names = list(state.loaded_sheets.keys())
    if len(names) == 1:
        print("当前仅导入了一个工作表。")
        return
    index = ask_choice("请选择要切换到的工作表：", names)
    state.set_active_sheet(names[index])
    print(f"当前工作表已切换为「{names[index]}」。")


# ---------------------------------------------------------------- 2. format operations

def menu_format(state):
    run_menu("数据格式操作", [
        ("行转列（按键聚合并合并值）", lambda: action_row_to_column(state)),
        ("列转行（行模式，支持文本标记）", lambda: action_column_to_row(state)),
        ("枚举值替换（配置规则）", lambda: action_add_enum_rule(state)),
        ("数值格式化（配置规则）", lambda: action_add_numeric_rule(state)),
        ("日期标准化（配置规则）", lambda: action_add_date_rule(state)),
        ("字符串处理（配置规则）", lambda: action_add_string_rule(state)),
        ("查看已配置的格式规则", lambda: action_show_rules(state)),
        ("清空已配置的格式规则", lambda: action_clear_rules(state)),
    ])


def action_row_to_column(state):
    df = state.require_data()
    key = ask_column(df, "请选择聚合键字段（编号或名称）：")
    value = ask_column(df, "请选择值字段（编号或名称）：")
    delimiter = choose_delimiter()
    connector = ask_text("请输入中间连接符（用于最后一项之前，可留空）：", allow_empty=True)
    prefix = ask_text("请输入每个值的前缀（可留空）：", allow_empty=True)
    suffix = ask_text("请输入每个值的后缀（可留空）：", allow_empty=True)
    result = data_processor.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    commit_result(state, "行转列", f"聚合键 {key}，值字段 {value}，分隔符 {repr(delimiter)}",
                  result, replace=True)


def action_column_to_row(state):
    df = state.require_data()
    columns = ask_multi_columns(df, "请选择要合并的字段（逗号分隔，编号或名称）：")
    delimiter = choose_delimiter()
    connector = ask_text("请输入中间连接符（用于最后一项之前，可留空）：", allow_empty=True)
    prefix = ask_text("请输入每个值的前缀（可留空）：", allow_empty=True)
    suffix = ask_text("请输入每个值的后缀（可留空）：", allow_empty=True)
    quote_index = ask_choice("请选择文本标记方式：", ["单引号 '", "双引号 \"", "无标记"])
    quote = ["single", "double", "none"][quote_index]
    result = data_processor.column_to_row(df, columns, delimiter, connector, prefix, suffix, quote)
    commit_result(state, "列转行（行模式）", f"字段 {columns}，文本标记 {quote}",
                  result, replace=True)


def action_add_enum_rule(state):
    df = state.require_data()
    column = ask_column(df, "请选择需要替换枚举值的字段：")
    path = ask_path("请输入映射表路径（第一列原值，第二列新值，支持 .xlsx/.xls/.csv）：",
                    extensions=(".xlsx", ".xls", ".csv"))
    mapping = data_processor.load_mapping(path)
    print(f"已读取映射表，共 {len(mapping)} 条映射。")
    _add_rule(state, {"type": "enum", "column": column, "mapping": mapping})


def action_add_numeric_rule(state):
    df = state.require_data()
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    index = ask_choice("请选择数值格式化方式：", [label for label, _ in NUMERIC_MODES])
    mode = NUMERIC_MODES[index][1]
    decimals = ask_int("请输入小数位数（0-10，默认 2）：", 0, 10, default=2)
    _add_rule(state, {"type": "numeric", "column": column, "mode": mode, "decimals": decimals})


def action_add_date_rule(state):
    df = state.require_data()
    column = ask_column(df, "请选择日期字段：")
    labels = [f"{fmt}  （示例：{ex}）" for fmt, ex in DATE_FORMATS] + ["自定义格式"]
    index = ask_choice("请选择目标日期格式：", labels)
    if index < len(DATE_FORMATS):
        fmt = DATE_FORMATS[index][0]
    else:
        fmt = ask_text("请输入 strftime 日期格式（如 %Y-%m-%d）：")
        if "%" not in fmt:
            raise ValueError("日期格式必须包含 % 占位符。")
    _add_rule(state, {"type": "date", "column": column, "fmt": fmt})


def action_add_string_rule(state):
    df = state.require_data()
    column = ask_column(df, "请选择字符串字段：")
    index = ask_choice("请选择字符串处理方式：", [label for label, _ in STRING_MODES])
    mode = STRING_MODES[index][1]
    _add_rule(state, {"type": "string", "column": column, "mode": mode})


def action_show_rules(state):
    if not state.format_rules:
        print("当前没有已配置的格式规则。")
        return
    for i, rule in enumerate(state.format_rules, 1):
        print(f"{i}. {describe_rule(rule)}")


def action_clear_rules(state):
    if ask_yes_no("确定清空所有格式规则吗？", default=False):
        state.format_rules = []
        print("已清空格式规则。")


# ---------------------------------------------------------------- 3. data cleaning

def menu_clean(state):
    run_menu("数据内容清洗", [
        ("缺失值统计（按字段 / 按记录）", lambda: action_missing_stats(state)),
        ("删除缺失值", lambda: action_delete_missing(state)),
        ("缺失值填充", lambda: action_fill_missing(state)),
        ("IQR 异常值检测", lambda: action_iqr(state)),
        ("Z-score 标准化", lambda: action_zscore(state)),
        ("异常值处理（标记 / 替换）", lambda: action_outlier_handle(state)),
    ])


def action_missing_stats(state):
    df = state.require_data()
    stats = data_processor.missing_value_stats(df)
    commit_result(state, "缺失值统计", f"工作表 {state.active_sheet}", stats, replace=False)


def action_delete_missing(state):
    df = state.require_data()
    index = ask_choice("请选择删除方式：", ["删除含缺失值的记录（全部字段）",
                                             "删除指定字段含缺失值的记录",
                                             "删除缺失比例超过阈值的字段"])
    before = len(df)
    if index == 0:
        result = data_processor.delete_missing_rows(df)
    elif index == 1:
        columns = ask_multi_columns(df, "请选择字段（逗号分隔，编号或名称）：")
        result = data_processor.delete_missing_rows(df, columns)
    else:
        ratio = ask_float("请输入缺失比例阈值（0-100，单位 %）：", 0, 100)
        result = data_processor.drop_columns_by_missing_ratio(df, ratio)
    print(f"处理前 {before} 行 {len(df.columns)} 列，处理后 {len(result)} 行 {len(result.columns)} 列。")
    commit_result(state, "删除缺失值", f"删除方式 {index + 1}", result, replace=True)


def action_fill_missing(state):
    df = state.require_data()
    column = ask_column(df, "请选择需要填充的字段：")
    labels = ["均值（数值型）", "中位数（数值型）", "众数", "固定值 0（数值型）",
              "前向填充", "后向填充", "自定义常数"]
    index = ask_choice("请选择填充方法：", labels)
    keys = ["mean", "median", "mode", "zero", "ffill", "bfill", None]
    method = keys[index]
    if method is None:
        value = ask_text("请输入填充常数：")
        method = f"constant:{value}"
    result = data_processor.handle_missing_values_fill(df, column, method)
    print(f"字段 {column} 缺失数量：{int(df[column].isna().sum())} -> {int(result[column].isna().sum())}")
    commit_result(state, "缺失值填充", f"字段 {column}，方法 {method}", result, replace=True)


def action_iqr(state):
    df = state.require_data()
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    lower, upper = analysis.iqr_bounds(df[column])
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"字段 {column}：IQR 下界 = {lower:.4f}，上界 = {upper:.4f}，异常值 {len(outliers)} 条。")
    commit_result(state, "IQR异常检测", f"字段 {column}，异常值 {len(outliers)} 条",
                  outliers, replace=False)


def action_zscore(state):
    df = state.require_data()
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    result = analysis.zscore_normalize(df, column)
    commit_result(state, "Z-score标准化", f"字段 {column}，新增列 {column}_zscore",
                  result, replace=True)


def action_outlier_handle(state):
    df = state.require_data()
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    index = ask_choice("请选择异常值处理方式：", ["标记异常值（新增标记列）", "截断到 IQR 边界",
                                                 "用中位数替换", "替换为缺失值"])
    method = ["mark", "clip", "median", "nan"][index]
    result = analysis.handle_outliers(df, column, method)
    commit_result(state, "异常值处理", f"字段 {column}，方式 {method}", result, replace=True)


# ---------------------------------------------------------------- 4. statistics

def menu_stats(state):
    run_menu("统计分析", [
        ("描述性统计", lambda: action_descriptive(state)),
        ("频数分布（等宽 / 等频分箱）", lambda: action_distribution(state)),
        ("相关系数（Pearson / Spearman）", lambda: action_correlation(state)),
    ])


def action_descriptive(state):
    df = state.require_data()
    column = ask_column(df, "请选择统计字段：")
    stats = analysis.get_descriptive_stats(df, column)
    commit_result(state, "描述性统计", f"字段 {column}", stats, replace=False)


def action_distribution(state):
    df = state.require_data()
    column = ask_column(df, "请选择数值字段：", numeric_only=True)
    index = ask_choice("请选择分箱方式：", ["等宽分箱", "等频分箱"])
    method = ["width", "freq"][index]
    bins = ask_int("请输入分箱数量（1-100，默认 10）：", 1, 100, default=10)
    table = analysis.frequency_distribution(df, column, bins, method)
    commit_result(state, "频数分布", f"字段 {column}，{['等宽', '等频'][index]}分箱 {bins} 组",
                  table, replace=False)


def action_correlation(state):
    df = state.require_data()
    columns = ask_multi_columns(df, "请选择至少两个数值字段（逗号分隔）：",
                                numeric_only=True, min_count=2)
    index = ask_choice("请选择相关系数方法：", ["Pearson", "Spearman"])
    method = ["pearson", "spearman"][index]
    matrix = analysis.correlation_matrix(df, columns, method)
    matrix = matrix.reset_index().rename(columns={"index": "字段"})
    commit_result(state, "相关系数", f"字段 {columns}，方法 {method}", matrix, replace=False)


# ---------------------------------------------------------------- 5. split and export

def menu_export(state):
    run_menu("数据拆分与导出", [
        ("按字段取值拆分并导出（每个取值一个 Excel 文件）", lambda: action_split_export(state)),
        ("直接导出当前工作数据", lambda: action_direct_export(state)),
    ])


def _rules_for_export(state):
    if state.format_rules and ask_yes_no("是否应用已配置的格式规则？", default=True):
        return list(state.format_rules)
    return None


def action_split_export(state):
    df = state.require_data()
    column = ask_column(df, "请选择拆分字段：")
    groups = exporter.split_by_column(df, column)
    if not groups:
        raise ValueError("该字段没有有效取值，无法拆分。")
    print(f"共 {len(groups)} 个取值：")
    for key, sub in groups.items():
        ok, reason = exporter.check_sheet_name(key)
        sheet = exporter.sanitize_sheet_name(key)
        status = "合法" if ok else f"不合法（{reason}），已调整"
        print(f"  取值 {key} -> 工作表 {sheet}（{status}），{len(sub)} 条记录")
    output_dir = ask_text("请输入输出目录（默认 output）：", default="output")
    rules = _rules_for_export(state)
    results = exporter.export_split(groups, output_dir, rules)
    print("导出完成：")
    show_result(pd.DataFrame(results))
    record_id = state.history.add("数据拆分导出", f"字段 {column}，{len(results)} 个文件",
                                  pd.DataFrame(results))
    print(f"已记录到历史记录，编号 {record_id}。")


def action_direct_export(state):
    df = state.require_data()
    path = ask_text("请输入输出文件路径（默认 output.xlsx）：", default="output.xlsx")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    sheet = ask_text("请输入工作表名称（默认 Sheet1）：", default="Sheet1")
    ok, reason = exporter.check_sheet_name(sheet)
    if not ok:
        raise ValueError(f"工作表名称不合法：{reason}")
    rules = _rules_for_export(state)
    exporter.export_df(df, path, sheet_name=sheet, rules=rules)
    print(f"已导出到：{os.path.abspath(path)}")
    state.history.add("直接导出", f"文件 {path}，工作表 {sheet}", None)


# ---------------------------------------------------------------- 6. history

def menu_history(state):
    run_menu("历史记录", [
        ("查看历史记录列表", lambda: action_list_history(state)),
        ("查看某条历史结果", lambda: action_view_record(state)),
        ("将某条结果保存为 Excel", lambda: action_save_record_excel(state)),
        ("保存历史记录到文件", lambda: action_save_history(state)),
        ("从文件加载历史记录", lambda: action_load_history(state)),
        ("清空历史记录", lambda: action_clear_history(state)),
    ])


def action_list_history(state):
    if not state.history.records:
        print("暂无历史记录。")
        return
    table = pd.DataFrame([
        {"编号": r["id"], "时间": r["time"], "操作": r["operation"], "摘要": r["summary"]}
        for r in state.history.records
    ])
    show_result(table)


def action_view_record(state):
    if not state.history.records:
        print("暂无历史记录。")
        return
    record_id = ask_int("请输入历史记录编号：", 1)
    record = state.history.get(record_id)
    print(f"[{record['id']}] {record['time']} {record['operation']} - {record['summary']}")
    show_result(record["result"])


def action_save_record_excel(state):
    record_id = ask_int("请输入要保存的历史记录编号：", 1)
    record = state.history.get(record_id)
    result = record["result"]
    if isinstance(result, pd.DataFrame):
        tables = {"结果": result}
    elif isinstance(result, dict):
        tables = {k: v for k, v in result.items() if isinstance(v, pd.DataFrame)}
    else:
        tables = {}
    if not tables:
        raise ValueError("该记录不包含表格数据，无法保存为 Excel。")
    path = ask_text(f"请输入保存路径（默认 history_{record_id}.xlsx）：",
                    default=f"history_{record_id}.xlsx")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    exporter.export_tables(tables, path)
    print(f"已保存到：{os.path.abspath(path)}")


def action_save_history(state):
    path = ask_text("请输入保存路径（默认 history.pkl）：", default="history.pkl")
    count = state.history.save(path)
    print(f"已保存 {count} 条历史记录到 {os.path.abspath(path)}。")


def action_load_history(state):
    path = ask_path("请输入历史记录文件路径（.pkl）：", must_exist=True)
    count = state.history.load(path)
    print(f"已加载 {count} 条历史记录。")


def action_clear_history(state):
    if ask_yes_no("确定清空所有历史记录吗？", default=False):
        state.history.clear()
        print("历史记录已清空。")


# ---------------------------------------------------------------- navigation

FEATURES = {
    1: menu_import,
    2: menu_format,
    3: menu_clean,
    4: menu_stats,
    5: menu_export,
    6: menu_history,
}


def dispatch(state, target):
    """Open a feature; handles direct navigation requests raised inside it."""
    while True:
        if target == "history":
            target = 6
        if target == "main":
            return
        try:
            FEATURES[target](state)
            return
        except NavigationRequest as nav:
            target = nav.target


def run():
    state = AppState()
    print("=" * 60)
    print("欢迎使用命令行数据预处理与分析工具")
    print(GLOBAL_HELP)
    print("=" * 60)
    try:
        while True:
            try:
                print("\n=== 主菜单 ===")
                for number, label in MAIN_MENU:
                    print(f"{number}. {label}")
                print("0. 退出程序")
                choice = ask_int("请输入功能编号：", 0, len(MAIN_MENU))
                if choice == 0:
                    break
                dispatch(state, choice)
            except NavigationRequest as nav:
                if nav.target != "main":
                    dispatch(state, nav.target)
    except QuitRequest:
        pass
    except KeyboardInterrupt:
        print()
    print("感谢使用，再见！")
