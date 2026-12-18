"""Interactive command-line menus and workflow controller."""
import functools
import os
import pprint

import pandas as pd

import analysis
import data_io
import data_processor as dp
import exporter
import state
from utils import (NavSignal, ask_column, ask_columns, ask_float, ask_int,
                   ask_option, ask_yes_no, prompt, print_df)

MAIN_ITEMS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "历史记录管理"),
]

DELIMITER_OPTIONS = [
    ("auto", "自动识别"),
    (",", "逗号 ,"),
    (";", "分号 ;"),
    (" ", "空格"),
    ("\t", "Tab制表符"),
]
CONNECTOR_OPTIONS = [
    (",", "逗号 ,"),
    (";", "分号 ;"),
    (" ", "空格"),
    ("", "无连接符（直接拼接）"),
    ("custom", "自定义连接符"),
]
QUOTE_CHAR_OPTIONS = [
    ("", "不加文本标记"),
    ('"', "双引号 \""),
    ("'", "单引号 '"),
]
QUOTE_MODE_OPTIONS = [
    ("none", "不加标记"),
    ("all", "全部值加标记"),
    ("minimal", "仅对非数值文本加标记"),
]


# ---------------------------------------------------------------- common helpers

def guard(func):
    """Catch and report operation errors in Chinese without leaving the program."""
    @functools.wraps(func)
    def wrapper(session, *args, **kwargs):
        try:
            return func(session, *args, **kwargs)
        except (NavSignal, EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")
    return wrapper


def require_data(session):
    if session.df is None:
        print("尚未导入数据，请先执行【数据导入】。")
        return None
    return session.df


def format_mode(mode):
    """Display a mode value (single value or list of tied modes)."""
    items = mode if isinstance(mode, list) else [mode]
    return ", ".join(str(m) for m in items)


def run_submenu(title, items, session):
    """Show a submenu. items: list of (key, label, handler)."""
    handlers = {key: handler for key, _, handler in items}
    while True:
        print(f"\n===== {title} =====")
        for key, label, _ in items:
            print(f"  {key}. {label}")
        print("  0. 返回主菜单")
        print("提示：可输入 /m 返回主菜单，/q 退出程序，/1~/6 直接切换到对应功能")
        choice = prompt("请选择操作编号：")
        if choice == "0":
            return
        if choice not in handlers:
            print("无效的选项编号，请重新输入。")
            continue
        handlers[choice](session)


def finish_operation(session, result, operation, summary):
    """Preview a transformation result, record it in history and optionally replace working data."""
    print("\n结果预览：")
    print_df(result.head(session.preview_rows))
    print(f"共 {len(result)} 行，{result.shape[1]} 列。")
    session.history.record(operation, result.copy(), summary)
    if ask_yes_no("是否将该结果替换为当前工作数据？", default=True):
        session.df = result
        print("当前工作数据已更新。")
    else:
        print("未替换当前数据，结果已保存到历史记录。")


def apply_format_step(session, op, params, desc):
    """Apply a formatting operation, and if confirmed, keep it as a reusable export rule."""
    df = require_data(session)
    if df is None:
        return
    result = dp.apply_format_rules(df, [{"op": op, "params": params}])
    print("\n格式化结果预览：")
    print_df(result.head(session.preview_rows))
    if ask_yes_no("是否应用该格式化并记录为导出规则？", default=True):
        session.df = result
        session.format_rules.append({"op": op, "params": params, "desc": desc})
        session.history.record(f"格式化：{desc}", result.copy(), desc)
        print("格式化已应用。")
    else:
        print("已取消本次格式化。")


def choose_rules(session):
    """Ask whether configured formatting rules should be applied during export."""
    if not session.format_rules:
        return None
    if ask_yes_no(f"是否应用已配置的 {len(session.format_rules)} 条格式化规则？", default=False):
        return list(session.format_rules)
    return None


def ask_output_dir(session, sub="exports"):
    default = os.path.join(session.output_dir, sub)
    raw = prompt(f"请输入输出目录（直接回车使用 {default}）：", allow_empty=True)
    return raw or default


def _result_type(result):
    if isinstance(result, pd.DataFrame):
        return "表格"
    if isinstance(result, dict):
        return "统计字典"
    return "文本"


# ---------------------------------------------------------------- 1. data import

@guard
def import_file(session):
    raw = prompt("请输入Excel文件路径（.xlsx/.xls）：")
    path = data_io.validate_excel_path(raw)
    sheets = data_io.list_sheet_names(path)
    print(f"共发现 {len(sheets)} 个工作表：")
    for i, name in enumerate(sheets, 1):
        print(f"  {i}. {name}")
    mode = ask_option("请选择导入方式：", [
        ("single", "导入单个工作表"),
        ("batch", "批量导入全部工作表"),
    ])
    if mode == "single":
        idx = ask_int("请输入工作表编号：", min_value=1, max_value=len(sheets))
        selected = [sheets[idx - 1]]
    else:
        selected = sheets
    session.workbook = data_io.read_worksheets(path, selected)
    session.file_path = path
    session.set_current(selected[0])
    session.format_rules = []
    print(f"导入成功，已导入 {len(selected)} 个工作表，当前工作表：{selected[0]}")


@guard
def show_metadata(session):
    df = require_data(session)
    if df is None:
        return
    print(f"\n当前工作表：{session.current_sheet}  记录数：{len(df)}  字段数：{df.shape[1]}")
    print_df(data_io.get_metadata(df))


@guard
def preview_data(session):
    df = require_data(session)
    if df is None:
        return
    n = ask_int(f"请输入预览行数（默认 {session.preview_rows}，范围 1-1000）：",
                default=session.preview_rows, min_value=1, max_value=1000)
    session.preview_rows = n
    print_df(data_io.preview(df, n))


@guard
def switch_sheet(session):
    if len(session.workbook) <= 1:
        print("当前只有一个工作表，无需切换。")
        return
    options = [(name, name) for name in session.workbook]
    name = ask_option("请选择要切换的工作表（未保存的修改将被丢弃）：", options)
    session.set_current(name)
    print(f"已切换到工作表：{name}")


@guard
def reset_data(session):
    if not session.workbook:
        print("尚未导入数据。")
        return
    session.set_current(session.current_sheet)
    session.format_rules = []
    print("已恢复为原始数据，格式化规则已清空。")


def data_import_menu(session):
    run_submenu("数据导入", [
        ("1", "导入Excel文件", import_file),
        ("2", "查看数据元信息", show_metadata),
        ("3", "数据预览", preview_data),
        ("4", "切换当前工作表", switch_sheet),
        ("5", "恢复原始数据", reset_data),
    ], session)


# ---------------------------------------------------------------- 2. format operations

@guard
def row_to_column_action(session):
    df = require_data(session)
    if df is None:
        return
    key = ask_column(df, "请选择聚合关键字段（编号或名称）：")
    value = ask_column(df, "请选择值字段（编号或名称）：")
    if key == value:
        print("值字段不能与关键字段相同。")
        return
    column_field = None
    if ask_yes_no("是否按另一字段展开为列（透视模式）？", default=False):
        column_field = ask_column(df, "请选择展开为列的字段：")
        if column_field in (key, value):
            print("展开字段不能与关键字段或值字段相同。")
            return
    connector = ask_option("请选择值之间的连接符：", CONNECTOR_OPTIONS)
    if connector == "custom":
        connector = prompt("请输入自定义连接符：")
    prefix = prompt("请输入前缀文本（无则直接回车）：", allow_empty=True)
    suffix = prompt("请输入后缀文本（无则直接回车）：", allow_empty=True)
    result = dp.row_to_column(df, key, value, column_field, connector, prefix, suffix)
    finish_operation(session, result, "行转列",
                     f"关键字段：{key}，值字段：{value}，展开字段：{column_field or '无'}")


@guard
def column_to_row_action(session):
    df = require_data(session)
    if df is None:
        return
    col = ask_column(df, "请选择需要拆分的字段：")
    delimiter = ask_option("请选择分隔符：", DELIMITER_OPTIONS)
    prefix = prompt("请输入每个值的前缀文本（无则直接回车）：", allow_empty=True)
    suffix = prompt("请输入每个值的后缀文本（无则直接回车）：", allow_empty=True)
    quote_char = ask_option("请选择文本标记字符：", QUOTE_CHAR_OPTIONS)
    quote_mode = "none"
    if quote_char:
        quote_mode = ask_option("请选择文本标记模式：", QUOTE_MODE_OPTIONS)
    result = dp.column_to_row(df, col, delimiter, prefix, suffix, quote_char, quote_mode)
    finish_operation(session, result, "列转行", f"字段：{col}，分隔符：{repr(delimiter)}")


@guard
def mapping_action(session):
    df = require_data(session)
    if df is None:
        return
    col = ask_column(df, "请选择需要替换的字段：")
    path = prompt("请输入映射文件路径（CSV/Excel，第一列原值，第二列新值）：")
    mapping = dp.load_mapping_file(path)
    print(f"已读取 {len(mapping)} 条映射记录。")
    apply_format_step(session, "mapping", {"column": col, "mapping": mapping},
                      f"枚举值映射 {col}（{len(mapping)} 条）")


@guard
def numeric_action(session):
    df = require_data(session)
    if df is None:
        return
    col = ask_column(df, "请选择数值字段：")
    mode = ask_option("请选择数值格式类型：", [
        ("fixed", "固定小数位"),
        ("percent", "百分比"),
        ("scientific", "科学计数法"),
    ])
    decimals = ask_int("请输入保留小数位数（0-10，默认 2）：", default=2, min_value=0, max_value=10)
    apply_format_step(session, "numeric",
                      {"column": col, "mode": mode, "decimals": decimals},
                      f"数值格式化 {col}（{mode}，{decimals}位小数）")


@guard
def date_action(session):
    df = require_data(session)
    if df is None:
        return
    col = ask_column(df, "请选择日期字段：")
    fmt = ask_option("请选择日期格式：", [
        ("ISO", "ISO 8601 日期（YYYY-MM-DD）"),
        ("ISO_DATETIME", "ISO 8601 日期时间（YYYY-MM-DDTHH:MM:SS）"),
        ("custom", "自定义格式"),
    ])
    if fmt == "custom":
        fmt = prompt("请输入自定义格式（如 %Y/%m/%d）：")
        try:
            pd.Timestamp("2000-01-01").strftime(fmt)
        except ValueError as exc:
            raise ValueError(f"自定义日期格式无效：{exc}") from exc
    apply_format_step(session, "date", {"column": col, "fmt": fmt},
                      f"日期标准化 {col}（{fmt}）")


@guard
def string_action(session):
    df = require_data(session)
    if df is None:
        return
    col = ask_column(df, "请选择字符串字段：")
    mode = ask_option("请选择字符串处理模式：", [
        ("upper", "转换为大写"),
        ("lower", "转换为小写"),
        ("title", "首字母大写"),
        ("strip", "去除首尾空格"),
        ("remove_spaces", "去除所有空白字符"),
        ("filter_special", "过滤特殊字符（保留字母、数字、下划线和中文）"),
    ])
    apply_format_step(session, "string", {"column": col, "mode": mode},
                      f"字符串处理 {col}（{mode}）")


@guard
def show_rules(session):
    if not session.format_rules:
        print("当前没有已配置的格式化规则。")
        return
    print("已配置的格式化规则：")
    for i, rule in enumerate(session.format_rules, 1):
        print(f"  {i}. {rule['desc']}")


@guard
def clear_rules(session):
    session.format_rules = []
    print("已清空所有格式化规则。")


def format_menu(session):
    run_submenu("数据格式操作", [
        ("1", "行转列", row_to_column_action),
        ("2", "列转行（行拆分）", column_to_row_action),
        ("3", "枚举值映射替换", mapping_action),
        ("4", "数值格式化", numeric_action),
        ("5", "日期标准化", date_action),
        ("6", "字符串处理", string_action),
        ("7", "查看已配置的格式化规则", show_rules),
        ("8", "清空格式化规则", clear_rules),
    ], session)


# ---------------------------------------------------------------- 3. cleaning

@guard
def missing_stats_action(session):
    df = require_data(session)
    if df is None:
        return
    field_df, record_stats = dp.missing_statistics(df)
    print("\n按字段统计：")
    print_df(field_df)
    print("\n按记录统计：")
    for key, value in record_stats.items():
        print(f"  {key}：{value}")
    session.history.record("缺失值统计", field_df, f"记录统计：{record_stats}")


@guard
def missing_handle_action(session):
    df = require_data(session)
    if df is None:
        return
    mode = ask_option("请选择缺失值处理方式：", [
        ("drop", "删除含缺失值的记录"),
        ("fill", "填充缺失值"),
    ])
    if mode == "drop":
        cols = None
        if ask_yes_no("是否仅针对指定字段判断缺失？", default=False):
            cols = ask_columns(df, "请输入字段（多个用逗号分隔）：")
        result = dp.drop_missing(df, cols, how="any")
        finish_operation(session, result, "删除缺失值",
                         f"删除前 {len(df)} 行，删除后 {len(result)} 行")
        return
    col = ask_column(df, "请选择需要填充的字段：")
    method = ask_option("请选择填充方式：", [
        ("mean", "均值（数值型）"),
        ("median", "中位数（数值型）"),
        ("mode", "众数"),
        ("zero", "零值（数值型）"),
        ("ffill", "前向填充"),
        ("bfill", "后向填充"),
        ("constant", "自定义常量"),
    ])
    if method == "constant":
        value = prompt("请输入填充常量：")
        method = f"constant:{value}"
    result = dp.handle_missing_values_fill(df, col, method)
    finish_operation(session, result, "缺失值填充", f"字段：{col}，方式：{method}")


@guard
def iqr_action(session):
    df = require_data(session)
    if df is None:
        return
    col = ask_column(df, "请选择数值字段：", numeric_only=True)
    lower, upper = analysis.iqr_bounds(df, col)
    outliers = analysis.detect_outliers_iqr(df, col)
    print(f"\nIQR 异常值边界：下界 = {lower:.4f}，上界 = {upper:.4f}")
    print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / len(df):.2%}）")
    if len(outliers):
        print("异常记录预览：")
        print_df(outliers.head(session.preview_rows))
    session.history.record("IQR异常值检测", outliers.copy(),
                           f"字段：{col}，下界 {lower:.4f}，上界 {upper:.4f}")


@guard
def zscore_action(session):
    df = require_data(session)
    if df is None:
        return
    col = ask_column(df, "请选择数值字段：", numeric_only=True)
    threshold = ask_float("请输入Z-score阈值（默认 3.0）：", default=3.0, min_value=0.01)
    outliers = analysis.detect_outliers_zscore(df, col, threshold)
    print(f"|Z| > {threshold} 的异常值数量：{len(outliers)}")
    result = dp.normalize_zscore(df, col)
    print("Z-score 标准化结果预览：")
    print_df(result[[col, f"{col}_zscore"]].head(session.preview_rows))
    if ask_yes_no("是否将标准化列添加到当前数据？", default=True):
        session.df = result
        print("已添加标准化列。")
    session.history.record("Z-score标准化", result[[col, f"{col}_zscore"]].copy(),
                           f"字段：{col}，阈值：{threshold}，异常数：{len(outliers)}")


@guard
def outlier_handle_action(session):
    df = require_data(session)
    if df is None:
        return
    col = ask_column(df, "请选择数值字段：", numeric_only=True)
    detect = ask_option("请选择异常值检测方法：", [
        ("iqr", "IQR（四分位距）"),
        ("zscore", "Z-score"),
    ])
    threshold = 3.0
    if detect == "zscore":
        threshold = ask_float("请输入Z-score阈值（默认 3.0）：", default=3.0, min_value=0.01)
    action = ask_option("请选择异常值处理方式：", [
        ("mark", "标记异常值（新增标记列）"),
        ("replace", "替换为中位数"),
        ("remove", "删除异常记录"),
    ])
    result = dp.handle_outliers(df, col, detect, action, threshold)
    finish_operation(session, result, "异常值处理",
                     f"字段：{col}，检测：{detect}，处理：{action}")


def cleaning_menu(session):
    run_submenu("数据内容清洗", [
        ("1", "缺失值统计", missing_stats_action),
        ("2", "缺失值处理（删除/填充）", missing_handle_action),
        ("3", "IQR异常值检测", iqr_action),
        ("4", "Z-score标准化", zscore_action),
        ("5", "异常值处理（标记/替换/删除）", outlier_handle_action),
    ], session)


# ---------------------------------------------------------------- 4. statistics

@guard
def descriptive_stats_action(session):
    df = require_data(session)
    if df is None:
        return
    columns = ask_columns(df, "请输入要统计的字段（多个字段用逗号分隔）：")
    for col in columns:
        stats = analysis.get_descriptive_stats(df, col)
        print(f"\n--- 字段：{col} ---")
        if "mean" in stats:
            print(f"均值：{stats['mean']:.4f}")
            print(f"中位数：{stats['median']:.4f}")
            print(f"标准差（样本）：{stats['std']:.4f}")
            print(f"极差：{stats['range']:.4f}")
            print(f"四分位数：25% = {stats['quartiles']['25%']:.4f}，"
                  f"75% = {stats['quartiles']['75%']:.4f}")
        else:
            print(f"唯一值数量：{stats['unique_count']}")
            print(f"众数：{format_mode(stats['mode'])}")
            table = pd.DataFrame({
                "取值": list(stats["counts"].keys()),
                "频数": list(stats["counts"].values()),
                "频率": [f"{stats['frequencies'][k]:.2%}" for k in stats["counts"]],
            })
            print_df(table)
        session.history.record("描述性统计", stats, f"字段：{col}")


@guard
def frequency_action(session):
    df = require_data(session)
    if df is None:
        return
    col = ask_column(df, "请选择数值字段：", numeric_only=True)
    bins = ask_int("请输入分箱数（1-100，默认 10）：", default=10, min_value=1, max_value=100)
    method = ask_option("请选择分箱方式：", [
        ("width", "等宽分箱"),
        ("frequency", "等频分箱"),
    ])
    table = analysis.frequency_distribution(df, col, bins, method)
    print_df(table)
    session.history.record("频数分布", table.copy(),
                           f"字段：{col}，分箱数：{bins}，方式：{method}")


@guard
def correlation_action(session):
    df = require_data(session)
    if df is None:
        return
    cols = ask_columns(df, "请输入至少两个数值字段（逗号分隔）：",
                       numeric_only=True, min_count=2)
    method = ask_option("请选择相关系数方法：", [
        ("pearson", "Pearson（线性相关）"),
        ("spearman", "Spearman（秩相关）"),
    ])
    matrix = analysis.correlation_matrix(df, cols, method).round(4)
    print("\n相关系数矩阵：")
    print(matrix.to_string())
    session.history.record("相关系数", matrix.reset_index().rename(columns={"index": "字段"}),
                           f"方法：{method}，字段：{', '.join(map(str, cols))}")


def analysis_menu(session):
    run_submenu("统计分析", [
        ("1", "描述性统计", descriptive_stats_action),
        ("2", "频数分布（分箱）", frequency_action),
        ("3", "相关系数", correlation_action),
    ], session)


# ---------------------------------------------------------------- 5. split & export

@guard
def split_excel_action(session):
    df = require_data(session)
    if df is None:
        return
    col = ask_column(df, "请选择拆分字段：")
    groups = exporter.split_by_column(df, col)
    print(f"按字段“{col}”共拆分为 {len(groups)} 组：")
    for label, part in groups.items():
        print(f"  {label}：{len(part)} 行")
    rules = choose_rules(session)
    out_dir = ask_output_dir(session, "excel")
    paths = exporter.export_excel_groups(groups, out_dir, session.current_sheet, rules)
    print("导出完成，生成文件：")
    for path in paths:
        print(f"  {path}")


@guard
def split_csv_action(session):
    df = require_data(session)
    if df is None:
        return
    col = ask_column(df, "请选择拆分字段（直接导出整表可选择任一字段后不拆分，此处按字段拆分）：")
    groups = exporter.split_by_column(df, col)
    print(f"按字段“{col}”共拆分为 {len(groups)} 组。")
    encoding = ask_option("请选择文件编码：", [
        ("utf-8-sig", "UTF-8（带BOM，Excel兼容）"),
        ("utf-8", "UTF-8"),
        ("gbk", "GBK"),
    ])
    sep = ask_option("请选择CSV分隔符：", [
        (",", "逗号 ,"),
        (";", "分号 ;"),
        ("\t", "Tab制表符"),
    ])
    quoting = ask_option("请选择引号模式：", [
        ("minimal", "按需加引号"),
        ("all", "全部加引号"),
        ("none", "不加引号"),
    ])
    rules = choose_rules(session)
    out_dir = ask_output_dir(session, "csv")
    paths = exporter.export_csv_groups(groups, out_dir, session.current_sheet, rules,
                                       encoding=encoding, sep=sep, quoting=quoting)
    print("导出完成，生成文件：")
    for path in paths:
        print(f"  {path}")


@guard
def export_current_action(session):
    df = require_data(session)
    if df is None:
        return
    rules = choose_rules(session)
    out_dir = ask_output_dir(session, "excel")
    label = session.current_sheet or "数据"
    paths = exporter.export_excel_groups({label: df}, out_dir, None, rules)
    print("导出完成，生成文件：")
    for path in paths:
        print(f"  {path}")


def export_menu(session):
    run_submenu("数据拆分与导出", [
        ("1", "按字段拆分并导出Excel（每组一个文件，工作表名为字段值）", split_excel_action),
        ("2", "按字段拆分并批量导出CSV", split_csv_action),
        ("3", "导出当前数据为Excel", export_current_action),
    ], session)


# ---------------------------------------------------------------- 6. history

@guard
def history_list(session):
    entries = session.history.entries()
    if not entries:
        print("暂无历史记录。")
        return
    rows = [{
        "编号": e["id"],
        "时间": e["time"],
        "操作": e["operation"],
        "摘要": e["summary"],
        "结果类型": _result_type(e["result"]),
    } for e in entries]
    print_df(pd.DataFrame(rows))


@guard
def history_detail(session):
    if not session.history.entries():
        print("暂无历史记录。")
        return
    entry_id = ask_int("请输入历史记录编号：", min_value=1)
    entry = session.history.get(entry_id)
    if entry is None:
        raise ValueError(f"未找到编号为 {entry_id} 的历史记录。")
    print(f"\n编号：{entry['id']}  时间：{entry['time']}  操作：{entry['operation']}")
    print(f"摘要：{entry['summary']}")
    result = entry["result"]
    if isinstance(result, pd.DataFrame):
        print(f"共 {len(result)} 行，预览：")
        print_df(result.head(session.preview_rows))
    elif isinstance(result, dict):
        pprint.pprint(result, sort_dicts=False)
    else:
        print(result)


@guard
def history_save(session):
    if not session.history.entries():
        print("暂无历史记录可保存。")
        return
    entry_id = ask_int("请输入需要保存的历史记录编号：", min_value=1)
    path = session.history.save(entry_id, os.path.join(session.output_dir, "history"))
    print(f"历史结果已保存到：{path}")


@guard
def history_load(session):
    path = prompt("请输入历史结果文件路径（.csv 或 .json）：")
    result = state.load_result_file(path)
    if isinstance(result, pd.DataFrame):
        print(f"已加载表格，共 {len(result)} 行：")
        print_df(result.head(session.preview_rows))
        if ask_yes_no("是否将其设为当前工作数据？", default=False):
            session.df = result
            print("已设为当前工作数据。")
    else:
        pprint.pprint(result, sort_dicts=False)
    session.history.record("加载历史文件", result, path)


def history_menu(session):
    run_submenu("历史记录管理", [
        ("1", "查看历史记录列表", history_list),
        ("2", "查看历史记录详情", history_detail),
        ("3", "保存历史结果到文件", history_save),
        ("4", "加载历史结果文件", history_load),
    ], session)


# ---------------------------------------------------------------- main loop

def main_menu_choice():
    print("\n==================================")
    print("   命令行数据预处理与分析工具")
    print("==================================")
    for key, label in MAIN_ITEMS:
        print(f"  {key}. {label}")
    print("  0. 退出程序")
    print("提示：任意子菜单中可输入 /m 返回主菜单，/q 退出，/1~/6 直接跳转功能")
    valid = {key for key, _ in MAIN_ITEMS} | {"0"}
    while True:
        choice = prompt("请选择功能编号：")
        if choice in valid:
            return "q" if choice == "0" else choice
        print("无效的选项编号，请重新输入。")


def run(session):
    """Main control loop with support for direct switching between functions."""
    handlers = {
        "1": data_import_menu,
        "2": format_menu,
        "3": cleaning_menu,
        "4": analysis_menu,
        "5": export_menu,
        "6": history_menu,
    }
    pending = None
    while True:
        try:
            if pending is None:
                pending = main_menu_choice()
            if pending == "q":
                print("程序已退出，再见。")
                break
            handlers[pending](session)
            pending = None
        except NavSignal as signal:
            pending = None if signal.target == "m" else signal.target
