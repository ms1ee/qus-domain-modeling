"""命令行菜单模块：各功能入口的交互流程与主循环。"""
import os
from datetime import datetime

import pandas as pd

import analysis as an
import data_importer as di
import data_processor as dp
import exporter as ex
import history as hs
from analysis import CATEGORICAL, DATE, NUMERICAL
from cli_utils import (
    SHORTCUTS,
    NavigationRequest,
    QuitProgram,
    ask_choice,
    ask_column,
    ask_int,
    ask_multi_columns,
    ask_option,
    ask_text,
    ask_yes_no,
    print_df,
    print_title,
)
from session import UserSession

MAIN_MENU_ITEMS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史"),
]


# ---------------- 通用辅助 ----------------

def run_menu(session: UserSession, title: str, options: list) -> None:
    """通用子菜单循环。options: [(编号, 名称, 处理函数)]。输入 0 返回主菜单。"""
    handlers = {key: handler for key, _label, handler in options}
    while True:
        print_title(title)
        for key, label, _handler in options:
            print(f"  {key}. {label}")
        print("  0. 返回主菜单")
        print("  提示：m 返回主菜单，#1~#6 直接切换功能（1导入 2格式 3清洗 4统计 5导出 6历史），q 退出程序")
        choice = ask_choice("请选择操作编号: ", [key for key, _, _ in options] + ["0"])
        if choice == "0":
            return
        try:
            handlers[choice](session)
        except (NavigationRequest, QuitProgram, EOFError):
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")


def _require_current(session: UserSession) -> pd.DataFrame:
    if session.current_df is None:
        raise ValueError("请先在【数据导入】中导入并选择工作表")
    return session.current_df


def _columns_of_type(df: pd.DataFrame, column_type: str) -> list:
    return [c for c in df.columns if an.detect_field_type(df[c]) == column_type]


def _produce_result(session: UserSession, df: pd.DataFrame, operation: str, summary: str) -> None:
    session.last_result = df
    session.last_result_name = operation
    preview_count = min(len(df), session.preview_rows)
    print_title(f"{operation}结果（共 {len(df)} 行，{len(df.columns)} 列；预览前 {preview_count} 行）")
    print_df(df.head(session.preview_rows))
    saved_path = None
    if ask_yes_no("是否将结果保存为Excel文件？"):
        saved_path = hs.save_result(df, session.output_dir, operation)
        print(f"结果已保存：{saved_path}")
    session.history.record(operation, summary, saved_path)
    if ask_yes_no("是否将该结果设为当前数据集（用于后续操作）？"):
        name = session.add_dataset(f"{session.current_name}_{operation}", df)
        print(f"已设为当前数据集：{name}")


def _choose_rule_for_export(session: UserSession):
    if not ask_yes_no("导出时是否应用已配置的格式规则？", default=False):
        return None
    if session.formatting_rule is None:
        print("尚未配置格式规则，将按原始数据导出。")
        return None
    return session.formatting_rule


def _describe_rule(rule: dp.FormattingRule) -> list:
    lines = [
        f"数值小数位数：{rule.decimal_places if rule.decimal_places is not None else '不格式化'}",
        f"百分比格式：{'是' if rule.percentage else '否'}",
        f"科学计数法：{'是' if rule.scientific else '否'}",
        f"日期格式：{rule.date_format}",
        f"字符串处理：{rule.string_mode or '不处理'}",
        f"映射表条目数：{len(rule.mapping)}",
        f"映射应用字段：{rule.mapping_column or '无'}",
    ]
    return lines


# ---------------- 数据导入 ----------------

def _import_workbook(session: UserSession) -> None:
    path = di.validate_excel_path(ask_text("请输入Excel文件路径（.xlsx/.xls）: "))
    names = di.list_sheet_names(path)
    if not names:
        raise ValueError("该文件中没有工作表")
    session.workbook_path = path
    session.sheet_names = names
    session.datasets.clear()
    session.current_name = None
    print(f"已加载工作簿：{os.path.basename(path)}，识别到 {len(names)} 个工作表：")
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")


def _show_workbook_info(session: UserSession) -> None:
    if not session.workbook_path:
        raise ValueError("尚未选择Excel文件")
    print_title("工作簿信息")
    print(f"文件名：{os.path.basename(session.workbook_path)}")
    print(f"文件路径：{session.workbook_path}")
    print(f"文件格式：{os.path.splitext(session.workbook_path)[1].lower().lstrip('.')}")
    print(f"工作表数量：{len(session.sheet_names)}")
    for index, name in enumerate(session.sheet_names, 1):
        print(f"  {index}. {name}")
    loaded = "、".join(session.datasets) if session.datasets else "无"
    print(f"已导入数据集：{loaded}")


def _require_workbook(session: UserSession) -> None:
    if not session.workbook_path or not session.sheet_names:
        raise ValueError("请先选择Excel文件（菜单项 1）")


def _parse_sheet_selection(session: UserSession, raw: str) -> list:
    selected = []
    for part in raw.replace("，", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if part.isdigit() and 1 <= int(part) <= len(session.sheet_names):
            name = session.sheet_names[int(part) - 1]
        elif part in session.sheet_names:
            name = part
        else:
            raise ValueError(f"工作表不存在：{part}")
        if name not in selected:
            selected.append(name)
    if not selected:
        raise ValueError("未选择任何工作表")
    return selected


def _import_sheets(session: UserSession, names: list) -> None:
    data = di.load_sheets(session.workbook_path, names)
    for name in names:
        session.set_dataset(name, data[name])
    for name in names:
        df = data[name]
        print(f"工作表 {name} 导入完成：{len(df)} 行，{len(df.columns)} 列")
    session.history.record("数据导入", f"导入工作表：{', '.join(names)}")


def _import_selected_sheets(session: UserSession) -> None:
    _require_workbook(session)
    print("工作表列表：" + "、".join(f"{i}.{n}" for i, n in enumerate(session.sheet_names, 1)))
    raw = ask_text("请输入要导入的工作表（编号或名称，多个用逗号分隔）: ")
    _import_sheets(session, _parse_sheet_selection(session, raw))


def _import_all_sheets(session: UserSession) -> None:
    _require_workbook(session)
    _import_sheets(session, list(session.sheet_names))


def _switch_dataset(session: UserSession) -> None:
    if not session.datasets:
        raise ValueError("尚未导入任何数据集")
    options = {name: name for name in session.datasets}
    session.current_name = ask_option("请选择当前数据集:", options, session.current_name)
    print(f"当前数据集：{session.current_name}")


def _show_metadata(session: UserSession) -> None:
    df = _require_current(session)
    print_title(f"数据元数据：{session.current_name}（{len(df)} 行，{len(df.columns)} 列）")
    print_df(di.build_metadata(df))


def _set_preview_rows(session: UserSession) -> None:
    session.preview_rows = ask_int("请输入预览行数（1-1000）: ", 1, 1000, default=session.preview_rows)
    print(f"预览行数已设置为 {session.preview_rows}")


def _preview_data(session: UserSession) -> None:
    df = _require_current(session)
    print_title(f"数据预览：{session.current_name}（前 {min(len(df), session.preview_rows)} 行）")
    print_df(di.preview(df, session.preview_rows))


def menu_import(session: UserSession) -> None:
    run_menu(session, "数据导入", [
        ("1", "选择Excel文件并识别工作表", _import_workbook),
        ("2", "查看工作簿与工作表信息", _show_workbook_info),
        ("3", "选择工作表导入（可多选）", _import_selected_sheets),
        ("4", "批量导入全部工作表", _import_all_sheets),
        ("5", "切换当前数据集", _switch_dataset),
        ("6", "查看数据元数据", _show_metadata),
        ("7", "设置预览行数", _set_preview_rows),
        ("8", "预览数据", _preview_data),
    ])


# ---------------- 数据格式操作 ----------------

def _row_to_column(session: UserSession) -> None:
    df = _require_current(session)
    key = ask_column("请选择关键字段（用于聚合）: ", df.columns)
    value = ask_column("请选择值字段: ", df.columns)
    delimiter = ask_option("请选择分隔符:", dp.DELIMITER_OPTIONS, "逗号")
    connector = ask_text("请输入连接符（可为空，直接回车跳过）: ", allow_empty=True)
    prefix = ask_text("请输入前缀文本（可为空，直接回车跳过）: ", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可为空，直接回车跳过）: ", allow_empty=True)
    result = dp.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    _produce_result(session, result, "行转列", f"关键字段={key}, 值字段={value}")


def _column_to_row(session: UserSession) -> None:
    df = _require_current(session)
    columns = ask_multi_columns("请选择要转换的字段（多个用逗号分隔）: ", df.columns)
    delimiter = ask_option("请选择分隔符:", dp.DELIMITER_OPTIONS, "逗号")
    connector = ask_text("请输入字段名与值之间的连接符（可为空，直接回车跳过）: ", allow_empty=True)
    prefix = ask_text("请输入前缀文本（可为空，直接回车跳过）: ", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可为空，直接回车跳过）: ", allow_empty=True)
    mark_mode = ask_option("请选择文本标记方式:", dp.TEXT_MARK_OPTIONS, "无标记")
    result = dp.column_to_row(df, columns, delimiter, connector, prefix, suffix, mark_mode)
    _produce_result(session, result, "列转行", f"字段={', '.join(map(str, columns))}")


def _enum_replace(session: UserSession) -> None:
    df = _require_current(session)
    path = ask_text("请输入映射表文件路径（csv/xlsx）: ")
    mapping = dp.load_mapping_table(path)
    column = ask_column("请选择需要替换枚举值的字段: ", df.columns)
    print(f"映射表共 {len(mapping)} 条有效记录")
    result = dp.replace_enum_values(df, column, mapping)
    _produce_result(session, result, "枚举值替换", f"字段={column}, 映射条目={len(mapping)}")


def _numeric_format(session: UserSession) -> None:
    df = _require_current(session)
    numeric_cols = _columns_of_type(df, NUMERICAL)
    if not numeric_cols:
        raise ValueError("当前数据没有数值型字段")
    column = ask_column("请选择数值字段: ", numeric_cols)
    places = ask_int("请输入小数位数（0-10，默认2）: ", 0, 10, default=2)
    percentage = ask_yes_no("是否转换为百分比格式？")
    scientific = ask_yes_no("是否使用科学计数法？")
    result = dp.format_numeric(df, column, places, percentage, scientific)
    _produce_result(session, result, "数值格式化", f"字段={column}, 小数位={places}")


def _date_standardize(session: UserSession) -> None:
    df = _require_current(session)
    date_cols = _columns_of_type(df, DATE) or list(df.columns)
    column = ask_column("请选择日期字段: ", date_cols)
    date_format = ask_option("请选择日期格式:", dp.DATE_FORMAT_OPTIONS, "YYYY-MM-DD")
    result = dp.standardize_dates(df, column, date_format)
    _produce_result(session, result, "日期标准化", f"字段={column}, 格式={date_format}")


def _string_process(session: UserSession) -> None:
    df = _require_current(session)
    text_cols = _columns_of_type(df, CATEGORICAL) or list(df.columns)
    column = ask_column("请选择字符串字段: ", text_cols)
    mode = ask_option("请选择字符串处理方式:", dp.STRING_MODE_OPTIONS, "去除首尾空格")
    result = dp.process_strings(df, column, mode)
    _produce_result(session, result, "字符串处理", f"字段={column}, 方式={mode}")


def _configure_rule(session: UserSession) -> None:
    df = _require_current(session)
    rule = session.formatting_rule or dp.FormattingRule()
    if ask_yes_no("是否启用数值格式化（小数位数/百分比/科学计数法）？", default=True):
        rule.decimal_places = ask_int("请输入小数位数（0-10，默认2）: ", 0, 10, default=2)
        rule.percentage = ask_yes_no("是否使用百分比格式？")
        rule.scientific = ask_yes_no("是否使用科学计数法？")
    else:
        rule.decimal_places = None
        rule.percentage = False
        rule.scientific = False
    rule.date_format = ask_option("请选择日期格式:", dp.DATE_FORMAT_OPTIONS, "YYYY-MM-DD")
    if ask_yes_no("是否启用字符串处理？"):
        rule.string_mode = ask_option("请选择字符串处理方式:", dp.STRING_MODE_OPTIONS, "去除首尾空格")
    else:
        rule.string_mode = None
    if ask_yes_no("是否使用映射表替换枚举值？"):
        path = ask_text("请输入映射表文件路径（csv/xlsx）: ")
        rule.mapping = dp.load_mapping_table(path)
        rule.mapping_column = ask_column("请选择应用映射的字段: ", df.columns)
    else:
        rule.mapping = {}
        rule.mapping_column = None
    session.formatting_rule = rule
    print_title("格式规则已保存")
    for line in _describe_rule(rule):
        print(line)


def menu_format(session: UserSession) -> None:
    run_menu(session, "数据格式操作", [
        ("1", "行转列", _row_to_column),
        ("2", "列转行（逐行模式，支持文本标记）", _column_to_row),
        ("3", "枚举值替换（映射表）", _enum_replace),
        ("4", "数值格式化（小数位/百分比/科学计数法）", _numeric_format),
        ("5", "日期标准化", _date_standardize),
        ("6", "字符串处理", _string_process),
        ("7", "配置导出用格式规则", _configure_rule),
    ])


# ---------------- 数据内容清洗 ----------------

def _missing_stats(session: UserSession) -> None:
    df = _require_current(session)
    per_field, summary = dp.missing_statistics(df)
    print_title("字段维度缺失统计")
    print_df(per_field)
    print_title("记录维度缺失统计")
    print(f"总记录数：{summary['总记录数']}")
    print(f"含缺失值记录数：{summary['含缺失值记录数']}")
    print(f"记录缺失率：{summary['记录缺失率']:.2%}")
    session.history.record("缺失值统计", f"含缺失值记录数={summary['含缺失值记录数']}")


def _drop_missing(session: UserSession) -> None:
    df = _require_current(session)
    columns = None
    if ask_yes_no("是否仅按部分字段判断缺失？（否则按所有字段判断）"):
        columns = ask_multi_columns("请选择参与判断的字段（多个用逗号分隔）: ", df.columns)
    result = dp.delete_missing_rows(df, columns)
    removed = len(df) - len(result)
    print(f"共删除 {removed} 条含缺失值的记录")
    _produce_result(session, result, "删除缺失值记录", f"删除{removed}条")


def _fill_missing(session: UserSession) -> None:
    df = _require_current(session)
    columns = ask_multi_columns("请选择要填充的字段（多个用逗号分隔）: ", df.columns)
    method = ask_option("请选择填充方式:", {
        "均值(mean)": "mean",
        "中位数(median)": "median",
        "众数(mode)": "mode",
        "前向填充(ffill)": "ffill",
        "后向填充(bfill)": "bfill",
        "指定常量(constant)": "constant",
    }, "均值(mean)")
    if method == "constant":
        value = ask_text("请输入常量值: ")
        method = f"constant:{value}"
    result = df.copy()
    for column in columns:
        result = dp.handle_missing_values_fill(result, column, method)
    _produce_result(session, result, "缺失值填充", f"字段={', '.join(map(str, columns))}, 方法={method}")


def _detect_outliers(session: UserSession) -> None:
    df = _require_current(session)
    numeric_cols = _columns_of_type(df, NUMERICAL)
    if not numeric_cols:
        raise ValueError("当前数据没有数值型字段")
    column = ask_column("请选择数值字段: ", numeric_cols)
    lower, upper = an.iqr_bounds(df, column)
    outliers = an.detect_outliers_iqr(df, column)
    ratio = len(outliers) / len(df) if len(df) else 0.0
    print(f"IQR 下界={lower:.4f}，上界={upper:.4f}，异常值数量={len(outliers)}（{ratio:.2%}）")
    print_df(outliers.head(session.preview_rows))
    session.history.record("IQR异常值检测", f"字段={column}, 异常值数量={len(outliers)}")


def _handle_outliers(session: UserSession) -> None:
    df = _require_current(session)
    numeric_cols = _columns_of_type(df, NUMERICAL)
    if not numeric_cols:
        raise ValueError("当前数据没有数值型字段")
    column = ask_column("请选择数值字段: ", numeric_cols)
    action = ask_option("请选择异常值处理方式:", {
        "标记异常值（新增标记列）": "mark",
        "截断至IQR边界": "clip",
        "替换为空值": "nan",
        "替换为中位数": "median",
    }, "标记异常值（新增标记列）")
    result = dp.handle_outliers(df, column, action)
    _produce_result(session, result, "异常值处理", f"字段={column}, 方式={action}")


def _zscore(session: UserSession) -> None:
    df = _require_current(session)
    numeric_cols = _columns_of_type(df, NUMERICAL)
    if not numeric_cols:
        raise ValueError("当前数据没有数值型字段")
    column = ask_column("请选择数值字段: ", numeric_cols)
    numeric = pd.to_numeric(df[column], errors="coerce")
    print(f"均值={numeric.mean():.4f}，标准差={numeric.std():.4f}")
    result = dp.zscore_normalize(df, column)
    _produce_result(session, result, "Z-score标准化", f"字段={column}")


def menu_clean(session: UserSession) -> None:
    run_menu(session, "数据内容清洗", [
        ("1", "缺失值统计（字段与记录维度）", _missing_stats),
        ("2", "删除含缺失值的记录", _drop_missing),
        ("3", "缺失值填充", _fill_missing),
        ("4", "IQR异常值检测", _detect_outliers),
        ("5", "异常值处理（标记/截断/置空/中位数替换）", _handle_outliers),
        ("6", "Z-score标准化", _zscore),
    ])


# ---------------- 统计分析 ----------------

def _descriptive(session: UserSession) -> None:
    df = _require_current(session)
    column = ask_column("请选择字段: ", df.columns)
    stats = an.get_descriptive_stats(df, column)
    print_title(f"字段 {column} 的描述性统计")
    if "quartiles" in stats:
        print(f"均值：{stats['mean']:.4f}")
        print(f"中位数：{stats['median']:.4f}")
        print(f"标准差：{stats['std']:.4f}")
        print(f"极差：{stats['range']:.4f}")
        print(f"25%分位数（Q1）：{stats['quartiles']['25%']:.4f}")
        print(f"75%分位数（Q3）：{stats['quartiles']['75%']:.4f}")
    else:
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [round(stats["frequencies"][k], 4) for k in stats["counts"]],
        })
        print_df(table)
        print(f"众数：{stats['mode']}")
        print(f"唯一值数量：{stats['unique_count']}")
    session.history.record("描述性统计", f"字段={column}")


def _frequency(session: UserSession) -> None:
    df = _require_current(session)
    numeric_cols = _columns_of_type(df, NUMERICAL)
    if not numeric_cols:
        raise ValueError("当前数据没有数值型字段")
    column = ask_column("请选择数值字段: ", numeric_cols)
    method = ask_option("请选择分箱方法:", {"等宽分箱": "equal_width", "等频分箱": "equal_frequency"}, "等宽分箱")
    bins = ask_int("请输入分箱数量（2-100，默认10）: ", 2, 100, default=10)
    table = an.frequency_distribution(df, column, method, bins)
    _produce_result(session, table, "频数分布", f"字段={column}, 方法={method}, 分箱数={bins}")


def _correlation(session: UserSession) -> None:
    df = _require_current(session)
    numeric_cols = _columns_of_type(df, NUMERICAL)
    if len(numeric_cols) < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数")
    columns = ask_multi_columns("请选择至少两个数值字段（多个用逗号分隔，回车表示全部数值字段）: ",
                                numeric_cols, default_all=True)
    if len(columns) < 2:
        raise ValueError("至少需要选择两个数值字段")
    method = ask_option("请选择相关系数方法:", {"Pearson": "pearson", "Spearman": "spearman"}, "Pearson")
    matrix = an.correlation_matrix(df, columns, method)
    matrix.index = [str(i) for i in matrix.index]
    matrix.columns = [str(c) for c in matrix.columns]
    table = matrix.reset_index().rename(columns={"index": "字段"})
    _produce_result(session, table, "相关系数", f"方法={method}, 字段={', '.join(matrix.columns)}")


def menu_stats(session: UserSession) -> None:
    run_menu(session, "统计分析", [
        ("1", "描述性统计", _descriptive),
        ("2", "频数分布（等宽/等频分箱）", _frequency),
        ("3", "相关系数（Pearson/Spearman）", _correlation),
    ])


# ---------------- 数据拆分与导出 ----------------

def _split_export(session: UserSession) -> None:
    df = _require_current(session)
    field_name = ask_column("请选择拆分字段（分类字段）: ", df.columns)
    groups = ex.split_by_field(df, field_name)
    print(f"将拆分为 {len(groups)} 个文件，取值包括：{'、'.join(list(groups)[:20])}")
    rule = _choose_rule_for_export(session)
    base_name = session.current_name
    out_dir = os.path.join(
        session.output_dir,
        ex.sanitize_file_name(f"{base_name}_按{field_name}拆分"),
    )
    paths = ex.export_split_files(df, field_name, out_dir, base_name, rule)
    session.history.record("数据拆分导出", f"按{field_name}拆分为{len(paths)}个文件", out_dir)
    print(f"拆分导出完成，共 {len(paths)} 个文件，保存目录：{out_dir}")


def _write_output(session: UserSession, df: pd.DataFrame, base_name: str, operation: str, rule) -> None:
    data = dp.apply_formatting_rule(df, rule) if rule is not None else df
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(session.output_dir, f"{ex.sanitize_file_name(base_name)}_{timestamp}.xlsx")
    ex.write_excel(data, path, ex.sanitize_sheet_name(base_name, set()))
    session.history.record(operation, str(base_name), path)
    print(f"已导出：{path}")


def _export_current(session: UserSession) -> None:
    df = _require_current(session)
    rule = _choose_rule_for_export(session)
    _write_output(session, df, session.current_name, "导出数据集", rule)


def _export_last_result(session: UserSession) -> None:
    if session.last_result is None:
        raise ValueError("尚无处理结果，请先执行数据处理或统计分析")
    rule = _choose_rule_for_export(session)
    _write_output(session, session.last_result, session.last_result_name or "处理结果", "导出处理结果", rule)


def _show_rule(session: UserSession) -> None:
    if session.formatting_rule is None:
        print("尚未配置格式规则（可在【数据格式操作】中配置）。")
        return
    print_title("当前格式规则")
    for line in _describe_rule(session.formatting_rule):
        print(line)


def menu_export(session: UserSession) -> None:
    run_menu(session, "数据拆分与导出", [
        ("1", "按字段值拆分并导出为多个Excel文件", _split_export),
        ("2", "导出当前数据集为Excel文件", _export_current),
        ("3", "导出最近一次处理结果", _export_last_result),
        ("4", "查看当前格式规则", _show_rule),
    ])


# ---------------- 操作历史 ----------------

def _view_history(session: UserSession) -> None:
    lines = session.history.format_lines()
    print_title("操作历史")
    if not lines:
        print("暂无历史记录。")
    for line in lines:
        print(line)


def _view_saved_result(session: UserSession) -> None:
    entries = session.history.entries
    if not entries:
        raise ValueError("暂无历史记录")
    _view_history(session)
    index = ask_int("请输入要查看的历史记录编号: ", 1, len(entries))
    entry = session.history.get(index)
    if not entry.saved_result_path:
        raise ValueError("该记录没有保存结果")
    df = hs.load_result(entry.saved_result_path)
    print_title(f"历史结果：{entry.operation_type}（{len(df)} 行，{len(df.columns)} 列）")
    print_df(df.head(session.preview_rows))
    if ask_yes_no("是否将该结果设为最近结果？"):
        session.last_result = df
        session.last_result_name = entry.operation_type
        print("已设为最近结果。")


def _save_last_result(session: UserSession) -> None:
    if session.last_result is None:
        raise ValueError("尚无处理结果")
    path = hs.save_result(session.last_result, session.output_dir, session.last_result_name or "结果")
    session.history.record("保存结果", session.last_result_name or "", path)
    print(f"结果已保存：{path}")


def _save_history_json(session: UserSession) -> None:
    default_path = os.path.join(session.output_dir, "history.json")
    raw = ask_text(f"请输入保存路径（回车使用默认路径 {default_path}）: ", allow_empty=True)
    path = raw.strip().strip('"') or default_path
    session.history.save_to_json(path)
    print(f"操作历史已保存：{path}")


def _load_history_json(session: UserSession) -> None:
    path = ask_text("请输入历史记录JSON文件路径: ")
    count = session.history.load_from_json(path)
    print(f"已加载 {count} 条历史记录。")


def menu_history(session: UserSession) -> None:
    run_menu(session, "操作历史", [
        ("1", "查看操作历史", _view_history),
        ("2", "查看历史保存结果", _view_saved_result),
        ("3", "保存最近一次处理结果", _save_last_result),
        ("4", "保存操作历史到JSON文件", _save_history_json),
        ("5", "从JSON文件加载操作历史", _load_history_json),
    ])


# ---------------- 主菜单与主循环 ----------------

MENU_HANDLERS = {
    "import": menu_import,
    "format": menu_format,
    "clean": menu_clean,
    "stats": menu_stats,
    "export": menu_export,
    "history": menu_history,
}


def _main_menu_choice() -> str:
    print_title("数据预处理与分析工具 - 主菜单")
    for key, label in MAIN_MENU_ITEMS:
        print(f"  {key}. {label}")
    print("  0. 退出程序")
    choice = ask_choice("请选择功能编号: ", ["0"] + [key for key, _ in MAIN_MENU_ITEMS])
    if choice == "0":
        raise QuitProgram()
    return SHORTCUTS[choice]


def run_app(session: UserSession) -> None:
    """主循环：支持在任意菜单中直接切换功能。"""
    target = None
    while True:
        try:
            if target is None:
                target = _main_menu_choice()
            handler = MENU_HANDLERS[target]
            target = None
            handler(session)
        except NavigationRequest as request:
            target = None if request.target == "main" else request.target
