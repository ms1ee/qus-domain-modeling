"""命令行数据预处理与分析工具的程序入口。

运行方式（在项目根目录下）：python src/main.py
"""

import json
import os
from typing import Callable, Optional

import pandas as pd

import analysis
import data_io
import data_processor
import exporter
from state import (AppState, export_history_index, load_result, save_result,
                   result_kind, to_builtin)
from utils import (SwitchTo, ask, ask_choice, ask_column, ask_columns, ask_float,
                   ask_int, ask_yes_no, print_df, print_title)

ERROR_TYPES = (ValueError, KeyError, TypeError, OSError, RuntimeError)

MAIN_MENU = [
    ("数据导入", "import"),
    ("数据格式操作", "transform"),
    ("数据内容清洗", "clean"),
    ("统计分析", "stats"),
    ("数据拆分与导出", "export"),
    ("操作历史记录", "history"),
]


def safe_call(func, *args, **kwargs):
    """执行数据操作，出错时输出中文提示并返回 None。"""
    try:
        return func(*args, **kwargs)
    except ERROR_TYPES as exc:
        print(f"操作失败：{exc}")
        return None


def need_data(state: AppState) -> bool:
    if state.df is None:
        print("提示：尚未加载数据，请先在『数据导入』中导入 Excel 文件。")
        return False
    return True


def commit(state: AppState, operation: str, summary: str, result: Optional[pd.DataFrame]) -> None:
    """将操作结果设为当前工作数据，并记录历史。"""
    if result is None:
        return
    state.df = result
    state.add_record(operation, summary, result)
    print(f"操作完成：{summary}，结果形状 {result.shape[0]} 行 × {result.shape[1]} 列")
    print_df(result, state.preview_rows)


def print_stats(column: str, stats: dict) -> None:
    print(f"字段：{column}")
    if "mean" in stats:
        print(f"  均值：{stats['mean']:.4f}")
        print(f"  中位数：{stats['median']:.4f}")
        print(f"  标准差（样本）：{stats['std']:.4f}")
        print(f"  极差：{stats['range']:.4f}")
        q = stats["quartiles"]
        print(f"  四分位数：25% = {q['25%']:.4f}，75% = {q['75%']:.4f}")
    else:
        print(f"  唯一值数量：{stats['unique_count']}")
        print(f"  众数：{', '.join(map(str, stats['mode']))}")
        rows = [{"取值": k, "频数": stats["counts"][k],
                 "频率": f"{stats['frequencies'][k]:.2%}"} for k in stats["counts"]]
        print_df(pd.DataFrame(rows, columns=["取值", "频数", "频率"]), 50)


def describe_rule(rule: dict) -> str:
    kind = {"enum": "枚举替换", "numeric": "数值格式化",
            "date": "日期标准化", "string": "字符串处理"}.get(rule.get("type"), "未知")
    if rule.get("type") == "enum":
        detail = f"映射条目 {len(rule['mapping'])} 个"
    elif rule.get("type") == "numeric":
        detail = f"模式={rule.get('mode')}, 小数位={rule.get('decimals')}"
    elif rule.get("type") == "date":
        detail = f"格式={rule.get('fmt')}"
    else:
        detail = f"模式={rule.get('mode')}"
    return f"{kind} | 字段={rule.get('column')} | {detail}"


# ================================================================ 数据导入

def show_metadata(state: AppState) -> None:
    print("数据元数据：")
    print_df(data_io.build_metadata(state.df), 200)


def show_preview(state: AppState) -> None:
    n = ask_int("请输入预览行数", default=state.preview_rows, min_value=1, max_value=1000)
    state.preview_rows = n
    print_df(data_io.preview_data(state.df, n), n)


def switch_sheet(state: AppState) -> None:
    names = list(state.worksheets.keys())
    if not names:
        print("提示：当前没有已导入的工作表。")
        return
    idx = ask_choice(names, "请选择工作表编号: ")
    if idx < 0:
        return
    state.set_active_sheet(names[idx])
    print(f"已切换到工作表：{names[idx]}（已丢弃该工作表之前的格式操作结果）")


def import_excel(state: AppState) -> None:
    path_raw = ask("请输入 Excel 文件路径(.xlsx/.xls): ")
    try:
        path = data_io.validate_excel_path(path_raw)
        names = data_io.list_sheet_names(path)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"错误：{exc}")
        return
    print(f"该文件共包含 {len(names)} 个工作表：{', '.join(names)}")
    mode = ask_choice(["选择单个工作表", "批量导入全部工作表"])
    if mode < 0:
        return
    if mode == 0:
        idx = ask_choice(names, "请选择工作表编号: ")
        if idx < 0:
            return
        selected = [names[idx]]
    else:
        selected = names
    try:
        worksheets = data_io.load_worksheets(path, selected)
    except Exception as exc:
        print(f"错误：读取工作表失败：{exc}")
        return
    state.file_path = path
    state.worksheets = worksheets
    if len(selected) == 1:
        active = selected[0]
    else:
        idx = ask_choice(selected, "请选择作为当前工作的工作表编号: ")
        if idx < 0:
            return
        active = selected[idx]
    state.set_active_sheet(active)
    shape = state.df.shape
    summary = (f"文件={os.path.basename(path)}, 工作表={', '.join(selected)}, "
               f"当前={active}, 形状={shape[0]}行×{shape[1]}列")
    state.add_record("数据导入", summary)
    print(f"导入成功：{summary}")
    show_metadata(state)
    show_preview(state)


def import_menu(state: AppState) -> None:
    while True:
        print_title("数据导入")
        choice = ask_choice(["导入 Excel 文件（单表/批量）", "查看当前数据元数据",
                             "数据预览", "切换当前工作表"])
        if choice < 0:
            return
        if choice == 0:
            import_excel(state)
            continue
        if not need_data(state):
            continue
        if choice == 1:
            show_metadata(state)
        elif choice == 2:
            show_preview(state)
        else:
            switch_sheet(state)


# ================================================================ 数据格式操作

def action_rows_to_columns(state: AppState) -> None:
    df = state.df
    key = ask_column(df, "请选择聚合键字段（字段名或编号）: ")
    value = ask_column(df, "请选择值字段: ")
    mode = ask_choice(["透视为宽表（每个键一行，值分列展开）",
                       "合并为单个字符串（按连接符连接）"])
    if mode < 0:
        return
    prefix = ask("请输入前缀文本（可留空）: ", default="")
    suffix = ask("请输入后缀文本（可留空）: ", default="")
    if mode == 0:
        connector = ask("请输入列名连接符（默认 _）: ", default="_")
        result = safe_call(data_processor.rows_to_columns, df, key, value, prefix, suffix, connector)
        op = "行转列-透视"
    else:
        connector = ask("请输入值之间的连接符（默认 ,）: ", default=",")
        result = safe_call(data_processor.join_values_by_key, df, key, value, connector, prefix, suffix)
        op = "行转列-合并"
    commit(state, op, f"键={key}, 值={value}", result)


def action_split_to_rows(state: AppState) -> None:
    df = state.df
    column = ask_column(df, "请选择需要拆分的字段: ")
    choice = ask_choice(["自动识别分隔符", "逗号 ,", "分号 ;", "空格", "Tab 制表符", "自定义分隔符"])
    if choice < 0:
        return
    delimiter_map = {0: "auto", 1: ",", 2: ";", 3: " ", 4: "\t"}
    if choice == 5:
        delimiter = ask("请输入自定义分隔符（单个字符）: ")
        if len(delimiter) != 1:
            print("输入错误：分隔符必须为单个字符。")
            return
    else:
        delimiter = delimiter_map[choice]
    quote_choice = ask_choice(["不加文本标记", "双引号 \"文本\"", "单引号 '文本'", "方括号 [文本]"])
    if quote_choice < 0:
        return
    quote_mode = ["none", "double", "single", "bracket"][quote_choice]
    prefix = ask("请输入前缀文本（可留空）: ", default="")
    suffix = ask("请输入后缀文本（可留空）: ", default="")
    connector = ask("请输入合并连接符（留空则不生成合并值列）: ", default="")
    result = safe_call(data_processor.split_column_to_rows, df, column, delimiter, quote_mode,
                       prefix, suffix, connector if connector else None)
    commit(state, "列转行-拆分", f"字段={column}, 分隔符={delimiter!r}, 标记={quote_mode}", result)


def apply_rule(state: AppState, operation: str, rule: dict) -> None:
    result = safe_call(data_processor.apply_format_rules, state.df, [rule])
    if result is None:
        return
    commit(state, operation, describe_rule(rule), result)
    if ask_yes_no("是否将该规则加入导出格式规则？", default=False):
        state.format_rules.append(rule)
        print("已加入导出格式规则。")


def action_enum(state: AppState) -> None:
    column = ask_column(state.df, "请选择需要替换的字段: ")
    path = ask("请输入映射表文件路径(.csv/.xlsx，第一列原值，第二列替换值): ")
    mapping = safe_call(data_processor.load_mapping_file, path)
    if mapping is None:
        return
    apply_rule(state, "枚举值替换", {"type": "enum", "column": column, "mapping": mapping})


def action_numeric(state: AppState) -> None:
    column = ask_column(state.df, "请选择数值字段: ", numeric=True)
    choice = ask_choice(["小数位数修约", "百分比格式（如 12.34%）", "科学计数法（如 1.23e+04）"])
    if choice < 0:
        return
    mode = ["decimal", "percent", "scientific"][choice]
    decimals = ask_int("请输入小数位数（0-10）: ", default=2, min_value=0, max_value=10)
    apply_rule(state, "数值格式化", {"type": "numeric", "column": column,
                                    "mode": mode, "decimals": decimals})


def action_date(state: AppState) -> None:
    column = ask_column(state.df, "请选择日期字段: ")
    choice = ask_choice(["ISO 8601 日期 (YYYY-MM-DD)",
                         "ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)",
                         "中文日期 (YYYY年MM月DD日)",
                         "自定义格式"])
    if choice < 0:
        return
    if choice == 3:
        fmt = ask("请输入自定义格式（如 %Y/%m/%d）: ")
        if "%" not in fmt:
            print("输入错误：自定义格式必须包含 % 占位符。")
            return
    else:
        fmt = ["iso", "iso_datetime", "cn"][choice]
    apply_rule(state, "日期标准化", {"type": "date", "column": column, "fmt": fmt})


def action_string(state: AppState) -> None:
    column = ask_column(state.df, "请选择需要处理的字段: ")
    choice = ask_choice(["转为大写", "转为小写", "首字母大写",
                         "去除首尾空格", "去除所有空格", "过滤特殊字符"])
    if choice < 0:
        return
    mode = ["upper", "lower", "title", "trim", "remove_space", "filter_special"][choice]
    apply_rule(state, "字符串处理", {"type": "string", "column": column, "mode": mode})


TRANSFORM_ACTIONS = [action_rows_to_columns, action_split_to_rows, action_enum,
                     action_numeric, action_date, action_string]


# ================================================================ 数据内容清洗

def action_missing_stats(state: AppState) -> None:
    field_df, record_df = data_processor.missing_statistics(state.df)
    print("【字段维度】")
    print_df(field_df)
    print("【记录维度】")
    print_df(record_df)
    state.add_record("缺失值统计", f"记录数={len(state.df)}", field_df)


def action_drop_missing(state: AppState) -> None:
    choice = ask_choice(["删除任意字段存在缺失的记录", "仅删除指定字段缺失的记录"])
    if choice < 0:
        return
    column = None if choice == 0 else ask_column(state.df, "请选择字段: ")
    before = len(state.df)
    result = safe_call(data_processor.drop_missing_values, state.df, column)
    if result is not None:
        commit(state, "删除缺失值", f"删除前 {before} 行，删除后 {len(result)} 行", result)


def action_fill_missing(state: AppState) -> None:
    column = ask_column(state.df, "请选择需要填充的字段: ")
    labels = list(data_processor.FILL_METHODS.values())
    choice = ask_choice(labels)
    if choice < 0:
        return
    method = list(data_processor.FILL_METHODS.keys())[choice]
    result = safe_call(data_processor.handle_missing_values_fill, state.df, column, method)
    commit(state, "缺失值填充", f"字段={column}, 方法={method}", result)


def action_iqr_detect(state: AppState) -> None:
    column = ask_column(state.df, "请选择数值字段: ", numeric=True)
    num = analysis.numeric_series(state.df[column])
    lower, upper = analysis.iqr_bounds(num)
    outliers = safe_call(analysis.detect_outliers_iqr, state.df, column)
    if outliers is None:
        return
    print(f"IQR 下界：{lower:.4f}，上界：{upper:.4f}，异常记录数：{len(outliers)}")
    print_df(outliers, state.preview_rows)
    state.add_record("IQR异常值检测", f"字段={column}, 异常数={len(outliers)}", outliers)


def action_zscore(state: AppState) -> None:
    column = ask_column(state.df, "请选择数值字段: ", numeric=True)
    threshold = ask_float("请输入 Z-score 阈值（默认 3.0）: ", default=3.0, min_value=0.1)
    result = safe_call(data_processor.handle_outliers, state.df, column, "normalize")
    if result is None:
        return
    result = safe_call(data_processor.handle_outliers, result, column, "mark", "zscore", threshold)
    commit(state, "Z-score标准化与异常标记", f"字段={column}, 阈值={threshold}", result)


def action_outlier_handle(state: AppState) -> None:
    column = ask_column(state.df, "请选择数值字段: ", numeric=True)
    method_choice = ask_choice(["IQR 方法（1.5 倍四分位距）", "Z-score 方法"])
    if method_choice < 0:
        return
    method = ["iqr", "zscore"][method_choice]
    threshold = 3.0
    if method == "zscore":
        threshold = ask_float("请输入 Z-score 阈值（默认 3.0）: ", default=3.0, min_value=0.1)
    action_choice = ask_choice(["新增异常标记列",
                                "替换异常值（IQR 截断 / Z-score 以中位数替换）",
                                "删除异常记录"])
    if action_choice < 0:
        return
    action = ["mark", "replace", "remove"][action_choice]
    result = safe_call(data_processor.handle_outliers, state.df, column, action, method, threshold)
    commit(state, "异常值处理", f"字段={column}, 方法={method}, 处理={action}", result)


CLEAN_ACTIONS = [action_missing_stats, action_drop_missing, action_fill_missing,
                 action_iqr_detect, action_zscore, action_outlier_handle]


# ================================================================ 统计分析

def action_describe(state: AppState) -> None:
    column = ask_column(state.df, "请选择字段: ")
    stats = safe_call(analysis.get_descriptive_stats, state.df, column)
    if stats is None:
        return
    print_stats(column, stats)
    state.add_record("描述统计", f"字段={column}", stats)


def action_describe_all(state: AppState) -> None:
    rows = []
    for col in state.df.columns:
        if analysis.numeric_series(state.df[col]) is None:
            continue
        try:
            stats = analysis.get_descriptive_stats(state.df, col)
        except ValueError:
            continue
        rows.append({
            "字段": col,
            "均值": stats["mean"],
            "中位数": stats["median"],
            "标准差": stats["std"],
            "极差": stats["range"],
            "25%分位": stats["quartiles"]["25%"],
            "75%分位": stats["quartiles"]["75%"],
        })
    if not rows:
        print("没有可统计的数值字段。")
        return
    table = pd.DataFrame(rows)
    print_df(table)
    state.add_record("全部数值字段描述统计", f"字段数={len(rows)}", table)


def action_frequency(state: AppState) -> None:
    column = ask_column(state.df, "请选择数值字段: ", numeric=True)
    bins = ask_int("请输入分组数（默认 10）: ", default=10, min_value=1, max_value=1000)
    choice = ask_choice(["等宽分箱", "等频分箱"])
    if choice < 0:
        return
    method = ["width", "frequency"][choice]
    table = safe_call(analysis.frequency_distribution, state.df, column, bins, method)
    if table is None:
        return
    print_df(table)
    state.add_record("频数分布", f"字段={column}, 分组数={bins}, 方式={method}", table)


def action_correlation(state: AppState) -> None:
    columns = ask_columns(state.df, "请选择至少两个数值字段（逗号分隔）: ",
                          numeric=True, min_count=2)
    choice = ask_choice(["Pearson 相关系数", "Spearman 秩相关系数"])
    if choice < 0:
        return
    method = ["pearson", "spearman"][choice]
    matrix = safe_call(analysis.correlation_matrix, state.df, columns, method)
    if matrix is None:
        return
    print_df(matrix.reset_index().rename(columns={"index": "字段"}))
    state.add_record("相关系数", f"方法={method}, 字段={', '.join(columns)}", matrix.reset_index())


STATS_ACTIONS = [action_describe, action_describe_all, action_frequency, action_correlation]


# ================================================================ 数据拆分与导出

def action_preview_split(state: AppState) -> None:
    column = ask_column(state.df, "请选择拆分字段: ")
    groups = safe_call(exporter.split_by_column, state.df, column)
    if groups is None:
        return
    used: set = set()
    rows = []
    for key, part in groups.items():
        rows.append({"分组值": key, "行数": len(part),
                     "工作表名": exporter.sanitize_sheet_name(key, used)})
        used.add(rows[-1]["工作表名"])
    print_df(pd.DataFrame(rows))
    state.add_record("拆分预览", f"字段={column}, 分组数={len(groups)}")


def ask_formatter(state: AppState) -> Optional[Callable[[pd.DataFrame], pd.DataFrame]]:
    if not state.format_rules:
        return None
    if ask_yes_no(f"是否应用已配置的 {len(state.format_rules)} 条格式规则？", default=True):
        rules = list(state.format_rules)
        return lambda frame: data_processor.apply_format_rules(frame, rules)
    return None


def action_export_excel(state: AppState) -> None:
    column = ask_column(state.df, "请选择拆分字段: ")
    groups = safe_call(exporter.split_by_column, state.df, column)
    if groups is None:
        return
    out_dir = ask("请输入输出目录: ", default=state.output_dir)
    formatter = ask_formatter(state)
    paths = safe_call(exporter.export_split_excel, groups, out_dir, formatter)
    if paths:
        print("已导出以下文件：")
        for p in paths:
            print(f"  {p}")
        state.add_record("拆分导出Excel", f"字段={column}, 文件数={len(paths)}, 目录={out_dir}",
                         pd.DataFrame({"文件路径": paths}))


def action_export_csv(state: AppState) -> None:
    column = ask_column(state.df, "请选择拆分字段: ")
    groups = safe_call(exporter.split_by_column, state.df, column)
    if groups is None:
        return
    out_dir = ask("请输入输出目录: ", default=state.output_dir)
    enc_choice = ask_choice(["UTF-8（带 BOM，推荐 Excel 打开）", "GBK（中文 Windows 兼容）"])
    if enc_choice < 0:
        return
    encoding = ["utf-8-sig", "gbk"][enc_choice]
    sep_choice = ask_choice(["逗号 ,", "分号 ;", "Tab 制表符"])
    if sep_choice < 0:
        return
    sep = [",", ";", "\t"][sep_choice]
    formatter = ask_formatter(state)
    paths = safe_call(exporter.export_split_csv, groups, out_dir, encoding, sep, formatter)
    if paths:
        print("已导出以下文件：")
        for p in paths:
            print(f"  {p}")
        state.add_record("批量导出CSV", f"字段={column}, 文件数={len(paths)}, 目录={out_dir}",
                         pd.DataFrame({"文件路径": paths}))


def action_manage_rules(state: AppState) -> None:
    if not state.format_rules:
        print("当前没有已配置的格式规则。")
        return
    for i, rule in enumerate(state.format_rules, 1):
        print(f"  {i}. {describe_rule(rule)}")
    choice = ask_choice(["清空全部规则", "删除指定编号的规则"])
    if choice < 0:
        return
    if choice == 0:
        if ask_yes_no("确认清空全部格式规则？", default=False):
            state.format_rules.clear()
            print("已清空全部格式规则。")
    else:
        idx = ask_int("请输入要删除的规则编号: ", min_value=1, max_value=len(state.format_rules))
        removed = state.format_rules.pop(idx - 1)
        print(f"已删除规则：{describe_rule(removed)}")


EXPORT_ACTIONS = [action_preview_split, action_export_excel, action_export_csv, action_manage_rules]


# ================================================================ 操作历史

def action_list_history(state: AppState) -> None:
    if not state.history:
        print("暂无历史记录。")
        return
    rows = [{"编号": r.index, "时间": r.time, "操作": r.operation,
             "摘要": r.summary, "结果类型": result_kind(r.result)} for r in state.history]
    print_df(pd.DataFrame(rows), 200)


def action_view_record(state: AppState) -> None:
    if not state.history:
        print("暂无历史记录。")
        return
    idx = ask_int(f"请输入记录编号(1-{len(state.history)}): ",
                  min_value=1, max_value=len(state.history))
    record = state.get_record(idx)
    print(f"[{record.index}] {record.time}  {record.operation}：{record.summary}")
    result = record.result
    if isinstance(result, pd.DataFrame):
        print_df(result, state.preview_rows)
    elif isinstance(result, dict):
        print(json.dumps(to_builtin(result), ensure_ascii=False, indent=2))
    elif result is None:
        print("（该记录没有结果数据）")
    else:
        print(result)


def action_save_record(state: AppState) -> None:
    if not state.history:
        print("暂无历史记录。")
        return
    idx = ask_int(f"请输入要保存的记录编号(1-{len(state.history)}): ",
                  min_value=1, max_value=len(state.history))
    record = state.get_record(idx)
    default_path = os.path.join(state.output_dir, f"历史结果_{idx}.csv")
    path = ask(f"请输入保存路径（默认 {default_path}）: ", default=default_path)
    saved = safe_call(save_result, record, path)
    if saved:
        print(f"结果已保存：{saved}")


def action_load_result(state: AppState) -> None:
    path = ask("请输入结果文件路径(.csv/.xlsx/.json): ")
    loaded = safe_call(load_result, path)
    if loaded is None:
        return
    kind, data = loaded
    if kind == "table":
        print_df(data, state.preview_rows)
    else:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    state.add_record("加载结果", f"文件={path}", data)
    print("结果已加载到历史记录中。")


def action_export_history(state: AppState) -> None:
    default_path = os.path.join(state.output_dir, "历史记录索引.json")
    path = ask(f"请输入保存路径（默认 {default_path}）: ", default=default_path)
    saved = safe_call(export_history_index, state.history, path)
    if saved:
        print(f"历史记录索引已导出：{saved}")


HISTORY_ACTIONS = [action_list_history, action_view_record, action_save_record,
                   action_load_result, action_export_history]


# ================================================================ 菜单框架

def run_submenu(title: str, options, actions, state: AppState, requires_data: bool = True) -> None:
    while True:
        print_title(title)
        choice = ask_choice(options)
        if choice < 0:
            return
        if requires_data and not need_data(state):
            return
        actions[choice](state)


def transform_menu(state: AppState) -> None:
    run_submenu("数据格式操作",
                ["行转列（透视/合并）", "列转行（按分隔符拆分）", "枚举值替换",
                 "数值格式化", "日期标准化", "字符串处理"],
                TRANSFORM_ACTIONS, state)


def clean_menu(state: AppState) -> None:
    run_submenu("数据内容清洗",
                ["缺失值统计", "删除缺失值", "缺失值填充", "IQR 异常值检测",
                 "Z-score 标准化与异常标记", "异常值处理（标记/替换/删除）"],
                CLEAN_ACTIONS, state)


def stats_menu(state: AppState) -> None:
    run_submenu("统计分析",
                ["单字段描述统计", "全部数值字段描述统计汇总",
                 "数值字段频数分布", "数值字段相关系数"],
                STATS_ACTIONS, state)


def export_menu(state: AppState) -> None:
    run_submenu("数据拆分与导出",
                ["预览按字段拆分结果", "导出为多个 Excel 文件（工作表名为字段值）",
                 "批量导出为 CSV 文件", "查看/管理导出格式规则"],
                EXPORT_ACTIONS, state)


def history_menu(state: AppState) -> None:
    run_submenu("操作历史记录",
                ["查看历史记录列表", "查看某条记录详情", "保存某条记录的结果",
                 "加载结果文件到历史记录", "导出历史记录索引（JSON）"],
                HISTORY_ACTIONS, state, requires_data=False)


ROUTES = {
    "import": import_menu,
    "transform": transform_menu,
    "clean": clean_menu,
    "stats": stats_menu,
    "export": export_menu,
    "history": history_menu,
}


def show_main_menu(state: AppState) -> str:
    print_title("主菜单")
    if state.df is None:
        status = "未加载数据"
    else:
        status = (f"工作表：{state.current_sheet}，"
                  f"{state.df.shape[0]} 行 × {state.df.shape[1]} 列")
    print(f"当前状态：{status}")
    for i, (label, _) in enumerate(MAIN_MENU, 1):
        print(f"  {i}. {label}")
    print("  0. 退出程序")
    print("提示：输入 i/t/c/s/e/h 可直接切换功能模块，输入 m 返回主菜单，q 退出程序。")
    while True:
        raw = ask("请输入功能编号: ")
        if raw == "0":
            return "quit"
        if raw.isdigit() and 1 <= int(raw) <= len(MAIN_MENU):
            return MAIN_MENU[int(raw) - 1][1]
        print(f"输入错误：请输入 0 到 {len(MAIN_MENU)} 之间的编号。")


def run() -> None:
    state = AppState()
    print_title("命令行数据预处理与分析工具")
    target = "main"
    while target != "quit":
        try:
            if target == "main":
                target = show_main_menu(state)
            else:
                ROUTES[target](state)
                target = "main"
        except SwitchTo as exc:
            target = exc.target
    print("程序已退出，再见。")


if __name__ == "__main__":
    run()
