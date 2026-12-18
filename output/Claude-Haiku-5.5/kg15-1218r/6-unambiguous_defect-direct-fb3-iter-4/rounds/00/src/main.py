"""命令行数据预处理与分析工具：程序入口与交互菜单。

运行方式：python src/main.py
"""

import functools
import json
import os
from typing import Any, Callable, Dict, List

import pandas as pd

import analysis
import data_io
import data_processor as dp
import exporter
from state import HistoryManager
from utils import (
    MenuJump,
    ask,
    clean_path,
    print_menu,
    print_title,
    prompt_column,
    prompt_columns,
    prompt_float,
    prompt_int,
    prompt_option,
    prompt_text,
    prompt_yes_no,
)

DEFAULT_PREVIEW_ROWS = 10
DEFAULT_HISTORY_DIR = "history"
DEFAULT_OUTPUT_DIR = "output"
CSV_ENCODINGS = [("utf-8-sig", "UTF-8 带BOM（Excel友好）"), ("utf-8", "UTF-8"), ("gbk", "GBK")]


class Session:
    """保存当前会话状态：已导入的工作表、当前工作数据与历史记录。"""

    def __init__(self) -> None:
        self.file_path = None
        self.sheets: Dict[str, pd.DataFrame] = {}
        self.current_sheet = None
        self.df = None
        self.preview_rows = DEFAULT_PREVIEW_ROWS
        self.history = HistoryManager()

    def require_data(self) -> pd.DataFrame:
        if self.df is None:
            raise ValueError("尚未导入数据，请先在“数据导入”中加载Excel文件。")
        return self.df

    def apply_result(self, new_df: pd.DataFrame, operation: str, summary: str) -> None:
        self.df = new_df
        if self.current_sheet is not None:
            self.sheets[self.current_sheet] = new_df
        self.history.add(operation, summary, new_df)


def error_message(exc: Exception) -> str:
    if isinstance(exc, KeyError) and exc.args:
        return str(exc.args[0])
    return str(exc)


def safe(func: Callable) -> Callable:
    """统一捕获操作异常并输出中文提示，不影响菜单跳转。"""
    @functools.wraps(func)
    def wrapper(session: Session, *args, **kwargs):
        try:
            return func(session, *args, **kwargs)
        except (MenuJump, EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # noqa: BLE001
            print(f"\n[操作失败] {error_message(exc)}")
            return None
    return wrapper


def format_value(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:,.4f}"
    return str(value)


def print_obj(obj: Any, indent: int = 2) -> None:
    pad = " " * indent
    if isinstance(obj, dict):
        for key, value in obj.items():
            if isinstance(value, (dict, list)):
                print(f"{pad}{key}:")
                print_obj(value, indent + 2)
            else:
                print(f"{pad}{key}: {format_value(value)}")
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, (dict, list)):
                print_obj(item, indent + 2)
            else:
                print(f"{pad}- {format_value(item)}")
    else:
        print(f"{pad}{format_value(obj)}")


def show_result(session: Session, df: pd.DataFrame) -> None:
    rows = min(session.preview_rows, len(df))
    print(f"\n处理后数据共 {len(df)} 行、{df.shape[1]} 列，预览前 {rows} 行：")
    print(df.head(session.preview_rows).to_string())


def run_submenu(session: Session, title: str, items: List[tuple]) -> None:
    """通用子菜单循环。items 为 (编号, 标签, 处理函数) 列表。"""
    handlers = {key: handler for key, _, handler in items}
    options = [(key, label) for key, label, _ in items] + [("0", "返回主菜单")]
    while True:
        print_menu(title, options)
        choice = ask("请选择功能编号：")
        if choice == "0":
            return
        handler = handlers.get(choice)
        if handler is None:
            print("输入无效：请输入菜单中的功能编号。")
            continue
        handler(session)


# ---------------------------------------------------------------------------
# 1. 数据导入
# ---------------------------------------------------------------------------

@safe
def act_load_excel(session: Session) -> None:
    path = clean_path(prompt_text("请输入Excel文件路径（.xlsx/.xls）：", allow_empty=False))
    names = data_io.list_sheet_names(path)
    print(f"共发现 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")

    while True:
        raw = ask("请选择工作表（编号或名称，逗号分隔；输入 all 批量导入全部，回车默认第1个）：")
        try:
            selected = data_io.parse_sheet_selection(raw or "1", names)
            break
        except ValueError as exc:
            print(f"输入无效：{exc}")

    sheets = data_io.read_sheets(path, selected)
    session.file_path = path
    session.sheets = sheets
    session.current_sheet = selected[0]
    session.df = sheets[selected[0]]
    session.history.add("数据导入", f"文件={os.path.basename(path)}; 工作表={', '.join(selected)}", None)

    df = session.df
    print(f"导入成功，已导入 {len(selected)} 个工作表，当前工作表：{session.current_sheet}")
    print(f"当前数据共 {len(df)} 行、{df.shape[1]} 列")
    if df.empty:
        print("[提示] 当前工作表没有数据。")


@safe
def act_metadata(session: Session) -> None:
    df = session.require_data()
    print_title("数据元数据")
    print(data_io.get_metadata(df).to_string(index=False))


@safe
def act_preview(session: Session) -> None:
    df = session.require_data()
    session.preview_rows = prompt_int(
        f"请输入预览行数（默认 {session.preview_rows}，1~1000）：",
        default=session.preview_rows, min_value=1, max_value=1000,
    )
    print(data_io.preview(df, session.preview_rows).to_string())


@safe
def act_switch_sheet(session: Session) -> None:
    if not session.sheets:
        raise ValueError("尚未导入数据")
    names = list(session.sheets)
    name = prompt_option("请选择要切换的工作表：", [(n, n) for n in names])
    session.current_sheet = name
    session.df = session.sheets[name]
    print(f"已切换到工作表：{name}")


def menu_import(session: Session) -> None:
    run_submenu(session, "数据导入", [
        ("1", "加载Excel文件（选择或批量导入工作表）", act_load_excel),
        ("2", "查看数据元数据（字段名/类型/缺失比例）", act_metadata),
        ("3", "数据预览", act_preview),
        ("4", "切换当前工作表", act_switch_sheet),
    ])


# ---------------------------------------------------------------------------
# 2. 数据格式操作
# ---------------------------------------------------------------------------

@safe
def act_rows_to_columns(session: Session) -> None:
    df = session.require_data()
    key = prompt_column("请选择聚合键字段（编号或名称）：", df.columns)
    value_cols = prompt_columns(
        "请选择值字段（逗号分隔，输入 all 选择全部非键字段）：",
        [c for c in df.columns if c != key], allow_all=True,
    )
    connector = prompt_text("请输入中间连接符（默认 _）：", default="_")
    prefix = prompt_text("请输入列名前缀（可留空）：", default="")
    suffix = prompt_text("请输入列名后缀（可留空）：", default="")
    result = dp.rows_to_columns(df, key, value_cols, connector, prefix, suffix)
    session.apply_result(result, "行转列", f"键字段={key}; 值字段={', '.join(map(str, value_cols))}")
    show_result(session, result)


@safe
def act_columns_to_rows(session: Session) -> None:
    df = session.require_data()
    col = prompt_column("请选择需要拆分的文本字段：", df.columns)
    auto = dp.detect_delimiter(df[col])
    if auto is None:
        print("自动识别结果：未识别到常见分隔符（逗号/分号/空格/Tab）")
    else:
        print(f"自动识别结果：{dp.DELIMITERS[auto]}")
    delim_options = [("auto", "自动识别")] + [(k, v) for k, v in dp.DELIMITERS.items()]
    choice = prompt_option("请选择分隔符：", delim_options, default="auto")
    delimiter = None if choice == "auto" else choice
    quote_options = [(k, v[2]) for k, v in dp.QUOTE_MODES.items()]
    quote = prompt_option("请选择文本标记方式：", quote_options, default="none")
    prefix = prompt_text("请输入前缀文本（可留空）：", default="")
    suffix = prompt_text("请输入后缀文本（可留空）：", default="")
    result = dp.columns_to_rows(df, col, delimiter, quote, prefix, suffix)
    session.apply_result(result, "列转行", f"字段={col}; 分隔符={choice}; 标记={quote}")
    show_result(session, result)


@safe
def act_enum_mapping(session: Session) -> None:
    df = session.require_data()
    path = clean_path(prompt_text("请输入映射表路径（首行为表头，前两列为原值与新值）：", allow_empty=False))
    mapping = dp.load_mapping_file(path)
    print(f"已加载映射规则 {len(mapping)} 条")
    col = prompt_column("请选择需要替换枚举值的字段：", df.columns)
    result = dp.map_enum_values(df, col, mapping)
    session.apply_result(result, "枚举值替换", f"字段={col}; 映射文件={os.path.basename(path)}")
    show_result(session, result)


@safe
def act_number_format(session: Session) -> None:
    df = session.require_data()
    cols = prompt_columns("请选择数值字段（逗号分隔，输入 all 选择全部）：",
                          data_io.numeric_columns(df), allow_all=True)
    mode = prompt_option("请选择数值格式：", list(dp.NUMBER_FORMAT_MODES.items()), default="decimal")
    decimals = prompt_int("请输入小数位数（默认2，0~10）：", default=2, min_value=0, max_value=10)
    result = dp.format_numeric(df, cols, mode, decimals)
    session.apply_result(result, "数值格式化", f"字段={', '.join(map(str, cols))}; 模式={mode}; 小数位={decimals}")
    show_result(session, result)


@safe
def act_date_format(session: Session) -> None:
    df = session.require_data()
    col = prompt_column("请选择日期字段：", df.columns)
    choice = prompt_option("请选择日期格式：", [
        ("iso", "ISO 8601 标准（YYYY-MM-DD）"),
        ("custom", "自定义格式（如 %Y/%m/%d）"),
    ], default="iso")
    if choice == "iso":
        pattern = "ISO"
    else:
        while True:
            pattern = prompt_text("请输入自定义日期格式（需包含 % 占位符）：", allow_empty=False)
            if "%" in pattern:
                break
            print("输入无效：自定义格式需包含 % 占位符，例如 %Y-%m-%d。")
    result = dp.standardize_dates(df, col, pattern)
    session.apply_result(result, "日期标准化", f"字段={col}; 格式={pattern}")
    show_result(session, result)


@safe
def act_string_process(session: Session) -> None:
    df = session.require_data()
    col = prompt_column("请选择字符串字段：", df.columns)
    mode = prompt_option("请选择字符串处理模式：", list(dp.STRING_MODES.items()))
    result = dp.process_strings(df, col, mode)
    session.apply_result(result, "字符串处理", f"字段={col}; 模式={mode}")
    show_result(session, result)


def menu_format(session: Session) -> None:
    run_submenu(session, "数据格式操作", [
        ("1", "行转列（聚合键与值字段）", act_rows_to_columns),
        ("2", "列转行（自动识别分隔符，可加标记与前后缀）", act_columns_to_rows),
        ("3", "枚举值替换（使用映射表）", act_enum_mapping),
        ("4", "数值格式化（小数位/百分比/科学计数法）", act_number_format),
        ("5", "日期标准化（ISO 8601 / 自定义格式）", act_date_format),
        ("6", "字符串处理（大小写/空格/特殊字符）", act_string_process),
    ])


# ---------------------------------------------------------------------------
# 3. 数据内容清洗
# ---------------------------------------------------------------------------

@safe
def act_missing_stats(session: Session) -> None:
    df = session.require_data()
    field_stats, record_info = dp.missing_statistics(df)
    shown = field_stats.copy()
    shown["缺失比例"] = shown["缺失比例"].map(lambda x: f"{x:.2%}")
    print_title("按字段统计缺失值")
    print(shown.to_string(index=False))
    print_title("按记录统计缺失值")
    print_obj(record_info)
    session.history.add("缺失值统计", f"记录总数={record_info['总记录数']}", field_stats)


@safe
def act_delete_missing(session: Session) -> None:
    df = session.require_data()
    only_field = prompt_yes_no("是否仅针对某个字段删除缺失记录？（否则删除任意字段存在缺失的记录）", default=False)
    col = prompt_column("请选择字段：", df.columns) if only_field else None
    result = dp.delete_missing(df, col)
    print(f"已删除 {len(df) - len(result)} 条记录")
    session.apply_result(result, "删除缺失值", f"字段={col if col is not None else '全部'}")
    show_result(session, result)


@safe
def act_fill_missing(session: Session) -> None:
    df = session.require_data()
    col = prompt_column("请选择需要填充缺失值的字段：", df.columns)
    method = prompt_option("请选择填充方法：", list(dp.FILL_METHODS.items()))
    result = dp.handle_missing_values_fill(df, col, method)
    session.apply_result(result, "缺失值填充", f"字段={col}; 方法={method}")
    show_result(session, result)


@safe
def act_iqr_detect(session: Session) -> None:
    df = session.require_data()
    col = prompt_column("请选择数值字段：", data_io.numeric_columns(df))
    series = analysis.to_numeric_series(df, col)
    q1, q3, lower, upper = analysis.iqr_bounds(series)
    outliers = analysis.detect_outliers_iqr(df, col)
    print_title(f"IQR 异常检测：{col}")
    print(f"  Q1={q1:.4f}  Q3={q3:.4f}  下界={lower:.4f}  上界={upper:.4f}")
    valid = int(series.notna().sum())
    ratio = len(outliers) / valid if valid else 0.0
    print(f"  异常值数量：{len(outliers)}（占有效值 {ratio:.2%}）")
    if not outliers.empty:
        print(outliers.head(session.preview_rows).to_string())
    session.history.add("IQR异常检测", f"字段={col}; 异常数={len(outliers)}", outliers)


@safe
def act_zscore_normalize(session: Session) -> None:
    df = session.require_data()
    col = prompt_column("请选择数值字段：", data_io.numeric_columns(df))
    result = dp.zscore_normalize(df, col)
    new_col = f"{col}_zscore"
    print(f"已新增标准化列：{new_col}")
    session.apply_result(result, "Z-score标准化", f"字段={col}")
    show_result(session, result)


@safe
def act_handle_outliers(session: Session) -> None:
    df = session.require_data()
    col = prompt_column("请选择数值字段：", data_io.numeric_columns(df))
    detect = prompt_option("请选择异常检测方法：", [("iqr", "IQR（四分位距）"), ("zscore", "Z-score")], default="iqr")
    threshold = 3.0
    if detect == "zscore":
        threshold = prompt_float("请输入Z-score阈值（默认3.0）：", default=3.0, min_value=0.0001)
    action = prompt_option("请选择异常值处理方式：", list(dp.OUTLIER_ACTIONS.items()), default="mark")
    result = dp.handle_outliers(df, col, detect, action, threshold)
    session.apply_result(result, "异常值处理", f"字段={col}; 检测={detect}; 处理={action}")
    show_result(session, result)


def menu_clean(session: Session) -> None:
    run_submenu(session, "数据内容清洗", [
        ("1", "缺失值统计（按字段与记录）", act_missing_stats),
        ("2", "删除缺失值", act_delete_missing),
        ("3", "缺失值填充", act_fill_missing),
        ("4", "IQR 异常值检测", act_iqr_detect),
        ("5", "Z-score 标准化", act_zscore_normalize),
        ("6", "异常值处理（标记/截断/替换/删除）", act_handle_outliers),
    ])


# ---------------------------------------------------------------------------
# 4. 统计分析
# ---------------------------------------------------------------------------

@safe
def act_descriptive(session: Session) -> None:
    df = session.require_data()
    col = prompt_column("请选择需要统计的字段：", df.columns)
    stats = analysis.get_descriptive_stats(df, col)
    print_title(f"描述性统计：{col}")
    print_obj(stats)
    session.history.add("描述性统计", f"字段={col}", stats)


@safe
def act_frequency(session: Session) -> None:
    df = session.require_data()
    col = prompt_column("请选择数值字段：", data_io.numeric_columns(df))
    bins = prompt_int("请输入分箱数量（默认10）：", default=10, min_value=1, max_value=1000)
    method = prompt_option("请选择分箱方式：", [("width", "等宽分箱"), ("frequency", "等频分箱")], default="width")
    table = analysis.frequency_distribution(df, col, bins, method)
    print_title(f"频数分布：{col}")
    print(table.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    session.history.add("频数分布", f"字段={col}; 分箱数={bins}; 方式={method}", table)


@safe
def act_correlation(session: Session) -> None:
    df = session.require_data()
    cols = prompt_columns("请选择数值字段（至少两个，输入 all 选择全部）：",
                          data_io.numeric_columns(df), allow_all=True)
    method = prompt_option("请选择相关系数方法：", [("pearson", "Pearson"), ("spearman", "Spearman")], default="pearson")
    matrix = analysis.correlation_matrix(df, cols, method)
    print_title(f"相关系数矩阵（{method}）")
    print(matrix.round(4).to_string())
    session.history.add("相关系数", f"方法={method}; 字段={', '.join(map(str, cols))}", matrix)


def menu_stats(session: Session) -> None:
    run_submenu(session, "统计分析", [
        ("1", "描述性统计", act_descriptive),
        ("2", "频数分布（等宽/等频分箱）", act_frequency),
        ("3", "相关系数（Pearson/Spearman）", act_correlation),
    ])


# ---------------------------------------------------------------------------
# 5. 数据拆分与导出
# ---------------------------------------------------------------------------

def _ask_format_transform() -> Any:
    """询问导出前是否应用数值格式化，返回转换函数或 None。"""
    if not prompt_yes_no("导出前是否应用数值格式化（统一小数位数）？", default=False):
        return None
    decimals = prompt_int("请输入小数位数（默认2，0~10）：", default=2, min_value=0, max_value=10)

    def transform(frame: pd.DataFrame) -> pd.DataFrame:
        cols = data_io.numeric_columns(frame)
        return dp.format_numeric(frame, cols, "decimal", decimals) if cols else frame

    return transform


def _choose_split(session: Session) -> tuple:
    df = session.require_data()
    col = prompt_column("请选择用于拆分的分类字段：", df.columns)
    groups = exporter.split_by_column(df, col)
    print(f"按字段“{col}”共拆分为 {len(groups)} 组：")
    for label, frame in groups.items():
        print(f"  {label}: {len(frame)} 行")
    return col, groups


@safe
def act_split_excel(session: Session) -> None:
    col, groups = _choose_split(session)
    base = prompt_text("请输入输出文件名前缀（默认 拆分结果）：", default="拆分结果")
    out_dir = prompt_text(f"请输入输出目录（默认 {DEFAULT_OUTPUT_DIR}）：", default=DEFAULT_OUTPUT_DIR)
    transform = _ask_format_transform()
    paths = exporter.export_split_excel(groups, out_dir, base, transform)
    print("已导出以下 Excel 文件：")
    for path in paths:
        print(f"  {path}")
    session.history.add("拆分导出Excel", f"字段={col}; 文件数={len(paths)}", None)


@safe
def act_split_csv(session: Session) -> None:
    col, groups = _choose_split(session)
    base = prompt_text("请输入输出文件名前缀（默认 拆分结果）：", default="拆分结果")
    out_dir = prompt_text(f"请输入输出目录（默认 {DEFAULT_OUTPUT_DIR}）：", default=DEFAULT_OUTPUT_DIR)
    sep = prompt_option("请选择CSV分隔符：", [(",", "逗号(,)"), (";", "分号(;)"), ("\t", "Tab制表符")], default=",")
    encoding = prompt_option("请选择CSV编码：", CSV_ENCODINGS, default="utf-8-sig")
    transform = _ask_format_transform()
    paths = exporter.export_split_csv(groups, out_dir, base, sep=sep, encoding=encoding, transform=transform)
    print("已导出以下 CSV 文件：")
    for path in paths:
        print(f"  {path}")
    session.history.add("拆分导出CSV", f"字段={col}; 文件数={len(paths)}", None)


@safe
def act_export_current_excel(session: Session) -> None:
    df = session.require_data()
    default_path = os.path.join(DEFAULT_OUTPUT_DIR, "当前数据.xlsx")
    path = clean_path(prompt_text(f"请输入保存路径（默认 {default_path}）：", default=default_path))
    exporter.export_excel(df, path, sheet_name=session.current_sheet or "Sheet1")
    print(f"已导出：{path}")


@safe
def act_export_current_csv(session: Session) -> None:
    df = session.require_data()
    default_path = os.path.join(DEFAULT_OUTPUT_DIR, "当前数据.csv")
    path = clean_path(prompt_text(f"请输入保存路径（默认 {default_path}）：", default=default_path))
    sep = prompt_option("请选择CSV分隔符：", [(",", "逗号(,)"), (";", "分号(;)"), ("\t", "Tab制表符")], default=",")
    encoding = prompt_option("请选择CSV编码：", CSV_ENCODINGS, default="utf-8-sig")
    exporter.export_csv(df, path, sep=sep, encoding=encoding)
    print(f"已导出：{path}")


def menu_export(session: Session) -> None:
    run_submenu(session, "数据拆分与导出", [
        ("1", "按字段拆分并导出为独立 Excel 文件", act_split_excel),
        ("2", "按字段拆分并批量导出 CSV", act_split_csv),
        ("3", "导出当前数据为 Excel", act_export_current_excel),
        ("4", "导出当前数据为 CSV", act_export_current_csv),
    ])


# ---------------------------------------------------------------------------
# 6. 操作历史
# ---------------------------------------------------------------------------

@safe
def act_history_list(session: Session) -> None:
    records = session.history.records()
    if not records:
        print("暂无历史记录。")
        return
    rows = []
    for rec in records:
        if isinstance(rec.result, pd.DataFrame):
            kind = f"表格({len(rec.result)}行)"
        elif isinstance(rec.result, dict):
            kind = "统计结果"
        elif rec.result is None:
            kind = "无"
        else:
            kind = "文本"
        rows.append({"编号": rec.index, "时间": rec.timestamp, "操作": rec.operation,
                     "摘要": rec.summary, "结果": kind})
    print(pd.DataFrame(rows).to_string(index=False))


@safe
def act_history_show(session: Session) -> None:
    total = len(session.history)
    if total == 0:
        raise ValueError("暂无历史记录")
    idx = prompt_int(f"请输入历史记录编号（1~{total}）：", min_value=1, max_value=total)
    rec = session.history.get(idx)
    print_title(f"记录 {rec.index}：{rec.operation}（{rec.timestamp}）")
    print(f"摘要：{rec.summary}")
    result = rec.result
    if isinstance(result, pd.DataFrame):
        print(result.head(session.preview_rows).to_string())
        if len(result) > session.preview_rows:
            print(f"... 共 {len(result)} 行，仅显示前 {session.preview_rows} 行")
    elif isinstance(result, dict):
        print_obj(result)
    elif result is None:
        print("该记录没有结果数据。")
    else:
        print(result)


@safe
def act_history_save(session: Session) -> None:
    directory = clean_path(prompt_text(f"请输入保存目录（默认 {DEFAULT_HISTORY_DIR}）：", default=DEFAULT_HISTORY_DIR))
    index_path = session.history.save(directory)
    print(f"历史记录已保存至：{index_path}")


@safe
def act_history_load(session: Session) -> None:
    directory = clean_path(prompt_text(f"请输入历史记录目录（默认 {DEFAULT_HISTORY_DIR}）：", default=DEFAULT_HISTORY_DIR))
    count = session.history.load(directory)
    print(f"已加载 {count} 条历史记录，当前共 {len(session.history)} 条。")


def menu_history(session: Session) -> None:
    run_submenu(session, "操作历史", [
        ("1", "查看历史记录列表", act_history_list),
        ("2", "查看某条记录的结果", act_history_show),
        ("3", "保存历史记录（含结果）", act_history_save),
        ("4", "加载历史记录", act_history_load),
    ])


# ---------------------------------------------------------------------------
# 主程序
# ---------------------------------------------------------------------------

MAIN_MENU = [
    ("1", "数据导入", menu_import),
    ("2", "数据格式操作", menu_format),
    ("3", "数据内容清洗", menu_clean),
    ("4", "统计分析", menu_stats),
    ("5", "数据拆分与导出", menu_export),
    ("6", "操作历史", menu_history),
]


def main() -> None:
    session = Session()
    menus = {key: (label, func) for key, label, func in MAIN_MENU}
    pending = None
    print("欢迎使用命令行数据预处理与分析工具")
    while True:
        try:
            if pending is None:
                print_menu("主菜单", [(k, l) for k, l, _ in MAIN_MENU] + [("0", "退出程序")])
                choice = ask("请选择功能编号：")
                if choice == "0":
                    break
                if choice not in menus:
                    print("输入无效：请输入主菜单中的功能编号。")
                    continue
                pending = choice
            func = menus[pending][1]
            pending = None
            func(session)
        except MenuJump as jump:
            if jump.target == "quit":
                break
            if jump.target == "main":
                pending = None
            else:
                pending = jump.target
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            break
    print("再见！")


if __name__ == "__main__":
    main()
