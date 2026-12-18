"""Interactive workflows for each functional area of the tool."""
import os
from datetime import datetime
from typing import Any, Callable, List, Optional, Sequence, Tuple

import pandas as pd

import analysis
import data_import
import data_processor as dp
import splitter
from history import OperationHistory
from models import Menu, MenuItem
from session import AppState
from ui import (
    ExitApplication,
    NavigateSignal,
    ask_choice,
    ask_file_path,
    ask_index_selection,
    ask_int,
    ask_text,
    ask_yes_no,
    print_error,
    print_info,
    print_menu,
)

Handler = Callable[[AppState], None]

STRING_MODE_LABELS = [
    ("none", "不处理"),
    ("upper", "转大写"),
    ("lower", "转小写"),
    ("title", "首字母大写"),
    ("remove_spaces", "去除所有空格"),
    ("filter_special", "过滤特殊字符"),
]
NUMBER_FORMAT_LABELS = [
    ("decimal", "小数格式"),
    ("percent", "百分比格式"),
    ("scientific", "科学计数法"),
]
TEXT_MARKING_OPTIONS = [("single", "单引号"), ("double", "双引号"), ("none", "不标记")]
BINNING_LABELS = [("equal_width", "等宽分箱"), ("equal_frequency", "等频分箱")]
CORRELATION_LABELS = [("pearson", "Pearson"), ("spearman", "Spearman")]


# ---------------------------------------------------------------- generic helpers

def _execute(handler: Handler, state: AppState) -> None:
    try:
        handler(state)
    except (NavigateSignal, ExitApplication, EOFError, KeyboardInterrupt):
        raise
    except Exception as exc:
        print_error(f"操作失败：{exc}")


def _run_submenu(state: AppState, title: str,
                 actions: Sequence[Tuple[str, Handler]]) -> None:
    menu = Menu(title=title, items=[
        MenuItem(label=label, command=str(index))
        for index, (label, _) in enumerate(actions, start=1)
    ])
    options = ["0"] + [item.command for item in menu.items]
    while True:
        print_menu(menu, back_label="返回主菜单")
        choice = ask_choice("请输入操作编号: ", options)
        if choice == "0":
            return
        _, handler = actions[int(choice) - 1]
        _execute(handler, state)


def _require_data(state: AppState) -> pd.DataFrame:
    df = state.current_df
    if df is None:
        raise ValueError("当前没有可用数据，请先在“数据导入”中导入Excel文件。")
    return df


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _index_of(options: Sequence[Tuple[str, str]], value: str) -> int:
    for index, (key, _) in enumerate(options, start=1):
        if key == value:
            return index
    return 1


def _fmt(value: Any) -> str:
    if value is None:
        return "无"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def _candidate_columns(df: pd.DataFrame, numeric_only: bool) -> List[str]:
    if not numeric_only:
        return list(df.columns)
    candidates = [column for column in df.columns
                  if data_import.coerce_numeric(df[column]) is not None]
    if not candidates:
        raise ValueError("当前数据集中没有可用的数值字段。")
    return candidates


def _print_columns(candidates: Sequence[str]) -> None:
    print_info("可选字段：")
    for index, name in enumerate(candidates, start=1):
        print_info(f"  {index}. {name}")


def _pick_column(df: pd.DataFrame, prompt: str, numeric_only: bool = False) -> str:
    candidates = _candidate_columns(df, numeric_only)
    _print_columns(candidates)
    while True:
        raw = ask_text(prompt)
        if raw in candidates:
            return raw
        if raw.isdigit() and 1 <= int(raw) <= len(candidates):
            return candidates[int(raw) - 1]
        print_error("字段不存在，请输入字段名或对应编号。")


def _pick_columns(df: pd.DataFrame, prompt: str, numeric_only: bool = False) -> List[str]:
    candidates = _candidate_columns(df, numeric_only)
    _print_columns(candidates)
    indices = ask_index_selection(prompt, len(candidates))
    return [candidates[index] for index in indices]


def _save_table(state: AppState, df: pd.DataFrame, name: str) -> str:
    file_name = f"{splitter.safe_filename(name)}_{_timestamp()}.xlsx"
    path = os.path.join(state.ensure_output_dir(), file_name)
    splitter.export_dataframe(df, path, sheet_name=name)
    print_info(f"结果已保存：{path}")
    return path


def _maybe_save(state: AppState, df: pd.DataFrame, name: str, default: bool = False) -> Optional[str]:
    if ask_yes_no("是否将结果保存为Excel文件？(y/n): ", default=default):
        return _save_table(state, df, name)
    return None


def _commit_result(state: AppState, df: pd.DataFrame, operation: str, replace: bool = True) -> None:
    print_info(f"【{operation}】结果预览（前 {state.preview_rows} 行，共 {len(df)} 行）：")
    print(df.head(state.preview_rows).to_string())
    if replace:
        state.replace_current(df)
        target = state.current_name
    else:
        target = state.add_dataset(f"{state.current_name}_{operation}", df)
        state.set_current(target)
    print_info(f"已更新数据集：{target}")
    path = _maybe_save(state, df, operation)
    state.history.record(operation, path)


# ---------------------------------------------------------------- 1. data import

def import_section(state: AppState) -> None:
    _run_submenu(state, "数据导入", [
        ("导入Excel文件（选择工作表）", import_excel_file),
        ("查看当前数据集元数据", show_metadata),
        ("数据预览", preview_data),
        ("切换当前数据集", switch_dataset),
    ])


def import_excel_file(state: AppState) -> None:
    path = ask_file_path("请输入Excel文件路径（.xlsx/.xls）: ", must_exist=True,
                         extensions=(".xlsx", ".xls"))
    workbook, worksheets = data_import.inspect_workbook(path)
    print_info(f"文件格式：{workbook.file_format}，工作表数量：{workbook.sheet_count}")
    for worksheet in worksheets:
        print_info(f"  {worksheet.index + 1}. {worksheet.name}")
    indices = ask_index_selection("请选择要导入的工作表编号（如 1,3 / 2-4 / all）: ", len(worksheets))
    selected = [worksheets[index].name for index in indices]
    frames = data_import.read_worksheets(path, selected)
    state.workbook = workbook
    state.worksheets = worksheets
    last_key = None
    for name in selected:
        df = frames[name]
        key = state.add_dataset(name, df)
        summary = data_import.build_dataset_summary(key, df)
        print_info(f"已导入“{key}”：{summary.row_count} 行，{summary.column_count} 列")
        last_key = key
    state.set_current(last_key)
    state.history.record("数据导入", path)


def show_metadata(state: AppState) -> None:
    df = _require_data(state)
    print_info(f"数据集：{state.current_name}  行数：{len(df)}  列数：{len(df.columns)}")
    metadata = data_import.get_field_metadata(df)
    table = pd.DataFrame([{
        "字段名": item.name,
        "数据类型": data_import.DATA_TYPE_LABELS[item.data_type],
        "缺失比例": f"{item.missing_value_ratio:.2%}",
    } for item in metadata], columns=["字段名", "数据类型", "缺失比例"])
    print(table.to_string(index=False))


def preview_data(state: AppState) -> None:
    df = _require_data(state)
    rows = ask_int(f"请输入预览行数（1-1000，回车默认 {state.preview_rows}）: ",
                   1, 1000, default=state.preview_rows)
    state.preview_rows = rows
    print(df.head(rows).to_string())


def switch_dataset(state: AppState) -> None:
    names = list(state.datasets.keys())
    if not names:
        raise ValueError("当前没有已导入的数据集。")
    for index, name in enumerate(names, start=1):
        marker = "  (当前)" if name == state.current_name else ""
        print_info(f"  {index}. {name}{marker}")
    index = ask_int("请输入数据集编号: ", 1, len(names))
    state.set_current(names[index - 1])
    print_info(f"当前数据集已切换为：{state.current_name}")


# ---------------------------------------------------------------- 2. data format operations

def _decode_escapes(raw: str) -> str:
    return raw.replace("\\t", "\t").replace("\\n", "\n")


def _display_text(text: str) -> str:
    return _decode_escapes(text).replace("\t", "\\t").replace("\n", "\\n") or "(空)"


def _ask_setting(prompt: str, current: str) -> str:
    raw = ask_text(prompt, allow_empty=True)
    if raw == "":
        return current
    if raw.lower() == "none":
        return ""
    return _decode_escapes(raw)


def configure_transform(state: AppState) -> None:
    config = state.transform_config
    print_info("提示：回车保持当前值，输入 none 表示空值；分隔符支持 \\t 与 \\n 转义。")
    config.delimiter = _ask_setting(
        f"请输入分隔符（当前：{_display_text(config.delimiter)}）: ", config.delimiter)
    config.connector = _ask_setting(
        f"请输入连接符（当前：{_display_text(config.connector)}）: ", config.connector)
    config.prefix = _ask_setting(
        f"请输入前缀文本（当前：{_display_text(config.prefix)}）: ", config.prefix)
    config.suffix = _ask_setting(
        f"请输入后缀文本（当前：{_display_text(config.suffix)}）: ", config.suffix)
    print_info("文本标记方式（仅列转行生效）：1. 单引号  2. 双引号  3. 不标记")
    current_index = _index_of(TEXT_MARKING_OPTIONS, config.text_marking_mode)
    index = ask_int(f"请选择文本标记方式（回车保持当前 {current_index}）: ", 1, 3,
                    default=current_index)
    config.text_marking_mode = TEXT_MARKING_OPTIONS[index - 1][0]
    print_info("转换参数已更新：" +
               f"分隔符={_display_text(config.delimiter)}，连接符={_display_text(config.connector)}，"
               f"前缀={_display_text(config.prefix)}，后缀={_display_text(config.suffix)}，"
               f"文本标记={dict(TEXT_MARKING_OPTIONS)[config.text_marking_mode]}")


def run_row_to_column(state: AppState) -> None:
    df = _require_data(state)
    key = _pick_column(df, "请选择聚合键字段（名称或编号）: ")
    value = _pick_column(df, "请选择值字段（名称或编号）: ")
    state.transform_config.mode = "row_to_column"
    result = dp.row_to_column(df, key, value, state.transform_config)
    _commit_result(state, result, "行转列", replace=False)


def run_column_to_row(state: AppState) -> None:
    df = _require_data(state)
    columns = _pick_columns(df, "请选择参与行模式转换的字段编号（如 1,2 或 all）: ")
    state.transform_config.mode = "column_to_row"
    result = dp.column_to_row(df, columns, state.transform_config)
    combined = dp.combine_row_texts(result, state.transform_config.connector)
    print_info("行模式转换结果（按连接符合并）：")
    print(combined)
    _commit_result(state, result, "列转行", replace=False)


def configure_formatting(state: AppState) -> None:
    rule = state.formatting_rule
    rule.decimal_places = ask_int(
        f"请输入小数位数（0-10，当前 {rule.decimal_places}，回车保持）: ", 0, 10,
        default=rule.decimal_places)
    print_info("数值格式：1. 小数格式  2. 百分比格式  3. 科学计数法")
    current_index = _index_of(NUMBER_FORMAT_LABELS, rule.number_format)
    index = ask_int(f"请选择数值格式（回车保持当前 {current_index}）: ", 1, 3, default=current_index)
    rule.number_format = NUMBER_FORMAT_LABELS[index - 1][0]
    while True:
        raw = ask_text(f"请输入日期格式（如 %Y-%m-%d，当前 {rule.date_format}，回车保持）: ",
                       allow_empty=True)
        if raw == "":
            break
        try:
            datetime.now().strftime(raw)
        except ValueError:
            print_error("日期格式不合法，请重新输入。")
            continue
        rule.date_format = raw
        break
    print_info("字符串处理方式：" + "  ".join(f"{i}. {label}" for i, (_, label)
                                         in enumerate(STRING_MODE_LABELS, start=1)))
    current_index = _index_of(STRING_MODE_LABELS, rule.string_processing_mode)
    index = ask_int(f"请选择字符串处理方式（回车保持当前 {current_index}）: ", 1,
                    len(STRING_MODE_LABELS), default=current_index)
    rule.string_processing_mode = STRING_MODE_LABELS[index - 1][0]
    while True:
        raw = ask_text("请输入映射表路径（.xlsx/.csv，回车保持，输入 none 清除）: ", allow_empty=True)
        if raw == "":
            break
        if raw.lower() == "none":
            rule.mapping_path = None
            break
        path = os.path.abspath(raw.strip().strip('"').strip("'"))
        if not os.path.isfile(path):
            print_error("映射表文件不存在，请重新输入。")
            continue
        rule.mapping_path = path
        break
    print_info(f"格式化规则已更新：小数位数={rule.decimal_places}，数值格式={rule.number_format}，"
               f"日期格式={rule.date_format}，字符串处理={rule.string_processing_mode}，"
               f"映射表={rule.mapping_path or '无'}")


def run_enum_replacement(state: AppState) -> None:
    df = _require_data(state)
    column = _pick_column(df, "请选择需要替换枚举值的字段（名称或编号）: ")
    path = ask_file_path("请输入映射表文件路径（.xlsx/.csv，第一列原值、第二列新值）: ",
                         must_exist=True, extensions=(".xlsx", ".csv"))
    mapping = dp.load_mapping_table(path)
    result = dp.replace_enum_values(df, column, mapping)
    changed = int((result[column].astype(str) != df[column].astype(str)).sum())
    print_info(f"已替换 {changed} 条记录的枚举值。")
    _commit_result(state, result, "枚举值替换", replace=True)


def run_apply_formatting(state: AppState) -> None:
    df = _require_data(state)
    result = dp.apply_formatting_rule(df, state.formatting_rule)
    _commit_result(state, result, "数据格式化", replace=True)


def format_section(state: AppState) -> None:
    _run_submenu(state, "数据格式操作", [
        ("设置行列转换参数（分隔符/连接符/前缀/后缀/文本标记）", configure_transform),
        ("行转列（按键字段聚合）", run_row_to_column),
        ("列转行（按行模式转换）", run_column_to_row),
        ("设置数据格式化规则", configure_formatting),
        ("枚举值替换（映射表）", run_enum_replacement),
        ("对当前数据应用格式化规则", run_apply_formatting),
    ])


# ---------------------------------------------------------------- 3. data content cleaning

def show_missing_statistics(state: AppState) -> None:
    df = _require_data(state)
    stats = dp.missing_value_statistics(df)
    print_info(f"记录总数：{stats['record_count']}，完整记录数：{stats['complete_record_count']}，"
               f"缺失单元格总数：{stats['total_missing_cells']}")
    field_table = pd.DataFrame({
        "字段名": list(stats["field_missing_ratio"].keys()),
        "缺失比例": [f"{ratio:.2%}" for ratio in stats["field_missing_ratio"].values()],
    }, columns=["字段名", "缺失比例"])
    print_info("字段维度统计：")
    print(field_table.to_string(index=False))
    print_info("记录维度统计：")
    record_counts = stats["record_missing_count"].value_counts().sort_index()
    for missing_number, count in record_counts.items():
        print_info(f"  缺失 {missing_number} 个字段的记录：{count} 条")


def handle_missing(state: AppState) -> None:
    df = _require_data(state)
    print_info("1. 删除含缺失值的记录  2. 填充缺失值")
    mode = ask_int("请选择处理方式（1/2）: ", 1, 2)
    if mode == 1:
        columns = _pick_columns(df, "请选择判断缺失的字段编号（如 1,2 或 all）: ")
        result = dp.delete_missing_rows(df, columns)
        print_info(f"删除前 {len(df)} 行，删除后 {len(result)} 行。")
        _commit_result(state, result, "删除缺失值", replace=True)
        return
    column = _pick_column(df, "请选择需要填充的字段（名称或编号）: ")
    print_info("填充方式：mean(均值) median(中位数) mode(众数) ffill(前值填充) "
               "bfill(后值填充) zero(补0) constant(自定义常量)")
    method = ask_choice("请输入填充方式: ", list(dp.MISSING_FILL_METHODS) + ["constant"])
    if method == "constant":
        value = ask_text("请输入填充常量: ")
        result = dp.fill_missing_with_constant(df, column, value)
        operation = "常量填充"
    else:
        result = dp.handle_missing_values_fill(df, column, method)
        operation = "缺失值填充"
    _commit_result(state, result, operation, replace=True)


def _show_bounds(values: pd.Series) -> Tuple[float, float]:
    q1, q3, lower, upper = analysis.compute_iqr_bounds(values)
    print_info(f"Q1={q1:.4f}  Q3={q3:.4f}  IQR下界={lower:.4f}  IQR上界={upper:.4f}")
    return lower, upper


def detect_outlier_section(state: AppState) -> None:
    df = _require_data(state)
    column = _pick_column(df, "请选择数值字段（名称或编号）: ", numeric_only=True)
    values = data_import.coerce_numeric(df[column]).dropna().astype(float)
    if not values.empty:
        _show_bounds(values)
    outliers = analysis.detect_outliers_iqr(df, column)
    ratio = len(outliers) / max(len(df), 1)
    print_info(f"异常值数量：{len(outliers)}（占比 {ratio:.2%}）")
    if not outliers.empty:
        print(outliers.head(state.preview_rows).to_string())


def handle_outlier_section(state: AppState) -> None:
    df = _require_data(state)
    column = _pick_column(df, "请选择数值字段（名称或编号）: ", numeric_only=True)
    values = data_import.coerce_numeric(df[column]).dropna().astype(float)
    if values.empty:
        raise ValueError("该字段没有有效数值。")
    lower, upper = _show_bounds(values)
    print_info("处理方式：mark(标记异常值)  clip(替换为边界值)  remove(删除异常记录)")
    mode = ask_choice("请输入处理方式: ", list(dp.OUTLIER_HANDLING_MODES))
    result = dp.handle_outliers(df, column, mode, lower, upper)
    _commit_result(state, result, "异常值处理", replace=True)


def zscore_section(state: AppState) -> None:
    df = _require_data(state)
    column = _pick_column(df, "请选择数值字段（名称或编号）: ", numeric_only=True)
    result, mean, std = dp.zscore_normalize(df, column)
    print_info(f"均值={mean:.4f}，标准差={std:.4f}，新增字段：{column}{dp.ZSCORE_SUFFIX}")
    _commit_result(state, result, "Z-score标准化", replace=True)


def clean_section(state: AppState) -> None:
    _run_submenu(state, "数据内容清洗", [
        ("缺失值统计（字段/记录维度）", show_missing_statistics),
        ("缺失值处理（删除或填充）", handle_missing),
        ("异常值检测（IQR算法）", detect_outlier_section),
        ("异常值处理（标记/替换/删除）", handle_outlier_section),
        ("Z-score标准化", zscore_section),
    ])


# ---------------------------------------------------------------- 4. statistical analysis

def descriptive_section(state: AppState) -> None:
    df = _require_data(state)
    column = _pick_column(df, "请选择字段（名称或编号）: ")
    stats = analysis.get_descriptive_stats(df, column)
    if "mean" in stats:
        rows = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差", stats["std"]),
            ("极差", stats["range"]),
            ("25%分位数(Q1)", stats["quartiles"]["25%"]),
            ("75%分位数(Q3)", stats["quartiles"]["75%"]),
        ]
        table = pd.DataFrame(rows, columns=["指标", "数值"])
        table["数值"] = table["数值"].map(_fmt)
        print_info(f"字段“{column}”为数值字段，描述性统计：")
        print(table.to_string(index=False))
        _maybe_save(state, table, f"描述性统计_{column}")
        state.history.record(f"描述性统计_{column}")
    else:
        print_info(f"字段“{column}”为分类字段，唯一值数量：{stats['unique_count']}，"
                   f"众数：{_fmt(stats['mode'])}")
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [f"{stats['frequencies'][key]:.2%}" for key in stats["counts"]],
        }, columns=["取值", "频数", "频率"])
        print(table.to_string(index=False))
        _maybe_save(state, table, f"分类统计_{column}")
        state.history.record(f"分类统计_{column}")


def distribution_section(state: AppState) -> None:
    df = _require_data(state)
    column = _pick_column(df, "请选择数值字段（名称或编号）: ", numeric_only=True)
    print_info("分箱方式：1. 等宽分箱  2. 等频分箱")
    method_index = ask_int("请选择分箱方式（1/2）: ", 1, 2)
    method = BINNING_LABELS[method_index - 1][0]
    bins = ask_int("请输入分箱数（2-100，回车默认 10）: ", 2, 100, default=10)
    table = analysis.frequency_distribution(df, column, method, bins)
    print(table.to_string(index=False))
    name = f"频数分布_{column}"
    _maybe_save(state, table, name)
    state.history.record(name)


def correlation_section(state: AppState) -> None:
    df = _require_data(state)
    columns = _pick_columns(df, "请选择至少两个数值字段编号（如 1,2,3）: ", numeric_only=True)
    if len(columns) < 2:
        raise ValueError("相关系数分析至少需要选择两个数值字段。")
    print_info("相关系数方法：1. Pearson  2. Spearman")
    method_index = ask_int("请选择方法（1/2）: ", 1, 2)
    method = CORRELATION_LABELS[method_index - 1][0]
    matrix = analysis.correlation_matrix(df, columns, method)
    print(matrix.round(4).to_string())
    table = matrix.copy()
    table.insert(0, "字段", list(matrix.index))
    table = table.reset_index(drop=True)
    name = f"相关系数_{method}"
    _maybe_save(state, table, name)
    state.history.record(name)


def stats_section(state: AppState) -> None:
    _run_submenu(state, "统计分析", [
        ("描述性统计（数值/分类字段）", descriptive_section),
        ("频数分布（等宽/等频分箱）", distribution_section),
        ("相关系数（Pearson/Spearman）", correlation_section),
    ])


# ---------------------------------------------------------------- 5. splitting and export

def split_and_export(state: AppState) -> None:
    df = _require_data(state)
    field = _pick_column(df, "请选择分类字段（名称或编号）: ")
    groups = splitter.split_by_field(df, field)
    if not groups:
        raise ValueError("所选字段没有可用于拆分的有效值。")
    print_info("拆分类别及记录数：")
    for name, group in groups.items():
        print_info(f"  {name}: {len(group)} 条")
    default_dir = state.output_dir
    output_dir = ask_text(f"请输入输出目录（回车默认 {default_dir}）: ", allow_empty=True)
    output_dir = os.path.abspath(output_dir.strip('"').strip("'")) if output_dir else default_dir
    default_base = state.current_name or "数据"
    base_name = ask_text(f"请输入文件名前缀（回车默认 {default_base}）: ", allow_empty=True)
    base_name = base_name or default_base
    apply_rule = ask_yes_no("导出时是否应用当前格式化规则？(y/n，默认 n): ", default=False)
    rule = state.formatting_rule if apply_rule else None
    outputs = splitter.export_split(df, field, output_dir, base_name, rule)
    print_info(f"共生成 {len(outputs)} 个独立Excel文件：")
    for original, output in zip(groups.keys(), outputs):
        note = "" if original == output.sheet_name else f"（类别“{original}”的工作表名已调整）"
        print_info(f"  {output.file_path}  工作表：{output.sheet_name}{note}")
        state.history.record("数据拆分导出", output.file_path)


def export_current(state: AppState) -> None:
    df = _require_data(state)
    apply_rule = ask_yes_no("导出时是否应用当前格式化规则？(y/n，默认 n): ", default=False)
    rule = state.formatting_rule if apply_rule else None
    default_path = os.path.join(state.ensure_output_dir(),
                                f"{splitter.safe_filename(state.current_name)}.xlsx")
    raw = ask_text(f"请输入保存路径（回车默认 {default_path}）: ", allow_empty=True)
    path = os.path.abspath(raw.strip('"').strip("'")) if raw else default_path
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    output = splitter.export_dataframe(df, path, sheet_name=state.current_name or "Sheet1",
                                       rule=rule)
    print_info(f"已导出：{output.file_path}（工作表：{output.sheet_name}）")
    state.history.record("数据导出", output.file_path)


def split_section(state: AppState) -> None:
    _run_submenu(state, "数据拆分与导出", [
        ("按分类字段拆分并导出为多个Excel文件", split_and_export),
        ("导出当前数据为Excel文件", export_current),
    ])


# ---------------------------------------------------------------- 6. history

def view_history(state: AppState) -> None:
    for line in state.history.format_lines():
        print_info(line)


def save_history(state: AppState) -> None:
    default_path = os.path.join(state.ensure_output_dir(), "history.json")
    raw = ask_text(f"请输入保存路径（回车默认 {default_path}）: ", allow_empty=True)
    path = os.path.abspath(raw.strip('"').strip("'")) if raw else default_path
    state.history.save(path)
    print_info(f"操作历史已保存：{path}")


def load_history(state: AppState) -> None:
    path = ask_file_path("请输入历史记录文件路径（.json）: ", must_exist=True, extensions=(".json",))
    state.history = OperationHistory.load(path)
    print_info(f"已加载操作历史，共 {len(state.history.entries)} 条记录。")


def load_result_file(state: AppState) -> None:
    path = ask_file_path("请输入历史结果文件路径（.xlsx）: ", must_exist=True, extensions=(".xlsx",))
    workbook, worksheets = data_import.inspect_workbook(path)
    print_info(f"工作表数量：{workbook.sheet_count}")
    for worksheet in worksheets:
        print_info(f"  {worksheet.index + 1}. {worksheet.name}")
    indices = ask_index_selection("请选择要加载的工作表编号（如 1,2 / all）: ", len(worksheets))
    names = [worksheets[index].name for index in indices]
    frames = data_import.read_worksheets(path, names)
    last_key = None
    for name in names:
        last_key = state.add_dataset(name, frames[name])
        print_info(f"已加载结果“{last_key}”：{len(frames[name])} 行")
    state.set_current(last_key)
    state.history.record("加载历史结果", path)


def history_section(state: AppState) -> None:
    _run_submenu(state, "操作历史", [
        ("查看操作历史", view_history),
        ("保存操作历史（JSON）", save_history),
        ("加载操作历史（JSON）", load_history),
        ("加载历史结果文件（Excel）", load_result_file),
    ])


SECTION_HANDLERS = {
    "1": import_section,
    "2": format_section,
    "3": clean_section,
    "4": stats_section,
    "5": split_section,
    "6": history_section,
}
