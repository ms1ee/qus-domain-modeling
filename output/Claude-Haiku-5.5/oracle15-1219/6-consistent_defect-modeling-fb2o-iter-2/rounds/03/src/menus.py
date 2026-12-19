"""交互式菜单模块：把各功能模块的命令行流程组织在一起。"""

import os
from datetime import datetime
from typing import Callable, Dict, List, Optional

import pandas as pd

from . import analysis, data_import, data_processor, formatting, history, splitting, transformation
from .cli import (
    BackToMain,
    SwitchModule,
    ask_choice,
    ask_columns,
    ask_float,
    ask_int,
    ask_text,
    ask_yes_no,
    print_dataframe,
    print_hint,
    print_title,
)
from .state import AppState

_PASS_THROUGH = (BackToMain, SwitchModule, EOFError, KeyboardInterrupt)

STAT_LABELS = {
    "mean": "均值", "median": "中位数", "std": "标准差", "range": "极差",
    "quartiles": "四分位数", "counts": "频数", "frequencies": "频率",
    "mode": "众数", "unique_count": "唯一值数量", "type": "类型",
    "min": "最小日期", "max": "最大日期", "min_length": "最短长度",
    "max_length": "最长长度",
}


# ---------------- 通用辅助 ----------------

def _run_submenu(title: str, options: List[str], actions: List[Callable], state: AppState) -> None:
    """通用子菜单循环：最后一个选项为返回上级。单个操作出错时给出提示并继续。"""
    while True:
        choice = ask_choice(title, options)
        if choice == len(options):
            return
        try:
            actions[choice - 1](state)
        except _PASS_THROUGH:
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")


def _require_workbook(state: AppState):
    if state.workbook is None:
        raise ValueError("请先导入Excel文件。")
    return state.workbook


def _field_label(meta: dict) -> str:
    category = "，分类字段" if meta["isCategorical"] else ""
    return (f"{data_import.DATA_TYPE_LABELS[meta['dataType']]}{category}，"
            f"缺失 {meta['missingProportion']:.2%}")


def _select_fields(df: pd.DataFrame, prompt: str, dtype: Optional[str] = None,
                   min_count: int = 1, max_count: Optional[int] = None) -> List[str]:
    meta = data_import.get_field_metadata(df)
    if dtype:
        meta = [m for m in meta if m["dataType"] == dtype]
    if not meta:
        raise ValueError("没有符合条件的字段可供选择。")
    names = [m["name"] for m in meta]
    labels = {m["name"]: _field_label(m) for m in meta}
    return ask_columns(names, prompt, labels, min_count, max_count)


def _choose_key(title: str, mapping: Dict[str, str]) -> str:
    keys = list(mapping.keys())
    index = ask_choice(title, [mapping[k] for k in keys])
    return keys[index - 1]


def _ask_delimiter() -> str:
    index = ask_choice("请选择分隔符", [label for label, _ in transformation.DELIMITER_OPTIONS])
    return transformation.DELIMITER_OPTIONS[index - 1][1]


def _ask_encoding() -> str:
    encoding = ask_text("请输入编码", default="utf-8-sig")
    return splitting.validate_encoding(encoding)


def _print_nested(data: dict, indent: int = 2) -> None:
    for key, value in data.items():
        label = STAT_LABELS.get(str(key), str(key))
        if isinstance(value, dict):
            print(f"{' ' * indent}{label}:")
            _print_nested(value, indent + 2)
        else:
            text = f"{value:.4f}" if isinstance(value, float) else str(value)
            print(f"{' ' * indent}{label}: {text}")


def _finish(state: AppState, result: pd.DataFrame, operation: str,
            on_accept: Optional[Callable[[], None]] = None) -> None:
    """统一的结果处理：预览、设为当前数据、保存到文件并记录历史。"""
    print_title(f"{operation} 结果预览")
    print_dataframe(result, state.preview_rows)
    result_path = ""
    if ask_yes_no("是否将结果设为当前工作数据？", default=True):
        state.working_df = result
        if on_accept is not None:
            on_accept()
        print("已更新当前工作数据。")
    if ask_yes_no("是否将结果保存到文件？", default=False):
        result_path = _save_result(state, result, operation)
    state.history.add(operation, result_path)


def _save_result(state: AppState, df: pd.DataFrame, operation: str) -> str:
    index = ask_choice("请选择保存格式", ["Excel (.xlsx)", "CSV (.csv)"])
    fmt = "xlsx" if index == 1 else "csv"
    delimiter, encoding = ",", "utf-8-sig"
    if fmt == "csv":
        delimiter = _ask_delimiter()
        encoding = _ask_encoding()
    base = ask_text("请输入文件名（不含扩展名）", default=operation)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    file_name = f"{splitting.sanitize_file_name(base, set())}_{stamp}.{fmt}"
    path = os.path.join(state.output_dir, file_name)
    saved = splitting.export_dataframe(df, path, fmt, delimiter, encoding)
    print(f"结果已保存：{os.path.abspath(saved)}")
    return saved


# ---------------- 主菜单 ----------------

def run_app(state: AppState) -> None:
    """主循环：显示主菜单，并支持通过 @编号 直接跳转到其他功能模块。"""
    target: Optional[int] = None
    while True:
        try:
            if target is None:
                print_hint()
                options = [label for label, _ in MAIN_MENU] + ["退出程序"]
                choice = ask_choice("主菜单", options)
                if choice == len(options):
                    print("再见！")
                    return
                target = choice
            _, handler = MAIN_MENU[target - 1]
            handler(state)
            target = None
        except SwitchModule as exc:
            target = exc.target
        except BackToMain:
            target = None


# ---------------- 数据导入 ----------------

def import_menu(state: AppState) -> None:
    options = ["导入Excel文件", "选择当前工作表", "查看字段元数据", "数据预览",
               "恢复为原始数据", "返回主菜单"]
    actions = [_import_file, _select_sheet, _show_metadata, _preview, _restore_original]
    _run_submenu("数据导入", options, actions, state)


def _import_file(state: AppState) -> None:
    path = ask_text("请输入Excel文件路径（.xlsx 或 .xls）")
    workbook = data_import.open_workbook(path)
    print(f"文件: {workbook.file_name}  格式: {workbook.format}  工作表数量: {workbook.sheet_count}")
    for index, name in enumerate(workbook.sheet_names, start=1):
        print(f"  {index}. {name}")
    mode = ask_choice("导入方式", ["导入单个工作表", "批量导入全部工作表"])
    if mode == 1:
        index = ask_int("请输入要导入的工作表编号", min_value=1, max_value=workbook.sheet_count)
        names = [workbook.sheet_names[index - 1]]
    else:
        names = list(workbook.sheet_names)
    data_import.load_sheets(workbook, names)
    state.workbook = workbook
    state.select_sheet(names[0])
    print(f"已导入 {len(names)} 个工作表，当前工作表：{names[0]}")
    state.history.add("数据导入", workbook.file_path)


def _select_sheet(state: AppState) -> None:
    workbook = _require_workbook(state)
    index = ask_choice("选择工作表", workbook.sheet_names)
    state.select_sheet(workbook.sheet_names[index - 1])
    print(f"当前工作表已切换为：{state.current_sheet}")


def _show_metadata(state: AppState) -> None:
    df = state.require_data()
    print(f"当前工作表: {state.current_sheet}  记录数: {len(df)}  字段数: {df.shape[1]}")
    print_dataframe(data_import.metadata_table(df))


def _preview(state: AppState) -> None:
    df = state.require_data()
    rows = ask_int("请输入预览行数", default=state.preview_rows, min_value=1, max_value=1000)
    state.preview_rows = rows
    print_dataframe(data_import.preview(df, rows))


def _restore_original(state: AppState) -> None:
    _require_workbook(state)
    state.select_sheet(state.current_sheet)
    print("已恢复为原始数据。")


# ---------------- 数据格式操作 ----------------

def format_menu(state: AppState) -> None:
    options = ["行列转换", "枚举值替换", "数值格式化", "日期标准化",
               "字符串处理", "查看/配置格式化规则（用于导出）", "返回主菜单"]
    actions = [_transform_menu, _mapping_action, _number_action, _date_action,
               _string_action, _rule_action]
    _run_submenu("数据格式操作", options, actions, state)


def _transform_menu(state: AppState) -> None:
    options = ["行转列（聚合）", "列转行（逐行拼接）", "返回上级菜单"]
    actions = [_row_to_column_action, _column_to_row_action]
    _run_submenu("行列转换", options, actions, state)


def _ask_config(row_to_column: bool) -> transformation.TransformationConfig:
    if row_to_column:
        delimiter = _ask_delimiter()
        connector = ask_text("请输入中间连接符（同一行多个值字段之间，无则直接回车）",
                             allow_empty=True)
        marking = "none"
    else:
        delimiter = ","
        connector = ""
        index = ask_choice("请选择文本标记方式",
                           list(transformation.TEXT_MARKING_MODES.values()))
        marking = list(transformation.TEXT_MARKING_MODES.keys())[index - 1]
    prefix = ask_text("请输入前缀文本（无则直接回车）", allow_empty=True)
    suffix = ask_text("请输入后缀文本（无则直接回车）", allow_empty=True)
    return transformation.TransformationConfig(
        delimiter=delimiter, connector=connector, prefix=prefix,
        suffix=suffix, text_marking_mode=marking,
    )


def _row_to_column_action(state: AppState) -> None:
    df = state.require_data()
    keys = _select_fields(df, "请选择聚合键字段", min_count=1)
    values = _select_fields(df, "请选择值字段", min_count=1)
    config = _ask_config(row_to_column=True)
    result = transformation.row_to_column(df, keys, values, config)
    _finish(state, result, "行转列")


def _column_to_row_action(state: AppState) -> None:
    df = state.require_data()
    values = _select_fields(df, "请选择需要逐行拼接的字段", min_count=1)
    config = _ask_config(row_to_column=False)
    result = transformation.column_to_row(df, values, config)
    _finish(state, result, "列转行")


def _mapping_action(state: AppState) -> None:
    df = state.require_data()
    column = _select_fields(df, "请选择需要替换枚举值的字段", max_count=1)[0]
    print("请输入映射关系，格式为 原值=新值，多组之间用逗号或分号分隔。例如：男=M,女=F")
    text = ask_text("映射关系")
    mapping = formatting.parse_mapping_text(text)
    print("映射关系：" + ", ".join(f"{k} → {v}" for k, v in mapping.items()))
    result = formatting.apply_value_mapping(df, column, mapping)

    def accept() -> None:
        state.formatting_rule.value_mappings[column] = mapping

    _finish(state, result, "枚举值替换", accept)


def _number_action(state: AppState) -> None:
    df = state.require_data()
    columns = _select_fields(df, "请选择需要格式化的数值字段", dtype="numerical")
    rule = state.formatting_rule
    places = ask_int("请输入小数位数", default=rule.decimal_places, min_value=0, max_value=10)
    number_format = _choose_key("请选择数值格式", formatting.NUMBER_FORMATS)
    result = df.copy()
    for column in columns:
        result = formatting.format_numeric(result, column, places, number_format)

    def accept() -> None:
        state.formatting_rule.decimal_places = places
        state.formatting_rule.number_format = number_format

    _finish(state, result, "数值格式化", accept)


def _date_action(state: AppState) -> None:
    df = state.require_data()
    columns = _select_fields(df, "请选择需要标准化的日期字段")
    date_kind = _choose_key("请选择 ISO 8601 输出格式", formatting.DATE_FORMATS)
    result = df.copy()
    for column in columns:
        result = formatting.format_date(result, column, date_kind)

    def accept() -> None:
        state.formatting_rule.date_format = date_kind

    _finish(state, result, "日期标准化", accept)


def _string_action(state: AppState) -> None:
    df = state.require_data()
    columns = _select_fields(df, "请选择需要处理的文本字段", dtype="text")
    mode = _choose_key("请选择字符串处理方式", formatting.STRING_MODES)
    result = df.copy()
    for column in columns:
        result = formatting.process_string(result, column, mode)

    def accept() -> None:
        state.formatting_rule.string_processing_mode = mode

    _finish(state, result, "字符串处理", accept)


def _rule_action(state: AppState) -> None:
    rule = state.formatting_rule
    print(f"当前格式化规则：{rule.describe()}")
    rule.decimal_places = ask_int("请输入小数位数", default=rule.decimal_places,
                                  min_value=0, max_value=10)
    rule.number_format = _choose_key("请选择数值格式", formatting.NUMBER_FORMATS)
    rule.date_format = _choose_key("请选择日期格式（ISO 8601）", formatting.DATE_FORMATS)
    rule.string_processing_mode = _choose_key("请选择字符串处理方式", formatting.STRING_MODES)
    print(f"规则已更新：{rule.describe()}")


# ---------------- 数据内容清洗 ----------------

def cleaning_menu(state: AppState) -> None:
    options = ["缺失值统计（按记录）", "缺失值处理（删除/填充）", "异常值检测（IQR）",
               "异常值处理（标记/替换）", "Z-score 标准化", "返回主菜单"]
    actions = [_missing_stats, _missing_handle, _outlier_detect, _outlier_handle, _zscore_action]
    _run_submenu("数据内容清洗", options, actions, state)


def _missing_stats(state: AppState) -> None:
    df = state.require_data()
    stats = analysis.missing_record_stats(df)
    print(f"记录总数: {stats['total_records']}")
    print(f"含缺失值的记录数: {stats['records_with_missing']}")
    print(f"完整记录数: {stats['complete_records']}")
    print(f"含缺失值记录占比: {stats['missing_proportion']:.2%}")


def _missing_handle(state: AppState) -> None:
    df = state.require_data()
    index = ask_choice("缺失值处理方式", ["删除含缺失值的记录", "填充数值字段的缺失值"])
    if index == 1:
        result = data_processor.delete_missing_rows(df)
        _finish(state, result, "删除缺失记录")
        return
    column = _select_fields(df, "请选择要填充的数值字段", dtype="numerical", max_count=1)[0]
    method_index = ask_choice("填充方式", ["均值（mean）", "中位数（median）",
                                           "众数（mode）", "自定义值"])
    if method_index == 4:
        value = ask_float("请输入自定义填充值")
        method = f"custom:{value}"
    else:
        method = ["mean", "median", "mode"][method_index - 1]
    result = data_processor.handle_missing_values_fill(df, column, method)
    _finish(state, result, f"缺失值填充({column})")


def _outlier_detect(state: AppState) -> None:
    df = state.require_data()
    column = _select_fields(df, "请选择数值字段", dtype="numerical", max_count=1)[0]
    lower, upper, q1, q3 = analysis.iqr_bounds(df, column)
    print(f"Q1={q1:.4f}  Q3={q3:.4f}  下界={lower:.4f}  上界={upper:.4f}")
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"检测到异常值 {len(outliers)} 条")
    if len(outliers) > 0:
        print_dataframe(outliers, state.preview_rows)


def _outlier_handle(state: AppState) -> None:
    df = state.require_data()
    column = _select_fields(df, "请选择数值字段", dtype="numerical", max_count=1)[0]
    method_index = ask_choice("异常值检测方法", ["IQR（四分位距）", "Z-score"])
    method = "iqr" if method_index == 1 else "zscore"
    threshold = 3.0
    if method == "zscore":
        threshold = ask_float("请输入 Z-score 阈值（大于 0，常用 2~3）", default=3.0, min_value=0)
    action_index = ask_choice("异常值处理方式", ["标记异常值（新增标记列）", "替换为正常值中位数"])
    action = "mark" if action_index == 1 else "replace"
    result = data_processor.handle_outliers(df, column, method, action, threshold)
    _finish(state, result, f"异常值处理({column})")


def _zscore_action(state: AppState) -> None:
    df = state.require_data()
    column = _select_fields(df, "请选择需要标准化的数值字段", dtype="numerical", max_count=1)[0]
    result = data_processor.zscore_normalize(df, column)
    _finish(state, result, f"Z-score标准化({column})")


# ---------------- 统计分析 ----------------

def analysis_menu(state: AppState) -> None:
    options = ["描述性统计", "数据分布（频数分布表）", "相关系数分析", "返回主菜单"]
    actions = [_descriptive_action, _distribution_action, _correlation_action]
    _run_submenu("统计分析", options, actions, state)


def _descriptive_action(state: AppState) -> None:
    df = state.require_data()
    column = _select_fields(df, "请选择需要统计的字段", max_count=1)[0]
    stats = analysis.get_descriptive_stats(df, column)
    print_title(f"字段 '{column}' 的描述性统计")
    _print_nested(stats)


def _distribution_action(state: AppState) -> None:
    df = state.require_data()
    column = _select_fields(df, "请选择数值字段", dtype="numerical", max_count=1)[0]
    method_index = ask_choice("分箱方法", ["等宽分箱", "等频分箱"])
    method = "equal_width" if method_index == 1 else "equal_frequency"
    bins = ask_int("请输入分箱数量", default=10, min_value=2, max_value=100)
    table = analysis.frequency_distribution(df, column, method, bins)
    print_title(f"字段 '{column}' 的频数分布表")
    print_dataframe(table)


def _correlation_action(state: AppState) -> None:
    df = state.require_data()
    columns = _select_fields(df, "请选择至少两个数值字段", dtype="numerical", min_count=2)
    method_index = ask_choice("相关系数方法", ["Pearson", "Spearman"])
    method = "pearson" if method_index == 1 else "spearman"
    matrix = analysis.correlation_matrix(df, columns, method)
    print_title(f"相关系数矩阵（{method}）")
    print(matrix.round(4).to_string())


# ---------------- 数据拆分与导出 ----------------

def export_menu(state: AppState) -> None:
    options = ["按分类字段拆分并导出为 Excel（每个值一个文件）",
               "按分类字段拆分并导出为 CSV（每个值一个文件）",
               "导出当前数据为单个文件", "返回主菜单"]
    actions = [lambda s: _split_export(s, "xlsx"),
               lambda s: _split_export(s, "csv"),
               _export_whole]
    _run_submenu("数据拆分与导出", options, actions, state)


def _split_export(state: AppState, fmt: str) -> None:
    df = state.require_data()
    field = _select_fields(df, "请选择用于拆分的分类字段", max_count=1)[0]
    groups = splitting.split_by_field(df, field)
    print(f"按字段 '{field}' 共拆分为 {len(groups)} 个分组：{', '.join(groups.keys())}")
    apply_rule = ask_yes_no("导出时是否应用当前格式化规则？", default=False)
    rule = state.formatting_rule if apply_rule else None
    out_dir = ask_text("请输入输出目录", default=state.output_dir)
    state.output_dir = out_dir
    if fmt == "xlsx":
        results = splitting.export_split_excel(groups, out_dir, rule)
    else:
        delimiter = _ask_delimiter()
        encoding = _ask_encoding()
        results = splitting.export_split_csv(groups, out_dir, delimiter, encoding, rule)
    print("导出完成：")
    for file_name, sheet in results:
        suffix = f"，工作表: {sheet}" if sheet else ""
        print(f"  文件: {file_name}{suffix}")
    state.history.add(f"拆分导出({fmt})", os.path.abspath(out_dir))


def _export_whole(state: AppState) -> None:
    df = state.require_data()
    apply_rule = ask_yes_no("导出时是否应用当前格式化规则？", default=False)
    data = formatting.apply_formatting_rule(df, state.formatting_rule) if apply_rule else df
    path = _save_result(state, data, "导出当前数据")
    state.history.add("导出当前数据", path)


# ---------------- 操作历史 ----------------

def history_menu(state: AppState) -> None:
    options = ["查看操作历史", "保存历史记录到文件", "加载历史记录文件",
               "查看并加载历史结果", "清空历史记录", "返回主菜单"]
    actions = [_view_history, _save_history, _load_history, _load_result, _clear_history]
    _run_submenu("操作历史", options, actions, state)


def _view_history(state: AppState) -> None:
    if len(state.history) == 0:
        print("暂无操作历史记录。")
        return
    print_dataframe(state.history.to_table())


def _save_history(state: AppState) -> None:
    path = ask_text("请输入保存路径", default=os.path.join(state.output_dir, "history.json"))
    saved = state.history.save(path)
    print(f"历史记录已保存：{os.path.abspath(saved)}")


def _load_history(state: AppState) -> None:
    path = ask_text("请输入历史记录文件路径（.json）")
    replace = ask_yes_no("是否覆盖当前历史记录？（否则追加）", default=False)
    count = state.history.load(path, replace=replace)
    print(f"已加载 {count} 条历史记录。")


def _load_result(state: AppState) -> None:
    if len(state.history) == 0:
        raise ValueError("暂无历史记录。")
    number = ask_int("请输入历史编号", min_value=1, max_value=len(state.history))
    record = state.history.get_record(number)
    if not record.result_path:
        print("该记录没有关联的结果文件。")
        return
    df = history.load_result_file(record.result_path)
    print_dataframe(df, state.preview_rows)
    if ask_yes_no("是否将该结果设为当前工作数据？", default=False):
        state.working_df = df
        print("已更新当前工作数据。")


def _clear_history(state: AppState) -> None:
    if ask_yes_no("确认清空全部历史记录？", default=False):
        state.history.clear()
        print("历史记录已清空。")


MAIN_MENU = [
    ("数据导入", import_menu),
    ("数据格式操作", format_menu),
    ("数据内容清洗", cleaning_menu),
    ("统计分析", analysis_menu),
    ("数据拆分与导出", export_menu),
    ("操作历史", history_menu),
]
