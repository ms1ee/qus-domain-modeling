"""Interactive command-line menu system and operation handlers."""

import os
from typing import Dict, List, Optional, Tuple

import pandas as pd

from src import analysis as an
from src import data_processor as dp
from src import excel_io
from src import exporter as ex
from src import history as hs
from src.cli_utils import (
    QuitProgram,
    ReturnToMain,
    ask_choice,
    ask_existing_file,
    ask_float,
    ask_index_list,
    ask_int,
    ask_text,
    ask_yes_no,
    print_title,
)

OUTPUT_DIR = os.path.join(os.getcwd(), "output")
HISTORY_FILE = os.path.join(OUTPUT_DIR, "history.json")

MAIN_MENU: List[Tuple[str, str]] = [
    ("import", "数据导入"),
    ("format", "数据格式操作"),
    ("clean", "数据内容清洗"),
    ("stats", "统计分析"),
    ("export", "数据拆分与导出"),
    ("history", "历史记录与结果管理"),
]
MODULE_TITLES: Dict[str, str] = dict(MAIN_MENU)
CSV_ENCODINGS = [("utf-8-sig", "UTF-8（带 BOM，推荐 Excel 打开）"), ("utf-8", "UTF-8"), ("gbk", "GBK")]
CSV_DELIMITERS = [(",", "逗号 ,"), (";", "分号 ;"), ("\t", "制表符 Tab"), ("|", "竖线 |")]


class Session:
    """Holds the state shared by all operations."""

    def __init__(self) -> None:
        self.file_path: str = ""
        self.sheet_names: List[str] = []
        self.datasets: Dict[str, pd.DataFrame] = {}
        self.current: Optional[str] = None
        self.preview_rows: int = 10
        self.history = hs.OperationHistory()

    @property
    def df(self) -> Optional[pd.DataFrame]:
        return self.datasets[self.current] if self.current is not None else None

    def set_current_df(self, df: pd.DataFrame) -> None:
        self.datasets[self.current] = df


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def require_data(session: Session) -> bool:
    if session.current is None or session.df is None:
        print("提示：尚未导入数据，请先执行【数据导入】。")
        return False
    return True


def show_frame(df: pd.DataFrame, rows: int = 5) -> None:
    print(df.head(rows).to_string())


def print_metadata(df: pd.DataFrame) -> None:
    print(f"数据规模：{len(df)} 行 × {df.shape[1]} 列")
    rows = excel_io.get_metadata(df)
    table = pd.DataFrame([{
        "字段名": r["name"],
        "数据类型": excel_io.TYPE_LABELS[r["dataType"]],
        "缺失率": f"{r['missingRate'] * 100:.2f}%",
    } for r in rows])
    print(table.to_string(index=False))


def ask_columns(df: pd.DataFrame, prompt: str, exclude=(), numeric_only: bool = False,
                min_count: int = 1, max_count: Optional[int] = None,
                allow_empty: bool = False) -> List:
    candidates = [c for c in df.columns
                  if c not in exclude and (not numeric_only or an.is_numeric_series(df[c]))]
    if not candidates:
        raise ValueError("没有可供选择的字段。")
    print("可选字段：")
    for i, c in enumerate(candidates, 1):
        print(f"  {i}. {c}")
    indices = ask_index_list(prompt, len(candidates), min_count, max_count, allow_empty)
    return [candidates[i] for i in indices]


def ask_column(df: pd.DataFrame, prompt: str, numeric_only: bool = False, exclude=()):
    return ask_columns(df, prompt, exclude=exclude, numeric_only=numeric_only,
                       min_count=1, max_count=1)[0]


def commit(session: Session, df: pd.DataFrame, operation: str) -> None:
    session.set_current_df(df)
    print(f"操作完成，当前数据集：{df.shape[0]} 行 × {df.shape[1]} 列。")
    show_frame(df)
    result_path = ""
    if ask_yes_no("是否将本次结果保存到 output 目录? (y/n): "):
        result_path = hs.save_result(df, OUTPUT_DIR, operation)
        print(f"结果已保存：{result_path}")
    session.history.record(operation, result_path)


def build_formatting_rule(df: pd.DataFrame) -> dp.FormattingRule:
    numeric_cols = an.numeric_columns(df)
    decimal_places = ask_int("请输入数值字段保留小数位数 (0-10，默认 2): ", 0, 10, default=2)
    number_format = ask_choice("请选择数值格式：", NUMBER_FORMAT_CHOICES)
    string_mode = ask_choice("请选择字符串处理方式：",
                             dp.STRING_MODE_OPTIONS + [("none", "不处理")])
    string_cols = [c for c in df.columns if c not in numeric_cols]
    date_cols = [c for c in df.columns if excel_io.infer_data_type(df[c]) == "date"]
    return dp.FormattingRule(
        decimal_places=decimal_places,
        number_format=number_format,
        date_format="ISO",
        string_processing_mode=string_mode,
        numeric_columns=numeric_cols,
        date_columns=date_cols,
        string_columns=string_cols if string_mode != "none" else [],
    )


NUMBER_FORMAT_CHOICES = dp.NUMBER_FORMAT_OPTIONS


# ---------------------------------------------------------------------------
# Data import operations
# ---------------------------------------------------------------------------

def op_import_file(session: Session) -> None:
    path = ask_existing_file("请输入 Excel 文件路径（.xlsx/.xls，输入 m 返回主菜单）: ",
                             (".xlsx", ".xls"))
    names = excel_io.list_sheets(path)
    print(f"文件包含 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    mode = ask_choice("请选择导入方式：", [
        ("select", "选择部分工作表导入（可单选或多选）"),
        ("all", "批量导入全部工作表"),
    ])
    if mode == "select":
        indices = ask_index_list("请输入要导入的工作表编号（多个用逗号分隔）: ", len(names))
        selected = [names[i] for i in indices]
    else:
        selected = list(names)
    datasets = excel_io.read_sheets(path, selected)
    session.file_path = path
    session.sheet_names = names
    session.datasets = datasets
    session.current = selected[0]
    session.history.record("数据导入", "")
    print(f"导入完成：共 {len(datasets)} 个工作表，当前工作表：{session.current}")
    print_metadata(session.df)


def op_switch_sheet(session: Session) -> None:
    if not require_data(session):
        return
    names = list(session.datasets.keys())
    print("已导入的工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    index = ask_int("请输入要切换的工作表编号: ", 1, len(names))
    session.current = names[index - 1]
    print(f"当前工作表已切换为：{session.current}")
    print_metadata(session.df)


def op_metadata(session: Session) -> None:
    if not require_data(session):
        return
    print_metadata(session.df)


def op_preview(session: Session) -> None:
    if not require_data(session):
        return
    rows = ask_int(f"请输入预览行数 (1-1000，默认 {session.preview_rows}): ", 1, 1000,
                   default=session.preview_rows)
    session.preview_rows = rows
    print(excel_io.preview(session.df, rows).to_string())


# ---------------------------------------------------------------------------
# Data format operations
# ---------------------------------------------------------------------------

def op_transform(session: Session) -> None:
    if not require_data(session):
        return
    df = session.df
    mode = ask_choice("请选择转换模式：", [
        ("row_to_column", "行转列（按关键字段聚合，值字段合并为一行）"),
        ("column_to_row", "列转行（按分隔符拆分为多行）"),
    ])
    if mode == "row_to_column":
        key = ask_column(df, "请选择聚合关键字段编号: ")
        values = ask_columns(df, "请选择需要聚合的值字段编号（多个用逗号分隔）: ", exclude=[key])
        connector = ask_text("请输入中间连接符（直接回车表示无）: ", allow_empty=True)
        delimiter = ","
    else:
        keep_key = ask_yes_no("是否保留关键字段（用于标识来源行）? (y/n): ")
        key = ask_column(df, "请选择关键字段编号: ") if keep_key else ""
        exclude = [key] if key else []
        values = ask_columns(df, "请选择需要拆分的值字段编号（多个用逗号分隔）: ", exclude=exclude)
        sample = pd.concat([df[c] for c in values])
        detected = dp.detect_delimiter(sample)
        print(f"自动识别的分隔符：{dict(dp.DELIMITER_OPTIONS).get(detected, detected)}")
        delimiter = ask_choice("请选择拆分分隔符：", [
            (dp.AUTO_DELIMITER, "自动识别（逗号/分号/空格/Tab）"),
        ] + dp.DELIMITER_OPTIONS)
        connector = ""
    prefix = ask_text("请输入前缀文本（直接回车表示无）: ", allow_empty=True)
    suffix = ask_text("请输入后缀文本（直接回车表示无）: ", allow_empty=True)
    mark = ask_choice("请选择文本标记方式：", dp.TEXT_MARK_OPTIONS)
    config = dp.TransformationConfig(
        mode=mode,
        aggregation_key=key or "",
        value_columns=values,
        delimiter=delimiter,
        connector=connector,
        prefix=prefix,
        suffix=suffix,
        text_mark_mode=mark,
    )
    result = dp.apply_transformation(df, config)
    commit(session, result, "行列转换")


def op_mapping(session: Session) -> None:
    if not require_data(session):
        return
    path = ask_existing_file("请输入映射表文件路径（.csv/.xlsx，首行为表头，前两列为原值与替换值）: ",
                             (".csv", ".xlsx", ".xls"))
    mapping = dp.load_mapping_file(path)
    print(f"已加载 {len(mapping)} 条映射规则。")
    cols = ask_columns(session.df, "请选择需要替换的字段编号（多个用逗号分隔）: ")
    result = dp.apply_mapping(session.df, cols, mapping)
    commit(session, result, "枚举值替换")


def op_numeric_format(session: Session) -> None:
    if not require_data(session):
        return
    df = session.df
    cols = ask_columns(df, "请选择需要格式化的数值字段编号（多个用逗号分隔）: ", numeric_only=True)
    places = ask_int("请输入保留小数位数 (0-10，默认 2): ", 0, 10, default=2)
    fmt = ask_choice("请选择数值格式：", NUMBER_FORMAT_CHOICES)
    result = dp.format_numeric(df, cols, places, fmt)
    commit(session, result, "数值格式化")


def op_date(session: Session) -> None:
    if not require_data(session):
        return
    df = session.df
    col = ask_column(df, "请选择日期字段编号: ")
    choice = ask_choice("请选择日期输出格式：", [
        ("ISO", "ISO 8601 标准（YYYY-MM-DD）"),
        ("custom", "自定义格式"),
    ])
    if choice == "custom":
        fmt = ask_text("请输入自定义日期格式（如 %Y/%m/%d、%d-%b-%Y）: ")
    else:
        fmt = "ISO"
    result = dp.standardize_dates(df, col, fmt)
    commit(session, result, "日期标准化")


def op_string(session: Session) -> None:
    if not require_data(session):
        return
    df = session.df
    cols = ask_columns(df, "请选择需要处理的字段编号（多个用逗号分隔）: ")
    mode = ask_choice("请选择字符串处理方式：", dp.STRING_MODE_OPTIONS)
    result = dp.process_strings(df, cols, mode)
    commit(session, result, "字符串处理")


# ---------------------------------------------------------------------------
# Data content cleaning
# ---------------------------------------------------------------------------

def op_missing_stats(session: Session) -> None:
    if not require_data(session):
        return
    field_stats, record_stats = dp.missing_statistics(session.df)
    print("按字段统计：")
    table = field_stats.copy()
    table["缺失率"] = table["缺失率"].map(lambda v: f"{v * 100:.2f}%")
    print(table.to_string(index=False))
    print("按记录统计：")
    print(f"  总记录数：{record_stats['总记录数']}")
    print(f"  含缺失值记录数：{record_stats['含缺失值记录数']}")
    print(f"  含缺失值记录比例：{record_stats['含缺失值记录比例'] * 100:.2f}%")


def op_missing_handle(session: Session) -> None:
    if not require_data(session):
        return
    df = session.df
    choice = ask_choice("请选择缺失值处理方式：", [
        ("delete", "删除含缺失值的记录"),
        ("fill", "填充缺失值"),
    ])
    if choice == "delete":
        cols = ask_columns(df, "请选择用于判断缺失的字段编号（直接回车表示所有字段）: ",
                           allow_empty=True)
        result = dp.delete_missing_rows(df, cols or None)
        print(f"删除记录数：{len(df) - len(result)}")
        commit(session, result, "缺失值删除")
    else:
        col = ask_column(df, "请选择需要填充的字段编号: ")
        method_choice = ask_choice("请选择填充方式：", [
            ("mean", "均值（仅数值字段）"),
            ("median", "中位数（仅数值字段）"),
            ("mode", "众数"),
            ("value", "自定义值"),
        ])
        if method_choice == "value":
            raw = ask_text("请输入自定义填充值: ")
            method = f"value:{raw}"
        else:
            method = method_choice
        result = dp.handle_missing_values_fill(df, col, method)
        commit(session, result, "缺失值填充")


def op_iqr(session: Session) -> None:
    if not require_data(session):
        return
    df = session.df
    col = ask_column(df, "请选择数值字段编号: ", numeric_only=True)
    lower, upper = an.iqr_bounds(df, col)
    outliers = an.detect_outliers_iqr(df, col)
    print(f"IQR 下界：{lower:.4f}，上界：{upper:.4f}")
    ratio = len(outliers) / len(df) * 100 if len(df) else 0.0
    print(f"检测到异常值 {len(outliers)} 条（占比 {ratio:.2f}%）")
    if len(outliers):
        print(outliers.head(20).to_string())


def op_zscore(session: Session) -> None:
    if not require_data(session):
        return
    df = session.df
    col = ask_column(df, "请选择数值字段编号: ", numeric_only=True)
    threshold = ask_float("请输入 Z-score 阈值（大于 0，常用 3）: ", min_value=0.0001)
    outliers = an.zscore_outliers(df, col, threshold)
    ratio = len(outliers) / len(df) * 100 if len(df) else 0.0
    print(f"Z-score 阈值 {threshold} 下检测到异常值 {len(outliers)} 条（占比 {ratio:.2f}%）")
    if len(outliers):
        print(outliers.head(20).to_string())
    if ask_yes_no("是否生成 Z-score 标准化列并作为当前数据? (y/n): "):
        result = an.zscore_normalize(df, col)
        commit(session, result, "Z-score标准化")


def op_outlier_handle(session: Session) -> None:
    if not require_data(session):
        return
    df = session.df
    col = ask_column(df, "请选择数值字段编号: ", numeric_only=True)
    method = ask_choice("请选择异常值检测方法：", [
        ("iqr", "IQR 四分位距法"),
        ("zscore", "Z-score 方法"),
    ])
    if method == "iqr":
        threshold = ask_float("请输入 IQR 倍数（默认 1.5）: ", min_value=0.0001, default=1.5)
    else:
        threshold = ask_float("请输入 Z-score 阈值（默认 3）: ", min_value=0.0001, default=3.0)
    handling = ask_choice("请选择异常值处理方式：", [
        ("mark", "标记异常值（新增标记列）"),
        ("replace", "用中位数替换异常值"),
        ("clip", "截断至边界值"),
        ("delete", "删除异常记录"),
    ])
    result = an.handle_outliers(df, col, method, handling, threshold)
    commit(session, result, "异常值处理")


# ---------------------------------------------------------------------------
# Statistical analysis
# ---------------------------------------------------------------------------

def op_descriptive(session: Session) -> None:
    if not require_data(session):
        return
    df = session.df
    cols = ask_columns(df, "请选择需要统计的字段编号（多个用逗号分隔）: ")
    for col in cols:
        stats = an.get_descriptive_stats(df, col)
        print_title(f"字段：{col}")
        if "quartiles" in stats:
            print(f"均值（mean）：{stats['mean']:.4f}")
            print(f"中位数（median）：{stats['median']:.4f}")
            print(f"标准差（std）：{stats['std']:.4f}")
            print(f"极差（range）：{stats['range']:.4f}")
            print(f"25% 分位数（Q1）：{stats['quartiles']['25%']:.4f}")
            print(f"75% 分位数（Q3）：{stats['quartiles']['75%']:.4f}")
        else:
            print(f"唯一值数量：{stats['unique_count']}")
            print(f"众数：{stats['mode']}")
            keys = list(stats["counts"].keys())
            table = pd.DataFrame({
                "取值": keys,
                "频数": [stats["counts"][k] for k in keys],
                "频率": [f"{stats['frequencies'][k] * 100:.2f}%" for k in keys],
            })
            print(table.head(50).to_string(index=False))


def op_freq(session: Session) -> None:
    if not require_data(session):
        return
    df = session.df
    col = ask_column(df, "请选择数值字段编号: ", numeric_only=True)
    method = ask_choice("请选择分箱方式：", [
        ("width", "等宽分箱"),
        ("frequency", "等频分箱"),
    ])
    bins = ask_int("请输入分箱数量 (2-100，默认 10): ", 2, 100, default=10)
    table = an.frequency_distribution(df, col, method, bins)
    print(table.to_string(index=False))


def op_corr(session: Session) -> None:
    if not require_data(session):
        return
    df = session.df
    method = ask_choice("请选择相关系数方法：", [
        ("pearson", "Pearson 皮尔逊相关系数"),
        ("spearman", "Spearman 斯皮尔曼相关系数"),
    ])
    mode = ask_choice("请选择计算方式：", [
        ("pair", "选择两个数值字段计算"),
        ("matrix", "计算全部数值字段的相关矩阵"),
    ])
    if mode == "pair":
        cols = ask_columns(df, "请选择两个数值字段编号（用逗号分隔）: ", numeric_only=True,
                           min_count=2, max_count=2)
        value = an.correlation(df, cols[0], cols[1], method)
        print(f"{cols[0]} 与 {cols[1]} 的 {method} 相关系数：{value:.4f}")
    else:
        cols = an.numeric_columns(df)
        matrix = an.correlation_matrix(df, cols, method)
        print(matrix.round(4).to_string())


# ---------------------------------------------------------------------------
# Data splitting and export
# ---------------------------------------------------------------------------

def _output_dir(prompt_default: str = OUTPUT_DIR) -> str:
    raw = ask_text(f"请输入输出目录（直接回车使用 {prompt_default}）: ", allow_empty=True)
    return os.path.abspath(raw) if raw else prompt_default


def op_split_excel(session: Session) -> None:
    if not require_data(session):
        return
    df = session.df
    field_name = ask_column(df, "请选择用于拆分的分类字段编号: ")
    rule = build_formatting_rule(df) if ask_yes_no("是否应用格式化规则导出? (y/n): ") else None
    out_dir = _output_dir()
    results = ex.export_split_excel(df, field_name, out_dir, rule)
    print(f"共导出 {len(results)} 个 Excel 文件：")
    for path, sheet in results:
        print(f"  文件：{path}  工作表：{sheet}")
    session.history.record("拆分导出Excel", out_dir)


def op_split_csv(session: Session) -> None:
    if not require_data(session):
        return
    df = session.df
    field_name = ask_column(df, "请选择用于拆分的分类字段编号: ")
    delimiter = ask_choice("请选择 CSV 分隔符：", CSV_DELIMITERS)
    encoding = ask_choice("请选择文件编码：", CSV_ENCODINGS)
    rule = build_formatting_rule(df) if ask_yes_no("是否应用格式化规则导出? (y/n): ") else None
    out_dir = _output_dir()
    paths = ex.export_split_csv(df, field_name, out_dir, delimiter, encoding, rule)
    for p in paths:
        print(f"  已导出：{p}")
    print(f"共导出 {len(paths)} 个 CSV 文件。")
    session.history.record("拆分导出CSV", out_dir)


def op_batch_csv(session: Session) -> None:
    if not require_data(session):
        return
    delimiter = ask_choice("请选择 CSV 分隔符：", CSV_DELIMITERS)
    encoding = ask_choice("请选择文件编码：", CSV_ENCODINGS)
    rule = build_formatting_rule(session.df) if ask_yes_no("是否应用格式化规则导出? (y/n): ") else None
    out_dir = _output_dir()
    paths = ex.export_datasets_csv(session.datasets, out_dir, delimiter, encoding, rule)
    for p in paths:
        print(f"  已导出：{p}")
    print(f"批量导出完成，共 {len(paths)} 个文件。")
    session.history.record("批量导出CSV", out_dir)


# ---------------------------------------------------------------------------
# History and result management
# ---------------------------------------------------------------------------

def op_view_history(session: Session) -> None:
    lines = session.history.describe()
    if not lines:
        print("暂无操作历史记录。")
        return
    print("操作历史记录：")
    for line in lines:
        print(f"  {line}")


def op_save_history(session: Session) -> None:
    path = ask_text(f"请输入保存路径（直接回车使用 {HISTORY_FILE}）: ", allow_empty=True)
    path = os.path.abspath(path) if path else HISTORY_FILE
    session.history.save(path)
    print(f"历史记录已保存：{path}")


def op_load_history(session: Session) -> None:
    path = ask_existing_file("请输入历史记录文件路径（.json）: ", (".json",))
    session.history = hs.OperationHistory.load(path)
    print(f"已加载历史记录，共 {len(session.history.entries)} 条。")


def op_load_result(session: Session) -> None:
    candidates = [e for e in session.history.entries
                  if e.result_path and os.path.isfile(e.result_path)]
    if not candidates:
        print("暂无可加载的历史结果文件。")
        return
    print("可加载的历史结果：")
    for i, e in enumerate(candidates, 1):
        print(f"  {i}. [{e.timestamp}] {e.operation_type} -> {e.result_path}")
    index = ask_int("请输入要加载的结果编号: ", 1, len(candidates))
    entry = candidates[index - 1]
    df = hs.load_result_csv(entry.result_path)
    name = f"历史结果_{index}"
    session.datasets[name] = df
    session.current = name
    print(f"已加载为当前数据集：{name}")
    print_metadata(df)


def op_save_current(session: Session) -> None:
    if not require_data(session):
        return
    path = hs.save_result(session.df, OUTPUT_DIR, "当前数据")
    session.history.record("保存当前数据", path)
    print(f"当前数据已保存：{path}")


# ---------------------------------------------------------------------------
# Module definitions and navigation
# ---------------------------------------------------------------------------

MODULE_DEFS = {
    "import": ("数据导入", [
        ("导入 Excel 文件（选择或批量导入工作表）", op_import_file),
        ("切换当前工作表", op_switch_sheet),
        ("查看数据元信息", op_metadata),
        ("数据预览", op_preview),
    ]),
    "format": ("数据格式操作", [
        ("行列转换", op_transform),
        ("枚举值替换（映射表）", op_mapping),
        ("数值格式化", op_numeric_format),
        ("日期标准化", op_date),
        ("字符串处理", op_string),
    ]),
    "clean": ("数据内容清洗", [
        ("缺失值统计", op_missing_stats),
        ("缺失值处理（删除/填充）", op_missing_handle),
        ("IQR 异常值检测", op_iqr),
        ("Z-score 标准化与异常判定", op_zscore),
        ("异常值处理（标记/替换/截断/删除）", op_outlier_handle),
    ]),
    "stats": ("统计分析", [
        ("描述性统计", op_descriptive),
        ("频数分布（等宽/等频分箱）", op_freq),
        ("相关系数计算", op_corr),
    ]),
    "export": ("数据拆分与导出", [
        ("按分类字段拆分并导出 Excel", op_split_excel),
        ("按分类字段拆分并导出 CSV", op_split_csv),
        ("批量导出 CSV", op_batch_csv),
    ]),
    "history": ("历史记录与结果管理", [
        ("查看操作历史", op_view_history),
        ("保存历史记录到文件", op_save_history),
        ("加载历史记录文件", op_load_history),
        ("加载历史结果数据", op_load_result),
        ("保存当前数据为结果", op_save_current),
    ]),
}


def run_module(session: Session, key: str) -> Optional[str]:
    """Run a module's operation menu.

    Returns the key of another module when the user switches directly to it,
    or None when the user returns to the main menu.
    """
    title, operations = MODULE_DEFS[key]
    jump_keys = [k for k, _ in MAIN_MENU if k != key]
    back_no = len(operations) + 1
    jump_start = back_no + 1
    last_no = jump_start + len(jump_keys) - 1
    while True:
        print_title(f"【{title}】")
        for i, (label, _) in enumerate(operations, 1):
            print(f"  {i}. {label}")
        print(f"  {back_no}. 返回主菜单")
        for offset, k in enumerate(jump_keys):
            print(f"  {jump_start + offset}. 直接切换到【{MODULE_TITLES[k]}】")
        choice = ask_int(f"请选择操作编号 (1-{last_no}，输入 m 返回主菜单，q 退出): ", 1, last_no)
        if choice == back_no:
            return None
        if choice >= jump_start:
            return jump_keys[choice - jump_start]
        label, func = operations[choice - 1]
        print_title(label)
        try:
            func(session)
        except (ReturnToMain, QuitProgram):
            raise
        except Exception as exc:  # report validation/processing errors and stay in the menu
            print(f"操作失败：{exc}")
