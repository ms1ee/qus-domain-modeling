"""各功能菜单的交互处理函数（命令行界面层）。"""
import os
from datetime import datetime

import pandas as pd

import analysis
import data_loader
import data_processor as dp
import exporter
from cli_utils import (
    ask, ask_int, ask_option, ask_yes_no, choose_column, choose_multi_columns,
    print_error, print_info, print_table, run_submenu,
)
from session import load_result

DELIMITER_OPTIONS = [
    ("逗号 ,", ","), ("分号 ;", ";"), ("空格", " "),
    ("竖线 |", "|"), ("换行符", "\n"), ("自定义", None),
]
MARK_OPTIONS = [("单引号 '", "single"), ('双引号 "', "double"), ("不加标记", "none")]
DATE_OPTIONS = ["%Y-%m-%d", "%Y/%m/%d", "%Y年%m月%d日", "%Y%m%d", "%d/%m/%Y", "%m/%d/%Y"]
NUMBER_OPTIONS = [
    ("不处理", None), ("保留小数位数", "decimal"),
    ("百分比", "percent"), ("科学计数法", "scientific"),
]
STRING_OPTIONS = [
    ("不处理", None), ("转大写", "upper"), ("转小写", "lower"),
    ("首字母大写", "title"), ("去除首尾空格", "trim"),
    ("去除所有空格", "remove_spaces"), ("过滤特殊字符", "remove_special"),
]
FILL_OPTIONS = [
    ("均值", "mean"), ("中位数", "median"), ("众数", "mode"),
    ("前向填充", "ffill"), ("后向填充", "bfill"), ("自定义常量", None),
]
OUTLIER_OPTIONS = [
    ("标记异常值（新增标记列）", "mark"), ("替换为上下界", "replace_bound"),
    ("替换为中位数", "replace_median"), ("替换为空值", "replace_nan"),
    ("删除异常记录", "remove"),
]
BINNING_OPTIONS = [("等宽分箱", "equal_width"), ("等频分箱", "equal_frequency")]
CORRELATION_OPTIONS = [("Pearson（皮尔逊）", "pearson"), ("Spearman（斯皮尔曼）", "spearman")]


# ---------------------------------------------------------------- 通用辅助

def _require_workbook(session):
    if session.workbook is None:
        raise ValueError("请先打开 Excel 文件。")
    return session.workbook


def _require_columns(names, label):
    if not names:
        raise ValueError(f"当前数据中没有{label}。")
    return names


def _pick_from_options(title, options):
    idx = ask_option(title, [label for label, _ in options])
    return options[idx][1]


def _ask_date_format(allow_skip=True):
    labels = (["不处理"] if allow_skip else [])
    labels += [f"{f}（示例：{datetime(2024, 3, 5).strftime(f)}）" for f in DATE_OPTIONS]
    labels += ["自定义格式"]
    idx = ask_option("请选择日期格式", labels)
    offset = 1 if allow_skip else 0
    if allow_skip and idx == 0:
        return None
    pos = idx - offset
    if pos < len(DATE_OPTIONS):
        return DATE_OPTIONS[pos]
    return ask("请输入日期格式（如 %Y-%m-%d）: ")


def _ask_delimiter():
    idx = ask_option("请选择分隔符", [label for label, _ in DELIMITER_OPTIONS])
    value = DELIMITER_OPTIONS[idx][1]
    if value is None:
        value = ask("请输入自定义分隔符: ")
    return value


def _offer_result(session, result, operation):
    """展示结果并让用户选择：替换当前数据、保存为 CSV 或放弃。"""
    print_table(result)
    choice = ask_option("请选择结果的处理方式",
                        ["替换当前工作数据", "保存为结果文件（CSV）", "放弃本次结果"])
    summary = f"{operation}：结果 {len(result)} 行 x {result.shape[1]} 列"
    if choice == 0:
        session.update_data(result, operation, summary)
        print_info("已替换当前工作数据。")
    elif choice == 1:
        name = ask(f"请输入结果文件名（不含扩展名，留空默认为“{operation}”）: ",
                   allow_empty=True)
        path = session.save_result(name or operation, result)
        session.history.add(operation, f"{summary}，已保存至 {path}", session.current_sheet or "")
        print_info(f"结果已保存：{path}")
    else:
        print_info("已放弃本次结果。")


def _save_table(session, table, name, operation):
    path = session.save_result(name, table)
    session.history.add(operation, f"结果已保存至 {path}", session.current_sheet or "")
    print_info(f"结果已保存：{path}")


# ---------------------------------------------------------------- 1. 数据导入

def menu_data_import(session):
    run_submenu(session, "数据导入", [
        ("打开 Excel 文件", _open_file),
        ("选择工作表导入", _select_sheet),
        ("批量导入全部工作表", _batch_import),
        ("查看数据元信息", _show_metadata),
        ("数据预览", _preview),
    ])


def _open_file(session):
    path = ask("请输入 Excel 文件路径（.xlsx/.xls）: ")
    workbook = data_loader.open_workbook(path)
    session.workbook = workbook
    session.clear_data()
    print_info(f"文件：{workbook.file_name}（{workbook.format}），"
               f"工作表数量：{workbook.sheet_count}，名称：{', '.join(workbook.sheet_names)}")
    if workbook.sheet_count == 1:
        df = data_loader.read_sheet(workbook.file_path, workbook.sheet_names[0])
        session.load_sheet(workbook.sheet_names[0], df)
        print_info(f"已自动导入工作表 {workbook.sheet_names[0]}：{len(df)} 行 x {df.shape[1]} 列")
        session.history.add("数据导入", f"导入工作表 {workbook.sheet_names[0]}",
                            workbook.sheet_names[0])
    else:
        _select_sheet(session)


def _select_sheet(session):
    workbook = _require_workbook(session)
    idx = ask_option("工作表列表", workbook.sheet_names, "请选择要导入的工作表编号: ")
    name = workbook.sheet_names[idx]
    df = data_loader.read_sheet(workbook.file_path, name)
    session.load_sheet(name, df)
    summary = f"导入工作表 {name}，{len(df)} 行 x {df.shape[1]} 列"
    session.history.add("数据导入", summary, name)
    print_info(f"已导入：{summary}")


def _batch_import(session):
    workbook = _require_workbook(session)
    dfs = data_loader.read_sheets(workbook.file_path, workbook.sheet_names)
    session.clear_data()
    for name, df in dfs.items():
        session.sheets[name] = df
        print_info(f"工作表 {name}：{len(df)} 行 x {df.shape[1]} 列")
    first = workbook.sheet_names[0]
    session.load_sheet(first, dfs[first])
    session.history.add("批量导入", f"批量导入 {len(dfs)} 个工作表", first)
    print_info(f"当前工作表已设为 {first}，可在数据导入菜单中重新选择工作表。")


def _show_metadata(session):
    df = session.require_data()
    print(f"\n工作表：{session.current_sheet}  行数：{len(df)}  列数：{df.shape[1]}")
    print_table(data_loader.describe_fields(df), max_rows=500)


def _preview(session):
    df = session.require_data()
    n = ask_int("请输入预览行数（1-1000）", 1, 1000, default=5)
    print_table(data_loader.preview(df, n), max_rows=n)


# ---------------------------------------------------------------- 2. 数据格式操作

def menu_data_format(session):
    run_submenu(session, "数据格式操作", [
        ("行列转换（行转列 / 列转行）", _transform),
        ("枚举值替换（映射表）", _mapping_replace),
        ("数值格式化", _numeric_format),
        ("日期标准化", _date_standardize),
        ("字符串处理", _string_process),
        ("恢复为原始数据", _reset_data),
    ])


def _transform(session):
    df = session.require_data()
    mode_idx = ask_option("请选择转换模式", ["行转列（按关键字段聚合）", "列转行（逐行模式）"])
    delimiter = _ask_delimiter()
    connector = ask("请输入连接符（用于标签与内容之间，可留空）: ", allow_empty=True)
    prefix = ask("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = ask("请输入后缀文本（可留空）: ", allow_empty=True)
    if mode_idx == 0:
        key = choose_column(list(df.columns), "请选择关键字段")
        value = choose_column([c for c in df.columns if c != key], "请选择值字段")
        cfg = dp.TransformationConfig(
            mode="row_to_column", delimiter=delimiter, connector=connector,
            prefix=prefix, suffix=suffix, key_column=key, value_column=value)
        result = dp.row_to_column(df, cfg)
        operation = "行转列"
    else:
        columns = choose_multi_columns(list(df.columns), "请选择要转换的字段", allow_all=True)
        mark = _pick_from_options("请选择文本标记方式", MARK_OPTIONS)
        cfg = dp.TransformationConfig(
            mode="column_to_row", delimiter=delimiter, connector=connector,
            prefix=prefix, suffix=suffix, text_mark_mode=mark)
        result = dp.column_to_row(df, columns, cfg)
        operation = "列转行"
    _offer_result(session, result, operation)


def _mapping_replace(session):
    df = session.require_data()
    path = ask("请输入映射表路径（.xlsx/.xls/.csv，第一行为表头，前两列为原值、新值）: ")
    mapping = dp.load_mapping_file(path)
    col = choose_column(list(df.columns), "请选择要替换的字段")
    matched = int(df[col].dropna().astype(str).isin(list(mapping.keys())).sum())
    print_info(f"映射表共 {len(mapping)} 条，字段中匹配到 {matched} 个取值。")
    result = dp.replace_by_mapping(df, col, mapping)
    _offer_result(session, result, "枚举值替换")


def _numeric_format(session):
    df = session.require_data()
    names = _require_columns(data_loader.columns_of_type(df, "numerical"), "数值型字段")
    col = choose_column(names, "请选择数值字段")
    fmt = _pick_from_options("请选择数值格式", NUMBER_OPTIONS)
    if fmt is None:
        print_info("未选择任何格式化操作。")
        return
    places = ask_int("请输入小数位数（0-10）", 0, 10, default=2)
    result = dp.format_numeric(df, col, places, fmt)
    _offer_result(session, result, "数值格式化")


def _date_standardize(session):
    df = session.require_data()
    names = _require_columns(data_loader.columns_of_type(df, "date"), "日期型字段")
    col = choose_column(names, "请选择日期字段")
    fmt = _ask_date_format(allow_skip=False)
    result = dp.standardize_dates(df, col, fmt)
    _offer_result(session, result, "日期标准化")


def _string_process(session):
    df = session.require_data()
    names = _require_columns(data_loader.columns_of_type(df, "categorical"), "分类型字段")
    col = choose_column(names, "请选择字符串字段")
    mode = _pick_from_options("请选择字符串处理方式", STRING_OPTIONS[1:])
    result = dp.process_strings(df, col, mode)
    _offer_result(session, result, "字符串处理")


def _reset_data(session):
    session.reset_data()
    print_info("已恢复为导入时的原始数据。")


# ---------------------------------------------------------------- 3. 数据内容清洗

def menu_data_clean(session):
    run_submenu(session, "数据内容清洗", [
        ("缺失值统计", _missing_stats),
        ("缺失值处理（删除 / 填充）", _missing_handle),
        ("异常值检测（IQR）", _outlier_detect),
        ("异常值处理", _outlier_handle),
        ("Z-score 标准化", _zscore),
    ])


def _missing_stats(session):
    df = session.require_data()
    field_table, record_stats = dp.missing_statistics(df)
    shown = field_table.copy()
    shown["缺失率"] = shown["缺失率"].map(lambda v: f"{v:.2%}")
    print("\n[按字段统计]")
    print(shown.to_string(index=False))
    print("\n[按记录统计]")
    for key, value in record_stats.items():
        if isinstance(value, float):
            print(f"  {key}: {value:.2%}")
        else:
            print(f"  {key}: {value}")


def _missing_handle(session):
    df = session.require_data()
    idx = ask_option("缺失值处理方式", [
        "删除含缺失值的记录",
        "删除缺失率超过阈值的字段",
        "填充缺失值",
    ])
    if idx == 0:
        if ask_yes_no("是否仅检查指定字段？", default=False):
            cols = choose_multi_columns(list(df.columns), "请选择检查字段", allow_all=False)
        else:
            cols = None
        result = dp.delete_missing_records(df, cols)
        print_info(f"删除记录数：{len(df) - len(result)}")
        _offer_result(session, result, "删除缺失记录")
    elif idx == 1:
        threshold = ask_int("请输入缺失率阈值（0-100，单位 %）", 0, 100, default=50)
        result, dropped = dp.drop_fields_by_missing_rate(df, threshold / 100)
        print_info(f"被删除的字段：{', '.join(dropped) if dropped else '无'}")
        _offer_result(session, result, "删除高缺失率字段")
    else:
        col = choose_column(list(df.columns), "请选择要填充的字段")
        method = _pick_from_options("请选择填充方法", FILL_OPTIONS)
        if method is None:
            method = ask("请输入自定义填充常量: ")
        result = dp.handle_missing_values_fill(df, col, method)
        _offer_result(session, result, "缺失值填充")


def _outlier_detect(session):
    df = session.require_data()
    names = _require_columns(data_loader.columns_of_type(df, "numerical"), "数值型字段")
    col = choose_column(names, "请选择数值字段")
    lower, upper, q1, q3 = analysis.iqr_bounds(df[col])
    outliers = analysis.detect_outliers_iqr(df, col)
    print_info(f"Q1={q1:.4f}，Q3={q3:.4f}，下界={lower:.4f}，上界={upper:.4f}")
    print_info(f"检测到异常值 {len(outliers)} 条（占比 {len(outliers) / len(df):.2%}）")
    if len(outliers) > 0 and ask_yes_no("是否显示异常值记录？", default=True):
        print_table(outliers)
    if len(outliers) > 0 and ask_yes_no("是否将异常值记录保存为结果文件？", default=False):
        _save_table(session, outliers, f"{col}_异常值", "异常值检测")


def _outlier_handle(session):
    df = session.require_data()
    names = _require_columns(data_loader.columns_of_type(df, "numerical"), "数值型字段")
    col = choose_column(names, "请选择数值字段")
    handling = _pick_from_options("请选择异常值处理方式", OUTLIER_OPTIONS)
    result, count = dp.handle_outliers(df, col, handling)
    print_info(f"共检测到异常值 {count} 个。")
    _offer_result(session, result, "异常值处理")


def _zscore(session):
    df = session.require_data()
    names = _require_columns(data_loader.columns_of_type(df, "numerical"), "数值型字段")
    col = choose_column(names, "请选择数值字段")
    result, stats = dp.zscore_normalize(df, col)
    print_info(f"均值={stats['mean']:.4f}，标准差={stats['std']:.4f}，"
               f"新增字段：{col}_zscore")
    _offer_result(session, result, "Z-score标准化")


# ---------------------------------------------------------------- 4. 统计分析

def menu_analysis(session):
    run_submenu(session, "统计分析", [
        ("描述性统计", _describe),
        ("数值字段频数分布", _frequency),
        ("字段相关系数", _correlation),
    ])


def _describe(session):
    df = session.require_data()
    col = choose_column(list(df.columns), "请选择字段")
    stats = analysis.get_descriptive_stats(df, col)
    print(f"\n字段 [{col}] 的描述性统计")
    if "quartiles" in stats:
        print(f"  均值（mean）:     {stats['mean']:.4f}")
        print(f"  中位数（median）: {stats['median']:.4f}")
        print(f"  标准差（std）:    {stats['std']:.4f}")
        print(f"  极差（range）:    {stats['range']:.4f}")
        print(f"  下四分位数 25%:   {stats['quartiles']['25%']:.4f}")
        print(f"  上四分位数 75%:   {stats['quartiles']['75%']:.4f}")
    else:
        keys = list(stats["counts"].keys())
        table = pd.DataFrame({
            "取值": keys,
            "频数": [stats["counts"][k] for k in keys],
            "频率": [f"{stats['frequencies'][k]:.2%}" for k in keys],
        })
        print_table(table, max_rows=100)
        print(f"  众数（mode）:     {stats['mode']}")
        print(f"  唯一值数量:       {stats['unique_count']}")


def _frequency(session):
    df = session.require_data()
    names = _require_columns(data_loader.columns_of_type(df, "numerical"), "数值型字段")
    col = choose_column(names, "请选择数值字段")
    method = _pick_from_options("请选择分箱方法", BINNING_OPTIONS)
    bins = ask_int("请输入分箱数量（2-100）", 2, 100, default=10)
    table = analysis.frequency_distribution(df[col], method, bins)
    print_table(table, max_rows=200)
    if ask_yes_no("是否保存频数分布表？", default=False):
        _save_table(session, table, f"{col}_频数分布", "频数分布")


def _correlation(session):
    df = session.require_data()
    names = _require_columns(data_loader.columns_of_type(df, "numerical"), "数值型字段")
    if len(names) < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数。")
    cols = choose_multi_columns(names, "请选择参与计算的数值字段", allow_all=True)
    method = _pick_from_options("请选择相关系数方法", CORRELATION_OPTIONS)
    matrix = analysis.correlation_matrix(df, cols, method).round(4)
    matrix_df = matrix.reset_index().rename(columns={"index": "字段"})
    print_table(matrix_df, max_rows=100)
    if ask_yes_no("是否保存相关系数矩阵？", default=False):
        _save_table(session, matrix_df, f"相关系数_{method}", "相关系数")


# ---------------------------------------------------------------- 5. 数据拆分与导出

def menu_export(session):
    run_submenu(session, "数据拆分与导出", [
        ("按分类字段拆分并导出", _export_split),
        ("导出当前数据为 Excel", _export_current),
    ])


def _ask_string_mode():
    idx = ask_option("请选择字符串处理方式", [label for label, _ in STRING_OPTIONS])
    return STRING_OPTIONS[idx][1]


def _ask_formatting_rule(df):
    print_info("配置导出时的格式化规则（每项均可选择不处理）")
    number_format = _pick_from_options("请选择数值格式", NUMBER_OPTIONS)
    decimal_places = None
    if number_format is not None:
        decimal_places = ask_int("请输入小数位数（0-10）", 0, 10, default=2)
    date_format = _ask_date_format(allow_skip=True)
    string_mode = _ask_string_mode()
    mapping = None
    mapping_column = None
    if ask_yes_no("是否使用映射表替换枚举值？", default=False):
        path = ask("请输入映射表路径: ")
        mapping = dp.load_mapping_file(path)
        mapping_column = choose_column(list(df.columns), "请选择应用映射的字段")
    return dp.FormattingRule(
        decimal_places=decimal_places,
        number_format=number_format,
        date_format=date_format,
        string_mode=string_mode,
        mapping=mapping,
        mapping_column=mapping_column,
    )


def _export_split(session):
    df = session.require_data()
    names = _require_columns(data_loader.columns_of_type(df, "categorical"), "分类型字段")
    field = choose_column(names, "请选择拆分字段")
    rule = None
    if ask_yes_no("导出时是否应用格式化规则？", default=False):
        rule = _ask_formatting_rule(df)
    out_dir = ask("请输入输出目录（留空使用默认目录）: ", allow_empty=True) or session.output_dir
    base = ask("请输入文件名前缀（留空则不加前缀）: ", allow_empty=True)
    paths = exporter.export_split(df, field, out_dir, base, rule)
    summary = f"按字段“{field}”拆分导出 {len(paths)} 个文件至 {out_dir}"
    session.history.add("数据拆分导出", summary, session.current_sheet or "")
    print_info(summary)
    for path in paths:
        print(f"  {path}")


def _export_current(session):
    df = session.require_data()
    path = ask("请输入导出文件路径（.xlsx，留空使用默认名称）: ", allow_empty=True)
    if not path:
        path = os.path.join(session.output_dir, f"{session.current_sheet or '导出数据'}.xlsx")
    sheet_input = ask("请输入工作表名称（留空使用原名称）: ", allow_empty=True)
    sheet = exporter.sanitize_sheet_name(sheet_input or session.current_sheet or "Sheet1")
    rule = None
    if ask_yes_no("导出时是否应用格式化规则？", default=False):
        rule = _ask_formatting_rule(df)
    written = exporter.export_dataframe(df, path, sheet, rule)
    session.history.add("导出数据", f"导出至 {written}", session.current_sheet or "")
    print_info(f"已导出：{written}")


# ---------------------------------------------------------------- 6. 历史记录

def menu_history(session):
    run_submenu(session, "历史记录", [
        ("查看操作历史记录", _show_history),
        ("保存历史记录到文件", _save_history),
        ("加载历史记录文件", _load_history),
        ("查看已保存的结果文件", _show_result),
        ("清空当前历史记录", _clear_history),
    ])


def _show_history(session):
    entries = session.history.entries
    if not entries:
        print_info("暂无操作历史记录。")
        return
    table = pd.DataFrame([
        {"序号": i, "时间": e.timestamp, "操作": e.operation_type,
         "工作表": e.worksheet, "结果摘要": e.result_summary}
        for i, e in enumerate(entries, 1)
    ])
    print_table(table, max_rows=100)


def _save_history(session):
    default_path = os.path.join(session.output_dir, "history.json")
    path = ask(f"请输入保存路径（留空默认为 {default_path}）: ", allow_empty=True) or default_path
    count = session.history.save(path)
    print_info(f"已保存 {count} 条历史记录至 {path}")


def _load_history(session):
    path = ask("请输入历史记录文件路径（.json）: ")
    count = session.history.load(path)
    print_info(f"已加载 {count} 条历史记录。")


def _show_result(session):
    folder = session.output_dir
    files = []
    if os.path.isdir(folder):
        files = sorted(f for f in os.listdir(folder) if f.lower().endswith(".csv"))
    if not files:
        print_info("输出目录中没有已保存的结果文件。")
        return
    idx = ask_option("已保存的结果文件", files)
    df = load_result(os.path.join(folder, files[idx]))
    print_table(df, max_rows=100)


def _clear_history(session):
    if ask_yes_no("确认清空当前全部历史记录？", default=False):
        session.history.clear()
        print_info("历史记录已清空。")
