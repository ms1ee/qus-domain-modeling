"""Interactive menus for each function area."""

import os
from datetime import datetime

import pandas as pd

import analysis as an
import cli_utils as ui
import data_loader as loader
import data_processor as dp
import exporter as ex
from data_processor import FormattingRule

DEFAULT_OUTPUT_DIR = "output"
DEFAULT_RESULT_DIR = "results"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _require_workbook(state):
    if not state.file_path:
        print("提示：请先选择 Excel 文件（数据导入 -> 选择 Excel 文件）。")
        return False
    return True


def _require_data(state):
    if not state.has_data():
        print("提示：当前没有数据，请先在“数据导入”中导入工作表。")
        return False
    return True


def _offer_rule(state, rule):
    if ui.ask_yes_no("是否将该操作加入导出格式规则？", default=False):
        state.formatting_rules.append(rule)
        print(f"已加入导出格式规则：{rule.describe()}")


def _default_output_path(name, extension=".xlsx"):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(DEFAULT_OUTPUT_DIR, f"{name}_{stamp}{extension}")


# ---------------------------------------------------------------------------
# 2.1 Data import
# ---------------------------------------------------------------------------

IMPORT_OPTIONS = [
    "选择 Excel 文件并识别工作表",
    "显示工作表列表",
    "选择单个工作表导入",
    "批量导入多个工作表",
    "查看数据元数据",
    "数据预览（设置预览行数）",
]


def import_menu(state):
    handlers = {
        1: _select_workbook,
        2: _show_sheets,
        3: _import_single_sheet,
        4: _import_multiple_sheets,
        5: _show_metadata,
        6: _preview_data,
    }
    while True:
        choice = ui.ask_menu_choice("数据导入", IMPORT_OPTIONS, back_label="返回主菜单")
        if choice == 0:
            return
        try:
            handlers[choice](state)
        except ValueError as exc:
            print(f"操作失败：{exc}")


def _select_workbook(state):
    path = ui.ask_path("请输入 Excel 文件路径（.xlsx/.xls）", must_exist=True)
    try:
        sheets = loader.list_sheets(path)
    except loader.DataLoadError as exc:
        print(f"错误：{exc}")
        return
    state.file_path = path
    state.sheet_names = sheets
    state.datasets = {}
    print(f"已识别 {len(sheets)} 个工作表。")
    _show_sheets(state)


def _show_sheets(state):
    if not _require_workbook(state):
        return
    print(f"文件：{state.file_path}")
    for index, name in enumerate(state.sheet_names, start=1):
        print(f"  {index}. {name}")


def _import_single_sheet(state):
    if not _require_workbook(state):
        return
    _show_sheets(state)
    index = ui.ask_int("请输入要导入的工作表编号", 1, len(state.sheet_names)) - 1
    name = state.sheet_names[index]
    try:
        df = loader.read_sheet(state.file_path, name)
    except loader.DataLoadError as exc:
        print(f"错误：{exc}")
        return
    state.datasets[name] = df
    state.current_sheet = name
    state.set_current(df, f"导入工作表：{name}")
    print(f"已导入工作表“{name}”：{df.shape[0]} 行 × {df.shape[1]} 列。")


def _import_multiple_sheets(state):
    if not _require_workbook(state):
        return
    _show_sheets(state)
    indices = ui.ask_index_list(len(state.sheet_names),
                                "请输入工作表编号（如 1,3 或 2-4，输入 all 表示全部）",
                                allow_all=True)
    imported = []
    for index in indices:
        name = state.sheet_names[index]
        try:
            df = loader.read_sheet(state.file_path, name)
        except loader.DataLoadError as exc:
            print(f"错误：{exc}")
            continue
        state.datasets[name] = df
        imported.append(name)
        print(f"  已导入“{name}”：{df.shape[0]} 行 × {df.shape[1]} 列")
    if not imported:
        print("没有成功导入任何工作表。")
        return
    state.current_sheet = imported[0]
    state.set_current(state.datasets[imported[0]], f"批量导入：{', '.join(imported)}")
    print(f"当前数据已切换为第一个导入的工作表“{imported[0]}”。")


def _show_metadata(state):
    if not _require_data(state):
        return
    meta = loader.get_metadata(state.current_df)
    meta["缺失比例"] = (meta["缺失比例"] * 100).round(2).astype(str) + "%"
    print(f"工作表：{state.current_sheet or '（未命名）'}  "
          f"记录数：{len(state.current_df)}  字段数：{state.current_df.shape[1]}")
    ui.print_dataframe(meta)


def _preview_data(state):
    if not _require_data(state):
        return
    rows = ui.ask_int("请输入预览行数", 1, 1000, default=state.preview_rows)
    state.preview_rows = rows
    ui.print_dataframe(loader.preview_data(state.current_df, rows))


# ---------------------------------------------------------------------------
# 2.2 Data format operations
# ---------------------------------------------------------------------------

FORMAT_OPTIONS = [
    "行转列（按键聚合合并）",
    "列转行（逐行模式）",
    "枚举值替换（映射文件）",
    "数值格式化",
    "日期标准化",
    "字符串处理",
]


def format_menu(state):
    handlers = {
        1: _row_to_column,
        2: _column_to_row,
        3: _apply_mapping,
        4: _format_numeric,
        5: _standardize_dates,
        6: _process_strings,
    }
    while True:
        choice = ui.ask_menu_choice("数据格式操作", FORMAT_OPTIONS, back_label="返回主菜单")
        if choice == 0:
            return
        if not _require_data(state):
            continue
        try:
            handlers[choice](state)
        except ValueError as exc:
            print(f"操作失败：{exc}")


def _row_to_column(state):
    df = state.current_df
    key = ui.ask_column(df.columns, "请选择聚合字段（键）的编号或名称")
    value = ui.ask_column(df.columns, "请选择值字段的编号或名称")
    delimiter = ui.ask_text("请输入值之间的分隔符", default=",")
    connector = ui.ask_text("请输入键与合并结果之间的连接符（可留空）", default="")
    prefix = ui.ask_text("请输入每个值的前缀（可留空）", default="")
    suffix = ui.ask_text("请输入每个值的后缀（可留空）", default="")
    result = dp.row_to_column(df, key, value, delimiter=delimiter,
                              prefix=prefix, suffix=suffix, connector=connector)
    state.set_current(result, "行转列")
    print("行转列完成：")
    ui.print_dataframe(result, state.preview_rows)


def _column_to_row(state):
    df = state.current_df
    columns = ui.ask_columns(df.columns, "请选择要转换的字段（多个用逗号分隔）")
    delimiter = ui.ask_text("请输入字段之间的分隔符", default=",")
    connector = ui.ask_text("请输入字段名与值之间的连接符（可留空，留空则只输出值）", default="")
    prefix = ui.ask_text("请输入每行的前缀（可留空）", default="")
    suffix = ui.ask_text("请输入每行的后缀（可留空）", default="")
    text_mark = ui.ask_select("请选择文本标记方式", [
        ("none", "不加标记"),
        ("single", "单引号 '"),
        ("double", '双引号 "'),
    ])
    result = dp.column_to_row(df, columns, delimiter=delimiter, connector=connector,
                              prefix=prefix, suffix=suffix, text_mark=text_mark)
    state.set_current(result, "列转行（逐行模式）")
    print("列转行完成：")
    ui.print_dataframe(result, state.preview_rows)


def _apply_mapping(state):
    df = state.current_df
    path = ui.ask_path("请输入映射文件路径（.csv/.xlsx，第一列为原值，第二列为替换值）",
                       must_exist=True)
    mapping = dp.load_mapping_table(path)
    column = ui.ask_column(df.columns, "请选择需要替换的字段")
    result = dp.apply_value_mapping(df, column, mapping)
    state.set_current(result, f"枚举值替换：{column}")
    print(f"已完成替换，共加载映射 {len(mapping)} 条。")
    _offer_rule(state, FormattingRule(field_name=column, rule_type="mapping", mapping=mapping))


def _format_numeric(state):
    df = state.current_df
    column = ui.ask_column(df.columns, "请选择需要格式化的字段")
    mode = ui.ask_select("请选择数值格式化方式", [
        ("decimal", "小数格式（保留指定小数位）"),
        ("percent", "百分比格式（如 12.35%）"),
        ("scientific", "科学计数法（如 1.23e+03）"),
    ])
    places = ui.ask_int("请输入小数位数", 0, dp.MAX_DECIMAL_PLACES, default=2)
    result = dp.format_numeric(df, column, places, mode)
    state.set_current(result, f"数值格式化：{column}")
    ui.print_dataframe(result, state.preview_rows)
    _offer_rule(state, FormattingRule(field_name=column, rule_type="numeric",
                                      decimal_places=places, numeric_mode=mode))


def _standardize_dates(state):
    df = state.current_df
    column = ui.ask_column(df.columns, "请选择日期字段")
    date_format = ui.ask_select("请选择日期输出格式", [
        ("%Y-%m-%d", "2024-01-31"),
        ("%Y/%m/%d", "2024/01/31"),
        ("%Y年%m月%d日", "2024年01月31日"),
        ("%Y%m%d", "20240131"),
        ("custom", "自定义格式（strftime 语法）"),
    ])
    if date_format == "custom":
        while True:
            date_format = ui.ask_text("请输入日期格式（如 %d/%m/%Y）")
            if dp._is_valid_date_format(date_format):
                break
            print("日期格式无效，请重新输入。")
    result = dp.standardize_dates(df, column, date_format)
    state.set_current(result, f"日期标准化：{column}")
    ui.print_dataframe(result, state.preview_rows)
    _offer_rule(state, FormattingRule(field_name=column, rule_type="date",
                                      date_format=date_format))


def _process_strings(state):
    df = state.current_df
    column = ui.ask_column(df.columns, "请选择字符串字段")
    mode = ui.ask_select("请选择字符串处理方式", [
        ("trim", "去除首尾空格"),
        ("remove_spaces", "去除所有空白字符"),
        ("upper", "转换为大写"),
        ("lower", "转换为小写"),
        ("title", "首字母大写"),
        ("remove_special", "过滤特殊字符（保留中英文和数字）"),
    ])
    result = dp.process_strings(df, column, mode)
    state.set_current(result, f"字符串处理：{column}")
    ui.print_dataframe(result, state.preview_rows)
    _offer_rule(state, FormattingRule(field_name=column, rule_type="string",
                                      string_mode=mode))


# ---------------------------------------------------------------------------
# 2.3 Data content cleaning
# ---------------------------------------------------------------------------

CLEAN_OPTIONS = [
    "缺失值统计（按字段与记录）",
    "删除缺失值记录",
    "填充缺失值",
    "异常值检测（IQR）与处理",
    "Z-score 标准化",
]


def clean_menu(state):
    handlers = {
        1: _missing_statistics,
        2: _delete_missing,
        3: _fill_missing,
        4: _outliers,
        5: _zscore,
    }
    while True:
        choice = ui.ask_menu_choice("数据内容清洗", CLEAN_OPTIONS, back_label="返回主菜单")
        if choice == 0:
            return
        if not _require_data(state):
            continue
        try:
            handlers[choice](state)
        except ValueError as exc:
            print(f"操作失败：{exc}")


def _missing_statistics(state):
    report = an.missing_value_report(state.current_df)
    print(f"总单元格数：{report['total_cells']}  缺失单元格数：{report['total_missing_count']}")
    print(f"总记录数：{report['total_records']}  含缺失值的记录数：{report['record_missing_count']}")
    print("按字段统计：")
    field_table = report["field_missing"].copy()
    field_table["缺失比例"] = (field_table["缺失比例"] * 100).round(2).astype(str) + "%"
    ui.print_dataframe(field_table)


def _delete_missing(state):
    df = state.current_df
    scoped = ui.ask_yes_no("是否仅针对指定字段删除缺失记录（否则针对所有字段）？", default=False)
    columns = ui.ask_columns(df.columns, "请选择字段（多个用逗号分隔）") if scoped else None
    result = dp.drop_missing_rows(df, columns)
    removed = len(df) - len(result)
    state.set_current(result, "删除缺失值记录")
    print(f"已删除 {removed} 条记录，剩余 {len(result)} 条。")


def _fill_missing(state):
    df = state.current_df
    column = ui.ask_column(df.columns, "请选择需要填充的字段")
    method = ui.ask_select("请选择填充方法", [
        ("mean", "均值（数值字段）"),
        ("median", "中位数（数值字段）"),
        ("mode", "众数"),
        ("ffill", "前向填充"),
        ("bfill", "后向填充"),
    ])
    before = int(df[column].isna().sum())
    result = dp.handle_missing_values_fill(df, column, method)
    state.set_current(result, f"填充缺失值：{column}（{method}）")
    print(f"已填充 {before - int(result[column].isna().sum())} 个缺失值。")


def _outliers(state):
    df = state.current_df
    column = ui.ask_column(df.columns, "请选择需要检测异常值的数值字段")
    summary = an.summarize_iqr_outliers(df, column)
    print(f"IQR 方法：下界={summary['lower_bound']:.4f}  上界={summary['upper_bound']:.4f}  "
          f"异常值数量={summary['outlier_count']}")
    outliers = an.detect_outliers_iqr(df, column)
    if not outliers.empty:
        print("异常值记录（最多显示 20 条）：")
        ui.print_dataframe(outliers, 20)
    mode = ui.ask_select("请选择异常值处理方式", [
        ("none", "仅检测，不处理"),
        ("mark", "添加异常标记列"),
        ("clip", "截断至 IQR 边界"),
        ("replace", "替换为指定值"),
        ("delete", "删除异常值记录"),
    ])
    if mode == "none":
        return
    replacement = None
    if mode == "replace":
        replacement = ui.ask_float("请输入替换值")
    result = an.handle_outliers(df, column, mode, replacement)
    state.set_current(result, f"异常值处理：{column}（{mode}）")
    print(f"处理完成，当前记录数：{len(result)}。")


def _zscore(state):
    df = state.current_df
    column = ui.ask_column(df.columns, "请选择需要标准化的数值字段")
    result, mean, std = an.zscore_normalize(df, column)
    state.set_current(result, f"Z-score标准化：{column}")
    print(f"均值={mean:.4f}  标准差={std:.4f}，已新增列“{column}{an.ZSCORE_SUFFIX}”。")
    ui.print_dataframe(result, state.preview_rows)


# ---------------------------------------------------------------------------
# 2.4 Statistical analysis
# ---------------------------------------------------------------------------

STATS_OPTIONS = [
    "描述性统计",
    "数据分布分析（频数分布）",
    "相关系数矩阵",
]


def stats_menu(state):
    handlers = {1: _descriptive, 2: _frequency, 3: _correlation}
    while True:
        choice = ui.ask_menu_choice("统计分析", STATS_OPTIONS, back_label="返回主菜单")
        if choice == 0:
            return
        if not _require_data(state):
            continue
        try:
            handlers[choice](state)
        except ValueError as exc:
            print(f"操作失败：{exc}")


def _descriptive(state):
    df = state.current_df
    column = ui.ask_column(df.columns, "请选择要统计的字段")
    stats = an.get_descriptive_stats(df, column)
    if "quartiles" in stats:
        print(f"均值：{stats['mean']:.4f}")
        print(f"中位数：{stats['median']:.4f}")
        print(f"标准差：{stats['std']:.4f}")
        print(f"极差：{stats['range']:.4f}")
        print(f"25% 分位数（Q1）：{stats['quartiles']['25%']:.4f}")
        print(f"75% 分位数（Q3）：{stats['quartiles']['75%']:.4f}")
    else:
        print(f"唯一值数量：{stats['unique_count']}")
        print(f"众数：{stats['mode']}")
        keys = list(stats["counts"].keys())
        table = pd.DataFrame({
            "取值": keys,
            "频数": [stats["counts"][k] for k in keys],
            "频率": [round(stats["frequencies"][k] * 100, 2) for k in keys],
        })
        table["频率"] = table["频率"].astype(str) + "%"
        ui.print_dataframe(table)


def _frequency(state):
    df = state.current_df
    column = ui.ask_column(df.columns, "请选择数值字段")
    method = ui.ask_select("请选择分箱方式", [
        ("equal_width", "等宽分箱"),
        ("equal_frequency", "等频分箱"),
    ])
    bins = ui.ask_int("请输入分箱数量", 2, 100, default=10)
    table = an.frequency_distribution(df, column, method, bins)
    ui.print_dataframe(table)
    state.history.record_operation(f"频数分布：{column}（{method}）", table)


def _correlation(state):
    df = state.current_df
    columns = ui.ask_columns(df.columns, "请选择数值字段（至少两个，逗号分隔）", min_count=2)
    method = ui.ask_select("请选择相关系数方法", [
        ("pearson", "Pearson 相关系数"),
        ("spearman", "Spearman 秩相关系数"),
    ])
    matrix = an.correlation_matrix(df, columns, method)
    ui.print_dataframe(matrix.round(4).reset_index().rename(columns={"index": "字段"}))
    state.history.record_operation(f"相关系数（{method}）", matrix.reset_index())


# ---------------------------------------------------------------------------
# 2.5 Splitting and export
# ---------------------------------------------------------------------------

EXPORT_OPTIONS = [
    "导出当前数据为 Excel 文件",
    "按分类字段拆分并导出（每个取值一个文件）",
    "查看导出格式规则",
    "清空导出格式规则",
]


def export_menu(state):
    while True:
        choice = ui.ask_menu_choice("数据拆分与导出", EXPORT_OPTIONS, back_label="返回主菜单")
        if choice == 0:
            return
        try:
            if choice == 1:
                if _require_data(state):
                    _export_current(state)
            elif choice == 2:
                if _require_data(state):
                    _split_export(state)
            elif choice == 3:
                _show_rules(state)
            else:
                state.formatting_rules = []
                print("已清空导出格式规则。")
        except (ValueError, OSError) as exc:
            print(f"导出失败：{exc}")


def _rules_for_export(state):
    if not state.formatting_rules:
        return None
    if ui.ask_yes_no(f"是否应用已配置的 {len(state.formatting_rules)} 条格式规则？", default=True):
        return list(state.formatting_rules)
    return None


def _export_current(state):
    path = ui.ask_text("请输入导出文件路径（.xlsx）", default=_default_output_path("导出数据"))
    sheet = ui.ask_text("请输入工作表名称", default="数据")
    rules = _rules_for_export(state)
    data = dp.apply_formatting_rules(state.current_df, rules) if rules else state.current_df
    saved = ex.export_dataframe(data, path, sheet)
    state.history.record_operation("导出当前数据", data, saved)
    print(f"已导出到：{saved}")


def _split_export(state):
    df = state.current_df
    field_name = ui.ask_column(df.columns, "请选择用于拆分的分类字段")
    output_dir = ui.ask_text("请输入输出目录", default=os.path.join(DEFAULT_OUTPUT_DIR, "拆分导出"))
    rules = _rules_for_export(state)
    paths = ex.export_split_files(df, field_name, output_dir, rules)
    print(f"已生成 {len(paths)} 个文件：")
    for path in paths:
        print(f"  {path}")
    state.history.record_operation(f"按字段拆分导出：{field_name}", None, output_dir)


def _show_rules(state):
    if not state.formatting_rules:
        print("当前没有导出格式规则。")
        return
    for index, rule in enumerate(state.formatting_rules, start=1):
        print(f"  {index}. {rule.describe()}")


# ---------------------------------------------------------------------------
# 2.6 Operation history
# ---------------------------------------------------------------------------

HISTORY_OPTIONS = [
    "查看操作历史记录",
    "将历史结果保存为 Excel 文件",
    "加载历史结果为当前数据",
    "保存历史记录索引（JSON）",
    "加载历史记录索引（JSON）",
]


def history_menu(state):
    handlers = {
        1: _show_history,
        2: _save_record,
        3: _load_record,
        4: _save_index,
        5: _load_index,
    }
    while True:
        choice = ui.ask_menu_choice("操作历史", HISTORY_OPTIONS, back_label="返回主菜单")
        if choice == 0:
            return
        try:
            handlers[choice](state)
        except (ValueError, OSError) as exc:
            print(f"操作失败：{exc}")


def _show_history(state):
    lines = state.history.format_lines()
    if not lines:
        print("暂无操作历史记录。")
        return
    print(f"会话编号：{state.history.session_id}")
    for line in lines:
        print(line)


def _select_record(state, message):
    count = len(state.history.records)
    if count == 0:
        print("暂无操作历史记录。")
        return None
    return ui.ask_int(message, 1, count) - 1


def _save_record(state):
    index = _select_record(state, "请输入要保存的历史记录编号")
    if index is None:
        return
    path = ui.ask_text("请输入保存路径（.xlsx）",
                       default=os.path.join(DEFAULT_RESULT_DIR, f"历史结果_{index + 1}.xlsx"))
    saved = state.history.save_record_result(index, path)
    print(f"已保存到：{saved}")


def _load_record(state):
    index = _select_record(state, "请输入要加载的历史记录编号")
    if index is None:
        return
    df = state.history.get_result(index)
    if df is None:
        print("该历史记录没有可加载的结果数据。")
        return
    state.set_current(df, f"加载历史结果 #{index + 1}")
    print(f"已加载历史结果为当前数据，共 {len(df)} 行。")
    ui.print_dataframe(df, state.preview_rows)


def _save_index(state):
    path = ui.ask_text("请输入历史索引保存路径（.json）",
                       default=os.path.join(DEFAULT_RESULT_DIR, "history_index.json"))
    saved = state.history.save_index(path)
    print(f"历史记录索引已保存到：{saved}")


def _load_index(state):
    path = ui.ask_path("请输入历史索引文件路径（.json）", must_exist=True)
    count = state.history.load_index(path)
    print(f"已加载 {count} 条历史记录。")
