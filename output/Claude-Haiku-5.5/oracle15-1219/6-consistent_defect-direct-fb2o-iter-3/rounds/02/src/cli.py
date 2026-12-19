"""命令行交互界面：主菜单、各功能模块的交互流程与状态联动。"""

import json
import os

import pandas as pd

from analysis import (
    add_zscore_column,
    correlation_matrix,
    detect_outliers_iqr,
    detect_outliers_zscore,
    frequency_distribution,
    get_descriptive_stats,
    handle_outliers,
    iqr_bounds,
)
from data_import import (
    build_metadata,
    dataset_missing_ratio,
    list_sheet_names,
    load_sheets,
    validate_file_path,
)
from data_processor import (
    column_to_row,
    delete_missing_records,
    format_numeric_columns,
    handle_missing_values_fill,
    missing_record_statistics,
    parse_mapping_text,
    process_strings,
    replace_enum_values,
    row_to_column,
    standardize_dates,
)
from data_splitting import export_csv_files, export_split_excel, split_by_column
from state import AppState, to_jsonable
from utils import (
    MODULE_COUNT,
    ModuleSwitch,
    ask_option,
    input_float,
    input_index_list,
    input_int,
    input_nonempty,
    input_text,
    input_yes_no,
    is_numeric_series,
    menu_choice,
    numeric_columns,
    print_dataframe,
    safe_input,
    sanitize_filename,
    select_columns,
)

MODULE_LABELS = [
    "数据导入",
    "数据格式操作",
    "数据内容清洗",
    "统计分析",
    "数据拆分与导出",
    "历史记录查看与管理",
]

ALL_DELIMITER_OPTIONS = [
    (",", "逗号 ,"),
    (";", "分号 ;"),
    ("\t", "制表符"),
    ("|", "竖线 |"),
    (" ", "空格"),
    ("\n", "换行符"),
]
CSV_DELIMITER_OPTIONS = [
    (",", "逗号 ,"),
    (";", "分号 ;"),
    ("\t", "制表符"),
    ("|", "竖线 |"),
]
MARK_OPTIONS = [
    ("none", "不加文本标记"),
    ("single", "单引号 '"),
    ("double", "双引号 \""),
]
ENCODING_OPTIONS = [
    ("utf-8-sig", "UTF-8（带BOM，Excel兼容）"),
    ("utf-8", "UTF-8"),
    ("gbk", "GBK"),
]
STRING_OPTIONS = [
    ("upper", "转大写"),
    ("lower", "转小写"),
    ("title", "首字母大写"),
    ("strip", "去除首尾空格"),
    ("remove_spaces", "去除全部空白字符"),
    ("filter_special", "过滤特殊字符（保留中英文和数字）"),
]


# ---------------------------------------------------------------- 通用辅助

def _require_data(state):
    if not state.has_data():
        print("提示：当前没有可用数据，请先在“数据导入”模块导入数据。")
        return False
    return True


def _run_menu(state, title, actions):
    """通用子菜单循环。actions 为 [(标签, 处理函数), ...]。"""
    labels = [label for label, _ in actions]
    while True:
        choice = menu_choice(title, labels)
        if choice is None:
            return
        try:
            actions[choice - 1][1](state)
        except ModuleSwitch:
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")


def _print_shape(df):
    print(f"数据规模：{df.shape[0]} 行 × {df.shape[1]} 列")


def _print_result(result):
    if isinstance(result, pd.DataFrame):
        print_dataframe(result, max_rows=30)
    elif result is None:
        print("（无结果数据）")
    else:
        print(json.dumps(to_jsonable(result), ensure_ascii=False, indent=2))


def _result_kind(result):
    if result is None:
        return "无"
    if isinstance(result, pd.DataFrame):
        return "表格"
    return "统计/字典"


def _finish_transform(state, operation, description, result):
    state.record(operation, description, result)
    print(f"转换结果已记录到历史记录（编号 {len(state.history)}）。")
    if input_yes_no("是否将转换结果设为当前数据集？", default=False):
        state.set_current(f"{operation}结果", result)
        print("已将转换结果设为当前数据集。")


# ---------------------------------------------------------------- 数据导入

def _menu_import(state):
    _run_menu(state, "数据导入", [
        ("选择Excel文件并导入工作表（支持多选）", _import_selected),
        ("批量导入全部工作表", _import_all),
        ("合并导入全部工作表（追加“来源工作表”列）", _import_merged),
        ("查看当前数据元数据", _show_metadata),
        ("数据预览（前N行）", _preview_data),
        ("切换当前工作表", _switch_sheet),
    ])


def _open_workbook_file(state):
    path = validate_file_path(input_nonempty("请输入Excel文件路径（.xlsx/.xls）: "))
    names = list_sheet_names(path)
    state.source_path = path
    state.sheet_names = names
    print(f"已识别文件，共包含 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    return path, names


def _load_into_state(state, path, selected):
    book = load_sheets(path, selected)
    state.workbook = book
    first = selected[0]
    state.set_current(first, book[first].copy())
    print(f"已导入 {len(selected)} 个工作表，当前工作表为“{first}”。")
    _print_shape(state.current_df)


def _import_selected(state):
    path, names = _open_workbook_file(state)
    indexes = input_index_list(f"请输入要导入的工作表编号（多个用逗号分隔，1-{len(names)}）: ", len(names))
    _load_into_state(state, path, [names[i - 1] for i in indexes])


def _import_all(state):
    path, names = _open_workbook_file(state)
    _load_into_state(state, path, names)


def _import_merged(state):
    path, names = _open_workbook_file(state)
    book = load_sheets(path, names)
    frames = [book[name].assign(**{"来源工作表": name}) for name in names]
    merged = pd.concat(frames, ignore_index=True)
    state.workbook = book
    state.set_current("合并数据", merged)
    print("已合并导入全部工作表。")
    _print_shape(merged)


def _show_metadata(state):
    if not _require_data(state):
        return
    df = state.current_df
    print(f"当前工作表：{state.current_name}")
    _print_shape(df)
    print(f"数据集缺失值比例：{dataset_missing_ratio(df):.2%}")
    print_dataframe(build_metadata(df))


def _preview_data(state):
    if not _require_data(state):
        return
    n = input_int("请输入预览行数（默认10）: ", 1, 1000, default=10)
    print_dataframe(state.current_df, max_rows=n)


def _switch_sheet(state):
    if not state.workbook:
        print("提示：当前没有已导入的工作表。")
        return
    names = list(state.workbook.keys())
    print("可选工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    idx = input_int(f"请选择工作表编号（1-{len(names)}）: ", 1, len(names))
    name = names[idx - 1]
    state.set_current(name, state.workbook[name].copy())
    print(f"已切换到工作表“{name}”。")
    _print_shape(state.current_df)


# ---------------------------------------------------------------- 数据格式操作

def _menu_format(state):
    _run_menu(state, "数据格式操作", [
        ("行转列（按聚合键合并值字段）", _action_row_to_column),
        ("列转行（逐行合并，逗号分隔）", _action_column_to_row),
        ("枚举值替换（原值=新值）", _action_enum_replace),
        ("数值格式化（小数位/百分比/科学计数法）", _action_numeric_format),
        ("日期标准化（ISO 8601）", _action_date_standardize),
        ("字符串处理", _action_string_process),
        ("设置导出格式规则", _action_set_export_rules),
    ])


def _action_row_to_column(state):
    if not _require_data(state):
        return
    df = state.current_df
    cols = list(df.columns)
    key = select_columns(cols, "请选择聚合键字段", multiple=False)[0]
    value = select_columns([c for c in cols if c != key], "请选择值字段", multiple=False)[0]
    delimiter = ask_option("请选择分隔符", ALL_DELIMITER_OPTIONS, default_index=0)
    connector = input_text("请输入中间连接符（可留空）: ")
    prefix = input_text("请输入前缀文本（可留空）: ")
    suffix = input_text("请输入后缀文本（可留空）: ")
    result = row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    print("转换结果预览：")
    print_dataframe(result, max_rows=30)
    _finish_transform(state, "行转列", f"聚合键={key}，值字段={value}，分隔符={delimiter!r}", result)


def _action_column_to_row(state):
    if not _require_data(state):
        return
    df = state.current_df
    cols = select_columns(list(df.columns), "请选择要合并的字段", multiple=True)
    connector = input_text("请输入中间连接符（可留空）: ")
    prefix = input_text("请输入前缀文本（可留空）: ")
    suffix = input_text("请输入后缀文本（可留空）: ")
    mark = ask_option("请选择文本标记方式", MARK_OPTIONS, default_index=0)
    result = column_to_row(df, cols, connector, prefix, suffix, mark)
    print("转换结果预览：")
    print_dataframe(result, max_rows=30)
    _finish_transform(state, "列转行", f"字段={cols}，标记={mark}", result)


def _action_enum_replace(state):
    if not _require_data(state):
        return
    df = state.current_df
    cols = select_columns(list(df.columns), "请选择要替换枚举值的字段", multiple=True)
    print("请输入映射规则，格式为 原值=新值，多组之间用英文逗号分隔，例如：男=M,女=F")
    mapping = parse_mapping_text(input_nonempty("映射规则: "))
    result = replace_enum_values(df, cols, mapping)
    state.update_current(result, "枚举值替换", f"字段={cols}，映射={mapping}")
    print(f"枚举值替换完成，映射规则：{mapping}")


def _action_numeric_format(state):
    if not _require_data(state):
        return
    df = state.current_df
    cols = select_columns(numeric_columns(df), "请选择数值型字段", multiple=True)
    decimals = input_int("请输入保留小数位数（0-10，默认2）: ", 0, 10, default=2)
    mode = ask_option(
        "请选择数值格式",
        [("decimal", "普通小数（保留指定小数位）"), ("percent", "百分比"), ("scientific", "科学计数法")],
        default_index=0,
    )
    result = format_numeric_columns(df, cols, decimals, mode)
    state.update_current(result, "数值格式化", f"字段={cols}，小数位={decimals}，模式={mode}")
    print("数值格式化完成。")


def _action_date_standardize(state):
    if not _require_data(state):
        return
    df = state.current_df
    cols = select_columns(list(df.columns), "请选择日期字段", multiple=True)
    with_time = input_yes_no("是否保留时间部分（ISO 8601 日期时间格式）？", default=False)
    result = standardize_dates(df, cols, with_time)
    state.update_current(result, "日期标准化", f"字段={cols}，含时间={with_time}")
    print("日期标准化完成。")


def _action_string_process(state):
    if not _require_data(state):
        return
    df = state.current_df
    text_cols = [c for c in df.columns if not is_numeric_series(df[c])]
    cols = select_columns(text_cols, "请选择字符串字段", multiple=True)
    mode = ask_option("请选择字符串处理方式", STRING_OPTIONS, default_index=0)
    result = process_strings(df, cols, mode)
    state.update_current(result, "字符串处理", f"字段={cols}，模式={mode}")
    print("字符串处理完成。")


def _action_set_export_rules(state):
    if not _require_data(state):
        return
    df = state.current_df
    rules = dict(state.format_rules)
    print("当前导出格式规则：")
    print(json.dumps(to_jsonable(rules), ensure_ascii=False, indent=2))

    if input_yes_no("是否对数值字段设置小数位格式化？", default=rules.get("decimals") is not None):
        rules["decimals"] = input_int("请输入小数位数（0-10）: ", 0, 10, default=2)
    else:
        rules["decimals"] = None

    date_cols = select_columns(
        list(df.columns), "请选择需要ISO 8601日期标准化的字段（留空表示不设置）",
        multiple=True, allow_empty=True,
    )
    rules["date_columns"] = date_cols
    rules["date_with_time"] = input_yes_no("导出日期是否包含时间部分？", default=False) if date_cols else False

    text_cols = [c for c in df.columns if not is_numeric_series(df[c])]
    string_cols = []
    mode = None
    if text_cols:
        string_cols = select_columns(
            text_cols, "请选择需要字符串处理的字段（留空表示不设置）",
            multiple=True, allow_empty=True,
        )
    if string_cols:
        mode = ask_option("请选择字符串处理方式", STRING_OPTIONS, default_index=0)
    rules["string_columns"] = string_cols
    rules["string_mode"] = mode

    state.format_rules = rules
    print("导出格式规则已更新，将在拆分导出时生效（可选择应用）。")


# ---------------------------------------------------------------- 数据内容清洗

def _menu_cleaning(state):
    _run_menu(state, "数据内容清洗", [
        ("缺失值统计（按记录维度）", _action_missing_stats),
        ("删除缺失值记录", _action_delete_missing),
        ("填充缺失值（众数适用于所有字段；均值/中位数/自定义值仅适用于数值型字段）", _action_fill_missing),
        ("IQR异常值检测", _action_iqr_detect),
        ("Z-score异常值检测（需指定阈值）", _action_zscore_detect),
        ("异常值处理（标记/中位数替换/截断/删除）", _action_outlier_handle),
        ("Z-score标准化转换", _action_zscore_convert),
    ])


def _action_missing_stats(state):
    if not _require_data(state):
        return
    stats = missing_record_statistics(state.current_df)
    for key, value in stats.items():
        if key == "含缺失值记录比例":
            print(f"{key}：{value:.2%}")
        else:
            print(f"{key}：{value}")
    state.record("缺失值统计", f"记录维度统计，工作表={state.current_name}", stats)


def _action_delete_missing(state):
    if not _require_data(state):
        return
    df = state.current_df
    mode = ask_option(
        "请选择删除范围",
        [("any", "任一字段为空即删除该记录"), ("subset", "仅考虑指定字段的缺失情况")],
        default_index=0,
    )
    subset = None
    if mode == "subset":
        subset = select_columns(list(df.columns), "请选择参与判断的字段", multiple=True)
    before = len(df)
    result = delete_missing_records(df, subset)
    state.update_current(result, "删除缺失值记录", f"删除前 {before} 行，删除后 {len(result)} 行，范围={mode}")
    print(f"删除完成：删除前 {before} 行，删除后 {len(result)} 行。")


def _action_fill_missing(state):
    if not _require_data(state):
        return
    df = state.current_df
    col = select_columns(list(df.columns), "请选择要填充的字段", multiple=False)[0]
    if df[col].isna().sum() == 0:
        print("提示：该字段不存在缺失值，无需填充。")
        return
    method = ask_option(
        "请选择填充方式",
        [
            ("mode", "众数（适用于所有字段）"),
            ("mean", "均值（仅数值型字段）"),
            ("median", "中位数（仅数值型字段）"),
            ("custom", "自定义值（仅数值型字段）"),
        ],
        default_index=0,
    )
    if method == "custom":
        value = input_float("请输入自定义填充数值: ")
        method = f"custom:{value}"
    result = handle_missing_values_fill(df, col, method)
    state.update_current(result, "缺失值填充", f"字段={col}，方式={method}")
    print("缺失值填充完成。")


def _action_iqr_detect(state):
    if not _require_data(state):
        return
    df = state.current_df
    col = select_columns(numeric_columns(df), "请选择数值型字段", multiple=False)[0]
    lower, upper = iqr_bounds(df[col])
    outliers = detect_outliers_iqr(df, col)
    print(f"IQR 边界：[{lower:.4f}, {upper:.4f}]，异常记录数：{len(outliers)}")
    print_dataframe(outliers, max_rows=20)
    state.record("IQR异常值检测", f"字段={col}，异常记录数={len(outliers)}", outliers)


def _action_zscore_detect(state):
    if not _require_data(state):
        return
    df = state.current_df
    col = select_columns(numeric_columns(df), "请选择数值型字段", multiple=False)[0]
    threshold = input_float("请输入Z-score阈值（大于0，如3）: ", min_value=1e-9, default=3.0)
    outliers = detect_outliers_zscore(df, col, threshold)
    print(f"|Z| > {threshold} 的异常记录数：{len(outliers)}")
    print_dataframe(outliers, max_rows=20)
    state.record("Z-score异常值检测", f"字段={col}，阈值={threshold}，异常记录数={len(outliers)}", outliers)


def _action_outlier_handle(state):
    if not _require_data(state):
        return
    df = state.current_df
    col = select_columns(numeric_columns(df), "请选择数值型字段", multiple=False)[0]
    method = ask_option("请选择检测方法", [("iqr", "IQR算法"), ("zscore", "Z-score算法")], default_index=0)
    threshold = 3.0
    if method == "zscore":
        threshold = input_float("请输入Z-score阈值（大于0，默认3）: ", min_value=1e-9, default=3.0)
    action = ask_option(
        "请选择处理方式",
        [
            ("mark", "标记异常值（新增标记列）"),
            ("median", "替换为非异常值的中位数"),
            ("clip", "截断至边界值"),
            ("delete", "删除异常记录"),
        ],
        default_index=0,
    )
    result = handle_outliers(df, col, method, action, threshold)
    state.update_current(result, "异常值处理", f"字段={col}，检测={method}，处理={action}，阈值={threshold}")
    print("异常值处理完成。")


def _action_zscore_convert(state):
    if not _require_data(state):
        return
    df = state.current_df
    col = select_columns(numeric_columns(df), "请选择数值型字段", multiple=False)[0]
    result = add_zscore_column(df, col)
    state.update_current(result, "Z-score标准化", f"字段={col}，新增列={col}_zscore")
    print(f"Z-score 标准化完成，已新增列“{col}_zscore”。")


# ---------------------------------------------------------------- 统计分析

def _menu_analysis(state):
    _run_menu(state, "统计分析", [
        ("描述性统计", _action_descriptive),
        ("数据分布分析（频数分布表）", _action_distribution),
        ("相关系数分析", _action_correlation),
    ])


def _action_descriptive(state):
    if not _require_data(state):
        return
    df = state.current_df
    col = select_columns(list(df.columns), "请选择要统计的字段", multiple=False)[0]
    stats = get_descriptive_stats(df, col)
    if is_numeric_series(df[col]):
        print(f"字段“{col}”（数值字段）描述性统计：")
        print(f"  均值：{stats['mean']:.6g}")
        print(f"  中位数：{stats['median']:.6g}")
        print(f"  标准差：{stats['std']:.6g}")
        print(f"  极差：{stats['range']:.6g}")
        print(f"  25%分位数：{stats['quartiles']['25%']:.6g}")
        print(f"  75%分位数：{stats['quartiles']['75%']:.6g}")
    else:
        print(f"字段“{col}”（分类字段）描述性统计：")
        print(f"  唯一值个数：{stats['unique_count']}")
        print(f"  众数：{stats['mode']}")
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [stats["frequencies"][k] for k in stats["counts"].keys()],
        })
        print_dataframe(table, max_rows=50)
    state.record("描述性统计", f"字段={col}", stats)


def _action_distribution(state):
    if not _require_data(state):
        return
    df = state.current_df
    col = select_columns(numeric_columns(df), "请选择数值型字段", multiple=False)[0]
    bins = input_int("请输入分箱数（2-100，默认10）: ", 2, 100, default=10)
    method = ask_option("请选择分箱方式", [("width", "等宽分箱"), ("frequency", "等频分箱")], default_index=0)
    table = frequency_distribution(df, col, bins, method)
    print_dataframe(table)
    state.record("频数分布", f"字段={col}，分箱数={bins}，方式={method}", table)


def _action_correlation(state):
    if not _require_data(state):
        return
    df = state.current_df
    candidates = numeric_columns(df)
    cols = select_columns(
        candidates, "请选择参与计算的数值型字段（多个用逗号分隔，留空表示全部数值字段）",
        multiple=True, allow_empty=True,
    )
    method = ask_option("请选择相关系数方法", [("pearson", "Pearson"), ("spearman", "Spearman")], default_index=0)
    corr = correlation_matrix(df, cols or None, method)
    print(corr.to_string(float_format=lambda x: f"{x:.4f}"))
    table = corr.copy()
    table.insert(0, "字段", table.index)
    table = table.reset_index(drop=True)
    state.record("相关系数分析", f"方法={method}，字段={list(corr.columns)}", table)


# ---------------------------------------------------------------- 数据拆分与导出

def _menu_split(state):
    _run_menu(state, "数据拆分与导出", [
        ("按分类字段拆分并导出为Excel文件（每组一个文件）", _action_split_excel),
        ("批量导出为CSV文件", _action_export_csv),
    ])


def _output_dir():
    raw = safe_input("请输入输出目录（留空默认 output）: ").strip()
    return raw or "output"


def _action_split_excel(state):
    if not _require_data(state):
        return
    df = state.current_df
    col = select_columns(list(df.columns), "请选择拆分字段（分类字段）", multiple=False)[0]
    groups = split_by_column(df, col)
    use_rules = input_yes_no("是否应用已配置的导出格式规则？", default=False)
    rules = state.format_rules if use_rules else None
    out_dir = _output_dir()
    base = sanitize_filename(state.current_name or "数据")
    records = export_split_excel(groups, out_dir, base, rules)
    rec_df = pd.DataFrame(records)
    print(f"共导出 {len(records)} 个Excel文件，输出目录：{os.path.abspath(out_dir)}")
    print_dataframe(rec_df)
    state.record("按字段拆分导出Excel", f"拆分字段={col}，文件数={len(records)}，输出目录={out_dir}", rec_df)


def _action_export_csv(state):
    if not _require_data(state):
        return
    df = state.current_df
    mode = ask_option(
        "请选择导出方式",
        [("whole", "整体导出为单个CSV文件"), ("split", "按分类字段拆分后批量导出")],
        default_index=0,
    )
    if mode == "split":
        col = select_columns(list(df.columns), "请选择拆分字段（分类字段）", multiple=False)[0]
        groups = split_by_column(df, col)
    else:
        groups = {"全部数据": df}
    delimiter = ask_option("请选择分隔符", CSV_DELIMITER_OPTIONS, default_index=0)
    encoding = ask_option("请选择文件编码", ENCODING_OPTIONS, default_index=0)
    use_rules = input_yes_no("是否应用已配置的导出格式规则？", default=False)
    rules = state.format_rules if use_rules else None
    out_dir = _output_dir()
    base = sanitize_filename(state.current_name or "数据")
    records = export_csv_files(groups, out_dir, base, delimiter, encoding, rules)
    rec_df = pd.DataFrame(records)
    print(f"共导出 {len(records)} 个CSV文件，输出目录：{os.path.abspath(out_dir)}")
    print_dataframe(rec_df)
    state.record("批量导出CSV", f"文件数={len(records)}，分隔符={delimiter!r}，编码={encoding}", rec_df)


# ---------------------------------------------------------------- 历史记录

def _menu_history(state):
    _run_menu(state, "历史记录查看与管理", [
        ("查看历史记录列表", _history_list),
        ("查看某条历史结果", _history_view),
        ("保存历史记录到目录", _history_save),
        ("从目录加载历史记录", _history_load),
    ])


def _history_list(state):
    entries = state.history.entries()
    if not entries:
        print("暂无历史记录。")
        return
    table = pd.DataFrame([
        {
            "编号": e["id"],
            "时间": e["time"],
            "操作": e["operation"],
            "说明": e["description"],
            "结果类型": _result_kind(e["result"]),
        }
        for e in entries
    ])
    print_dataframe(table)


def _history_view(state):
    entries = state.history.entries()
    if not entries:
        print("暂无历史记录。")
        return
    entry_id = input_int("请输入历史记录编号: ", 1, max(e["id"] for e in entries))
    entry = state.history.get(entry_id)
    if entry is None:
        print("输入错误：该编号不存在。")
        return
    print(f"[{entry['id']}] {entry['time']} {entry['operation']}：{entry['description']}")
    _print_result(entry["result"])


def _history_save(state):
    folder = safe_input("请输入保存目录（留空默认 history_records）: ").strip() or "history_records"
    count = state.history.save(folder)
    print(f"已保存 {count} 条历史记录到：{os.path.abspath(folder)}")


def _history_load(state):
    folder = input_nonempty("请输入历史记录所在目录: ")
    count = state.history.load(folder)
    print(f"已加载 {count} 条历史记录。")


# ---------------------------------------------------------------- 主菜单

def main_menu_choice():
    print("\n==== 主菜单 ====")
    for i, label in enumerate(MODULE_LABELS, 1):
        print(f"  {i}. {label}")
    print("  0. 退出程序")
    while True:
        raw = safe_input("请输入功能编号: ").strip()
        if raw.isdigit() and 0 <= int(raw) <= MODULE_COUNT:
            return int(raw)
        print(f"输入错误：请输入 0 至 {MODULE_COUNT} 之间的编号。")


MODULE_HANDLERS = {
    1: _menu_import,
    2: _menu_format,
    3: _menu_cleaning,
    4: _menu_analysis,
    5: _menu_split,
    6: _menu_history,
}


def run():
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具。")
    print("提示：在任一子菜单中输入 @编号（如 @3）可直接切换到对应功能模块。")
    while True:
        choice = main_menu_choice()
        if choice == 0:
            print("感谢使用，再见！")
            return
        target = choice
        while target is not None:
            handler = MODULE_HANDLERS[target]
            try:
                handler(state)
                target = None
            except ModuleSwitch as switch:
                target = switch.target
