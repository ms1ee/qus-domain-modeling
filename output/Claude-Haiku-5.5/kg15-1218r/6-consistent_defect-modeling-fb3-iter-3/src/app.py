"""Interactive command-line application: menus, workflows and state management."""

import os
from typing import Callable, Dict, List, Optional, Tuple

import pandas as pd

import analysis
import data_io
import data_processor as dp
import exporter
from history import OperationHistory
from validation import (
    InputAborted, ask_choice, ask_column, ask_columns, ask_directory, ask_encoding,
    ask_file_path, ask_float, ask_int, ask_mapping, ask_text, ask_yes_no,
    print_error, print_info,
)

DEFAULT_OUTPUT_DIR = "output"
DEFAULT_ENCODING = "utf-8-sig"
HISTORY_SHEET_NAME = "历史结果"
DELIMITER_CHOICES = {"1": ",", "2": ";", "3": "|", "4": "\t"}
TRANSFORM_CHOICES = {"1": dp.ROW_TO_COLUMN, "2": dp.COLUMN_TO_ROW}
MARKING_CHOICES = {"1": "single", "2": "double", "3": "none"}
FILL_CHOICES = {"1": "mean", "2": "median", "3": "mode"}
OUTLIER_CHOICES = {"1": "mark", "2": "replace_missing", "3": "replace_median", "4": "clip"}
BINNING_CHOICES = {"1": "equal_width", "2": "equal_frequency"}
CORRELATION_CHOICES = {"1": "pearson", "2": "spearman"}
NUMERIC_FORMAT_CHOICES = {"1": "decimal", "2": "percent", "3": "scientific"}
STRING_CHOICES = {"1": "upper", "2": "lower", "3": "title", "4": "trim",
                  "5": "remove_spaces", "6": "filter_special"}
DATE_CHOICES = {"1": "iso8601"}

Action = Callable[["AppState"], None]
Item = Tuple[str, str, Action]


class AppState:
    def __init__(self) -> None:
        self.workbook: Optional[data_io.Workbook] = None
        self.sheets: Dict[str, pd.DataFrame] = {}
        self.active_sheet: Optional[str] = None
        self.preview_rows: int = data_io.DEFAULT_PREVIEW_ROWS
        self.format_rules = dp.FormatRules()
        self.output_dir: str = DEFAULT_OUTPUT_DIR
        self.history = OperationHistory(DEFAULT_OUTPUT_DIR)
        self.base_name: str = "data"

    @property
    def df(self) -> Optional[pd.DataFrame]:
        if self.active_sheet is None:
            return None
        return self.sheets.get(self.active_sheet)

    def require_df(self) -> pd.DataFrame:
        df = self.df
        if df is None:
            raise ValueError("当前没有可用数据，请先执行『数据导入』。")
        return df

    def set_df(self, df: pd.DataFrame) -> None:
        self.sheets[self.active_sheet] = df


# ---------------------------------------------------------------- helpers

def _columns(df: pd.DataFrame) -> List[str]:
    return [str(c) for c in df.columns]


def _numeric_columns(df: pd.DataFrame) -> List[str]:
    return [c for c in _columns(df) if analysis.is_numeric_column(df, c)]


def _offer_save(state: AppState, df: pd.DataFrame, operation: str) -> None:
    if ask_yes_no("是否将结果保存到历史记录目录? (y/n): "):
        path = state.history.save_result(df, operation)
        print_info(f"结果已保存: {path}")


def _choose_rules(state: AppState) -> Optional[dp.FormatRules]:
    if state.format_rules.is_empty():
        return None
    if ask_yes_no("是否应用已配置的格式规则到导出结果? (y/n): "):
        return state.format_rules
    return None


def _report_files(state: AppState, files, label: str, out_dir: str) -> None:
    print_info(f"共生成 {len(files)} 个文件:")
    for f in files:
        print(f"  {f.filePath}")
    state.history.add_operation(f"{label}({out_dir})", "")


def ask_delimiter(prompt: str = "请选择分隔符 1-逗号 2-分号 3-竖线 4-制表符 5-自定义: ") -> str:
    choice = ask_choice(prompt, {"1": ",", "2": ";", "3": "|", "4": "\t", "5": "custom"})
    if choice != "5":
        return DELIMITER_CHOICES[choice]
    while True:
        raw = ask_text("请输入自定义分隔符(1个字符): ")
        if len(raw) == 1:
            return raw
        print_error("自定义分隔符必须为 1 个字符。")


def _message(exc: Exception) -> str:
    text = str(exc)
    if isinstance(exc, KeyError):
        text = text.strip("'\"")
    return text


def execute(state: AppState, action: Action) -> bool:
    """Run an action, converting errors into Chinese messages. /q propagates."""
    try:
        action(state)
        return True
    except InputAborted:
        raise
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print_error(_message(exc))
    except Exception as exc:
        print_error(f"操作失败: {exc}")
    return False


def run_submenu(state: AppState, title: str, items: List[Item]) -> None:
    options = {key: label for key, label, _ in items}
    options["0"] = "返回主菜单"
    while True:
        print(f"\n===== {title} =====")
        for key, label, _ in items:
            print(f"  {key}. {label}")
        print("  0. 返回主菜单")
        choice = ask_choice("请选择操作: ", options)
        if choice == "0":
            return
        action = next(func for key, _, func in items if key == choice)
        execute(state, action)


# ---------------------------------------------------------------- 2.1 data import

def import_file(state: AppState) -> None:
    path = ask_file_path("请输入 Excel 文件路径(.xlsx/.xls): ")
    wb = data_io.open_workbook(path)
    print_info(f"工作簿共包含 {wb.sheetCount} 个工作表:")
    for i, name in enumerate(wb.sheetNames, 1):
        print(f"  {i}. {name}")
    mode = ask_choice("导入方式 1-导入单个工作表  2-批量导入全部工作表: ",
                      {"1": "单个工作表", "2": "批量导入"})
    if mode == "1":
        idx = ask_int("请输入要导入的工作表序号: ", min_value=1, max_value=wb.sheetCount)
        names = [wb.sheetNames[idx - 1]]
    else:
        names = list(wb.sheetNames)
    sheets = data_io.read_sheets(wb, names)
    state.workbook = wb
    state.sheets = sheets
    state.active_sheet = names[0]
    state.base_name = os.path.splitext(os.path.basename(wb.filePath))[0]
    print_info(f"已导入 {len(names)} 个工作表，当前工作表: {names[0]}")
    show_metadata(state)
    preview_data(state)


def switch_sheet(state: AppState) -> None:
    if not state.sheets:
        raise ValueError("尚未导入任何工作表。")
    names = list(state.sheets)
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    idx = ask_int("请选择当前工作表序号: ", min_value=1, max_value=len(names))
    state.active_sheet = names[idx - 1]
    print_info(f"当前工作表已切换为: {state.active_sheet}")


def show_metadata(state: AppState) -> None:
    df = state.require_df()
    print_info(f"工作表 '{state.active_sheet}': {len(df)} 行, {len(df.columns)} 列")
    print(data_io.metadata_table(df).to_string(index=False))
    stats = dp.missing_record_stats(df)
    print_info(f"记录维度缺失: 含缺失记录 {stats['records_with_missing']} 条，"
               f"完整记录 {stats['complete_records']} 条 "
               f"(缺失记录占比 {stats['missing_record_ratio']:.2%})")


def preview_data(state: AppState) -> None:
    df = state.require_df()
    n = ask_int(f"请输入预览行数(默认 {state.preview_rows}): ",
                default=state.preview_rows, min_value=1, max_value=100000)
    state.preview_rows = n
    print(data_io.preview_rows(df, n).to_string())


def menu_import(state: AppState) -> None:
    run_submenu(state, "数据导入", [
        ("1", "导入 Excel 文件", import_file),
        ("2", "切换当前工作表", switch_sheet),
        ("3", "查看数据元信息", show_metadata),
        ("4", "数据预览", preview_data),
    ])


# ---------------------------------------------------------------- 2.2 format operations

def action_transform(state: AppState) -> None:
    df = state.require_df()
    cols = _columns(df)
    mode = TRANSFORM_CHOICES[ask_choice("转换模式 1-行转列(按键字段聚合)  2-列转行(逐行逗号拼接): ",
                                        {"1": "行转列", "2": "列转行"})]
    if mode == dp.ROW_TO_COLUMN:
        key = ask_column("请选择聚合键字段(字段名或序号): ", cols)
        value_cols = ask_columns("请选择值字段(多个用逗号分隔): ", [c for c in cols if c != key])
        delimiter = ask_delimiter("请选择值之间的分隔符 1-逗号 2-分号 3-竖线 4-制表符 5-自定义: ")
        marking = "none"
    else:
        key = None
        value_cols = ask_columns("请选择要转换的字段(多个用逗号分隔): ", cols)
        delimiter = ","
        marking = MARKING_CHOICES[ask_choice("文本标记 1-单引号 2-双引号 3-不标记: ",
                                             {"1": "单引号", "2": "双引号", "3": "不标记"})]
    connector = ask_text("中间连接符(可留空直接回车): ", allow_empty=True)
    prefix = ask_text("前缀文本(可留空直接回车): ", allow_empty=True)
    suffix = ask_text("后缀文本(可留空直接回车): ", allow_empty=True)
    config = dp.TransformationConfig(mode=mode, delimiter=delimiter, connector=connector,
                                     prefix=prefix, suffix=suffix, textMarkingMode=marking)
    if mode == dp.ROW_TO_COLUMN:
        result = dp.row_to_column(df, key, value_cols, config)
    else:
        result = dp.column_to_row(df, value_cols, config)
    print_info(f"转换完成，共 {len(result)} 行，预览:")
    print(result.head(state.preview_rows).to_string(index=False))
    _offer_save(state, result, "行列转换")


def action_mapping(state: AppState) -> None:
    df = state.require_df()
    col = ask_column("请选择要替换枚举值的字段: ", _columns(df))
    mapping = ask_mapping("请输入替换映射(格式 原值=新值，多组用分号分隔，如 1=男;2=女): ")
    state.format_rules.value_mappings[col] = mapping
    print_info(f"已添加枚举替换规则 [{col}]，共 {len(mapping)} 项。")


def action_numeric_rule(state: AppState) -> None:
    df = state.require_df()
    col = ask_column("请选择数值字段: ", _numeric_columns(df))
    places = ask_int("请输入小数位数(0-15，默认 2): ", default=2, min_value=0, max_value=15)
    fmt = NUMERIC_FORMAT_CHOICES[ask_choice("格式类型 1-小数 2-百分比 3-科学计数法: ",
                                            {"1": "小数", "2": "百分比", "3": "科学计数法"})]
    state.format_rules.numeric_rules[col] = (places, fmt)
    print_info(f"已添加数值格式规则 [{col}]: 小数位={places}, 类型={fmt}")


def action_date_rule(state: AppState) -> None:
    df = state.require_df()
    col = ask_column("请选择日期字段: ", _columns(df))
    target = DATE_CHOICES[ask_choice("目标日期格式 1-ISO 8601 (YYYY-MM-DD): ", {"1": "ISO 8601"})]
    state.format_rules.date_rules[col] = target
    print_info(f"已添加日期标准化规则 [{col}]: ISO 8601 (YYYY-MM-DD)")


def action_string_rule(state: AppState) -> None:
    df = state.require_df()
    col = ask_column("请选择文本字段: ", _columns(df))
    mode = STRING_CHOICES[ask_choice(
        "字符串处理 1-转大写 2-转小写 3-首字母大写 4-去首尾空格 5-去除所有空格 6-过滤特殊字符: ",
        {"1": "大写", "2": "小写", "3": "首字母大写", "4": "去首尾空格",
         "5": "去除所有空格", "6": "过滤特殊字符"})]
    state.format_rules.string_rules[col] = mode
    print_info(f"已添加字符串处理规则 [{col}]: {mode}")


def action_apply_rules(state: AppState) -> None:
    df = state.require_df()
    rules = state.format_rules
    if rules.is_empty():
        raise ValueError("尚未配置任何格式规则。")
    print_info("当前格式规则:")
    for line in rules.describe():
        print(f"  {line}")
    if not ask_yes_no("是否将规则应用到当前工作表? (y/n): "):
        print_info("已取消应用。")
        return
    new_df = dp.apply_format_rules(df, rules)
    state.set_df(new_df)
    print_info("格式规则已应用到当前工作表，预览:")
    print(new_df.head(state.preview_rows).to_string(index=False))


def menu_format(state: AppState) -> None:
    run_submenu(state, "数据格式操作", [
        ("1", "行列转换(行转列 / 列转行)", action_transform),
        ("2", "枚举值替换", action_mapping),
        ("3", "数值格式化", action_numeric_rule),
        ("4", "日期标准化", action_date_rule),
        ("5", "字符串处理", action_string_rule),
        ("6", "将格式规则应用到当前数据", action_apply_rules),
    ])


# ---------------------------------------------------------------- 2.3 cleaning

def action_missing_stats(state: AppState) -> None:
    df = state.require_df()
    stats = dp.missing_record_stats(df)
    print_info("记录维度缺失统计:")
    print(f"  总记录数        : {stats['total_records']}")
    print(f"  含缺失值的记录数: {stats['records_with_missing']}")
    print(f"  完整记录数      : {stats['complete_records']}")
    print(f"  缺失记录占比    : {stats['missing_record_ratio']:.2%}")


def action_drop_missing(state: AppState) -> None:
    df = state.require_df()
    before = len(df)
    new_df = dp.drop_missing_records(df)
    state.set_df(new_df)
    print_info(f"已删除含缺失值的记录 {before - len(new_df)} 条，剩余 {len(new_df)} 条。")


def action_fill_missing(state: AppState) -> None:
    df = state.require_df()
    col = ask_column("请选择数值字段(仅数值字段支持填充): ", _numeric_columns(df))
    choice = ask_choice("填充方式 1-均值 2-中位数 3-众数 4-自定义值: ",
                        {"1": "均值", "2": "中位数", "3": "众数", "4": "自定义值"})
    if choice == "4":
        value = ask_float("请输入自定义填充值: ")
        new_df = dp.fill_missing_custom(df, col, value)
    else:
        new_df = dp.handle_missing_values_fill(df, col, FILL_CHOICES[choice])
    state.set_df(new_df)
    print_info(f"缺失值已填充，字段 [{col}] 剩余缺失 {int(new_df[col].isna().sum())} 个。")


def action_iqr_detect(state: AppState) -> None:
    df = state.require_df()
    col = ask_column("请选择数值字段: ", _numeric_columns(df))
    outliers = analysis.detect_outliers_iqr(df, col)
    lower, upper = analysis.iqr_bounds(analysis.to_numeric_series(df, col))
    print_info(f"IQR 正常范围: [{lower:.4f}, {upper:.4f}]")
    print_info(f"异常值 {len(outliers)} 条 (占比 {len(outliers) / max(len(df), 1):.2%})")
    if not outliers.empty:
        print(outliers.head(state.preview_rows).to_string())


def action_outlier_handle(state: AppState) -> None:
    df = state.require_df()
    col = ask_column("请选择数值字段: ", _numeric_columns(df))
    handling = OUTLIER_CHOICES[ask_choice(
        "处理方式 1-标记(新增标记列) 2-替换为缺失值 3-替换为中位数 4-截断至IQR边界: ",
        {"1": "标记", "2": "缺失值", "3": "中位数", "4": "截断"})]
    new_df = dp.handle_outliers(df, col, handling)
    state.set_df(new_df)
    print_info(f"异常值已按 '{handling}' 方式处理。")


def action_zscore(state: AppState) -> None:
    df = state.require_df()
    col = ask_column("请选择数值字段: ", _numeric_columns(df))
    threshold = ask_float("请输入 Z-score 阈值(正数，如 3): ", min_value=0, strict=True)
    new_df = dp.zscore_normalize(df, col, threshold)
    state.set_df(new_df)
    count = int(new_df[f"{col}_zscore_outlier"].sum())
    print_info(f"Z-score 转换完成，新增列 '{col}_zscore' 与 '{col}_zscore_outlier'，"
               f"超过阈值 {threshold} 的记录 {count} 条。")


def menu_cleaning(state: AppState) -> None:
    run_submenu(state, "数据内容清洗", [
        ("1", "缺失值统计(记录维度)", action_missing_stats),
        ("2", "删除含缺失值的记录", action_drop_missing),
        ("3", "数值字段缺失值填充", action_fill_missing),
        ("4", "IQR 异常值检测", action_iqr_detect),
        ("5", "异常值处理(标记/替换)", action_outlier_handle),
        ("6", "Z-score 标准化与阈值标记", action_zscore),
    ])


# ---------------------------------------------------------------- 2.4 statistics

def action_descriptive(state: AppState) -> None:
    df = state.require_df()
    col = ask_column("请选择字段: ", _columns(df))
    stats = analysis.get_descriptive_stats(df, col)
    print_info(f"字段 [{col}] 描述性统计:")
    if "mean" in stats:
        print(f"  均值     : {stats['mean']:.4f}")
        print(f"  中位数   : {stats['median']:.4f}")
        print(f"  标准差   : {stats['std']:.4f}")
        print(f"  极差     : {stats['range']:.4f}")
        print(f"  25%分位数: {stats['quartiles']['25%']:.4f}")
        print(f"  75%分位数: {stats['quartiles']['75%']:.4f}")
    else:
        table = pd.DataFrame([
            {"取值": k, "频数": c, "频率": f"{stats['frequencies'][k]:.2%}"}
            for k, c in stats["counts"].items()
        ], columns=["取值", "频数", "频率"])
        print(table.to_string(index=False))
        print(f"  众数: {stats['mode']}")
        print(f"  唯一值数量: {stats['unique_count']}")


def action_distribution(state: AppState) -> None:
    df = state.require_df()
    col = ask_column("请选择数值字段: ", _numeric_columns(df))
    method = BINNING_CHOICES[ask_choice("分箱方式 1-等宽分箱  2-等频分箱: ",
                                        {"1": "等宽", "2": "等频"})]
    bins = ask_int("请输入分箱数量(默认 10): ", default=10, min_value=1, max_value=200)
    table = analysis.frequency_distribution(df, col, method, bins)
    print(table.to_string(index=False))
    _offer_save(state, table, "频数分布")


def action_correlation(state: AppState) -> None:
    df = state.require_df()
    numeric = _numeric_columns(df)
    if len(numeric) < 2:
        raise ValueError("相关系数分析至少需要两个数值字段。")
    cols = ask_columns("请选择至少2个数值字段(多个用逗号分隔): ", numeric)
    if len(cols) < 2:
        raise ValueError("请至少选择两个数值字段。")
    method = CORRELATION_CHOICES[ask_choice("相关系数方法 1-Pearson  2-Spearman: ",
                                            {"1": "Pearson", "2": "Spearman"})]
    matrix = analysis.correlation_matrix(df, cols, method)
    print_info(f"{method} 相关系数矩阵:")
    print(matrix.round(4).to_string())
    _offer_save(state, matrix.reset_index().rename(columns={"index": "字段"}), "相关系数")


def menu_statistics(state: AppState) -> None:
    run_submenu(state, "统计分析", [
        ("1", "描述性统计", action_descriptive),
        ("2", "频数分布(分箱)", action_distribution),
        ("3", "相关系数(Pearson/Spearman)", action_correlation),
        ("4", "数据元信息报告", show_metadata),
    ])


# ---------------------------------------------------------------- 2.5 split and export

def action_split_export(state: AppState) -> None:
    df = state.require_df()
    field_name = ask_column("请选择拆分字段(按其取值拆分): ", _columns(df))
    rules = _choose_rules(state)
    out_dir = ask_directory(f"请输入输出目录(默认 {state.output_dir}): ", state.output_dir)
    files = exporter.export_split_excel(df, field_name, out_dir, state.base_name, rules)
    _report_files(state, files, "拆分导出Excel", out_dir)


def action_csv_export(state: AppState) -> None:
    df = state.require_df()
    split_field = None
    if ask_yes_no("是否按字段取值拆分为多个 CSV 文件? (y/n): "):
        split_field = ask_column("请选择拆分字段: ", _columns(df))
    delimiter = ask_delimiter()
    encoding = ask_encoding(f"请输入文件编码(默认 {DEFAULT_ENCODING}): ", DEFAULT_ENCODING)
    rules = _choose_rules(state)
    out_dir = ask_directory(f"请输入输出目录(默认 {state.output_dir}): ", state.output_dir)
    files = exporter.export_csv_batch(df, out_dir, state.base_name, delimiter, encoding,
                                      split_field, rules)
    _report_files(state, files, "批量导出CSV", out_dir)


def action_excel_export(state: AppState) -> None:
    df = state.require_df()
    rules = _choose_rules(state)
    out_dir = ask_directory(f"请输入输出目录(默认 {state.output_dir}): ", state.output_dir)
    name = ask_text("请输入输出文件名(默认 result.xlsx): ", allow_empty=True, default="result.xlsx")
    file_obj = exporter.export_formatted_excel(df, os.path.join(out_dir, name), rules)
    _report_files(state, [file_obj], "导出Excel", out_dir)


def menu_export(state: AppState) -> None:
    run_submenu(state, "数据拆分与导出", [
        ("1", "按字段拆分并导出为独立 Excel 文件", action_split_export),
        ("2", "批量导出 CSV(指定分隔符与编码)", action_csv_export),
        ("3", "导出当前数据为 Excel", action_excel_export),
    ])


# ---------------------------------------------------------------- operation history

def action_history_list(state: AppState) -> None:
    records = state.history.list_records()
    if not records:
        print_info("暂无操作历史记录。")
        return
    table = pd.DataFrame([{
        "序号": i,
        "时间": r.timestamp,
        "操作类型": r.operationType,
        "结果文件": r.resultPath or "-",
    } for i, r in enumerate(records, 1)], columns=["序号", "时间", "操作类型", "结果文件"])
    print(table.to_string(index=False))


def action_history_load(state: AppState) -> None:
    records = state.history.list_records()
    if not records:
        raise ValueError("暂无历史记录可加载。")
    idx = ask_int("请输入要加载的历史记录序号: ", min_value=1, max_value=len(records))
    df = state.history.load_result(idx - 1)
    print_info(f"历史结果共 {len(df)} 行，预览:")
    print(df.head(state.preview_rows).to_string(index=False))
    if ask_yes_no("是否将该结果设为当前工作表? (y/n): "):
        state.sheets[HISTORY_SHEET_NAME] = df
        state.active_sheet = HISTORY_SHEET_NAME
        print_info("已切换为历史结果工作表。")


def action_history_save(state: AppState) -> None:
    df = state.require_df()
    path = state.history.save_result(df, "手动保存当前数据")
    print_info(f"当前数据已保存: {path}")


def menu_history(state: AppState) -> None:
    run_submenu(state, "操作历史", [
        ("1", "查看操作历史记录", action_history_list),
        ("2", "加载并显示历史结果", action_history_load),
        ("3", "保存当前数据为结果", action_history_save),
    ])


# ---------------------------------------------------------------- main loop

MAIN_ITEMS: List[Item] = [
    ("1", "数据导入", menu_import),
    ("2", "数据格式操作", menu_format),
    ("3", "数据内容清洗", menu_cleaning),
    ("4", "统计分析", menu_statistics),
    ("5", "数据拆分与导出", menu_export),
    ("6", "操作历史", menu_history),
]


def _print_main_menu(state: AppState) -> None:
    print("\n========== 主菜单 ==========")
    for key, label, _ in MAIN_ITEMS:
        print(f"  {key}. {label}")
    print("  0. 退出程序")
    if state.df is not None:
        print(f"  [当前工作表: {state.active_sheet}，{len(state.df)} 行]")


def run() -> None:
    state = AppState()
    print("=== 命令行数据预处理与分析工具 ===")
    print("提示: 在任意输入处输入 /q 可取消当前操作并返回主菜单。")
    options = {key: label for key, label, _ in MAIN_ITEMS}
    options["0"] = "退出程序"
    while True:
        try:
            _print_main_menu(state)
            choice = ask_choice("请选择功能编号: ", options)
            if choice == "0":
                print_info("程序已退出。")
                return
            action = next(func for key, _, func in MAIN_ITEMS if key == choice)
            execute(state, action)
        except InputAborted:
            print_info("已取消当前操作，返回主菜单。")
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            return
