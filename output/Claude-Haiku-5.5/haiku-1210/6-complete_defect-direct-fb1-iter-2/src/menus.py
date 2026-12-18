"""Interactive command-line menu modules for every functional area."""

import os
from typing import Any, List, Tuple

import pandas as pd

import analysis
import data_io
import data_processor as dp
import exporter
from state import AppState
from utils import (
    parse_column_list,
    parse_index_list,
    prompt_choice,
    prompt_int,
    prompt_text,
    prompt_yes_no,
    read_input,
)

DELIMITER_CHOICES = [
    (", ", "逗号 ( , )"),
    ("; ", "分号 ( ; )"),
    ("、", "顿号 ( 、 )"),
    (" ", "空格"),
    ("\n", "换行"),
    (None, "自定义"),
]
MARK_CHOICES = [("none", "不加引号"), ("single", "单引号 ' '"), ("double", "双引号 \" \"")]
FILL_CHOICES = [
    ("mean", "均值填充（数值型）"),
    ("median", "中位数填充（数值型）"),
    ("mode", "众数填充"),
    ("zero", "填充为 0（数值型）"),
    ("ffill", "向前填充"),
    ("bfill", "向后填充"),
]
STRING_CHOICES = [
    ("upper", "转大写"),
    ("lower", "转小写"),
    ("title", "首字母大写"),
    ("strip", "去除首尾空格"),
    ("remove_spaces", "去除所有空格"),
    ("remove_special", "过滤特殊字符"),
]
DATE_CHOICES = [
    ("%Y-%m-%d", "YYYY-MM-DD"),
    ("%Y/%m/%d", "YYYY/MM/DD"),
    ("%Y%m%d", "YYYYMMDD"),
    ("%Y年%m月%d日", "YYYY年MM月DD日"),
]
NUMBER_CHOICES = [
    ("decimal", "小数格式（保留指定小数位）"),
    ("percent", "百分比格式"),
    ("scientific", "科学计数法"),
]
OUTLIER_CHOICES = [
    ("mark", "标记异常值（新增标记列）"),
    ("clip", "截断为 IQR 边界值"),
    ("nan", "替换为空值"),
    ("median", "替换为中位数"),
]
METHOD_CHOICES = [("equal_width", "等宽分箱"), ("equal_frequency", "等频分箱")]
CORR_CHOICES = [("pearson", "Pearson 线性相关"), ("spearman", "Spearman 秩相关")]


# ---------------------------------------------------------------- helpers

def run_menu(state: AppState, title: str, actions: List[Tuple[str, Any]]) -> None:
    """Generic sub-menu loop. Errors are reported in Chinese and the loop continues."""
    while True:
        print(f"\n==================== {title} ====================")
        for i, (label, _) in enumerate(actions, 1):
            print(f"{i}. {label}")
        print("0. 返回主菜单")
        print("提示：输入 m 返回主菜单，输入 g1~g6 直接跳转到对应功能模块。")
        choice = prompt_int("请选择操作编号: ", 0, len(actions))
        if choice == 0:
            return
        try:
            actions[choice - 1][1](state)
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:
            from utils import NavigateRequest, ReturnToMain
            if isinstance(exc, (NavigateRequest, ReturnToMain)):
                raise
            print(f"操作失败：{exc}")


def _choose(title: str, choices: List[Tuple[Any, str]]) -> Any:
    index = prompt_choice(title, [label for _, label in choices])
    return choices[index][0]


def _text_with_default(prompt: str, default: str) -> str:
    raw = prompt_text(prompt, allow_empty=True)
    return raw if raw else default


def choose_delimiter() -> str:
    value = _choose("请选择分隔符:", DELIMITER_CHOICES)
    if value is None:
        return prompt_text("请输入自定义分隔符（可留空）: ", allow_empty=True)
    return value


def _candidate_columns(df: pd.DataFrame, kind: str = None) -> List[Any]:
    candidates = [c for c in df.columns
                  if kind is None or data_io.infer_column_type(df[c]) == kind]
    if not candidates:
        raise ValueError("当前数据中没有符合条件的字段。")
    return candidates


def _print_candidates(candidates: List[Any], df: pd.DataFrame) -> None:
    print("可选字段：")
    for i, col in enumerate(candidates, 1):
        label = data_io.TYPE_LABELS[data_io.infer_column_type(df[col])]
        print(f"  {i}. {col} [{label}]")


def select_column(df: pd.DataFrame, prompt: str = "请输入字段编号或字段名: ", kind: str = None):
    candidates = _candidate_columns(df, kind)
    _print_candidates(candidates, df)
    lookup = {str(c): c for c in candidates}
    while True:
        raw = prompt_text(prompt)
        if raw.isdigit() and 1 <= int(raw) <= len(candidates):
            return candidates[int(raw) - 1]
        if raw in lookup:
            return lookup[raw]
        print("字段无效，请输入列表中的编号或字段名。")


def select_multi_columns(df: pd.DataFrame, prompt: str, kind: str = None) -> List[Any]:
    candidates = _candidate_columns(df, kind)
    _print_candidates(candidates, df)
    while True:
        text = prompt_text(prompt)
        try:
            return parse_column_list(text, candidates)
        except ValueError as exc:
            print(exc)


def _print_df(df: pd.DataFrame, rows: int = 20) -> None:
    print(df.head(rows).to_string())
    if len(df) > rows:
        print(f"... 共 {len(df)} 行，仅显示前 {rows} 行")


def _print_result(value: Any, indent: int = 0) -> None:
    pad = "  " * indent
    if isinstance(value, pd.DataFrame):
        _print_df(value, 50)
    elif isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, (dict, pd.DataFrame)):
                print(f"{pad}{key}:")
                _print_result(item, indent + 1)
            else:
                print(f"{pad}{key}: {item}")
    else:
        print(f"{pad}{value}")


def _finish_format(state: AppState, op_name: str, column: str, new_df: pd.DataFrame,
                   rule_key: str, rule_value: Any, summary: str) -> None:
    print("处理结果预览：")
    _print_df(new_df, 10)
    apply_now = prompt_yes_no("是否立即应用到当前工作数据？(y/n，默认 y): ", default=True)
    save_rule = prompt_yes_no("是否将该规则保存为导出时的格式规则？(y/n，默认 n): ", default=False)
    if apply_now:
        state.set_current_df(new_df)
    if save_rule:
        state.format_rules[rule_key][column] = rule_value
    state.add_history(op_name, summary + ("（已应用）" if apply_now else "（未应用）"),
                      new_df if apply_now else None)
    print("操作完成。" + ("已保存为导出规则。" if save_rule else ""))


def _export_rules(state: AppState):
    if not state.has_format_rules():
        return None
    if prompt_yes_no("是否应用已配置的格式规则？(y/n，默认 y): ", default=True):
        return state.format_rules
    return None


# ---------------------------------------------------------------- 1. data import

def menu_import(state: AppState) -> None:
    run_menu(state, "数据导入", [
        ("导入 Excel 文件（选择单个/多个/全部工作表）", import_excel),
        ("查看数据元信息", show_metadata),
        ("数据预览", preview_data),
        ("切换当前工作表", switch_sheet),
    ])


def import_excel(state: AppState) -> None:
    path = prompt_text("请输入 Excel 文件路径（.xlsx/.xls）: ").strip('"').strip("'")
    sheets = data_io.list_sheet_names(path)
    print(f"共识别到 {len(sheets)} 个工作表：")
    for i, name in enumerate(sheets, 1):
        print(f"  {i}. {name}")
    mode = prompt_choice("请选择导入方式:", ["导入单个工作表", "导入多个工作表（批量）", "导入全部工作表"])
    if mode == 2:
        indices = list(range(len(sheets)))
    else:
        hint = ("请输入要导入的工作表编号: " if mode == 0
                else "请输入工作表编号（多个用逗号分隔，如 1,3）: ")
        while True:
            try:
                indices = parse_index_list(prompt_text(hint), len(sheets))
                if mode == 0 and len(indices) != 1:
                    raise ValueError("单个导入模式只能选择一个工作表。")
                break
            except ValueError as exc:
                print(exc)
    selected = [sheets[i] for i in indices]
    datasets = data_io.load_sheets(path, selected)
    state.load_datasets(path, datasets)
    for name, df in datasets.items():
        print(f"已导入工作表 '{name}'：{df.shape[0]} 行 × {df.shape[1]} 列")
    print(f"当前工作表：{state.current_name}")
    state.add_history("数据导入", f"文件 {os.path.basename(path)}，工作表 {', '.join(selected)}")


def show_metadata(state: AppState) -> None:
    df = state.current_df()
    print(f"当前工作表：{state.current_name}，{len(df)} 行 × {df.shape[1]} 列")
    print(data_io.get_metadata(df).to_string(index=False))


def preview_data(state: AppState) -> None:
    df = state.current_df()
    n = prompt_int("请输入预览行数（1-1000，默认 5）: ", 1, 1000, default=5)
    print(df.head(n).to_string())


def switch_sheet(state: AppState) -> None:
    names = state.dataset_names()
    if len(names) <= 1:
        raise ValueError("当前没有可切换的其他工作表。")
    index = prompt_choice("请选择要使用的工作表:", names)
    state.switch_dataset(names[index])
    print(f"已切换到工作表 '{names[index]}'。")


# ---------------------------------------------------------------- 2. format operations

def menu_format(state: AppState) -> None:
    run_menu(state, "数据格式操作", [
        ("行转列（按关键字段聚合）", row_to_column_action),
        ("列转行（逐行文本，支持文本标记）", column_to_row_action),
        ("枚举值替换（映射表）", enum_replace_action),
        ("数值格式化", number_format_action),
        ("日期标准化", date_standardize_action),
        ("字符串处理", string_process_action),
    ])


def row_to_column_action(state: AppState) -> None:
    df = state.current_df()
    key = select_column(df, "请选择聚合关键字段（编号或名称）: ")
    value = select_column(df, "请选择值字段（编号或名称）: ")
    print("请设置分隔符（用于连接同一关键字段下的多个值）")
    delimiter = choose_delimiter()
    connector = _text_with_default("请输入连接符（关键字段与合并文本之间，默认 \": \"）: ", ": ")
    prefix = prompt_text("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = prompt_text("请输入后缀文本（可留空）: ", allow_empty=True)
    result = dp.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    if result.empty:
        raise ValueError("没有可聚合的数据。")
    print("转换结果预览：")
    _print_df(result)
    state.add_history("行转列", f"关键字段 {key}，值字段 {value}", result)
    if prompt_yes_no("是否将转换结果设为当前工作数据？(y/n，默认 n): ", default=False):
        state.set_current_df(result)


def column_to_row_action(state: AppState) -> None:
    df = state.current_df()
    columns = select_multi_columns(df, "请选择要转换的字段（多个用逗号分隔，可输入编号或名称）: ")
    id_column = None
    if prompt_yes_no("是否指定标识字段（每行文本前加上标识）？(y/n，默认 n): ", default=False):
        id_column = select_column(df, "请选择标识字段（编号或名称）: ")
    delimiter = choose_delimiter()
    connector = ""
    if id_column is not None:
        connector = _text_with_default("请输入标识与文本之间的连接符（默认 \": \"）: ", ": ")
    prefix = prompt_text("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = prompt_text("请输入后缀文本（可留空）: ", allow_empty=True)
    mark = _choose("请选择文本标记方式:", MARK_CHOICES)
    result = dp.column_to_row(df, columns, delimiter, connector, prefix, suffix, mark, id_column)
    print("转换结果预览：")
    _print_df(result)
    state.add_history("列转行", f"字段 {', '.join(map(str, columns))}，标记 {mark}", result)
    if prompt_yes_no("是否将转换结果设为当前工作数据？(y/n，默认 n): ", default=False):
        state.set_current_df(result)


def enum_replace_action(state: AppState) -> None:
    df = state.current_df()
    path = prompt_text("请输入映射表文件路径（.xlsx/.xls/.csv，第一列原值，第二列新值）: ").strip('"')
    mapping = dp.load_mapping_file(path)
    column = select_column(df, "请选择需要替换枚举值的字段: ")
    new_df = dp.replace_enum_values(df, column, mapping)
    _finish_format(state, "枚举值替换", column, new_df, "enum", mapping,
                   f"字段 {column}，映射 {len(mapping)} 条")


def number_format_action(state: AppState) -> None:
    df = state.current_df()
    column = select_column(df, "请选择数值字段: ", kind="numerical")
    mode = _choose("请选择数值格式:", NUMBER_CHOICES)
    decimals = prompt_int("请输入小数位数（0-10，默认 2）: ", 0, 10, default=2)
    new_df = dp.format_numeric(df, column, decimals, mode)
    _finish_format(state, "数值格式化", column, new_df, "number",
                   {"decimals": decimals, "mode": mode},
                   f"字段 {column}，{mode}，{decimals} 位小数")


def date_standardize_action(state: AppState) -> None:
    df = state.current_df()
    column = select_column(df, "请选择日期字段（编号或名称）: ")
    fmt = _choose("请选择目标日期格式:", DATE_CHOICES)
    new_df = dp.standardize_dates(df, column, fmt)
    if new_df[column].isna().all() and not df[column].isna().all():
        raise ValueError("无法识别该字段中的日期内容。")
    _finish_format(state, "日期标准化", column, new_df, "date", fmt, f"字段 {column}，格式 {fmt}")


def string_process_action(state: AppState) -> None:
    df = state.current_df()
    column = select_column(df, "请选择需要处理的字段（编号或名称）: ")
    mode = _choose("请选择字符串处理方式:", STRING_CHOICES)
    new_df = dp.process_strings(df, column, mode)
    _finish_format(state, "字符串处理", column, new_df, "string", mode, f"字段 {column}，方式 {mode}")


# ---------------------------------------------------------------- 3. data cleaning

def menu_cleaning(state: AppState) -> None:
    run_menu(state, "数据内容清洗", [
        ("缺失值统计（按字段 / 按记录）", missing_stats_action),
        ("删除缺失值", delete_missing_action),
        ("填充缺失值", fill_missing_action),
        ("IQR 异常值检测", detect_outliers_action),
        ("Z-score 标准化", zscore_action),
        ("异常值处理（标记 / 替换）", handle_outliers_action),
    ])


def missing_stats_action(state: AppState) -> None:
    df = state.current_df()
    stats = dp.missing_value_statistics(df)
    print(f"总记录数：{stats['total_records']}，含缺失值的记录数：{stats['records_with_missing']}")
    print("\n按字段统计：")
    print(stats["by_field"].to_string(index=False))
    print("\n按记录统计（每条记录的缺失字段数）：")
    print(stats["by_record"].to_string(index=False))
    state.add_history("缺失值统计", f"总记录 {stats['total_records']}，含缺失记录 "
                      f"{stats['records_with_missing']}", stats["by_field"])


def delete_missing_action(state: AppState) -> None:
    df = state.current_df()
    how = _choose("请选择删除规则:", [
        ("any", "任一字段缺失即删除该记录"),
        ("all", "所有字段均缺失时才删除该记录"),
    ])
    limited = prompt_yes_no("是否仅依据部分字段判断缺失？(y/n，默认 n): ", default=False)
    subset = select_multi_columns(df, "请选择参与判断的字段（多个用逗号分隔）: ") if limited else None
    new_df = dp.delete_missing_values(df, how, subset)
    removed = len(df) - len(new_df)
    state.set_current_df(new_df)
    print(f"已删除 {removed} 条记录，剩余 {len(new_df)} 条。")
    state.add_history("删除缺失值", f"规则 {how}，删除 {removed} 条", new_df)


def fill_missing_action(state: AppState) -> None:
    df = state.current_df()
    column = select_column(df, "请选择需要填充的字段（编号或名称）: ")
    method = _choose("请选择填充方式:", FILL_CHOICES)
    new_df = dp.handle_missing_values_fill(df, column, method)
    filled = int(df[column].isna().sum() - new_df[column].isna().sum())
    state.set_current_df(new_df)
    print(f"已填充 {filled} 个缺失值。")
    state.add_history("填充缺失值", f"字段 {column}，方式 {method}，填充 {filled} 个", new_df)


def detect_outliers_action(state: AppState) -> None:
    df = state.current_df()
    column = select_column(df, "请选择数值字段（编号或名称）: ", kind="numerical")
    q1, q3, lower, upper = analysis.compute_iqr_bounds(df, column)
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"Q1={q1:.4f}，Q3={q3:.4f}，下界={lower:.4f}，上界={upper:.4f}")
    ratio = len(outliers) / max(len(df), 1) * 100
    print(f"检测到异常值 {len(outliers)} 条（占比 {ratio:.2f}%）")
    if not outliers.empty:
        _print_df(outliers, 20)
    state.add_history("IQR异常值检测", f"字段 {column}，异常值 {len(outliers)} 条", outliers)


def zscore_action(state: AppState) -> None:
    df = state.current_df()
    column = select_column(df, "请选择数值字段（编号或名称）: ", kind="numerical")
    name = _text_with_default(f"请输入新列名（默认 {column}_zscore）: ", f"{column}_zscore")
    new_df = dp.add_zscore_column(df, column, name)
    state.set_current_df(new_df)
    print(f"已新增 Z-score 标准化列：{name}")
    _print_df(new_df[[column, name]], 10)
    state.add_history("Z-score标准化", f"字段 {column}，新列 {name}", new_df)


def handle_outliers_action(state: AppState) -> None:
    df = state.current_df()
    column = select_column(df, "请选择数值字段（编号或名称）: ", kind="numerical")
    action = _choose("请选择异常值处理方式:", OUTLIER_CHOICES)
    before = len(analysis.detect_outliers_iqr(df, column))
    new_df = dp.handle_outliers(df, column, action)
    state.set_current_df(new_df)
    print(f"检测到异常值 {before} 条，已按“{action}”方式处理。")
    if action == "mark":
        flag = f"{column}_是否异常"
        print(f"异常标记列：{flag}")
        _print_df(new_df[[column, flag]], 10)
    state.add_history("异常值处理", f"字段 {column}，方式 {action}，异常值 {before} 条", new_df)


# ---------------------------------------------------------------- 4. statistics

def menu_statistics(state: AppState) -> None:
    run_menu(state, "统计分析", [
        ("描述性统计", descriptive_action),
        ("数据分布分析（频数分布表）", distribution_action),
        ("相关系数分析", correlation_action),
    ])


def descriptive_action(state: AppState) -> None:
    df = state.current_df()
    column = select_column(df, "请选择需要统计的字段（编号或名称）: ")
    stats = analysis.get_descriptive_stats(df, column)
    print(f"字段 '{column}' 的描述性统计：")
    if "counts" in stats:
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [stats["frequencies"][k] for k in stats["counts"]],
        })
        print(table.to_string(index=False))
        print(f"众数：{stats['mode']}；唯一值数量：{stats['unique_count']}")
    else:
        _print_result(stats)
    state.add_history("描述性统计", f"字段 {column}", stats)


def distribution_action(state: AppState) -> None:
    df = state.current_df()
    column = select_column(df, "请选择数值字段（编号或名称）: ", kind="numerical")
    bins = prompt_int("请输入分箱数量（2-100，默认 10）: ", 2, 100, default=10)
    method = _choose("请选择分箱方式:", METHOD_CHOICES)
    table = analysis.frequency_distribution(df, column, bins, method)
    print(table.to_string(index=False))
    state.add_history("频数分布", f"字段 {column}，{method}，{bins} 箱", table)


def correlation_action(state: AppState) -> None:
    df = state.current_df()
    columns = select_multi_columns(df, "请选择至少两个数值字段（多个用逗号分隔）: ", kind="numerical")
    if len(columns) < 2:
        raise ValueError("相关系数分析至少需要选择两个数值字段。")
    method = _choose("请选择相关系数方法:", CORR_CHOICES)
    matrix = analysis.correlation_matrix(df, columns, method)
    print(matrix.round(4).to_string())
    state.add_history("相关系数分析", f"字段 {', '.join(map(str, columns))}，{method}", matrix)


# ---------------------------------------------------------------- 5. split and export

def menu_export(state: AppState) -> None:
    run_menu(state, "数据拆分与导出", [
        ("按字段取值拆分并导出", split_export_action),
        ("导出当前数据为 Excel 文件", export_current_action),
    ])


def split_export_action(state: AppState) -> None:
    df = state.current_df()
    column = select_column(df, "请选择用于拆分的字段（编号或名称）: ")
    groups = exporter.split_by_column(df, column)
    print(f"该字段共有 {len(groups)} 个取值：{', '.join(list(groups.keys())[:20])}")
    out_dir = _text_with_default("请输入输出目录（默认 output）: ", "output")
    single = prompt_yes_no("是否输出为单个工作簿（每个取值一个工作表）？(y/n，默认 n): ", default=False)
    rules = _export_rules(state)
    files = exporter.export_split(df, column, out_dir, rules, single)
    for path in files:
        print(f"已生成：{path}")
    state.add_history("数据拆分导出", f"字段 {column}，{len(groups)} 个取值，生成 {len(files)} 个文件")


def export_current_action(state: AppState) -> None:
    df = state.current_df()
    path = prompt_text("请输入导出文件路径（.xlsx，缺少扩展名时自动补充）: ").strip('"')
    rules = _export_rules(state)
    saved = exporter.export_dataframe(df, path, rules)
    print(f"已导出：{os.path.abspath(saved)}")
    state.add_history("导出数据", f"导出到 {saved}")


# ---------------------------------------------------------------- 6. history

def menu_history(state: AppState) -> None:
    run_menu(state, "操作历史", [
        ("查看历史记录列表", list_history_action),
        ("查看某条历史结果", view_history_action),
        ("保存某条历史结果到文件", save_history_action),
        ("加载历史结果文件", load_history_action),
        ("将某条历史结果设为当前数据", restore_history_action),
    ])


def _select_entry(state: AppState):
    if not state.history:
        raise ValueError("暂无历史记录。")
    entry_id = prompt_int("请输入历史记录编号: ", 1)
    return state.get_history(entry_id)


def list_history_action(state: AppState) -> None:
    if not state.history:
        print("暂无历史记录。")
        return
    rows = [{"编号": e.entry_id, "时间": e.time, "操作": e.operation, "摘要": e.summary}
            for e in state.history]
    print(pd.DataFrame(rows).to_string(index=False))


def view_history_action(state: AppState) -> None:
    entry = _select_entry(state)
    print(f"[{entry.entry_id}] {entry.time} {entry.operation}：{entry.summary}")
    if entry.result is None:
        print("该记录没有保存结果数据。")
    else:
        _print_result(entry.result)


def save_history_action(state: AppState) -> None:
    entry = _select_entry(state)
    directory = _text_with_default("请输入保存目录（默认 history_results）: ", "history_results")
    path = state.save_history_entry(entry.entry_id, directory)
    print(f"历史结果已保存：{os.path.abspath(path)}")


def load_history_action(state: AppState) -> None:
    path = prompt_text("请输入历史结果文件路径（.pkl）: ").strip('"')
    entry = state.load_history_file(path)
    print(f"已加载历史结果，编号为 {entry.entry_id}。")


def restore_history_action(state: AppState) -> None:
    entry = _select_entry(state)
    if not isinstance(entry.result, pd.DataFrame):
        raise ValueError("该历史记录不包含可设为当前数据的表格结果。")
    state.set_current_df(entry.result.copy())
    print(f"已将历史记录 {entry.entry_id} 的结果设为当前数据。")
