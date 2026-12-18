"""交互式命令行菜单：主菜单、各功能子菜单及其交互流程。"""

import os

import pandas as pd

import analysis
import data_processor as dp
import exporter
from app_state import AppState
from cli_utils import (
    ExitRequest,
    JumpRequest,
    ask_column,
    ask_columns,
    ask_float,
    ask_int,
    ask_option,
    ask_path,
    ask_text,
    ask_yes_no,
    prompt,
    print_error,
    print_info,
    print_title,
    show_table,
)


# ---------------------------------------------------------------------------
# 通用辅助
# ---------------------------------------------------------------------------

def _require_data(state):
    if not state.has_data:
        raise ValueError("当前没有可用数据，请先通过『数据导入与元数据解析』导入Excel文件。")


def _friendly_message(exc):
    if isinstance(exc, ImportError):
        return "读取该文件需要额外依赖（如 .xls 文件需要安装 xlrd 库），或请改用 .xlsx 格式。"
    if isinstance(exc, KeyError):
        return f"操作失败: 找不到对应的键 {exc}"
    return f"操作失败: {exc}"


def _run_handler(handler, state):
    try:
        handler(state)
    except (JumpRequest, ExitRequest):
        raise
    except Exception as exc:  # noqa: BLE001 - 统一转为中文提示，保证程序不崩溃
        print_error(_friendly_message(exc))


def run_menu(title, items, state):
    """通用子菜单循环。items 为 [(菜单名, 处理函数)]；输入 0 返回上一级。"""
    while True:
        print_title(title)
        for i, (label, _) in enumerate(items, 1):
            print(f"  {i}. {label}")
        print("  0. 返回上一级")
        print("  提示: 输入 @编号 可直接跳转到主菜单功能（如 @3）；输入 q 退出程序。")
        choice = prompt("请选择功能编号: ")
        if choice == "0":
            return
        if choice.lower() == "q":
            raise ExitRequest()
        if not choice.isdigit() or not 1 <= int(choice) <= len(items):
            print_error("无效的菜单编号，请重新输入。")
            continue
        _run_handler(items[int(choice) - 1][1], state)


def _commit(state, new_df, operation):
    """预览处理结果，确认后应用到当前工作表并记录历史。"""
    new_df = new_df.reset_index(drop=True)
    print_info(f"处理结果预览（共 {len(new_df)} 行，{new_df.shape[1]} 列，前10行）:")
    show_table(new_df.head(10))
    if ask_yes_no("是否将结果应用到当前工作表?", default=True):
        state.set_data(new_df)
        state.record(operation, "")
        print_info("已应用到当前工作表。")
    else:
        print_info("已取消，数据未修改。")


def _offer_save(state, table, operation):
    """询问是否将结果保存到历史记录（results 目录）。"""
    if ask_yes_no("是否将该结果保存到历史记录(results目录)?", default=False):
        fmt = ask_option("请选择保存格式", [("xlsx", "Excel (.xlsx)"), ("csv", "CSV")], default="xlsx")
        path = state.save_result(table, operation, fmt)
        state.record(operation, path)
        print_info(f"结果已保存: {path}")


def _ask_delimiter():
    return ask_option("请选择分隔符", [(",", "逗号 ,"), (";", "分号 ;"), ("\t", "制表符 Tab")], default=",")


def _ask_encoding():
    encoding = ask_option("请选择文件编码", [
        ("utf-8-sig", "UTF-8（带BOM，Excel兼容）"),
        ("utf-8", "UTF-8"),
        ("gbk", "GBK"),
        ("custom", "自定义编码"),
    ], default="utf-8-sig")
    if encoding == "custom":
        encoding = ask_text("请输入编码名称(如 utf-16)")
    exporter.check_encoding(encoding)
    return encoding


def _status_line(state):
    if not state.has_data:
        return "当前状态: 未导入数据"
    df = state.data
    return (f"当前文件: {os.path.basename(state.file_path)} | 工作表: {state.current_sheet} | "
            f"{len(df)} 行 × {df.shape[1]} 列")


# ---------------------------------------------------------------------------
# 1. 数据导入与元数据
# ---------------------------------------------------------------------------

def _ask_sheet_selection(sheet_names):
    while True:
        raw = prompt("请输入要导入的工作表编号(逗号分隔，直接回车表示全部): ")
        if raw == "":
            return list(sheet_names)
        try:
            indexes = [int(x) for x in raw.replace("，", ",").split(",") if x.strip()]
        except ValueError:
            print_error("请输入以逗号分隔的数字编号。")
            continue
        if not indexes or any(not 1 <= i <= len(sheet_names) for i in indexes):
            print_error("工作表编号超出范围，请重新输入。")
            continue
        return [sheet_names[i - 1] for i in dict.fromkeys(indexes)]


def _import_file(state):
    path = ask_path("请输入Excel文件路径(.xlsx/.xls)")
    sheet_names = dp.get_sheet_names(path)
    print_info(f"共检测到 {len(sheet_names)} 个工作表:")
    for i, name in enumerate(sheet_names, 1):
        print(f"  {i}. {name}")
    mode = ask_option("请选择导入方式", [("single", "导入单个工作表"), ("batch", "批量导入多个工作表")],
                      default="single")
    if mode == "single":
        index = ask_int("请输入工作表编号", min_value=1, max_value=len(sheet_names))
        selected = [sheet_names[index - 1]]
    else:
        selected = _ask_sheet_selection(sheet_names)
    frames = dp.read_sheets(path, selected)
    state.load_sheets(path, frames)
    for name in selected:
        print_info(f"已导入工作表 '{name}'：{len(frames[name])} 行，{frames[name].shape[1]} 列")
    print_info(f"当前工作表: {state.current_sheet}")
    state.record("数据导入", path)


def _switch_sheet(state):
    names = list(state.working)
    if not names:
        raise ValueError("尚未导入任何工作表。")
    chosen = ask_option("请选择当前工作表", [(n, n) for n in names], default=state.current_sheet)
    state.current_sheet = chosen
    print_info(f"当前工作表已切换为: {chosen}")


def _show_metadata(state):
    _require_data(state)
    meta = dp.get_metadata(state.data)
    print_info("数据元数据（字段名、数据类型、缺失情况）:")
    show_table(meta)


def _preview(state):
    _require_data(state)
    n = ask_int("请输入预览行数", default=10, min_value=1, max_value=10000)
    show_table(dp.preview_rows(state.data, n))


def _restore_original(state):
    _require_data(state)
    if ask_yes_no("确认恢复当前工作表为原始数据（已有处理结果将丢失）?", default=False):
        state.restore_current()
        state.record("恢复原始数据", "")
        print_info("已恢复为原始数据。")


def import_menu(state):
    run_menu("数据导入与元数据解析", [
        ("导入Excel文件（单表 / 批量）", _import_file),
        ("切换当前工作表", _switch_sheet),
        ("查看数据元数据", _show_metadata),
        ("数据预览", _preview),
        ("恢复当前工作表原始数据", _restore_original),
    ], state)


# ---------------------------------------------------------------------------
# 2. 数据格式操作
# ---------------------------------------------------------------------------

def _ask_text_mark():
    return ask_option("请选择文本标记模式", [
        ("none", "无标记"), ("single", "单引号 '"), ("double", '双引号 "'),
    ], default="none")


def _row_to_column(state):
    _require_data(state)
    df = state.data
    key = ask_column(df, "请选择聚合键字段(编号或名称)")
    others = [c for c in df.columns if c != key]
    values = []
    if others:
        values = ask_columns(df, "请选择值字段(逗号分隔，回车表示除聚合键外全部字段)", allow_empty=True)
    connector = ask_text("请输入中间连接符(输入'无'表示无连接符)", default=",")
    prefix = ask_text("请输入前缀文本(输入'无'表示无前缀)", default="无", allow_empty=True)
    suffix = ask_text("请输入后缀文本(输入'无'表示无后缀)", default="无", allow_empty=True)
    mark = _ask_text_mark()
    result = dp.row_to_column(df, key, values or None, connector, prefix, suffix, mark)
    _commit(state, result, "行转列")


def _column_to_row(state):
    _require_data(state)
    df = state.data
    col = ask_column(df, "请选择需要按分隔符拆分的字段(编号或名称)")
    delimiter = ask_option("请选择分隔符(自动识别将根据内容选择最常见的分隔符)", [
        ("auto", "自动识别"), (",", "逗号 ,"), (";", "分号 ;"), (" ", "空格"), ("\t", "制表符 Tab"),
    ], default="auto")
    if delimiter == "auto":
        delimiter = None
    prefix = ask_text("请输入前缀文本(输入'无'表示无前缀)", default="无", allow_empty=True)
    suffix = ask_text("请输入后缀文本(输入'无'表示无后缀)", default="无", allow_empty=True)
    mark = _ask_text_mark()
    if delimiter is None:
        print_info(f"自动识别分隔符: {dp.DELIMITER_OPTIONS.get(dp.detect_delimiter(df[col]), '')}")
    result = dp.column_to_row(df, col, delimiter, prefix, suffix, mark)
    _commit(state, result, "列转行")


def _transform_menu(state):
    run_menu("行列转换", [
        ("行转列（按聚合键汇总）", _row_to_column),
        ("列转行（按分隔符逐行拆分）", _column_to_row),
    ], state)


def _mapping_replace(state):
    _require_data(state)
    df = state.data
    path = ask_path("请输入映射表文件路径(第一列为原值，第二列为替换值，支持csv/xlsx)")
    mapping = dp.load_mapping_table(path)
    col = ask_column(df, "请选择需要替换枚举值的字段(编号或名称)")
    print_info(f"映射表共 {len(mapping)} 条记录。")
    _commit(state, dp.apply_mapping(df, col, mapping), "枚举值映射替换")


def _number_format(state):
    _require_data(state)
    df = state.data
    numeric = dp.get_columns_by_type(df, dp.DATA_TYPE_NUMERIC)
    if not numeric:
        raise ValueError("当前数据没有数值型字段。")
    cols = ask_columns(df, "请选择数值字段(逗号分隔，回车表示全部数值字段)",
                       numeric_only=True, allow_empty=True)
    cols = cols or numeric
    places = ask_int("请输入小数位数", default=2, min_value=0, max_value=15)
    mode = ask_option("请选择数字格式", [
        ("decimal", "保留小数位数（如 12.35）"),
        ("percent", "百分比格式（如 12.35%）"),
        ("scientific", "科学计数法（如 1.23e+04）"),
    ], default="decimal")
    _commit(state, dp.format_dates if False else dp.format_numbers(df, cols, places, mode), "数值格式化")


def _date_standardize(state):
    _require_data(state)
    df = state.data
    col = ask_column(df, "请选择日期字段(编号或名称)")
    fmt = ask_option("请选择日期标准化格式", [
        ("iso", "ISO 8601 日期（YYYY-MM-DD）"),
        ("iso_datetime", "ISO 8601 日期时间（YYYY-MM-DDTHH:MM:SS）"),
        ("custom", "自定义格式（strftime，如 %Y/%m/%d）"),
    ], default="iso")
    if fmt == "custom":
        fmt = ask_text("请输入自定义日期格式(如 %Y年%m月%d日)")
    _commit(state, dp.format_dates(df, col, fmt), "日期标准化")


def _string_process(state):
    _require_data(state)
    df = state.data
    non_numeric = [c for c in df.columns
                   if c not in dp.get_columns_by_type(df, dp.DATA_TYPE_NUMERIC)]
    if not non_numeric:
        raise ValueError("当前数据没有可处理的非数值字段。")
    cols = ask_columns(df, "请选择字符串字段(逗号分隔，回车表示全部非数值字段)",
                       allow_empty=True)
    cols = cols or non_numeric
    mode = ask_option("请选择字符串处理方式", [
        ("upper", "转大写"), ("lower", "转小写"), ("title", "首字母大写"),
        ("trim", "去除首尾空格"), ("nospace", "去除所有空格"), ("filter", "过滤特殊字符"),
    ], default="trim")
    _commit(state, dp.process_strings(df, cols, mode), "字符串处理")


def _configure_rule(state):
    rule = state.rule
    places = ask_int("导出时的小数位数", default=rule.decimal_places, min_value=0, max_value=15)
    number = ask_option("导出时的数字格式", [
        ("none", "不处理"), ("decimal", "保留小数位数"),
        ("percent", "百分比"), ("scientific", "科学计数法"),
    ], default=rule.number_format)
    date = ask_option("导出时的日期格式", [
        ("none", "不处理"), ("iso", "ISO 8601 日期"),
        ("iso_datetime", "ISO 8601 日期时间"), ("custom", "自定义格式"),
    ], default="none" if rule.date_format == "none" else "custom")
    if date == "custom":
        date = ask_text("请输入自定义日期格式(如 %Y/%m/%d)")
    string_mode = ask_option("导出时的字符串处理", [
        ("none", "不处理"), ("upper", "转大写"), ("lower", "转小写"), ("title", "首字母大写"),
        ("trim", "去除首尾空格"), ("nospace", "去除所有空格"), ("filter", "过滤特殊字符"),
    ], default=rule.string_mode)
    rule.decimal_places = places
    rule.number_format = number
    rule.date_format = date
    rule.string_mode = string_mode
    if ask_yes_no("是否加载枚举映射表用于导出时替换?", default=False):
        path = ask_path("请输入映射表文件路径")
        rule.mapping = dp.load_mapping_table(path)
        rule.mapping_path = path
    print_info("当前格式化规则（导出时可选择应用）:")
    print(rule.describe())
    state.record("配置格式化规则", "")


def format_menu(state):
    run_menu("数据格式操作", [
        ("行列转换（行转列 / 列转行）", _transform_menu),
        ("枚举值映射替换", _mapping_replace),
        ("数值格式化", _number_format),
        ("日期标准化", _date_standardize),
        ("字符串处理", _string_process),
        ("配置导出格式化规则", _configure_rule),
    ], state)


# ---------------------------------------------------------------------------
# 3. 数据内容清洗
# ---------------------------------------------------------------------------

def _missing_stats(state):
    _require_data(state)
    stats = dp.missing_statistics(state.data)
    print_info("按字段统计缺失情况:")
    show_table(stats["fields"])
    rec = stats["records"]
    print_info(f"按记录统计: 总记录数 {rec['总记录数']}，含缺失值记录数 {rec['含缺失值记录数']}，"
               f"占比 {rec['含缺失值记录数比例'] if '含缺失值记录数比例' in rec else rec['含缺失值记录数比例']:.2%}")


def _fill_missing(state):
    _require_data(state)
    df = state.data
    col = ask_column(df, "请选择需要处理缺失值的字段(编号或名称)")
    method = ask_option("请选择缺失值处理方式", [
        ("drop", "删除含缺失值的记录"),
        ("mean", "均值填充（数值型）"),
        ("median", "中位数填充（数值型）"),
        ("mode", "众数填充"),
        ("custom", "自定义值填充"),
    ])
    if method == "custom":
        method = ask_text("请输入自定义填充值")
    _commit(state, dp.handle_missing_values_fill(df, col, method), "缺失值处理")


def _iqr_detect(state):
    _require_data(state)
    df = state.data
    col = ask_column(df, "请选择数值字段进行IQR异常值检测(编号或名称)", numeric_only=True)
    q1, q3, lower, upper = analysis.iqr_bounds(df[col])
    print_info(f"Q1={q1:.4f}, Q3={q3:.4f}, IQR={q3 - q1:.4f}；异常值边界: [{lower:.4f}, {upper:.4f}]")
    outliers = analysis.detect_outliers_iqr(df, col)
    print_info(f"检测到 {len(outliers)} 条异常记录（最多显示前20条）:")
    show_table(outliers.head(20))


def _zscore(state):
    _require_data(state)
    df = state.data
    col = ask_column(df, "请选择数值字段进行Z-score标准化(编号或名称)", numeric_only=True)
    threshold = ask_float("请输入Z-score异常阈值(|z|大于该值视为异常)", default=3.0, min_value=0.0001)
    z = analysis.zscore_series(df[col])
    outliers = analysis.detect_outliers_zscore(df, col, threshold)
    print_info(f"Z-score 阈值 {threshold}，检测到 {len(outliers)} 条异常记录（最多显示前20条）:")
    show_table(outliers.head(20))
    new_df = df.copy()
    new_df[f"{col}{analysis.ZSCORE_SUFFIX}"] = z
    _commit(state, new_df, "Z-score标准化")


def _outlier_handle(state):
    _require_data(state)
    df = state.data
    col = ask_column(df, "请选择数值字段进行异常值处理(编号或名称)", numeric_only=True)
    mode = ask_option("请选择异常值处理方式", [
        ("mark", "标记异常值（新增异常标记列）"),
        ("replace", "替换异常值（截断为IQR边界值）"),
        ("remove", "删除异常值所在记录"),
    ], default="mark")
    _commit(state, analysis.handle_outliers_iqr(df, col, mode), "异常值处理")


def cleaning_menu(state):
    run_menu("数据内容清洗", [
        ("缺失值统计（字段与记录维度）", _missing_stats),
        ("缺失值处理（删除/填充）", _fill_missing),
        ("IQR异常值检测", _iqr_detect),
        ("Z-score标准化与阈值检测", _zscore),
        ("异常值处理（标记/替换/删除）", _outlier_handle),
    ], state)


# ---------------------------------------------------------------------------
# 4. 统计分析
# ---------------------------------------------------------------------------

def _descriptive(state):
    _require_data(state)
    df = state.data
    col = ask_column(df, "请选择要统计的字段(编号或名称)")
    stats = analysis.get_descriptive_stats(df, col)
    if "counts" in stats:
        table = pd.DataFrame({
            "取值": [str(k) for k in stats["counts"]],
            "频数": list(stats["counts"].values()),
            "频率": [round(stats["frequencies"][k], 4) for k in stats["counts"]],
        })
        print_info(f"分类字段 '{col}' 描述性统计:")
        show_table(table)
        print_info(f"众数: {stats['mode']}，唯一值数量: {stats['unique_count']}")
    else:
        table = pd.DataFrame([
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差", stats["std"]),
            ("极差", stats["range"]),
            ("25%分位数(Q1)", stats["quartiles"]["25%"]),
            ("75%分位数(Q3)", stats["quartiles"]["75%"]),
        ], columns=["指标", "数值"])
        print_info(f"数值字段 '{col}' 描述性统计:")
        show_table(table)
    _offer_save(state, table, f"描述性统计_{col}")


def _frequency(state):
    _require_data(state)
    df = state.data
    col = ask_column(df, "请选择数值字段生成频率分布(编号或名称)", numeric_only=True)
    method = ask_option("请选择分箱方式", [("width", "等宽分箱"), ("frequency", "等频分箱")], default="width")
    bins = ask_int("请输入分箱数", default=10, min_value=1, max_value=1000)
    table = analysis.frequency_distribution(df, col, method, bins)
    print_info(f"字段 '{col}' 频率分布表:")
    show_table(table)
    _offer_save(state, table, f"频率分布_{col}")


def _correlation(state):
    _require_data(state)
    df = state.data
    col1 = ask_column(df, "请选择第一个数值字段(编号或名称)", numeric_only=True)
    col2 = ask_column(df, "请选择第二个数值字段(编号或名称)", numeric_only=True)
    method = ask_option("请选择相关系数方法", [("pearson", "Pearson"), ("spearman", "Spearman")], default="pearson")
    coef = analysis.correlation_coefficient(df, col1, col2, method)
    print_info(f"{method} 相关系数 ({col1}, {col2}) = {coef:.4f}")
    table = pd.DataFrame([{"方法": method, "字段1": str(col1), "字段2": str(col2), "相关系数": round(coef, 4)}])
    _offer_save(state, table, f"相关系数_{col1}_{col2}")


def _correlation_matrix(state):
    _require_data(state)
    df = state.data
    method = ask_option("请选择相关系数方法", [("pearson", "Pearson"), ("spearman", "Spearman")], default="pearson")
    matrix = analysis.correlation_matrix(df, method)
    print_info(f"{method} 相关系数矩阵:")
    show_table(matrix.reset_index().rename(columns={"index": "字段"}))
    _offer_save(state, matrix.reset_index().rename(columns={"index": "字段"}), f"相关矩阵_{method}")


def stats_menu(state):
    run_menu("统计分析", [
        ("描述性统计", _descriptive),
        ("数值字段频率分布（等宽/等频分箱）", _frequency),
        ("两字段相关系数", _correlation),
        ("数值字段相关系数矩阵", _correlation_matrix),
    ], state)


# ---------------------------------------------------------------------------
# 5. 数据拆分与导出
# ---------------------------------------------------------------------------

def _ask_rule_usage(state):
    if state.rule.is_empty():
        return None
    if ask_yes_no("是否应用已配置的格式化规则进行导出?", default=True):
        return state.rule
    return None


def _split_excel(state):
    _require_data(state)
    df = state.data
    field_name = ask_column(df, "请选择拆分依据字段(编号或名称)")
    out_dir = ask_text("请输入输出目录", default=os.path.join(state.results_dir, "split_excel"))
    rule = _ask_rule_usage(state)
    files = exporter.export_split_excel(df, field_name, out_dir, rule)
    print_info(f"共生成 {len(files)} 个Excel文件:")
    for f in files:
        note = "" if f.sheet_name == str(f.source_value) else "（工作表名已调整为合法名称）"
        print(f"  {f.file_path} | 工作表: {f.sheet_name} | 字段值: {f.source_value} {note}")
    state.record("拆分导出Excel", out_dir)


def _split_csv(state):
    _require_data(state)
    df = state.data
    field_name = ask_column(df, "请选择拆分依据字段(编号或名称)")
    delimiter = _ask_delimiter()
    encoding = _ask_encoding()
    out_dir = ask_text("请输入输出目录", default=os.path.join(state.results_dir, "split_csv"))
    rule = _ask_rule_usage(state)
    files = exporter.export_split_csv(df, field_name, out_dir, delimiter, encoding, rule)
    print_info(f"共批量导出 {len(files)} 个CSV文件:")
    for f in files:
        print(f"  {f.file_path} | 字段值: {f.source_value}")
    state.record("拆分导出CSV", out_dir)


def _export_current(state):
    _require_data(state)
    df = state.data
    fmt = ask_option("请选择导出格式", [("xlsx", "Excel (.xlsx)"), ("csv", "CSV")], default="xlsx")
    delimiter = ","
    encoding = "utf-8-sig"
    if fmt == "csv":
        delimiter = _ask_delimiter()
        encoding = _ask_encoding()
    default_path = os.path.join(state.results_dir, f"{state.current_sheet}_export.{fmt}")
    path = ask_text("请输入导出文件路径", default=default_path)
    rule = _ask_rule_usage(state)
    result = exporter.export_table(df, path, fmt, delimiter, encoding, rule,
                                   sheet_name=state.current_sheet or "Sheet1")
    print_info(f"已导出: {result.file_path}")
    state.record("导出当前数据", result.file_path)


def export_menu(state):
    run_menu("数据拆分与导出", [
        ("按字段拆分并导出为独立Excel文件", _split_excel),
        ("按字段拆分并批量导出CSV", _split_csv),
        ("导出当前工作表数据", _export_current),
    ], state)


# ---------------------------------------------------------------------------
# 6. 操作历史
# ---------------------------------------------------------------------------

def _view_history(state):
    if not state.history:
        print_info("暂无操作历史记录。")
        return
    rows = [{
        "序号": i,
        "时间": e.timestamp,
        "操作类型": e.operation_type,
        "工作表": e.sheet_name,
        "结果路径": e.result_path,
    } for i, e in enumerate(state.history, 1)]
    show_table(pd.DataFrame(rows))


def _save_current(state):
    _require_data(state)
    name = ask_text("请输入结果名称", default=state.current_sheet)
    fmt = ask_option("请选择保存格式", [("xlsx", "Excel (.xlsx)"), ("csv", "CSV")], default="xlsx")
    path = state.save_result(state.data, name, fmt)
    state.record("保存结果", path)
    print_info(f"结果已保存: {path}")


def _select_history_index(state):
    if not state.history:
        raise ValueError("暂无操作历史记录。")
    _view_history(state)
    return ask_int("请输入历史记录序号", min_value=1, max_value=len(state.history))


def _load_history_result(state):
    index = _select_history_index(state)
    entry = state.history[index - 1]
    if not entry.result_path:
        raise ValueError("该历史记录没有关联的结果文件。")
    df = AppState.load_table(entry.result_path)
    name = os.path.splitext(os.path.basename(entry.result_path))[0]
    state.add_working_table(name, df)
    print_info(f"已加载历史结果为当前工作表 '{name}'，共 {len(df)} 行。")
    state.record("加载历史结果", entry.result_path)


def _preview_history_file(state):
    index = _select_history_index(state)
    entry = state.history[index - 1]
    if not entry.result_path:
        raise ValueError("该历史记录没有关联的结果文件。")
    df = AppState.load_table(entry.result_path)
    n = ask_int("请输入预览行数", default=10, min_value=1, max_value=10000)
    show_table(df.head(n))


def history_menu(state):
    run_menu("操作历史管理", [
        ("查看操作历史记录", _view_history),
        ("保存当前工作表结果", _save_current),
        ("加载历史结果为当前工作表", _load_history_result),
        ("预览历史结果文件", _preview_history_file),
    ], state)


# ---------------------------------------------------------------------------
# 主菜单
# ---------------------------------------------------------------------------

MAIN_MENU = [
    ("数据导入与元数据解析", import_menu),
    ("数据格式操作", format_menu),
    ("数据内容清洗", cleaning_menu),
    ("统计分析", stats_menu),
    ("数据拆分与导出", export_menu),
    ("操作历史管理", history_menu),
]


def run_app(state):
    """主菜单循环。支持 @编号 在任意菜单中直接跳转到其他功能。"""
    pending = None
    while True:
        try:
            if pending is None:
                print_title("数据预处理与分析工具 - 主菜单")
                print(_status_line(state))
                for i, (label, _) in enumerate(MAIN_MENU, 1):
                    print(f"  {i}. {label}")
                print("  0. 退出程序")
                print("  提示: 输入 @编号 可直接跳转到对应功能。")
                choice = prompt("请选择功能编号: ")
                if choice == "0" or choice.lower() == "q":
                    print_info("感谢使用，再见！")
                    return
                if not choice.isdigit() or not 1 <= int(choice) <= len(MAIN_MENU):
                    print_error("无效的菜单编号，请重新输入。")
                    continue
                index = int(choice)
            else:
                index = pending
                pending = None
            _, handler = MAIN_MENU[index - 1]
            handler(state)
        except JumpRequest as jump:
            if jump.index == 0:
                pending = None
            elif 1 <= jump.index <= len(MAIN_MENU):
                pending = jump.index
            else:
                print_error("跳转编号无效，请重新输入。")
        except ExitRequest:
            print_info("感谢使用，再见！")
            return
        except Exception as exc:  # noqa: BLE001
            print_error(_friendly_message(exc))
            pending = None
