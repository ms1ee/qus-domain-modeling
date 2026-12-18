"""命令行交互界面：主菜单、子菜单与会话状态管理（所有提示均为中文）。"""
from __future__ import annotations

import os

import pandas as pd

from src import analysis, data_import, data_processor, exporter, history
from src.data_import import DATA_TYPE_LABELS
from src.data_processor import FormattingRule, TransformationConfig
from src.validators import (
    JumpRequest,
    ask,
    prompt_choice,
    prompt_column,
    prompt_columns,
    prompt_file,
    prompt_float,
    prompt_int,
    prompt_text,
    prompt_yes_no,
)

RECOVERABLE_ERRORS = (ValueError, KeyError, TypeError, OSError, ImportError, ZeroDivisionError)
EXCEL_EXTS = [".xlsx", ".xls"]
TABLE_EXTS = [".xlsx", ".xls", ".csv"]
MAPPING_EXTS = [".xlsx", ".xls", ".csv"]

MAIN_MENU = [
    ("数据导入", "1"),
    ("数据格式操作", "2"),
    ("数据内容清洗", "3"),
    ("统计分析", "4"),
    ("数据拆分与导出", "5"),
    ("操作历史", "6"),
    ("退出程序", "0"),
]

DELIMITER_OPTIONS = [
    ("逗号 ,", ","), ("分号 ;", ";"), ("竖线 |", "|"),
    ("空格", " "), ("换行符", "\n"), ("自定义", None),
]
MARK_OPTIONS = [("单引号 'x'", "single"), ('双引号 "x"', "double"), ("不加标记", "none")]
NUMERIC_FORMAT_OPTIONS = [("普通小数", "fixed"), ("百分比", "percent"), ("科学计数法", "scientific")]
CASE_OPTIONS = [("不转换", "none"), ("全部大写", "upper"), ("全部小写", "lower"), ("首字母大写", "title")]
DATE_FORMAT_OPTIONS = [
    ("YYYY-MM-DD", "%Y-%m-%d"),
    ("YYYY/MM/DD", "%Y/%m/%d"),
    ("YYYY年MM月DD日", "%Y年%m月%d日"),
    ("YYYYMMDD", "%Y%m%d"),
    ("自定义格式", None),
]


def _err_text(exc: Exception) -> str:
    return str(exc.args[0]) if exc.args else str(exc)


def _choose(prompt: str, options: list[tuple[str, object]]):
    idx = prompt_choice(prompt, [label for label, _ in options])
    return options[idx][1]


class Session:
    """会话状态：当前 Excel 文件、工作表数据、预览设置与操作历史。"""

    def __init__(self) -> None:
        self.excel_file: data_import.ExcelFile | None = None
        self.datasets: dict[str, pd.DataFrame] = {}
        self.current_name: str | None = None
        self.preview_rows: int = 5
        self.history = history.OperationHistory()

    @property
    def df(self) -> pd.DataFrame | None:
        if self.current_name is None:
            return None
        return self.datasets.get(self.current_name)

    def set_df(self, df: pd.DataFrame) -> None:
        self.datasets[self.current_name] = df


# ---------------------------------------------------------------- 通用辅助

def _require_df(session: Session) -> pd.DataFrame:
    if session.df is None:
        raise ValueError("尚未导入数据，请先在“数据导入”中导入 Excel 文件。")
    return session.df


def _columns_of_type(df: pd.DataFrame, dtype: str) -> list[str]:
    return [c for c in df.columns if data_import.infer_data_type(df[c]) == dtype]


def _pick_column(df: pd.DataFrame, dtype: str | None, prompt: str) -> str:
    cols = list(df.columns) if dtype is None else _columns_of_type(df, dtype)
    if not cols:
        label = DATA_TYPE_LABELS.get(dtype, "")
        raise ValueError(f"当前数据中没有可用的{label}字段。")
    return prompt_column(prompt, cols)


def _pick_columns(df: pd.DataFrame, dtype: str | None, prompt: str,
                  min_count: int = 1) -> list[str]:
    cols = list(df.columns) if dtype is None else _columns_of_type(df, dtype)
    if not cols:
        label = DATA_TYPE_LABELS.get(dtype, "")
        raise ValueError(f"当前数据中没有可用的{label}字段。")
    return prompt_columns(prompt, cols, min_count=min_count)


def prompt_output_path(prompt: str) -> str:
    while True:
        raw = prompt_text(prompt).strip('"').strip("'")
        ext = os.path.splitext(raw)[1].lower()
        if ext == "":
            raw += ".xlsx"
            ext = ".xlsx"
        if ext not in (".xlsx", ".csv"):
            print("输入错误：仅支持保存为 .xlsx 或 .csv 格式。")
            continue
        directory = os.path.dirname(os.path.abspath(raw))
        if not os.path.isdir(directory):
            print("输入错误：目录不存在，请重新输入。")
            continue
        return raw


def show_preview(df: pd.DataFrame, rows: int) -> None:
    print(f"数据预览（前 {min(rows, len(df))} 行，共 {len(df)} 行）：")
    print(df.head(rows).to_string())


def show_metadata(df: pd.DataFrame) -> None:
    meta = data_import.field_metadata(df)
    table = pd.DataFrame([
        {
            "字段名": name,
            "数据类型": DATA_TYPE_LABELS[info["dataType"]],
            "缺失比例": f"{info['missingRatio']:.2%}",
            "唯一值数量": info["uniqueCount"],
        }
        for name, info in meta.items()
    ])
    print(f"数据规模：{len(df)} 行 × {len(df.columns)} 列")
    print(table.to_string(index=False))


def run_submenu(title: str, options: list[tuple[str, object]], session: Session) -> None:
    while True:
        print(f"\n===== {title} =====")
        for i, (label, _) in enumerate(options, 1):
            print(f"  {i}. {label}")
        print("  0. 返回主菜单")
        print("  提示：输入 /m 返回主菜单，输入 /1 至 /6 直接跳转功能，/q 退出程序")
        raw = ask("请选择操作编号: ")
        if raw == "0":
            return
        if not (raw.isdigit() and 1 <= int(raw) <= len(options)):
            print("输入错误：请输入菜单中列出的编号。")
            continue
        func = options[int(raw) - 1][1]
        try:
            func(session)
        except RECOVERABLE_ERRORS as exc:
            print(f"操作失败：{_err_text(exc)}")


def _commit_result(session: Session, op_name: str, inputs: list, result: pd.DataFrame) -> None:
    session.set_df(result)
    print(f"操作完成，当前工作数据：{result.shape[0]} 行 × {result.shape[1]} 列")
    show_preview(result, session.preview_rows)
    if prompt_yes_no("是否将结果保存为文件？(y/n，默认 n): "):
        path = prompt_output_path("请输入保存路径（.xlsx 或 .csv）: ")
        data_import.save_table(result, path)
        print(f"结果已保存至：{path}")
        session.history.add(op_name, path, inputs)
    else:
        session.history.add(op_name, "", inputs)


def _offer_save_table(session: Session, table: pd.DataFrame, op_name: str, inputs: list) -> None:
    if prompt_yes_no("是否将该结果保存为文件？(y/n，默认 n): "):
        path = prompt_output_path("请输入保存路径（.xlsx 或 .csv）: ")
        data_import.save_table(table, path)
        print(f"结果已保存至：{path}")
        session.history.add(op_name, path, inputs)
    else:
        session.history.add(op_name, "", inputs)


def _ask_transform_config(need_mark: bool) -> TransformationConfig:
    delimiter = _choose("请选择分隔符：", DELIMITER_OPTIONS)
    if delimiter is None:
        delimiter = prompt_text("请输入自定义分隔符: ")
    connector = prompt_text("请输入连接符（直接回车表示无）: ", allow_empty=True)
    prefix = prompt_text("请输入前缀文本（直接回车表示无）: ", allow_empty=True)
    suffix = prompt_text("请输入后缀文本（直接回车表示无）: ", allow_empty=True)
    mark = _choose("请选择文本标记方式：", MARK_OPTIONS) if need_mark else "none"
    return TransformationConfig(delimiter=delimiter, connector=connector,
                                prefix=prefix, suffix=suffix, text_mark_mode=mark)


def _choose_date_format() -> str:
    fmt = _choose("请选择日期格式：", DATE_FORMAT_OPTIONS)
    if fmt is None:
        while True:
            fmt = prompt_text("请输入自定义日期格式（如 %Y-%m-%d）: ")
            try:
                pd.Timestamp("2020-01-02").strftime(fmt)
                return fmt
            except ValueError:
                print("输入错误：日期格式无效，请重新输入。")
    return fmt


def _build_formatting_rule() -> FormattingRule:
    rule = FormattingRule(name="导出格式规则")
    if prompt_yes_no("是否进行数值格式化？(y/n，默认 n): "):
        rule.decimal_places = prompt_int("请输入保留小数位数（0-10，默认 2）: ", 0, 10, default=2)
        rule.numeric_format = _choose("请选择数值格式：", NUMERIC_FORMAT_OPTIONS)
    if prompt_yes_no("是否进行日期标准化？(y/n，默认 n): "):
        rule.date_format = _choose_date_format()
    if prompt_yes_no("是否进行字符串处理？(y/n，默认 n): "):
        rule.case_conversion = _choose("请选择大小写转换方式：", CASE_OPTIONS)
        rule.remove_spaces = prompt_yes_no("是否去除空格？(y/n，默认 n): ")
        rule.filter_special_chars = prompt_yes_no("是否过滤特殊字符？(y/n，默认 n): ")
    if prompt_yes_no("是否使用映射表替换枚举值？(y/n，默认 n): "):
        path = prompt_file("请输入映射表路径（首列为源值，次列为目标值）: ", MAPPING_EXTS)
        rule.mapping = data_processor.load_mapping_table(path)
    return rule


# ---------------------------------------------------------------- 数据导入

def _import_excel(session: Session) -> None:
    path = prompt_file("请输入 Excel 文件路径（.xlsx/.xls）: ", EXCEL_EXTS)
    excel = data_import.open_excel_file(path)
    print(f"该文件共包含 {excel.worksheet_count} 个工作表：")
    for i, name in enumerate(excel.sheet_names, 1):
        print(f"  {i}. {name}")
    mode = prompt_choice("请选择导入方式：", ["导入单个工作表", "批量导入全部工作表"])
    if mode == 0:
        idx = prompt_choice("请选择要导入的工作表：", excel.sheet_names)
        names = [excel.sheet_names[idx]]
    else:
        names = list(excel.sheet_names)
    loaded = data_import.load_worksheets(path, names)
    session.excel_file = excel
    session.datasets = loaded
    session.current_name = names[0]
    for name, df in loaded.items():
        ws = data_import.describe_worksheet(name, df)
        print(f"工作表 [{ws.name}]：{ws.row_count} 行，{ws.column_count} 列")
    show_metadata(session.df)
    show_preview(session.df, session.preview_rows)
    session.history.add("数据导入", "", [path, ", ".join(names)])
    print("导入成功。")


def _show_metadata_action(session: Session) -> None:
    df = _require_df(session)
    show_metadata(df)
    session.history.add("查看元数据", "", [session.current_name])


def _preview_action(session: Session) -> None:
    df = _require_df(session)
    session.preview_rows = prompt_int(
        f"请输入预览行数（1-1000，直接回车保持当前值 {session.preview_rows}）: ",
        1, 1000, default=session.preview_rows,
    )
    show_preview(df, session.preview_rows)
    session.history.add("数据预览", "", [str(session.preview_rows)])


def _switch_sheet(session: Session) -> None:
    if not session.datasets:
        raise ValueError("尚未导入数据。")
    names = list(session.datasets)
    idx = prompt_choice("请选择当前工作表：", names)
    session.current_name = names[idx]
    print(f"当前工作表已切换为：{session.current_name}")


def menu_import(session: Session) -> None:
    run_submenu("数据导入", [
        ("导入 Excel 文件（单个或批量工作表）", _import_excel),
        ("查看数据元数据", _show_metadata_action),
        ("数据预览（可设置预览行数）", _preview_action),
        ("切换当前工作表", _switch_sheet),
    ], session)


# ---------------------------------------------------------------- 数据格式操作

def _row_to_column(session: Session) -> None:
    df = _require_df(session)
    keys = prompt_columns("请选择聚合键字段（可多选，逗号分隔）: ", list(df.columns))
    value_col = prompt_column("请选择需要合并的值字段: ", list(df.columns))
    config = _ask_transform_config(need_mark=False)
    result = data_processor.row_to_column(df, keys, value_col, config)
    _commit_result(session, "行转列", [",".join(keys), value_col, config.delimiter,
                                    config.connector, config.prefix, config.suffix], result)


def _column_to_row(session: Session) -> None:
    df = _require_df(session)
    value_cols = prompt_columns("请选择需要转换的字段（逗号分隔，按列顺序合并）: ", list(df.columns))
    config = _ask_transform_config(need_mark=True)
    result = data_processor.column_to_row(df, value_cols, config)
    _commit_result(session, "列转行", [",".join(value_cols), config.delimiter,
                                    config.connector, config.text_mark_mode], result)


def _format_mapping(session: Session) -> None:
    df = _require_df(session)
    col = _pick_column(df, None, "请选择需要替换枚举值的字段: ")
    path = prompt_file("请输入映射表路径（首列为源值，次列为目标值）: ", MAPPING_EXTS)
    mapping = data_processor.load_mapping_table(path)
    result = data_processor.replace_with_mapping(df, col, mapping)
    _commit_result(session, "枚举值替换", [col, path, str(len(mapping))], result)


def _format_numeric(session: Session) -> None:
    df = _require_df(session)
    col = _pick_column(df, "numerical", "请选择需要格式化的数值字段: ")
    decimals = prompt_int("请输入保留小数位数（0-10，默认 2）: ", 0, 10, default=2)
    fmt = _choose("请选择数值格式：", NUMERIC_FORMAT_OPTIONS)
    result = data_processor.format_numeric(df, col, decimals, fmt)
    _commit_result(session, "数值格式化", [col, str(decimals), fmt], result)


def _format_date(session: Session) -> None:
    df = _require_df(session)
    col = _pick_column(df, None, "请选择需要标准化的日期字段: ")
    fmt = _choose_date_format()
    result = data_processor.standardize_dates(df, col, fmt)
    _commit_result(session, "日期标准化", [col, fmt], result)


def _format_string(session: Session) -> None:
    df = _require_df(session)
    col = _pick_column(df, None, "请选择需要处理的字段: ")
    case = _choose("请选择大小写转换方式：", CASE_OPTIONS)
    remove_spaces = prompt_yes_no("是否去除空格？(y/n，默认 n): ")
    filter_special = prompt_yes_no("是否过滤特殊字符？(y/n，默认 n): ")
    if case == "none" and not remove_spaces and not filter_special:
        raise ValueError("未选择任何字符串处理方式，操作已取消。")
    result = data_processor.process_strings(df, col, case, remove_spaces, filter_special)
    _commit_result(session, "字符串处理", [col, case, str(remove_spaces), str(filter_special)], result)


def menu_format(session: Session) -> None:
    run_submenu("数据格式操作", [
        ("行转列（按聚合键合并）", _row_to_column),
        ("列转行（逐行模式，支持文本标记）", _column_to_row),
        ("枚举值替换（映射表）", _format_mapping),
        ("数值格式化（小数位、百分比、科学计数法）", _format_numeric),
        ("日期标准化", _format_date),
        ("字符串处理（大小写、去空格、过滤特殊字符）", _format_string),
    ], session)


# ---------------------------------------------------------------- 数据内容清洗

def _missing_stats(session: Session) -> None:
    df = _require_df(session)
    stats = data_processor.missing_statistics(df)
    total = len(df)
    field_table = pd.DataFrame([
        {"字段名": k, "缺失数量": v, "缺失比例": f"{(v / total):.2%}" if total else "0.00%"}
        for k, v in stats["by_field"].items()
    ])
    print("按字段统计：")
    print(field_table.to_string(index=False))
    print(f"记录总数：{stats['total_records']}，含缺失值的记录数：{stats['records_with_missing']}，"
          f"缺失值总数：{stats['total_missing']}")
    if stats["by_record"]:
        rec_table = pd.DataFrame(list(stats["by_record"].items()), columns=["行号", "缺失字段数"])
        print("按记录统计（行号从 1 开始，最多显示前 50 条）：")
        print(rec_table.head(50).to_string(index=False))
    session.history.add("缺失值统计", "", [str(stats["total_missing"])])


def _missing_delete(session: Session) -> None:
    df = _require_df(session)
    scope = prompt_choice("请选择删除范围：", ["任一字段有缺失即删除整条记录", "仅针对指定字段"])
    cols = None if scope == 0 else prompt_columns("请选择字段（逗号分隔）: ", list(df.columns))
    result = data_processor.delete_missing_rows(df, cols)
    print(f"已删除 {len(df) - len(result)} 条记录。")
    _commit_result(session, "删除缺失值记录", [",".join(cols) if cols else "全部字段"], result)


def _missing_fill(session: Session) -> None:
    df = _require_df(session)
    col = prompt_column("请选择需要填充的字段: ", list(df.columns))
    method = _choose("请选择填充方法：", [
        ("均值（数值型）", "mean"),
        ("中位数（数值型）", "median"),
        ("众数", "mode"),
        ("前向填充", "ffill"),
        ("后向填充", "bfill"),
        ("自定义常量", "constant"),
    ])
    if method == "constant":
        value = prompt_text("请输入填充常量: ")
        result = data_processor.fill_constant(df, col, value)
    else:
        result = data_processor.handle_missing_values_fill(df, col, method)
    _commit_result(session, "缺失值填充", [col, method], result)


def _outlier_detect(session: Session) -> None:
    df = _require_df(session)
    col = _pick_column(df, "numerical", "请选择需要检测异常值的数值字段: ")
    lower, upper = analysis.iqr_bounds(df, col)
    outliers = analysis.detect_outliers_iqr(df, col)
    print(f"IQR 异常值边界：下界 {lower:.4f}，上界 {upper:.4f}")
    print(f"检测到异常值 {len(outliers)} 条（共 {len(df)} 条）。")
    if not outliers.empty:
        print("异常值明细（最多显示前 50 条）：")
        print(outliers.head(50).to_string())
        _offer_save_table(session, outliers, "异常值检测", [col, str(len(outliers))])
    else:
        session.history.add("异常值检测", "", [col, "0"])


def _outlier_handle(session: Session) -> None:
    df = _require_df(session)
    col = _pick_column(df, "numerical", "请选择需要处理异常值的数值字段: ")
    action = _choose("请选择异常值处理方式：", [
        ("标记异常值（新增标记列）", "mark"),
        ("截断至 IQR 上下界", "clip"),
        ("替换为指定数值", "replace"),
        ("删除异常值所在记录", "delete"),
    ])
    replacement = None
    if action == "replace":
        replacement = prompt_float("请输入替换数值: ")
    result = data_processor.handle_outliers(df, col, action, replacement)
    _commit_result(session, "异常值处理", [col, action, "" if replacement is None else str(replacement)], result)


def _zscore(session: Session) -> None:
    df = _require_df(session)
    col = _pick_column(df, "numerical", "请选择需要标准化的数值字段: ")
    result, params = data_processor.zscore_normalize(df, col)
    print(f"均值：{params['mean']:.6f}，标准差：{params['standardDeviation']:.6f}")
    print(f"已生成新字段：{col}_zscore")
    _commit_result(session, "Z-score标准化", [col], result)


def menu_cleaning(session: Session) -> None:
    run_submenu("数据内容清洗", [
        ("缺失值统计（按字段与记录）", _missing_stats),
        ("删除缺失值记录", _missing_delete),
        ("填充缺失值", _missing_fill),
        ("异常值检测（IQR 算法）", _outlier_detect),
        ("异常值处理（标记/截断/替换/删除）", _outlier_handle),
        ("Z-score 标准化", _zscore),
    ], session)


# ---------------------------------------------------------------- 统计分析

def _print_stats(col: str, stats: dict) -> None:
    if "quartiles" in stats:
        print(f"字段 [{col}]（数值型）")
        rows = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差", stats["std"]),
            ("极差", stats["range"]),
            ("25% 分位数(Q1)", stats["quartiles"]["25%"]),
            ("75% 分位数(Q3)", stats["quartiles"]["75%"]),
        ]
        for name, value in rows:
            print(f"  {name}: {value:.4f}")
    else:
        print(f"字段 [{col}]（分类型）")
        print(f"  唯一值数量: {stats['unique_count']}")
        print(f"  众数: {stats['mode']}")
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [f"{stats['frequencies'][k]:.2%}" for k in stats["counts"]],
        })
        print(table.head(50).to_string(index=False))


def _descriptive(session: Session) -> None:
    df = _require_df(session)
    cols = _pick_columns(df, None, "请选择需要统计的字段（逗号分隔）: ")
    for col in cols:
        _print_stats(col, analysis.get_descriptive_stats(df, col))
    session.history.add("描述性统计", "", cols)


def _frequency(session: Session) -> None:
    df = _require_df(session)
    col = _pick_column(df, "numerical", "请选择数值字段: ")
    method_idx = prompt_choice("请选择分箱方法：", ["等宽分箱", "等频分箱"])
    method = ["width", "frequency"][method_idx]
    bins = prompt_int("请输入分箱数（1-100，默认 10）: ", 1, 100, default=10)
    table = analysis.frequency_distribution(df, col, method, bins)
    print(table.to_string(index=False))
    _offer_save_table(session, table, "频数分布", [col, method, str(bins)])


def _correlation(session: Session) -> None:
    df = _require_df(session)
    cols = _pick_columns(df, "numerical", "请选择数值字段（至少两个，逗号分隔）: ", min_count=2)
    method_idx = prompt_choice("请选择相关系数方法：", ["Pearson", "Spearman"])
    method = ["pearson", "spearman"][method_idx]
    matrix = analysis.correlation_matrix(df, cols, method).round(4)
    print(matrix.to_string())
    _offer_save_table(session, matrix.reset_index().rename(columns={"index": "字段"}),
                      "相关系数", [",".join(cols), method])


def menu_statistics(session: Session) -> None:
    run_submenu("统计分析", [
        ("描述性统计", _descriptive),
        ("数值字段频数分布（等宽/等频分箱）", _frequency),
        ("字段相关系数（Pearson/Spearman）", _correlation),
    ], session)


# ---------------------------------------------------------------- 数据拆分与导出

def _split_export(session: Session) -> None:
    df = _require_df(session)
    field_name = _pick_column(df, "categorical", "请选择用于拆分的分类字段: ")
    rule = _build_formatting_rule() if prompt_yes_no(
        "导出时是否应用已配置的格式化规则？(y/n，默认 n): ") else None
    default_dir = os.path.join(os.getcwd(), "split_output")
    out_dir = prompt_text(f"请输入输出目录（直接回车使用 {default_dir}）: ", default=default_dir)
    base = prompt_text(f"请输入文件名前缀（直接回车使用 {session.current_name}）: ",
                       default=str(session.current_name))
    results = exporter.export_split(df, field_name, out_dir, base, rule)
    print(f"共导出 {len(results)} 个文件：")
    for item in results:
        print(f"  工作表 [{item['sheetName']}] 共 {item['rows']} 行 -> {item['filePath']}")
    session.history.add("数据拆分与导出", out_dir, [field_name, base, str(len(results))])


def menu_split_export(session: Session) -> None:
    run_submenu("数据拆分与导出", [
        ("按分类字段拆分并导出为独立 Excel 文件", _split_export),
    ], session)


# ---------------------------------------------------------------- 操作历史

def _history_view(session: Session) -> None:
    for line in session.history.lines():
        print(line)


def _history_save(session: Session) -> None:
    path = prompt_text("请输入历史记录保存路径（JSON，默认 history.json）: ", default="history.json")
    if not path.lower().endswith(".json"):
        path += ".json"
    session.history.save(path)
    print(f"历史记录已保存至：{path}")


def _history_load(session: Session) -> None:
    path = prompt_file("请输入历史记录文件路径（.json）: ", [".json"])
    loaded = history.OperationHistory.load(path)
    print(f"已加载历史记录（保存时间：{loaded.saved_at or '未知'}）：")
    for line in loaded.lines():
        print(line)


def _result_load(session: Session) -> None:
    path = prompt_file("请输入结果文件路径（.xlsx/.xls/.csv）: ", TABLE_EXTS)
    df = data_import.load_table(path)
    name = os.path.basename(path)
    session.datasets[name] = df
    session.current_name = name
    show_metadata(df)
    show_preview(df, session.preview_rows)
    session.history.add("加载结果文件", path, [name])


def _result_save(session: Session) -> None:
    df = _require_df(session)
    path = prompt_output_path("请输入保存路径（.xlsx 或 .csv）: ")
    data_import.save_table(df, path)
    print(f"当前数据已保存至：{path}")
    session.history.add("保存当前结果", path, [session.current_name])


def menu_history(session: Session) -> None:
    run_submenu("操作历史与结果管理", [
        ("查看本次操作历史", _history_view),
        ("保存操作历史（JSON）", _history_save),
        ("加载并显示历史记录文件（JSON）", _history_load),
        ("加载历史结果文件（Excel/CSV）", _result_load),
        ("保存当前数据结果到文件", _result_save),
    ], session)


# ---------------------------------------------------------------- 主循环

HANDLERS = {
    "1": menu_import,
    "2": menu_format,
    "3": menu_cleaning,
    "4": menu_statistics,
    "5": menu_split_export,
    "6": menu_history,
}


def choose_main_menu() -> str:
    codes = {code for _, code in MAIN_MENU}
    print("\n==================== 主菜单 ====================")
    for label, code in MAIN_MENU:
        print(f"  {code}. {label}")
    while True:
        raw = ask("请输入功能编号: ")
        if raw in codes:
            return raw
        print("输入错误：请输入主菜单中列出的编号。")


def run() -> None:
    session = Session()
    print("欢迎使用命令行数据预处理与分析工具！输入 /m 可随时返回主菜单，/q 退出程序。")
    pending: str | None = None
    while True:
        try:
            if pending is None:
                pending = choose_main_menu()
            if pending == "0":
                print("感谢使用，程序已退出。")
                break
            handler = HANDLERS[pending]
            pending = None
            handler(session)
        except JumpRequest as jump:
            if jump.target == "exit":
                print("感谢使用，程序已退出。")
                break
            if jump.target == "main":
                pending = None
            elif jump.target == "0" or jump.target in HANDLERS:
                pending = jump.target
            else:
                print("输入错误：无效的跳转命令。")
                pending = None
        except RECOVERABLE_ERRORS as exc:
            print(f"操作失败：{_err_text(exc)}")
            pending = None
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            break
