"""Interactive command-line interface: menus, workflows and state management."""
from typing import Callable, Dict, List, Optional

import pandas as pd

import analysis
import data_processor as dp
import exporter
import history
import importer
from utils import (
    MenuSwitch,
    ask,
    ask_float,
    ask_index,
    ask_int,
    ask_multi_index,
    ask_text,
    ask_yes_no,
    print_error,
    print_info,
    read_menu_choice,
)

MAIN_OPTIONS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("h", "操作历史记录"),
    ("q", "退出程序"),
]
ALLOWED_NUMERIC = [importer.TYPE_NUMERIC]


class AppState:
    """Holds the session state shared by all menus."""

    def __init__(self) -> None:
        self.file_path: Optional[str] = None
        self.sheet_names: List[str] = []
        self.sheets: Dict[str, pd.DataFrame] = {}
        self.working: Optional[pd.DataFrame] = None
        self.working_name: str = ""
        self.preview_rows: int = 10
        self.history = history.HistoryManager()


# ------------------------------------------------------------------ helpers

def _guard(func: Callable[[AppState], None], state: AppState) -> None:
    """Run a workflow, converting ordinary errors into Chinese error messages."""
    try:
        func(state)
    except MenuSwitch:
        raise
    except Exception as exc:  # noqa: BLE001 - report any failure to the user
        print_error(f"操作失败：{exc}")


def run_menu(state: AppState, title: str, options, handlers: Dict[str, Callable]) -> None:
    while True:
        choice = read_menu_choice(title, options)
        if choice == "0":
            return
        handler = handlers.get(choice)
        if handler is not None:
            _guard(handler, state)


def require_data(state: AppState) -> bool:
    if state.working is None:
        print_error("当前没有可用数据，请先在【数据导入】中导入工作表。")
        return False
    return True


def require_file(state: AppState) -> bool:
    if not state.file_path or not state.sheet_names:
        print_error("请先选择 Excel 文件。")
        return False
    return True


def show_table(df: Optional[pd.DataFrame], max_rows: int = 50) -> None:
    if df is None or df.empty:
        print("（无数据）")
        return
    print(df.head(max_rows).to_string())
    if len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")


def choose_column(df: pd.DataFrame, title: str, allowed: Optional[List[str]] = None) -> Optional[str]:
    cols = list(df.columns)
    types = {c: importer.infer_column_type(df[c]) for c in cols}
    if allowed is not None:
        cols = [c for c in cols if types[c] in allowed]
    if not cols:
        print_error("当前数据中没有符合条件的字段。")
        return None
    print(f"-- {title} --")
    labels = [f"{c}（{types[c]}）" for c in cols]
    return cols[ask_index("请选择字段编号：", labels)]


def apply_result(state: AppState, df: pd.DataFrame, operation: str, summary: str,
                 name: Optional[str] = None) -> None:
    state.working = df
    if name is not None:
        state.working_name = name
    print_info(f"操作完成，当前数据共 {len(df)} 行、{len(df.columns)} 列。结果预览：")
    show_table(df, 5)
    try:
        state.history.add_record(operation, summary, df)
    except OSError as exc:
        print_error(f"历史记录保存失败：{exc}")


def _optional_text(prompt: str) -> str:
    return ask(prompt)


def _clean_path(raw: str) -> str:
    return raw.strip().strip('"').strip("'")


# ------------------------------------------------------------------ data import

def do_select_file(state: AppState) -> None:
    path = _clean_path(ask_text("请输入 Excel 文件路径（.xlsx/.xls）："))
    names = importer.list_sheets(path)
    state.file_path = path
    state.sheet_names = names
    state.sheets = {}
    print_info(f"识别到 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")


def do_import_single(state: AppState) -> None:
    if not require_file(state):
        return
    idx = ask_index("请选择要导入的工作表：", state.sheet_names)
    name = state.sheet_names[idx]
    df = importer.load_sheet(state.file_path, name)
    state.sheets[name] = df
    apply_result(state, df, "数据导入", f"工作表：{name}", name=name)


def do_import_batch(state: AppState) -> None:
    if not require_file(state):
        return
    indices = ask_multi_index("请选择要批量导入的工作表", state.sheet_names)
    names = [state.sheet_names[i] for i in indices]
    loaded = importer.load_sheets(state.file_path, names)
    state.sheets.update(loaded)
    first = names[0]
    print_info(f"已批量导入 {len(names)} 个工作表：{', '.join(names)}。默认当前数据为“{first}”。")
    apply_result(state, loaded[first], "批量数据导入", f"工作表：{', '.join(names)}", name=first)


def do_switch_working(state: AppState) -> None:
    if not state.sheets:
        print_error("尚未导入任何工作表。")
        return
    names = list(state.sheets.keys())
    idx = ask_index("请选择要作为当前数据的工作表：", names)
    name = names[idx]
    state.working = state.sheets[name]
    state.working_name = name
    print_info(f"当前数据已切换为“{name}”。")


def do_metadata(state: AppState) -> None:
    if not require_data(state):
        return
    meta = importer.get_metadata(state.working)
    show_table(meta, len(meta))


def do_preview(state: AppState) -> None:
    if not require_data(state):
        return
    n = ask_int(f"请输入预览行数（默认 {state.preview_rows}）：", default=state.preview_rows,
                min_value=1, max_value=100000)
    show_table(importer.preview_data(state.working, n), n)


def do_set_preview(state: AppState) -> None:
    state.preview_rows = ask_int(f"请输入默认预览行数（当前 {state.preview_rows}）：",
                                 default=state.preview_rows, min_value=1, max_value=100000)
    print_info(f"默认预览行数已设置为 {state.preview_rows}。")


def import_menu(state: AppState) -> None:
    options = [
        ("1", "选择 Excel 文件并识别工作表"),
        ("2", "导入单个工作表为当前数据"),
        ("3", "批量导入多个工作表"),
        ("4", "切换当前数据工作表"),
        ("5", "查看数据元数据"),
        ("6", "数据预览"),
        ("7", "设置默认预览行数"),
        ("0", "返回主菜单"),
    ]
    handlers = {
        "1": do_select_file, "2": do_import_single, "3": do_import_batch,
        "4": do_switch_working, "5": do_metadata, "6": do_preview, "7": do_set_preview,
    }
    run_menu(state, "数据导入", options, handlers)


# ------------------------------------------------------------------ format operations

def do_replace_enum(state: AppState) -> None:
    if not require_data(state):
        return
    col = choose_column(state.working, "选择需要替换枚举值的字段")
    if col is None:
        return
    path = _clean_path(ask_text("请输入映射文件路径（.xlsx/.csv/.json，前两列为原值与新值）："))
    mapping = dp.load_mapping_file(path)
    keep = ask_yes_no("未匹配的值是否保留原值？", default=True)
    result = dp.replace_enum_values(state.working, col, mapping, keep)
    apply_result(state, result, "枚举值替换", f"字段：{col}；映射条数：{len(mapping)}")


def do_format_number(state: AppState) -> None:
    if not require_data(state):
        return
    col = choose_column(state.working, "选择需要格式化的数值字段", allowed=ALLOWED_NUMERIC)
    if col is None:
        return
    decimals = ask_int("请输入小数位数（默认 2）：", default=2, min_value=0, max_value=15)
    mode_keys = list(dp.NUMBER_FORMAT_MODES)
    idx = ask_index("请选择数值格式：", list(dp.NUMBER_FORMAT_MODES.values()))
    mode = mode_keys[idx]
    result = dp.format_numbers(state.working, col, decimals, mode)
    apply_result(state, result, "数值格式化", f"字段：{col}；模式：{mode}；小数位：{decimals}")


def do_format_date(state: AppState) -> None:
    if not require_data(state):
        return
    col = choose_column(state.working, "选择需要标准化的日期字段")
    if col is None:
        return
    formats = [
        ("%Y-%m-%d", "ISO 8601 日期（YYYY-MM-DD）"),
        ("%Y/%m/%d", "YYYY/MM/DD"),
        ("%Y年%m月%d日", "YYYY年MM月DD日"),
        ("custom", "自定义格式"),
    ]
    idx = ask_index("请选择日期格式：", [label for _, label in formats])
    fmt = formats[idx][0]
    if fmt == "custom":
        fmt = ask_text("请输入自定义日期格式（如 %d/%m/%Y）：")
    result = dp.standardize_dates(state.working, col, fmt)
    apply_result(state, result, "日期标准化", f"字段：{col}；格式：{fmt}")


def do_process_string(state: AppState) -> None:
    if not require_data(state):
        return
    col = choose_column(state.working, "选择需要处理的字段", allowed=[importer.TYPE_CATEGORICAL])
    if col is None:
        return
    mode_keys = list(dp.STRING_MODES)
    idx = ask_index("请选择字符串处理模式：", list(dp.STRING_MODES.values()))
    mode = mode_keys[idx]
    result = dp.process_strings(state.working, col, mode)
    apply_result(state, result, "字符串处理", f"字段：{col}；模式：{mode}")


def _choose_delimiter(series: pd.Series) -> Optional[str]:
    keys = list(dp.DELIMITERS)
    labels = ["自动识别"] + list(dp.DELIMITERS.values())
    idx = ask_index("请选择分隔符：", labels)
    return None if idx == 0 else keys[idx - 1]


def do_column_to_row(state: AppState) -> None:
    if not require_data(state):
        return
    col = choose_column(state.working, "选择需要按分隔符拆分为行的字段")
    if col is None:
        return
    delimiter = _choose_delimiter(state.working[col])
    prefix = _optional_text("请输入前缀文本（可留空）：")
    suffix = _optional_text("请输入后缀文本（可留空）：")
    quote_keys = list(dp.QUOTE_MODES)
    idx = ask_index("请选择文本标记（引号）模式：", list(dp.QUOTE_MODES.values()))
    quote_mode = quote_keys[idx]
    result = dp.column_to_rows(state.working, col, delimiter, prefix, suffix, quote_mode)
    apply_result(state, result, "列转行", f"字段：{col}；引号模式：{quote_mode}")


def do_row_to_column(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.working
    key = choose_column(df, "选择聚合键字段")
    if key is None:
        return
    value_candidates = [c for c in df.columns if c != key]
    if not value_candidates:
        print_error("没有可作为值的其他字段。")
        return
    print("-- 选择值字段 --")
    value = value_candidates[ask_index("请选择值字段编号：",
                                       [f"{c}（{importer.infer_column_type(df[c])}）"
                                        for c in value_candidates])]
    idx = ask_index("请选择行转列模式：", ["透视展开（同一键的值分列为 字段_1、字段_2...）",
                                          "合并拼接（同一键的值用连接符合并到一个单元格）"])
    mode = "pivot" if idx == 0 else "join"
    connector = ","
    if mode == "join":
        connector = ask("请输入连接符（默认为英文逗号，可留空使用默认）：") or ","
    prefix = _optional_text("请输入前缀文本（可留空）：")
    suffix = _optional_text("请输入后缀文本（可留空）：")
    result = dp.row_to_column(df, key, value, mode, connector, prefix, suffix)
    apply_result(state, result, "行转列", f"键：{key}；值：{value}；模式：{mode}")


def format_menu(state: AppState) -> None:
    options = [
        ("1", "替换枚举值（映射表）"),
        ("2", "数值格式化（小数位/百分比/科学计数法）"),
        ("3", "日期标准化"),
        ("4", "字符串处理"),
        ("5", "列转行（按分隔符逐行展开）"),
        ("6", "行转列（聚合键与值字段）"),
        ("0", "返回主菜单"),
    ]
    handlers = {
        "1": do_replace_enum, "2": do_format_number, "3": do_format_date,
        "4": do_process_string, "5": do_column_to_row, "6": do_row_to_column,
    }
    run_menu(state, "数据格式操作", options, handlers)


# ------------------------------------------------------------------ data cleaning

def do_missing_stats(state: AppState) -> None:
    if not require_data(state):
        return
    stats = dp.missing_statistics(state.working)
    print("-- 按字段统计 --")
    show_table(stats["by_column"], len(stats["by_column"]))
    print(f"-- 按记录统计 --")
    print(f"总记录数：{stats['total_rows']}，含缺失值的记录数：{stats['rows_with_missing']}，"
          f"占比：{stats['rows_missing_ratio']:.2%}")
    dist = stats["row_missing_distribution"]
    for missing_count, rows in dist.items():
        print(f"  缺失 {missing_count} 个字段的记录数：{rows}")


def do_delete_missing(state: AppState) -> None:
    if not require_data(state):
        return
    idx = ask_index("请选择删除方式：", ["删除含缺失值的记录", "删除缺失比例超过阈值的字段"])
    if idx == 0:
        columns = None
        if ask_yes_no("是否仅针对部分字段判断缺失？", default=False):
            cols = list(state.working.columns)
            chosen = ask_multi_index("请选择参与判断的字段", cols)
            columns = [cols[i] for i in chosen]
        result = dp.delete_missing_values(state.working, "rows", columns)
        summary = "删除含缺失值记录" + (f"；字段：{', '.join(columns)}" if columns else "")
    else:
        threshold = ask_float("请输入缺失比例阈值（0~1，默认 0.5）：", default=0.5,
                              min_value=0.0, max_value=1.0)
        result = dp.delete_missing_values(state.working, "columns", threshold=threshold)
        summary = f"删除缺失比例超过 {threshold} 的字段"
    apply_result(state, result, "删除缺失值", summary)


def do_fill_missing(state: AppState) -> None:
    if not require_data(state):
        return
    df = state.working
    missing_cols = [c for c in df.columns if df[c].isna().any()]
    if not missing_cols:
        print_info("当前数据不存在缺失值。")
        return
    idx = ask_index("请选择需要填充缺失值的字段：",
                    [f"{c}（缺失 {int(df[c].isna().sum())} 个）" for c in missing_cols])
    col = missing_cols[idx]
    method_keys = list(dp.FILL_METHODS)
    midx = ask_index("请选择填充方法：", list(dp.FILL_METHODS.values()))
    method = method_keys[midx]
    result = dp.handle_missing_values_fill(df, col, method)
    apply_result(state, result, "缺失值填充", f"字段：{col}；方法：{method}")


def do_iqr_detect(state: AppState) -> None:
    if not require_data(state):
        return
    col = choose_column(state.working, "选择需要进行 IQR 异常检测的数值字段", allowed=ALLOWED_NUMERIC)
    if col is None:
        return
    lower, upper, q1, q3 = analysis.iqr_bounds(state.working[col])
    outliers = analysis.detect_outliers_iqr(state.working, col)
    print_info(f"Q1={q1:.4f}，Q3={q3:.4f}，异常值范围：<{lower:.4f} 或 >{upper:.4f}")
    print_info(f"共检测到 {len(outliers)} 条异常记录。")
    show_table(outliers, 50)


def do_zscore(state: AppState) -> None:
    if not require_data(state):
        return
    col = choose_column(state.working, "选择需要 Z-score 标准化的数值字段", allowed=ALLOWED_NUMERIC)
    if col is None:
        return
    result = dp.zscore_normalize(state.working, col)
    apply_result(state, result, "Z-score标准化", f"字段：{col}；新增列：{col}_zscore")


def do_handle_outliers(state: AppState) -> None:
    if not require_data(state):
        return
    col = choose_column(state.working, "选择需要处理异常值的数值字段", allowed=ALLOWED_NUMERIC)
    if col is None:
        return
    ridx = ask_index("请选择异常检测规则：", ["IQR 四分位距法", "Z-score 法"])
    rule = "iqr" if ridx == 0 else "zscore"
    threshold = 3.0
    if rule == "zscore":
        threshold = ask_float("请输入 Z-score 阈值（默认 3.0）：", default=3.0, min_value=0.1)
    action_keys = ["mark", "clip", "nan", "median"]
    aidx = ask_index("请选择异常值处理方式：",
                     ["标记异常值（新增标记列）", "截断到边界值（Winsorize）",
                      "替换为缺失值", "替换为中位数"])
    action = action_keys[aidx]
    result = dp.handle_outliers(state.working, col, rule, action, threshold)
    apply_result(state, result, "异常值处理", f"字段：{col}；规则：{rule}；方式：{action}")


def clean_menu(state: AppState) -> None:
    options = [
        ("1", "缺失值统计（按字段与记录）"),
        ("2", "删除缺失值"),
        ("3", "填充缺失值"),
        ("4", "IQR 异常值检测"),
        ("5", "Z-score 标准化"),
        ("6", "异常值处理（标记/截断/替换）"),
        ("0", "返回主菜单"),
    ]
    handlers = {
        "1": do_missing_stats, "2": do_delete_missing, "3": do_fill_missing,
        "4": do_iqr_detect, "5": do_zscore, "6": do_handle_outliers,
    }
    run_menu(state, "数据内容清洗", options, handlers)


# ------------------------------------------------------------------ statistics

def do_descriptive(state: AppState) -> None:
    if not require_data(state):
        return
    col = choose_column(state.working, "选择需要统计的字段")
    if col is None:
        return
    stats = analysis.get_descriptive_stats(state.working, col)
    if "quartiles" in stats:
        print(f"-- 字段“{col}”描述性统计（数值型）--")
        print(f"  均值：{stats['mean']:.4f}")
        print(f"  中位数：{stats['median']:.4f}")
        print(f"  标准差（样本）：{stats['std']:.4f}")
        print(f"  极差：{stats['range']:.4f}")
        print(f"  25% 分位数（Q1）：{stats['quartiles']['25%']:.4f}")
        print(f"  75% 分位数（Q3）：{stats['quartiles']['75%']:.4f}")
    else:
        print(f"-- 字段“{col}”描述性统计（分类型）--")
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [f"{stats['frequencies'][k]:.2%}" for k in stats["counts"]],
        })
        show_table(table, 100)
        print(f"  众数：{', '.join(stats['mode']) if stats['mode'] else '无'}")
        print(f"  唯一值个数：{stats['unique_count']}")


def do_distribution(state: AppState) -> None:
    if not require_data(state):
        return
    col = choose_column(state.working, "选择需要分布分析的数值字段", allowed=ALLOWED_NUMERIC)
    if col is None:
        return
    midx = ask_index("请选择分箱方式：", ["等宽分箱", "等频分箱"])
    method = "width" if midx == 0 else "frequency"
    bins = ask_int("请输入分箱数（默认 10）：", default=10, min_value=1, max_value=200)
    table = analysis.frequency_distribution(state.working[col], bins, method)
    print(f"-- 字段“{col}”频率分布 --")
    show_table(table, 200)


def do_correlation(state: AppState) -> None:
    if not require_data(state):
        return
    numeric_cols = [c for c in state.working.columns
                    if importer.infer_column_type(state.working[c]) == importer.TYPE_NUMERIC]
    if len(numeric_cols) < 2:
        print_error("数值型字段不足两个，无法计算相关系数。")
        return
    chosen = ask_multi_index("请选择参与相关分析的数值字段", numeric_cols)
    cols = [numeric_cols[i] for i in chosen]
    midx = ask_index("请选择相关系数方法：", ["Pearson（线性相关）", "Spearman（秩相关）"])
    method = "pearson" if midx == 0 else "spearman"
    matrix = analysis.correlation_matrix(state.working, cols, method)
    print(f"-- {method.capitalize()} 相关系数矩阵 --")
    print(matrix.round(4).to_string())


def stats_menu(state: AppState) -> None:
    options = [
        ("1", "描述性统计"),
        ("2", "频率分布分析（等宽/等频分箱）"),
        ("3", "相关系数分析"),
        ("0", "返回主菜单"),
    ]
    handlers = {"1": do_descriptive, "2": do_distribution, "3": do_correlation}
    run_menu(state, "统计分析", options, handlers)


# ------------------------------------------------------------------ split & export

def _choose_split_column(state: AppState) -> Optional[str]:
    return choose_column(state.working, "选择用于拆分的分类字段", allowed=[importer.TYPE_CATEGORICAL,
                                                                          importer.TYPE_DATE])


def do_preview_split(state: AppState) -> None:
    if not require_data(state):
        return
    col = _choose_split_column(state)
    if col is None:
        return
    groups = exporter.split_by_column(state.working, col)
    table = pd.DataFrame({"取值（工作表名）": list(groups.keys()),
                          "记录数": [len(g) for g in groups.values()]})
    print(f"-- 按字段“{col}”拆分结果（共 {len(groups)} 组）--")
    show_table(table, 200)


def do_split_excel(state: AppState) -> None:
    if not require_data(state):
        return
    col = _choose_split_column(state)
    if col is None:
        return
    groups = exporter.split_by_column(state.working, col)
    idx = ask_index("请选择 Excel 导出方式：", ["单个工作簿（每个取值一个工作表）",
                                              "独立文件（每个取值一个 Excel 文件）"])
    mode = "workbook" if idx == 0 else "files"
    out_dir = ask_text("请输入输出目录（默认 output）：", default="output")
    base = ask_text(f"请输入输出文件基础名（默认 {state.working_name or 'data'}）：",
                    default=state.working_name or "data")
    paths = exporter.export_split_excel(groups, out_dir, base, mode)
    print_info("导出完成，生成文件：")
    for p in paths:
        print(f"  {p}")
    state.history.add_record("拆分导出Excel", f"字段：{col}；方式：{mode}；文件数：{len(paths)}")


def do_batch_csv(state: AppState) -> None:
    if not require_data(state):
        return
    idx = ask_index("请选择 CSV 导出范围：", ["导出整个当前数据", "按字段拆分后批量导出"])
    col = None
    if idx == 0:
        groups = {"": state.working}
    else:
        col = _choose_split_column(state)
        if col is None:
            return
        groups = exporter.split_by_column(state.working, col)
    seps = [",", ";", "\t"]
    sidx = ask_index("请选择字段分隔符：", ["逗号(,)", "分号(;)", "Tab制表符"])
    out_dir = ask_text("请输入输出目录（默认 output）：", default="output")
    base = ask_text(f"请输入文件基础名（默认 {state.working_name or 'data'}）：",
                    default=state.working_name or "data")
    paths = exporter.export_csv(groups, out_dir, base, encoding="utf-8-sig", sep=seps[sidx])
    print_info("CSV 导出完成，生成文件：")
    for p in paths:
        print(f"  {p}")
    state.history.add_record("批量导出CSV", f"文件数：{len(paths)}；分隔符：{repr(seps[sidx])}")


def do_export_excel_current(state: AppState) -> None:
    if not require_data(state):
        return
    path = _clean_path(ask_text("请输入输出 Excel 路径（如 output/result.xlsx）："))
    saved = exporter.export_dataframe_excel(state.working, path)
    print_info(f"已导出：{saved}")


def do_export_csv_current(state: AppState) -> None:
    if not require_data(state):
        return
    path = _clean_path(ask_text("请输入输出 CSV 路径（如 output/result.csv）："))
    saved = exporter.export_dataframe_csv(state.working, path)
    print_info(f"已导出：{saved}")


def export_menu(state: AppState) -> None:
    options = [
        ("1", "预览按字段拆分结果"),
        ("2", "按字段拆分并导出 Excel（工作簿/独立文件）"),
        ("3", "批量导出 CSV（整体或按字段拆分）"),
        ("4", "导出当前数据为 Excel"),
        ("5", "导出当前数据为 CSV"),
        ("0", "返回主菜单"),
    ]
    handlers = {
        "1": do_preview_split, "2": do_split_excel, "3": do_batch_csv,
        "4": do_export_excel_current, "5": do_export_csv_current,
    }
    run_menu(state, "数据拆分与导出", options, handlers)


# ------------------------------------------------------------------ history

def do_history_list(state: AppState) -> None:
    records = state.history.list_records()
    if not records:
        print_info("暂无历史记录。")
        return
    table = pd.DataFrame([{
        "编号": r["id"],
        "时间": r["time"],
        "操作": r["operation"],
        "摘要": r["summary"],
        "含结果数据": "是" if r.get("result_file") else "否",
    } for r in records])
    show_table(table, len(table))


def do_history_view(state: AppState) -> None:
    rid = ask_int("请输入历史记录编号：", min_value=1)
    df = state.history.load_result(rid)
    print(f"-- 历史记录 {rid} 结果预览 --")
    show_table(df, 50)


def do_history_load(state: AppState) -> None:
    rid = ask_int("请输入要加载为当前数据的历史记录编号：", min_value=1)
    df = state.history.load_result(rid)
    apply_result(state, df, "加载历史结果", f"历史记录编号：{rid}", name=f"历史记录{rid}")


def do_history_save(state: AppState) -> None:
    rid = ask_int("请输入要保存的历史记录编号：", min_value=1)
    path = _clean_path(ask_text("请输入保存路径（.xlsx 或 .csv）："))
    saved = state.history.export_result(rid, path)
    print_info(f"历史结果已保存至：{saved}")


def history_menu(state: AppState) -> None:
    options = [
        ("1", "查看历史记录列表"),
        ("2", "查看某条历史结果"),
        ("3", "加载历史结果为当前数据"),
        ("4", "保存历史结果到文件"),
        ("0", "返回主菜单"),
    ]
    handlers = {
        "1": do_history_list, "2": do_history_view,
        "3": do_history_load, "4": do_history_save,
    }
    run_menu(state, "操作历史记录", options, handlers)


# ------------------------------------------------------------------ main loop

FUNCTION_MENUS = {
    "1": import_menu,
    "2": format_menu,
    "3": clean_menu,
    "4": stats_menu,
    "5": export_menu,
}


def run() -> None:
    state = AppState()
    print("=" * 60)
    print("  命令行数据预处理与分析工具")
    print("=" * 60)
    pending: Optional[str] = None
    try:
        while True:
            try:
                if pending is not None:
                    choice, pending = pending, None
                else:
                    choice = read_menu_choice("主菜单", MAIN_OPTIONS)
                if choice == "q":
                    break
                if choice == "h":
                    _guard(lambda s: history_menu(s), state)
                elif choice in FUNCTION_MENUS:
                    _guard(FUNCTION_MENUS[choice], state)
            except MenuSwitch as switch:
                if switch.target == "quit":
                    break
                if switch.target == "main":
                    pending = None
                else:
                    pending = switch.target
    except KeyboardInterrupt:
        print()
    print("感谢使用，再见！")
