"""Command-line entry point: interactive menu system for data preprocessing and analysis."""
from __future__ import annotations

import os
import sys
from typing import Callable, List, Optional, Tuple

_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

import pandas as pd  # noqa: E402

from src.analysis import (  # noqa: E402
    CORRELATION_METHODS,
    DISTRIBUTION_METHODS,
    correlation_matrix,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
    handle_outliers,
    infer_column_type,
    iqr_bounds,
    zscore_normalize,
)
from src.cli_utils import (  # noqa: E402
    ExitProgram,
    JumpTo,
    NavigationSignal,
    ReturnToMain,
    ask_int,
    ask_optional,
    ask_text,
    ask_yes_no,
    select_item,
    select_multi,
)
from src.data_processor import (  # noqa: E402
    apply_format_rules,
    describe_rule,
    drop_missing,
    format_numeric,
    handle_missing_values_fill,
    missing_by_field,
    missing_by_record,
    process_strings,
    replace_enum,
    standardize_dates,
    transform_column_to_row,
    transform_row_to_column,
)
from src.exporter import export_split  # noqa: E402
from src.io_utils import (  # noqa: E402
    get_metadata,
    list_worksheets,
    load_mapping_file,
    preview,
    read_worksheets,
    validate_excel_path,
    validate_mapping_path,
)
from src.state import SessionState  # noqa: E402

# ---------------------------------------------------------------------------
# Label -> value tables for menu choices
# ---------------------------------------------------------------------------

FILL_LABELS = {
    "均值填充": "mean",
    "中位数填充": "median",
    "众数填充": "mode",
    "前向填充": "ffill",
    "后向填充": "bfill",
    "填充为 0": "zero",
}
NUMBER_LABELS = {
    "普通小数（四舍五入）": "decimal",
    "百分比": "percent",
    "科学计数法": "scientific",
}
STRING_LABELS = {
    "转大写": "upper",
    "转小写": "lower",
    "首字母大写": "title",
    "去除首尾及多余空格": "strip",
    "去除所有空格": "remove_spaces",
    "过滤特殊字符": "filter_special",
}
DATE_LABELS = {
    "2024-01-31 (%Y-%m-%d)": "%Y-%m-%d",
    "2024/01/31 (%Y/%m/%d)": "%Y/%m/%d",
    "2024年01月31日 (%Y年%m月%d日)": "%Y年%m月%d日",
    "20240131 (%Y%m%d)": "%Y%m%d",
    "自定义格式": None,
}
DELIMITER_LABELS = {
    "逗号 ,": ",",
    "分号 ;": ";",
    "顿号 、": "、",
    "竖线 |": "|",
    "空格": " ",
    "换行": "\n",
    "无分隔符": "",
}
QUOTE_LABELS = {
    "不加标记": "none",
    "单引号 '": "single",
    "双引号 \"": "double",
}
OUTLIER_LABELS = {
    "仅标记（新增标记列）": "mark",
    "删除异常记录": "remove",
    "替换为中位数": "median",
    "截断至边界值": "clip",
}
DISTRIBUTION_LABELS = {
    "等宽分箱": "width",
    "等频分箱": "frequency",
}
CORRELATION_LABELS = {
    "Pearson 相关系数": "pearson",
    "Spearman 秩相关系数": "spearman",
}

MAIN_MENU_ITEMS = [
    "数据导入",
    "数据格式操作",
    "数据内容清洗",
    "统计分析",
    "数据拆分与导出",
    "历史记录与结果管理",
]
EXIT_OPTION = len(MAIN_MENU_ITEMS) + 1


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------

def choose_from_labels(title: str, labels: dict) -> str:
    label = select_item(title, list(labels))
    return labels[label]


def choose_delimiter() -> str:
    label = select_item("请选择分隔符:", list(DELIMITER_LABELS) + ["自定义"])
    if label == "自定义":
        return ask_optional("请输入自定义分隔符（可为空）: ")
    return DELIMITER_LABELS[label]


def _choose_column(state: SessionState, title: str, types: Optional[Tuple[str, ...]] = None) -> str:
    state.require_data()
    df = state.df
    columns = [str(c) for c in df.columns if types is None or infer_column_type(df[c]) in types]
    if not columns:
        raise ValueError("当前数据中没有符合要求的字段")
    return select_item(title, columns)


def apply_result(state: SessionState, result: pd.DataFrame, operation: str,
                 description: str, rule: Optional[dict] = None) -> None:
    """Preview a transformation result and let the user apply it (and record history)."""
    print("\n结果预览（前 10 行）:")
    print(result.head(10).to_string(index=False))
    print(f"结果维度: {result.shape[0]} 行 × {result.shape[1]} 列")
    if ask_yes_no("是否将结果应用到当前工作数据并记录历史？(y/n): "):
        state.df = result
        state.record(operation, description, result)
        print("已应用到当前数据，并已记录到历史。")
    elif rule is not None and ask_yes_no("是否将该操作保存为导出格式规则（导出时应用）？(y/n): "):
        state.format_rules.append(rule)
        print(f"已保存导出格式规则: {describe_rule(rule)}")
    else:
        print("已取消，当前数据未改变。")


def run_menu(title: str, entries: List[Tuple[str, Callable[[SessionState], None]]],
             state: SessionState) -> None:
    """Show a sub-menu and dispatch until the user returns to the main menu."""
    while True:
        print(f"\n==== {title} ====")
        print(f"  {state.status_line()}")
        for i, (label, _) in enumerate(entries, 1):
            print(f"  {i}. {label}")
        print("  0. 返回主菜单")
        print("  提示: 输入 m 返回主菜单，输入 #编号 直接切换模块，输入 q 退出程序")
        choice = ask_int("请选择操作编号: ", 0, len(entries))
        if choice == 0:
            return
        handler = entries[choice - 1][1]
        try:
            handler(state)
        except NavigationSignal:
            raise
        except Exception as exc:  # noqa: BLE001 - report any user-facing failure
            print(f"操作失败: {exc}")


# ---------------------------------------------------------------------------
# 1. Data import
# ---------------------------------------------------------------------------

def action_import(state: SessionState) -> None:
    path = validate_excel_path(ask_text("请输入 Excel 文件路径(.xlsx/.xls): "))
    sheets = list_worksheets(path)
    print(f"该文件共包含 {len(sheets)} 个工作表:")
    for i, name in enumerate(sheets, 1):
        print(f"  {i}. {name}")
    mode = select_item("请选择导入方式:", ["单个工作表", "批量导入多个工作表", "导入全部工作表"])
    if mode == "单个工作表":
        chosen = [select_item("请选择工作表:", sheets)]
    elif mode == "批量导入多个工作表":
        chosen = select_multi("请选择需要导入的工作表:", sheets)
    else:
        chosen = list(sheets)
    data = read_worksheets(path, chosen)
    state.set_workbook(path, data)
    for name in chosen:
        df = data[name]
        print(f"  {name}: {df.shape[0]} 行 × {df.shape[1]} 列")
    state.record("数据导入", f"文件 {os.path.basename(path)}，工作表: {', '.join(chosen)}")
    print(f"导入成功，当前工作表: {state.current_sheet}")


def action_metadata(state: SessionState) -> None:
    state.require_data()
    print(f"数据维度: {state.df.shape[0]} 行 × {state.df.shape[1]} 列")
    meta = get_metadata(state.df)
    meta["missing_ratio"] = meta["missing_ratio"].map(lambda x: f"{x:.2%}")
    print(meta.to_string(index=False))


def action_preview(state: SessionState) -> None:
    state.require_data()
    n = ask_int("请输入预览行数(1-1000，直接回车默认 10): ", 1, 1000, default=10)
    print(preview(state.df, n).to_string(index=False))


def action_switch_sheet(state: SessionState) -> None:
    names = list(state.sheets)
    if len(names) < 2:
        print("当前仅导入了一个工作表。")
        return
    name = select_item("请选择要切换的工作表:", names)
    if name == state.current_sheet:
        return
    if not ask_yes_no("切换工作表将放弃当前工作表未记录的修改，是否继续？(y/n): "):
        return
    state.set_current_sheet(name)
    print(f"已切换到工作表: {name}")


# ---------------------------------------------------------------------------
# 2. Data format operations
# ---------------------------------------------------------------------------

def action_row_to_column(state: SessionState) -> None:
    state.require_data()
    columns = [str(c) for c in state.df.columns]
    key = select_item("请选择聚合键字段（同一键下的多行将合并为一行）:", columns)
    value = select_item("请选择需要合并的值字段:", [c for c in columns if c != key])
    delimiter = choose_delimiter()
    prefix = ask_optional("请输入前缀文本（可留空）: ")
    suffix = ask_optional("请输入后缀文本（可留空）: ")
    result = transform_row_to_column(state.df, key, value, delimiter=delimiter,
                                     prefix=prefix, suffix=suffix)
    apply_result(state, result, "行转列",
                 f"聚合键={key}, 值字段={value}, 分隔符={delimiter!r}, 前缀={prefix!r}, 后缀={suffix!r}")


def action_column_to_row(state: SessionState) -> None:
    state.require_data()
    columns = select_multi("请选择需要按行合并的字段（按选择顺序合并）:", [str(c) for c in state.df.columns])
    connector = ask_optional("请输入字段名与值之间的连接符（如 = 或 :，留空则只输出值）: ")
    delimiter = choose_delimiter()
    prefix = ask_optional("请输入前缀文本（可留空）: ")
    suffix = ask_optional("请输入后缀文本（可留空）: ")
    quote = choose_from_labels("请选择文本标记方式:", QUOTE_LABELS)
    result = transform_column_to_row(state.df, columns, delimiter=delimiter, connector=connector,
                                     prefix=prefix, suffix=suffix, quote_mode=quote)
    apply_result(state, result, "列转行",
                 f"字段={columns}, 连接符={connector!r}, 分隔符={delimiter!r}, 标记={quote}")


def action_enum_replace(state: SessionState) -> None:
    state.require_data()
    path = validate_mapping_path(ask_text("请输入映射表文件路径(首列原值，次列新值，支持 .xlsx/.xls/.csv): "))
    mapping = load_mapping_file(path)
    print(f"已加载映射条目: {len(mapping)} 条")
    col = _choose_column(state, "请选择需要替换的字段:")
    result = replace_enum(state.df, col, mapping)
    changed = int((result[col].astype(str) != state.df[col].astype(str)).sum())
    print(f"预计替换 {changed} 个单元格")
    apply_result(state, result, "枚举值替换", f"字段={col}, 映射条目={len(mapping)}",
                 rule={"op": "enum", "column": col, "mapping": mapping})


def action_number_format(state: SessionState) -> None:
    col = _choose_column(state, "请选择需要格式化的数值字段:", ("numerical",))
    decimals = ask_int("请输入小数位数(0-10): ", 0, 10)
    mode = choose_from_labels("请选择数值格式化方式:", NUMBER_LABELS)
    result = format_numeric(state.df, col, decimals, mode)
    apply_result(state, result, "数值格式化", f"字段={col}, 小数位={decimals}, 方式={mode}",
                 rule={"op": "number", "column": col, "decimals": decimals, "mode": mode})


def action_date_format(state: SessionState) -> None:
    col = _choose_column(state, "请选择需要标准化的日期字段:")
    fmt = choose_from_labels("请选择目标日期格式:", DATE_LABELS)
    if fmt is None:
        fmt = ask_text("请输入自定义日期格式（如 %Y-%m-%d）: ")
    result, failed = standardize_dates(state.df, col, fmt)
    print(f"无法识别为日期的单元格数量: {failed}（已保持原值）")
    apply_result(state, result, "日期标准化", f"字段={col}, 格式={fmt}",
                 rule={"op": "date", "column": col, "format": fmt})


def action_string_process(state: SessionState) -> None:
    col = _choose_column(state, "请选择需要处理的文本字段:")
    mode = choose_from_labels("请选择字符串处理方式:", STRING_LABELS)
    result = process_strings(state.df, col, mode)
    apply_result(state, result, "字符串处理", f"字段={col}, 方式={mode}",
                 rule={"op": "string", "column": col, "mode": mode})


# ---------------------------------------------------------------------------
# 3. Data content cleaning
# ---------------------------------------------------------------------------

def action_missing_stats(state: SessionState) -> None:
    state.require_data()
    df = state.df
    field_stats = missing_by_field(df)
    field_stats["missing_ratio"] = field_stats["missing_ratio"].map(lambda x: f"{x:.2%}")
    print("\n-- 按字段统计 --")
    print(field_stats.to_string(index=False))
    records = missing_by_record(df)
    print(f"\n-- 按记录统计 --\n存在缺失值的记录数: {len(records)} / {len(df)}")
    if not records.empty:
        records["missing_ratio"] = records["missing_ratio"].map(lambda x: f"{x:.2%}")
        print(records.head(20).to_string(index=False))


def action_drop_missing(state: SessionState) -> None:
    state.require_data()
    scope = select_item("请选择删除范围:", ["删除包含任意缺失值的记录", "仅针对指定字段删除缺失记录"])
    col = None
    if scope != "删除包含任意缺失值的记录":
        col = _choose_column(state, "请选择字段:")
    before = len(state.df)
    result = drop_missing(state.df, col)
    print(f"将删除 {before - len(result)} 条记录")
    apply_result(state, result, "删除缺失值", f"范围={'全部字段' if col is None else col}")


def action_fill_missing(state: SessionState) -> None:
    state.require_data()
    col = _choose_column(state, "请选择需要填充的字段:")
    method = choose_from_labels("请选择填充方式:", FILL_LABELS)
    result = handle_missing_values_fill(state.df, col, method)
    apply_result(state, result, "缺失值填充", f"字段={col}, 方式={method}")


def action_iqr_detect(state: SessionState) -> None:
    col = _choose_column(state, "请选择需要检测异常值的数值字段:", ("numerical",))
    lower, upper = iqr_bounds(state.df, col)
    outliers = detect_outliers_iqr(state.df, col)
    print(f"IQR 边界: 下界 = {lower:.4f}, 上界 = {upper:.4f}")
    print(f"异常值记录数: {len(outliers)}")
    if not outliers.empty:
        print(outliers.head(20).to_string(index=False))
    state.record("IQR异常值检测", f"字段={col}, 下界={lower:.4f}, 上界={upper:.4f}, 异常数={len(outliers)}")


def action_outlier_handle(state: SessionState) -> None:
    col = _choose_column(state, "请选择需要处理异常值的数值字段:", ("numerical",))
    action = choose_from_labels("请选择异常值处理方式:", OUTLIER_LABELS)
    result = handle_outliers(state.df, col, action)
    apply_result(state, result, "异常值处理", f"字段={col}, 方式={action}")


def action_zscore(state: SessionState) -> None:
    col = _choose_column(state, "请选择需要标准化的数值字段:", ("numerical",))
    result = zscore_normalize(state.df, col)
    apply_result(state, result, "Z-score 标准化", f"字段={col}")


# ---------------------------------------------------------------------------
# 4. Statistical analysis
# ---------------------------------------------------------------------------

def _print_stats(column: str, stats: dict) -> None:
    print(f"\n--- 字段: {column} ---")
    if "counts" in stats:
        table = pd.DataFrame({"count": stats["counts"], "frequency": stats["frequencies"]})
        table["frequency"] = table["frequency"].map(lambda x: f"{x:.2%}")
        print(f"  众数: {stats['mode']}    唯一值数量: {stats['unique_count']}")
        print(table.to_string())
    elif "quartiles" in stats:
        print(f"  均值: {stats['mean']:.4f}  中位数: {stats['median']:.4f}  "
              f"标准差: {stats['std']:.4f}  极差: {stats['range']:.4f}")
        q = stats["quartiles"]
        print(f"  四分位数: 25% = {q['25%']:.4f}, 75% = {q['75%']:.4f}")
    else:
        for key, value in stats.items():
            print(f"  {key}: {value}")


def action_descriptive(state: SessionState) -> None:
    state.require_data()
    columns = select_multi("请选择需要统计的字段:", [str(c) for c in state.df.columns])
    for col in columns:
        try:
            _print_stats(col, get_descriptive_stats(state.df, col))
        except ValueError as exc:
            print(f"\n--- 字段: {col} ---\n  无法统计: {exc}")
    state.record("描述性统计", f"字段={', '.join(columns)}")


def action_frequency(state: SessionState) -> None:
    col = _choose_column(state, "请选择需要生成频数分布的数值字段:", ("numerical",))
    bins = ask_int("请输入分箱数量(2-100，默认 10): ", 2, 100, default=10)
    method = choose_from_labels("请选择分箱方式:", DISTRIBUTION_LABELS)
    table = frequency_distribution(state.df, col, bins, method)
    table["frequency"] = table["frequency"].map(lambda x: f"{x:.2%}")
    table["cumulative_frequency"] = table["cumulative_frequency"].map(lambda x: f"{x:.2%}")
    print(table.to_string(index=False))
    state.record("频数分布", f"字段={col}, 分箱数={bins}, 方式={method}")


def action_correlation(state: SessionState) -> None:
    state.require_data()
    numeric_cols = [str(c) for c in state.df.columns if infer_column_type(state.df[c]) == "numerical"]
    if len(numeric_cols) < 2:
        raise ValueError("数值字段少于两个，无法计算相关系数")
    columns = select_multi("请选择需要计算相关系数的数值字段（至少两个）:", numeric_cols)
    if len(columns) < 2:
        raise ValueError("请至少选择两个字段")
    method = choose_from_labels("请选择相关系数方法:", CORRELATION_LABELS)
    matrix = correlation_matrix(state.df, columns, method)
    print(matrix.round(4).to_string())
    state.record("相关系数", f"字段={', '.join(columns)}, 方法={method}")


# ---------------------------------------------------------------------------
# 5. Splitting and export
# ---------------------------------------------------------------------------

def action_split_export(state: SessionState) -> None:
    col = _choose_column(state, "请选择用于拆分的分类字段:")
    raw_dir = ask_optional("请输入导出目录（直接回车使用 outputs/split）: ")
    output_dir = raw_dir or os.path.join("outputs", "split")
    rules = list(state.format_rules)
    apply_rules = bool(rules) and ask_yes_no(
        f"是否应用已配置的 {len(rules)} 条格式规则？(y/n): ")
    formatter = (lambda part: apply_format_rules(part, rules)) if apply_rules else None
    files = export_split(state.df, col, output_dir, formatter)
    print(f"已导出 {len(files)} 个文件:")
    for path in files:
        print(f"  {path}")
    state.record("数据拆分导出", f"字段={col}, 文件数={len(files)}, 目录={output_dir}")


def action_view_rules(state: SessionState) -> None:
    if not state.format_rules:
        print("当前没有导出格式规则。")
        return
    for i, rule in enumerate(state.format_rules, 1):
        print(f"  {i}. {describe_rule(rule)}")


def action_clear_rules(state: SessionState) -> None:
    if not state.format_rules:
        print("当前没有导出格式规则。")
        return
    if ask_yes_no("确认清空全部导出格式规则？(y/n): "):
        state.format_rules.clear()
        print("已清空导出格式规则。")


# ---------------------------------------------------------------------------
# 6. History
# ---------------------------------------------------------------------------

def action_view_history(state: SessionState) -> None:
    if not state.history:
        print("暂无历史记录。")
        return
    table = pd.DataFrame(state.history)
    columns = [c for c in ["id", "time", "operation", "description", "rows", "columns", "file"]
               if c in table.columns]
    print(table[columns].tail(50).to_string(index=False))


def action_save_current(state: SessionState) -> None:
    state.require_data()
    description = ask_text("请输入本次保存的说明: ")
    entry = state.record("手动保存", description, state.df)
    print(f"已保存历史记录 #{entry['id']}: {entry['file']}")


def action_load_history(state: SessionState) -> None:
    if not state.history:
        print("暂无历史记录。")
        return
    ids = [e["id"] for e in state.history]
    entry_id = ask_int(f"请输入要加载的历史记录编号({min(ids)}-{max(ids)}): ", min(ids), max(ids))
    df = state.load_entry(entry_id)
    state.df = df
    state.record("加载历史结果", f"加载历史记录 #{entry_id} 到当前数据", None)
    print(f"已加载历史记录 #{entry_id}，{df.shape[0]} 行 × {df.shape[1]} 列")
    print(df.head(10).to_string(index=False))


# ---------------------------------------------------------------------------
# Menus
# ---------------------------------------------------------------------------

def menu_import(state: SessionState) -> None:
    run_menu("数据导入", [
        ("导入 Excel 文件（单个 / 批量工作表）", action_import),
        ("查看数据元数据", action_metadata),
        ("数据预览", action_preview),
        ("切换当前工作表", action_switch_sheet),
    ], state)


def menu_format(state: SessionState) -> None:
    run_menu("数据格式操作", [
        ("行转列（按键聚合）", action_row_to_column),
        ("列转行（逐行合并）", action_column_to_row),
        ("枚举值替换（映射表）", action_enum_replace),
        ("数值格式化", action_number_format),
        ("日期标准化", action_date_format),
        ("字符串处理", action_string_process),
    ], state)


def menu_clean(state: SessionState) -> None:
    run_menu("数据内容清洗", [
        ("缺失值统计", action_missing_stats),
        ("删除缺失值", action_drop_missing),
        ("缺失值填充", action_fill_missing),
        ("IQR 异常值检测", action_iqr_detect),
        ("异常值处理（标记/删除/替换/截断）", action_outlier_handle),
        ("Z-score 标准化", action_zscore),
    ], state)


def menu_stats(state: SessionState) -> None:
    run_menu("统计分析", [
        ("描述性统计", action_descriptive),
        ("频数分布（等宽/等频分箱）", action_frequency),
        ("相关系数（Pearson/Spearman）", action_correlation),
    ], state)


def menu_export(state: SessionState) -> None:
    run_menu("数据拆分与导出", [
        ("按字段拆分并导出 Excel", action_split_export),
        ("查看导出格式规则", action_view_rules),
        ("清空导出格式规则", action_clear_rules),
    ], state)


def menu_history(state: SessionState) -> None:
    run_menu("历史记录与结果管理", [
        ("查看操作历史", action_view_history),
        ("保存当前数据到历史", action_save_current),
        ("加载历史结果到当前数据", action_load_history),
    ], state)


MODULES = {
    1: menu_import,
    2: menu_format,
    3: menu_clean,
    4: menu_stats,
    5: menu_export,
    6: menu_history,
}


def print_main_menu(state: SessionState) -> None:
    print("\n==== 数据预处理与分析工具 ====")
    print(f"  {state.status_line()}")
    for i, item in enumerate(MAIN_MENU_ITEMS, 1):
        print(f"  {i}. {item}")
    print(f"  {EXIT_OPTION}. 退出程序")


def main() -> None:
    state = SessionState()
    print("欢迎使用数据预处理与分析工具。输入 m 可随时返回主菜单，输入 #编号 可直接切换模块。")
    pending: Optional[int] = None
    while True:
        try:
            if pending is None:
                print_main_menu(state)
                choice = ask_int(f"请选择功能编号 (1-{EXIT_OPTION}): ", 1, EXIT_OPTION)
            else:
                choice, pending = pending, None
            if choice == EXIT_OPTION:
                break
            MODULES[choice](state)
        except ReturnToMain:
            pending = None
        except JumpTo as jump:
            if 1 <= jump.index <= EXIT_OPTION:
                pending = jump.index
            else:
                print("输入无效：模块编号不存在。")
        except ExitProgram:
            break
        except (KeyboardInterrupt, EOFError):
            print()
            break
        except Exception as exc:  # noqa: BLE001
            print(f"发生未预期的错误: {exc}")
    print("感谢使用，再见！")


if __name__ == "__main__":
    main()
