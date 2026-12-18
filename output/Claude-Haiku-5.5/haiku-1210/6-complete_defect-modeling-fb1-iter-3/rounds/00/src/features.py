"""交互式功能模块：每个主菜单对应一组命令行操作流程。"""

from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd

from analysis import (compute_iqr_bounds, correlation_coefficient, detect_outliers_iqr,
                      frequency_distribution, get_descriptive_stats)
from data_io import TYPE_LABELS, build_field_metadata, list_sheet_names, load_worksheets
from data_processor import (
    FormattingRule, TransformationConfig, apply_enum_mapping, column_to_row,
    delete_missing_values, format_numeric, handle_missing_values_fill, handle_outliers,
    load_mapping_table, missing_value_statistics, process_strings, row_to_column,
    standardize_dates, zscore_normalize,
)
from history import OperationHistory
from splitter import export_split_files, split_by_field, write_excel_workbook
from validators import (
    BackToMenu, ExitProgram, ask, ask_choice, ask_column, ask_file_path, ask_index_list,
    ask_int, ask_output_dir, ask_output_path, ask_required_text, ask_text, ask_yes_no,
    parse_separator,
)

MAIN_MENU_ITEMS = {
    "1": "数据导入",
    "2": "数据格式操作",
    "3": "数据内容清洗",
    "4": "统计分析",
    "5": "数据拆分与导出",
    "6": "操作历史",
}
PREVIEW_LIMIT = 20


class AppState:
    """应用全局状态：导入的数据、当前工作表、配置与操作历史。"""

    def __init__(self) -> None:
        self.file_path: Optional[str] = None
        self.sheet_names: List[str] = []
        self.datasets: Dict[str, pd.DataFrame] = {}
        self.current_sheet: Optional[str] = None
        self.df: Optional[pd.DataFrame] = None
        self.preview_rows: int = 5
        self.transform_config = TransformationConfig()
        self.formatting_rule = FormattingRule()
        self.history = OperationHistory()
        self.last_result: Optional[pd.DataFrame] = None


# ---------------------------------------------------------------- 通用辅助

def print_section(title: str) -> None:
    print()
    print("-" * 60)
    print(f"【{title}】")
    print("-" * 60)


def print_table(df: Optional[pd.DataFrame], max_rows: int = PREVIEW_LIMIT) -> None:
    if df is None or df.empty:
        print("（无数据）")
        return
    print(df.head(max_rows).to_string(index=False))


def require_data(state: AppState) -> None:
    if state.df is None:
        raise ValueError("请先在“数据导入”中导入数据。")


def numeric_columns(df: pd.DataFrame) -> List[Any]:
    return [c for c in df.columns
            if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]


def require_numeric_columns(df: pd.DataFrame) -> List[Any]:
    cols = numeric_columns(df)
    if not cols:
        raise ValueError("当前工作表中没有可用的数值型字段。")
    return cols


def print_metadata(df: pd.DataFrame) -> None:
    rows = []
    for meta in build_field_metadata(df):
        rows.append({
            "字段名": str(meta["name"]),
            "数据类型": meta["type_label"],
            "缺失数量": meta["missing_count"],
            "缺失比例": f"{meta['missing_rate']:.2%}",
        })
    print(pd.DataFrame(rows).to_string(index=False))


def print_worksheet_summary(state: AppState) -> None:
    df = state.df
    print(f"当前工作表：{state.current_sheet}；行数：{len(df)}；列数：{df.shape[1]}")
    print_metadata(df)
    print(f"数据预览（前 {state.preview_rows} 行）：")
    print_table(df, state.preview_rows)


def offer_export(sheets: Dict[str, pd.DataFrame], default_name: str) -> Optional[str]:
    """询问是否导出结果为 Excel 文件。"""
    if not ask_yes_no("是否将结果导出为 Excel 文件？", default=False):
        return None
    path = ask_output_path("请输入导出文件路径（直接回车使用默认名称）：", default_name)
    write_excel_workbook(sheets, path)
    print(f"已导出：{path}")
    return path


def run_submenu(state: AppState, title: str,
                options: List[Tuple[str, Callable[[AppState], None]]]) -> Optional[str]:
    """通用子菜单循环。返回 None 表示回到主菜单；返回功能编号表示直接切换功能。"""
    while True:
        print_section(title)
        for idx, (label, _) in enumerate(options, 1):
            print(f"  {idx}. {label}")
        print("  0. 返回主菜单")
        print("  提示：输入 @编号 可直接切换到其他功能（例如 @3 切换到数据内容清洗）")
        raw = ask("请选择操作编号：")
        if raw == "0":
            return None
        if raw.startswith("@"):
            target = raw[1:].strip()
            if target in MAIN_MENU_ITEMS:
                return target
            print("输入无效：请输入有效的功能编号，例如 @1。")
            continue
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            func = options[int(raw) - 1][1]
            try:
                func(state)
            except (BackToMenu, ExitProgram, EOFError):
                raise
            except Exception as exc:
                print(f"操作失败：{exc}")
            continue
        print("输入无效：请输入列表中的操作编号。")


# ---------------------------------------------------------------- 1. 数据导入

def run_data_import(state: AppState) -> Optional[str]:
    return run_submenu(state, "数据导入", [
        ("导入 Excel 文件（可选择或批量导入工作表）", import_workbook),
        ("预览当前数据", preview_data),
        ("查看字段元数据（字段名、类型、缺失比例）", show_metadata),
        ("切换当前工作表", switch_worksheet),
        ("恢复当前工作表原始数据", restore_original),
    ])


def import_workbook(state: AppState) -> None:
    path = ask_file_path("请输入 Excel 文件路径（.xlsx/.xls，可直接拖入文件）：")
    sheet_names = list_sheet_names(path)
    if not sheet_names:
        raise ValueError("该文件不包含任何工作表。")
    print(f"文件共包含 {len(sheet_names)} 个工作表：")
    selected = ask_index_list("请选择要导入的工作表编号（多个用逗号分隔，输入 all 批量导入）：", sheet_names)
    datasets = load_worksheets(path, selected)
    state.file_path = path
    state.sheet_names = sheet_names
    state.datasets = datasets
    state.current_sheet = selected[0]
    state.df = datasets[selected[0]].copy()
    state.last_result = None
    state.history.add("数据导入", f"文件：{path}；已导入工作表：{'、'.join(selected)}")
    print(f"导入成功：共导入 {len(selected)} 个工作表，当前工作表为“{selected[0]}”。")
    print_worksheet_summary(state)


def preview_data(state: AppState) -> None:
    require_data(state)
    state.preview_rows = ask_int(
        f"请输入预览行数（正整数，直接回车保持 {state.preview_rows}）：",
        minimum=1, default=state.preview_rows)
    print(f"数据预览（前 {state.preview_rows} 行）：")
    print_table(state.df, state.preview_rows)


def show_metadata(state: AppState) -> None:
    require_data(state)
    print(f"当前工作表：{state.current_sheet}；行数：{len(state.df)}；列数：{state.df.shape[1]}")
    print_metadata(state.df)


def switch_worksheet(state: AppState) -> None:
    require_data(state)
    if len(state.datasets) <= 1:
        print("当前仅导入了一个工作表，无需切换。")
        return
    names = list(state.datasets.keys())
    options = {str(i): name for i, name in enumerate(names, 1)}
    key = ask_choice("请选择要切换到的工作表：", options)
    target = options[key]
    if target != state.current_sheet and ask_yes_no("切换将丢弃当前工作表的未保存修改，是否继续？"):
        state.current_sheet = target
        state.df = state.datasets[target].copy()
        state.last_result = None
        print(f"已切换到工作表“{target}”。")
        print_worksheet_summary(state)


def restore_original(state: AppState) -> None:
    require_data(state)
    state.df = state.datasets[state.current_sheet].copy()
    state.last_result = None
    print("已恢复为当前工作表的原始数据。")


# ---------------------------------------------------------------- 2. 数据格式操作

def run_format_module(state: AppState) -> Optional[str]:
    return run_submenu(state, "数据格式操作", [
        ("行列转换（行转列 / 列转行）", run_transform),
        ("枚举值替换（使用映射表）", run_enum_mapping),
        ("数值格式化（小数位数 / 百分比 / 科学计数法）", run_number_format),
        ("日期标准化", run_date_standardize),
        ("字符串处理（大小写 / 空格 / 特殊字符）", run_string_process),
        ("查看或清空已配置的格式化规则", manage_formatting_rule),
    ])


def _register_rule_column(rule: FormattingRule, column: Any) -> None:
    if rule.columns is None:
        rule.columns = [column]
    elif column not in rule.columns:
        rule.columns.append(column)


def run_transform(state: AppState) -> None:
    require_data(state)
    df = state.df
    mode = ask_choice("请选择转换模式：", {
        "1": "行转列（按关键字段聚合，同一关键字段的值合并为一行文本）",
        "2": "列转行（逐行模式，每行输出一条文本记录）",
    })
    delimiter = parse_separator(ask_text("请输入值之间的分隔符（默认 ,，可用 \\s 表示空格）：", default=","))
    connector = parse_separator(ask_text("请输入连接符（默认 :，用于键与值、字段名与值之间）：", default=":"))
    prefix = parse_separator(ask_text("请输入前缀文本（直接回车跳过）："))
    suffix = parse_separator(ask_text("请输入后缀文本（直接回车跳过）："))

    if mode == "1":
        config = TransformationConfig("row_to_column", delimiter, connector, prefix, suffix, "none")
        key = ask_column(list(df.columns), "请选择聚合关键字段（编号或字段名）：")
        value = ask_column(list(df.columns), "请选择需要合并的值字段：")
        result = row_to_column(df, key, value, config)
        summary = f"行转列：关键字段={key}，值字段={value}，分隔符={delimiter!r}，连接符={connector!r}"
    else:
        marking = ask_choice("请选择文本标记方式（逐行模式）：", {
            "1": "不加标记", "2": "单引号 'value'", "3": "双引号 \"value\"",
        })
        marking_key = {"1": "none", "2": "single", "3": "double"}[marking]
        config = TransformationConfig("column_to_row", delimiter, connector, prefix, suffix, marking_key)
        columns = ask_index_list("请选择参与转换的字段（多个用逗号分隔，或输入 all）：", list(df.columns))
        result = column_to_row(df, columns, config)
        summary = f"列转行：字段={'、'.join(str(c) for c in columns)}，分隔符={delimiter!r}，连接符={connector!r}，标记={marking_key}"

    state.transform_config = config
    state.last_result = result
    print("转换结果预览：")
    print_table(result)
    state.history.add("行列转换", f"{summary}；共 {len(result)} 条结果")
    offer_export({"转换结果": result}, "transform_result.xlsx")


def run_enum_mapping(state: AppState) -> None:
    require_data(state)
    path = ask_file_path("请输入映射表路径（.xlsx/.xls/.csv，第一列为原值，第二列为新值）：")
    mapping = load_mapping_table(path)
    print(f"已读取映射关系 {len(mapping)} 条。")
    col = ask_column(list(state.df.columns), "请选择需要替换枚举值的字段：")
    before = state.df[col].astype(str)
    state.df = apply_enum_mapping(state.df, col, mapping)
    changed = int((before != state.df[col].astype(str)).sum())
    state.history.add("枚举值替换", f"字段={col}；映射文件={path}；替换 {changed} 个值")
    print(f"替换完成：共替换 {changed} 个值。")
    print_table(state.df[[col]], state.preview_rows)


def run_number_format(state: AppState) -> None:
    require_data(state)
    cols = require_numeric_columns(state.df)
    col = ask_column(cols, "请选择需要格式化的数值字段：")
    decimals = ask_int("请输入保留小数位数（0-10，默认 2）：", 0, 10, default=2)
    fmt_key = {"1": "decimal", "2": "percent", "3": "scientific"}[ask_choice("请选择数值格式：", {
        "1": "普通小数（四舍五入）",
        "2": "百分比（如 12.35%）",
        "3": "科学计数法（如 1.24e+03）",
    })]
    state.df = format_numeric(state.df, col, decimals, fmt_key)
    rule = state.formatting_rule
    rule.decimal_places = decimals
    rule.number_format = fmt_key
    _register_rule_column(rule, col)
    state.history.add("数值格式化", f"字段={col}；小数位={decimals}；格式={fmt_key}")
    print("数值格式化完成（已登记为格式化规则，导出时可复用）。")
    print_table(state.df[[col]], state.preview_rows)


def run_date_standardize(state: AppState) -> None:
    require_data(state)
    col = ask_column(list(state.df.columns), "请选择日期字段：")
    choice = ask_choice("请选择目标日期格式：", {
        "1": "%Y-%m-%d（如 2024-01-31）",
        "2": "%Y/%m/%d（如 2024/01/31）",
        "3": "%Y年%m月%d日（如 2024年01月31日）",
        "4": "%Y%m%d（如 20240131）",
        "5": "自定义格式",
    })
    formats = {"1": "%Y-%m-%d", "2": "%Y/%m/%d", "3": "%Y年%m月%d日", "4": "%Y%m%d"}
    if choice == "5":
        date_format = ask_required_text("请输入 strftime 格式（如 %d/%m/%Y）：")
    else:
        date_format = formats[choice]
    before_missing = int(state.df[col].isna().sum())
    state.df = standardize_dates(state.df, col, date_format)
    failed = int(state.df[col].isna().sum()) - before_missing
    if failed > 0:
        print(f"提示：有 {failed} 个值无法识别为日期，已置为空值。")
    state.formatting_rule.date_format = date_format
    _register_rule_column(state.formatting_rule, col)
    state.history.add("日期标准化", f"字段={col}；格式={date_format}；无法识别 {failed} 个")
    print("日期标准化完成。")
    print_table(state.df[[col]], state.preview_rows)


def run_string_process(state: AppState) -> None:
    require_data(state)
    col = ask_column(list(state.df.columns), "请选择需要处理的字段：")
    options = {
        "1": "转为大写", "2": "转为小写", "3": "首字母大写",
        "4": "去除首尾空格", "5": "去除所有空格",
        "6": "过滤特殊字符（保留字母、数字、下划线和中文）",
    }
    keys = {"1": "upper", "2": "lower", "3": "title", "4": "trim", "5": "remove_spaces", "6": "filter_special"}
    mode = keys[ask_choice("请选择字符串处理方式：", options)]
    state.df = process_strings(state.df, col, mode)
    state.formatting_rule.string_mode = mode
    _register_rule_column(state.formatting_rule, col)
    state.history.add("字符串处理", f"字段={col}；模式={mode}")
    print("字符串处理完成。")
    print_table(state.df[[col]], state.preview_rows)


def manage_formatting_rule(state: AppState) -> None:
    print(state.formatting_rule.describe())
    if not state.formatting_rule.is_empty() and ask_yes_no("是否清空已配置的格式化规则？"):
        state.formatting_rule = FormattingRule()
        print("格式化规则已清空。")


# ---------------------------------------------------------------- 3. 数据内容清洗

def run_cleaning_module(state: AppState) -> Optional[str]:
    return run_submenu(state, "数据内容清洗", [
        ("缺失值统计（按字段与记录）", run_missing_stats),
        ("删除缺失值", run_delete_missing),
        ("填充缺失值", run_fill_missing),
        ("异常值检测（IQR 算法）", run_outlier_detect),
        ("异常值处理（标记 / 截断 / 置空 / 中位数替换）", run_outlier_treat),
        ("Z-score 标准化", run_zscore),
    ])


def run_missing_stats(state: AppState) -> None:
    require_data(state)
    stats = missing_value_statistics(state.df)
    total = stats["total_records"]
    print(f"记录总数：{total}；含缺失值的记录数：{stats['records_with_missing']}"
          f"（{stats['records_missing_rate']:.2%}）")
    rows = [{"字段名": str(f["field"]), "缺失数量": f["missing_count"],
             "缺失比例": f"{f['missing_rate']:.2%}"} for f in stats["fields"]]
    print(pd.DataFrame(rows).to_string(index=False))
    counts = stats["record_missing_counts"]
    top = counts[counts > 0].sort_values(ascending=False).head(10)
    if not top.empty:
        print("含缺失值最多的前 10 条记录：")
        for idx, cnt in top.items():
            print(f"  第 {int(idx) + 1} 行：{int(cnt)} 个缺失值")
    state.history.add("缺失值统计", f"记录总数={total}；含缺失记录={stats['records_with_missing']}")


def run_delete_missing(state: AppState) -> None:
    require_data(state)
    df = state.df
    if not df.isna().any().any():
        print("当前数据不存在缺失值。")
        return
    choice = ask_choice("请选择删除范围：", {
        "1": "删除任一字段含缺失值的记录（整行删除）",
        "2": "仅针对指定字段删除缺失记录",
    })
    columns = None
    if choice == "2":
        columns = ask_index_list("请选择字段（多个用逗号分隔，或输入 all）：", list(df.columns))
    check_cols = columns if columns else list(df.columns)
    affected = int(df[check_cols].isna().any(axis=1).sum())
    if not ask_yes_no(f"将删除 {affected} 条记录，是否继续？"):
        print("已取消删除。")
        return
    before = len(df)
    state.df = delete_missing_values(df, columns)
    removed = before - len(state.df)
    state.history.add("删除缺失值", f"删除 {removed} 条记录；剩余 {len(state.df)} 条")
    print(f"删除完成：共删除 {removed} 条记录，剩余 {len(state.df)} 条。")


def run_fill_missing(state: AppState) -> None:
    require_data(state)
    df = state.df
    col = ask_column(list(df.columns), "请选择需要填充的字段：")
    missing = int(df[col].isna().sum())
    if missing == 0:
        print("该字段不存在缺失值。")
        return
    print(f"该字段缺失值数量：{missing}")
    choice = ask_choice("请选择填充方式：", {
        "1": "均值（数值型）",
        "2": "中位数（数值型）",
        "3": "众数（任意类型）",
        "4": "前向填充",
        "5": "后向填充",
        "6": "填充为 0（数值型）",
        "7": "自定义常量",
    })
    method_map = {"1": "mean", "2": "median", "3": "mode", "4": "ffill", "5": "bfill", "6": "zero"}
    if choice == "7":
        value = ask_required_text("请输入填充常量：")
        method = f"constant:{value}"
    else:
        method = method_map[choice]
    state.df = handle_missing_values_fill(df, col, method)
    state.history.add("填充缺失值", f"字段={col}；方法={method}；填充 {missing} 个")
    print("填充完成。")
    print_table(state.df[[col]], state.preview_rows)


def run_outlier_detect(state: AppState) -> None:
    require_data(state)
    df = state.df
    col = ask_column(require_numeric_columns(df), "请选择数值字段：")
    lower, upper, q1, q3 = compute_iqr_bounds(df[col])
    outliers = detect_outliers_iqr(df, col)
    print(f"Q1={q1:.4f}，Q3={q3:.4f}，IQR={q3 - q1:.4f}")
    print(f"异常值下界={lower:.4f}，上界={upper:.4f}")
    ratio = len(outliers) / len(df) if len(df) else 0.0
    print(f"检测到异常值 {len(outliers)} 条（占比 {ratio:.2%}）")
    if not outliers.empty:
        print_table(outliers, PREVIEW_LIMIT)
    state.last_result = outliers
    state.history.add("异常值检测", f"字段={col}；异常值 {len(outliers)} 条；范围[{lower:.4f}, {upper:.4f}]")
    offer_export({"异常值": outliers}, "outliers.xlsx")


def run_outlier_treat(state: AppState) -> None:
    require_data(state)
    col = ask_column(require_numeric_columns(state.df), "请选择数值字段：")
    choice = ask_choice("请选择异常值处理方式：", {
        "1": "标记（新增“<字段>_异常标记”列）",
        "2": "截断（替换为 IQR 上下界）",
        "3": "置为缺失值",
        "4": "替换为中位数",
    })
    mode = {"1": "mark", "2": "clip", "3": "nan", "4": "median"}[choice]
    state.df = handle_outliers(state.df, col, mode)
    state.history.add("异常值处理", f"字段={col}；方式={mode}")
    print("异常值处理完成。")
    cols = [col, f"{col}_异常标记"] if mode == "mark" else [col]
    print_table(state.df[cols], state.preview_rows)


def run_zscore(state: AppState) -> None:
    require_data(state)
    col = ask_column(require_numeric_columns(state.df), "请选择数值字段：")
    state.df = zscore_normalize(state.df, col)
    new_col = f"{col}_zscore"
    state.history.add("Z-score 标准化", f"字段={col}；新增列={new_col}")
    print(f"标准化完成，已新增列“{new_col}”。")
    print_table(state.df[[col, new_col]], state.preview_rows)


# ---------------------------------------------------------------- 4. 统计分析

def run_stats_module(state: AppState) -> Optional[str]:
    return run_submenu(state, "统计分析", [
        ("描述性统计（数值 / 分类字段）", run_descriptive),
        ("数值字段频数分布（等宽 / 等频分箱）", run_frequency),
        ("字段间相关系数（Pearson / Spearman）", run_correlation),
    ])


def run_descriptive(state: AppState) -> None:
    require_data(state)
    df = state.df
    col = ask_column(list(df.columns), "请选择需要统计的字段：")
    stats = get_descriptive_stats(df, col)
    if "mean" in stats:
        print(f"均值：{stats['mean']:.4f}")
        print(f"中位数：{stats['median']:.4f}")
        print(f"标准差：{stats['std']:.4f}")
        print(f"极差：{stats['range']:.4f}")
        print(f"25% 分位数（Q1）：{stats['quartiles']['25%']:.4f}")
        print(f"75% 分位数（Q3）：{stats['quartiles']['75%']:.4f}")
        summary = (f"字段={col}；均值={stats['mean']:.4f}；中位数={stats['median']:.4f}；"
                   f"标准差={stats['std']:.4f}；极差={stats['range']:.4f}")
    else:
        print(f"唯一值数量：{stats['unique_count']}")
        print(f"众数：{stats['mode']}")
        rows = [{"取值": k, "频数": v, "频率": f"{stats['frequencies'][k]:.2%}"}
                for k, v in stats["counts"].items()]
        print(pd.DataFrame(rows).head(50).to_string(index=False))
        summary = f"字段={col}；唯一值={stats['unique_count']}；众数={stats['mode']}"
    state.history.add("描述性统计", summary)


def run_frequency(state: AppState) -> None:
    require_data(state)
    df = state.df
    col = ask_column(require_numeric_columns(df), "请选择数值字段：")
    method = {"1": "width", "2": "frequency"}[ask_choice("请选择分箱方式：", {
        "1": "等宽分箱", "2": "等频分箱",
    })]
    bins = ask_int("请输入分箱数量（2-100，默认 10）：", 2, 100, default=10)
    table = frequency_distribution(df, col, method, bins)
    total = int(table["count"].sum()) if not table.empty else 0
    display = table.copy()
    display["占比"] = [f"{(c / total):.2%}" if total else "0.00%" for c in table["count"]]
    print(display.to_string(index=False))
    state.last_result = table
    state.history.add("频数分布", f"字段={col}；方式={method}；分箱数={bins}")
    offer_export({"频数分布": table}, "frequency_distribution.xlsx")


def _describe_strength(r: float) -> str:
    a = abs(r)
    if a >= 0.8:
        strength = "极强"
    elif a >= 0.6:
        strength = "强"
    elif a >= 0.4:
        strength = "中等"
    elif a >= 0.2:
        strength = "弱"
    else:
        strength = "极弱或无明显相关"
    direction = "正相关" if r > 0 else ("负相关" if r < 0 else "无方向")
    return f"{strength}{direction}" if strength != "极弱或无明显相关" else strength


def run_correlation(state: AppState) -> None:
    require_data(state)
    cols = require_numeric_columns(state.df)
    col_a = ask_column(cols, "请选择第一个数值字段：")
    col_b = ask_column(cols, "请选择第二个数值字段：")
    if col_a == col_b:
        raise ValueError("两个字段不能相同。")
    method = {"1": "pearson", "2": "spearman"}[ask_choice("请选择相关系数方法：", {
        "1": "Pearson（线性相关）", "2": "Spearman（秩相关）",
    })]
    r = correlation_coefficient(state.df, col_a, col_b, method)
    print(f"{method.capitalize()} 相关系数：{r:.4f}（{_describe_strength(r)}）")
    state.history.add("相关系数", f"{col_a} 与 {col_b}；方法={method}；系数={r:.4f}")


# ---------------------------------------------------------------- 5. 数据拆分与导出

def run_split_module(state: AppState) -> Optional[str]:
    return run_submenu(state, "数据拆分与导出", [
        ("按分类字段拆分并导出独立 Excel 文件", run_split_export),
        ("预览拆分结果（各取值行数）", run_split_preview),
    ])


def run_split_preview(state: AppState) -> None:
    require_data(state)
    col = ask_column(list(state.df.columns), "请选择用于拆分的字段：")
    groups = split_by_field(state.df, col)
    rows = [{"取值（工作表名）": label, "行数": len(sub)} for label, sub in groups.items()]
    print(f"共拆分为 {len(groups)} 个分组：")
    print(pd.DataFrame(rows).to_string(index=False))


def run_split_export(state: AppState) -> None:
    require_data(state)
    df = state.df
    col = ask_column(list(df.columns), "请选择用于拆分的分类字段：")
    groups = split_by_field(df, col)
    print(f"将拆分为 {len(groups)} 个独立 Excel 文件。")
    if len(groups) > 200 and not ask_yes_no("拆分数量较多，是否继续？"):
        print("已取消导出。")
        return
    out_dir = ask_output_dir("请输入导出目录（不存在时将自动创建）：")
    rule = None
    if not state.formatting_rule.is_empty():
        print(f"已配置的格式化规则：{state.formatting_rule.describe()}")
        if ask_yes_no("是否应用已配置的格式化规则导出？", default=True):
            rule = state.formatting_rule
    results = export_split_files(df, col, out_dir, rule)
    rows = [{"取值": r["label"], "工作表名": r["sheet_name"], "行数": r["row_count"],
             "文件路径": r["path"]} for r in results]
    print(pd.DataFrame(rows).to_string(index=False))
    state.history.add("数据拆分导出", f"字段={col}；输出 {len(results)} 个文件；目录={out_dir}")
    print(f"导出完成，共生成 {len(results)} 个文件。")


# ---------------------------------------------------------------- 6. 操作历史

def run_history_module(state: AppState) -> Optional[str]:
    return run_submenu(state, "操作历史", [
        ("查看历史记录（摘要）", view_history),
        ("查看某条记录的完整结果", view_history_detail),
        ("保存历史记录到 JSON 文件", save_history),
        ("从 JSON 文件加载历史记录", load_history),
        ("将某条历史结果保存为文本文件", save_history_entry),
        ("清空历史记录", clear_history),
    ])


def _require_history(state: AppState) -> None:
    if len(state.history) == 0:
        raise ValueError("暂无操作历史记录。")


def view_history(state: AppState) -> None:
    print(state.history.format_summary())


def view_history_detail(state: AppState) -> None:
    _require_history(state)
    idx = ask_int(f"请输入记录编号（1-{len(state.history)}）：", 1, len(state.history))
    print(state.history.format_detail(idx))


def save_history(state: AppState) -> None:
    path = ask_output_path("请输入保存路径（JSON 文件，直接回车使用 history.json）：", "history.json")
    count = state.history.save(path)
    print(f"已保存 {count} 条历史记录到：{path}")


def load_history(state: AppState) -> None:
    path = ask_file_path("请输入历史记录 JSON 文件路径：")
    count = state.history.load(path)
    print(f"已加载 {count} 条历史记录。")


def save_history_entry(state: AppState) -> None:
    _require_history(state)
    idx = ask_int(f"请输入记录编号（1-{len(state.history)}）：", 1, len(state.history))
    path = ask_output_path("请输入保存路径（文本文件，直接回车使用 history_entry.txt）：", "history_entry.txt")
    state.history.save_entry_text(idx, path)
    print(f"已保存到：{path}")


def clear_history(state: AppState) -> None:
    if ask_yes_no("确认清空全部操作历史记录？"):
        state.history.clear()
        print("操作历史已清空。")
