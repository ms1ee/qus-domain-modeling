"""命令行交互界面：主菜单、子菜单、状态管理以及各功能的交互流程。"""

import os
import re
from datetime import datetime

import pandas as pd

import analysis
import data_processor as dp
import excel_io
import exporter
import formatter
from formatter import FormattingRule
from history import OperationHistory, load_result, save_result
from transformer import TransformationConfig, column_to_row, row_to_column
from utils import (
    BackToMain,
    JumpTo,
    ask_choice,
    ask_column,
    ask_columns,
    ask_encoding,
    ask_file,
    ask_int,
    ask_positive_float,
    ask_text,
    ask_yes_no,
    safe_filename,
)

MAIN_MENU = {
    "1": "数据导入",
    "2": "数据格式操作",
    "3": "数据内容清洗",
    "4": "统计分析",
    "5": "数据拆分与导出",
    "6": "操作历史",
    "0": "退出程序",
}

DELIMITER_LABELS = {"1": "自动识别（逗号/分号/空格/Tab）", "2": "逗号 ,", "3": "分号 ;", "4": "空格", "5": "Tab"}
DELIMITER_MAP = {"1": None, "2": ",", "3": ";", "4": " ", "5": "\t"}
CSV_DELIMITER_LABELS = {"1": "逗号 ,", "2": "分号 ;", "3": "Tab", "4": "竖线 |"}
CSV_DELIMITER_MAP = {"1": ",", "2": ";", "3": "\t", "4": "|"}
MARK_LABELS = {"1": "不加标记", "2": "单引号 '", "3": "双引号 \""}
MARK_MAP = {"1": "none", "2": "single", "3": "double"}
NUMERIC_LABELS = {"1": "普通小数", "2": "百分比", "3": "科学计数法"}
NUMERIC_MAP = {"1": "fixed", "2": "percent", "3": "scientific"}
STRING_LABELS = {"1": "转大写", "2": "转小写", "3": "首字母大写",
                 "4": "去除首尾空格", "5": "去除所有空格", "6": "过滤特殊字符"}
STRING_MAP = {"1": "upper", "2": "lower", "3": "title", "4": "trim", "5": "nospace", "6": "filter"}


class AppState:
    """应用运行状态：已导入数据集、当前数据集、配置与历史记录。"""

    def __init__(self) -> None:
        self.file_path: str | None = None
        self.workbook: excel_io.WorkbookInfo | None = None
        self.datasets: dict[str, pd.DataFrame] = {}
        self.current: str | None = None
        self.preview_rows: int = 10
        self.output_dir: str = os.path.join(os.getcwd(), "output")
        self.history = OperationHistory()
        self.started_at = datetime.now()
        self.current_menu = "主菜单"

    def current_df(self) -> pd.DataFrame:
        if self.current is None or self.current not in self.datasets:
            raise ValueError("当前没有可用数据，请先在【数据导入】中导入工作表。")
        return self.datasets[self.current]


# ---------------------------------------------------------------- 通用辅助

def run_submenu(state: AppState, title: str, options: dict[str, str], actions: dict) -> None:
    """运行子菜单循环，直到用户选择返回。"""
    state.current_menu = title
    while True:
        choice = ask_choice(f"\n--- {title} ---", options, prompt="请输入选项编号: ")
        if choice == "0":
            return
        try:
            actions[choice](state)
        except (BackToMain, JumpTo, EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # 统一捕获并以中文提示错误，保持在当前菜单
            print(f"操作失败：{exc}")


def ask_path(message: str, default: str) -> str:
    raw = ask_text(message, allow_empty=True)
    return raw or default


def save_output(state: AppState, operation: str, df: pd.DataFrame, summary: str | None = None) -> str:
    """保存分析结果文件并记录历史，不改变当前数据集。"""
    path = save_result(df, operation, state.output_dir)
    state.history.record(operation, summary or f"{df.shape[0]} 行 × {df.shape[1]} 列", path)
    print(f"结果已保存至：{path}")
    return path


def store_result(state: AppState, operation: str, df: pd.DataFrame, replace: bool = False) -> None:
    """保存数据处理结果：替换当前数据集或新增数据集，并保存结果文件。"""
    if replace:
        name = state.current
    else:
        base = f"{state.current}_{operation}"
        name = base
        index = 2
        while name in state.datasets:
            name = f"{base}_{index}"
            index += 1
    state.datasets[name] = df
    state.current = name
    save_output(state, operation, df)
    print(f"当前数据集已更新为：{name}")
    print(df.head(state.preview_rows).to_string())


def parse_sheet_selection(raw: str, names: list[str]) -> list[str]:
    """解析工作表选择输入：编号、名称（逗号分隔）或 all。"""
    if raw.lower() in ("all", "全部"):
        return list(names)
    chosen: list[str] = []
    for part in re.split(r"[,，]", raw):
        part = part.strip()
        if not part:
            continue
        if part in names:
            target = part
        elif part.isdigit() and 1 <= int(part) <= len(names):
            target = names[int(part) - 1]
        else:
            raise ValueError(f"无效的工作表：{part}")
        if target not in chosen:
            chosen.append(target)
    if not chosen:
        raise ValueError("未选择任何工作表。")
    return chosen


def ask_formatting_rule() -> FormattingRule:
    """交互式构建综合格式化规则。"""
    decimal = None
    while True:
        raw = ask_text("请输入小数位数(0-10，回车表示不处理): ", allow_empty=True)
        if raw == "":
            break
        if raw.isdigit() and int(raw) <= 10:
            decimal = int(raw)
            break
        print("请输入 0 至 10 之间的整数，或直接回车跳过。")

    numeric_key = ask_choice("请选择数值格式:", {"0": "不处理", **NUMERIC_LABELS})
    numeric = NUMERIC_MAP.get(numeric_key)

    date_format = None
    while True:
        raw = ask_text("请输入日期格式(ISO 或自定义，如 %Y/%m/%d，回车表示不处理): ", allow_empty=True)
        if not raw:
            break
        try:
            date_format = formatter.validate_date_format(raw)
            break
        except ValueError as exc:
            print(exc)

    string_key = ask_choice("请选择字符串处理方式:", {"0": "不处理", **STRING_LABELS})
    string_mode = STRING_MAP.get(string_key)

    return FormattingRule(decimal_places=decimal, numeric_format=numeric,
                          date_format=date_format, string_mode=string_mode)


def ask_split(state: AppState) -> tuple[str, dict[str, pd.DataFrame]]:
    df = state.current_df()
    field = ask_column(df, "请选择分类字段（拆分依据，编号或字段名）: ")
    groups = exporter.split_by_field(df, field)
    summary = pd.DataFrame([{"取值": k, "记录数": len(v)} for k, v in groups.items()])
    print(f"按字段 {field} 共拆分为 {len(groups)} 组：")
    print(summary.to_string(index=False))
    return field, groups


# ---------------------------------------------------------------- 1. 数据导入

def menu_import(state: AppState) -> None:
    run_submenu(state, "数据导入", {
        "1": "打开工作簿并选择/批量导入工作表",
        "2": "切换当前工作表",
        "3": "查看元数据（字段、数据类型、缺失比例）",
        "4": "数据预览",
        "5": "设置默认预览行数",
        "0": "返回主菜单",
    }, {
        "1": action_open_workbook,
        "2": action_switch_sheet,
        "3": action_metadata,
        "4": action_preview,
        "5": action_set_preview,
    })


def action_open_workbook(state: AppState) -> None:
    path = ask_file("请输入 Excel 文件路径(.xlsx/.xls): ", extensions=excel_io.SUPPORTED_EXTENSIONS)
    sheets = excel_io.read_all_sheets(path)
    info = excel_io.build_workbook_info(path, sheets)
    print(f"文件路径：{info.file_path}\n文件格式：{info.file_format}\n工作表数量：{info.worksheet_count}")
    for ws in info.worksheets:
        print(f"  {ws.index}. {ws.name}  （{ws.row_count} 行 × {ws.column_count} 列）")
    names = [ws.name for ws in info.worksheets]
    while True:
        raw = ask_text("请输入要导入的工作表编号或名称(多个用逗号分隔，输入 all 导入全部): ")
        try:
            chosen = parse_sheet_selection(raw, names)
            break
        except ValueError as exc:
            print(exc)
    state.file_path = path
    state.workbook = info
    state.datasets = {name: sheets[name] for name in chosen}
    state.current = chosen[0]
    print(f"已导入 {len(chosen)} 个工作表，当前工作表：{state.current}")


def action_switch_sheet(state: AppState) -> None:
    if not state.datasets:
        raise ValueError("尚未导入任何工作表。")
    names = list(state.datasets.keys())
    options = {str(i + 1): name for i, name in enumerate(names)}
    choice = ask_choice("请选择要切换的工作表:", options)
    state.current = options[choice]
    print(f"当前工作表已切换为：{state.current}")


def action_metadata(state: AppState) -> None:
    df = state.current_df()
    if state.workbook:
        wb = state.workbook
        print(f"文件路径：{wb.file_path}\n文件格式：{wb.file_format}\n工作表数量：{wb.worksheet_count}")
        for ws in wb.worksheets:
            print(f"  {ws.index}. {ws.name}  （{ws.row_count} 行 × {ws.column_count} 列）")
    print(f"\n当前工作表：{state.current}  记录数：{df.shape[0]}  字段数：{df.shape[1]}")
    print(excel_io.get_metadata(df).to_string(index=False))


def action_preview(state: AppState) -> None:
    df = state.current_df()
    rows = ask_int(f"请输入预览行数(回车使用默认值 {state.preview_rows}): ",
                   default=state.preview_rows, minimum=1, maximum=10000)
    print(excel_io.preview(df, rows).to_string())


def action_set_preview(state: AppState) -> None:
    state.preview_rows = ask_int("请输入默认预览行数(1-1000): ", minimum=1, maximum=1000)
    print(f"默认预览行数已设置为 {state.preview_rows}。")


# ---------------------------------------------------------------- 2. 数据格式操作

def menu_format(state: AppState) -> None:
    run_submenu(state, "数据格式操作", {
        "1": "行列转换",
        "2": "数据格式化",
        "0": "返回主菜单",
    }, {
        "1": menu_transform,
        "2": menu_formatting,
    })


def menu_transform(state: AppState) -> None:
    run_submenu(state, "行列转换", {
        "1": "行转列（按关键字段聚合）",
        "2": "列转行（逐行拆分，支持文本标记）",
        "0": "返回上级菜单",
    }, {
        "1": action_row_to_column,
        "2": action_column_to_row,
    })


def action_row_to_column(state: AppState) -> None:
    df = state.current_df()
    key = ask_column(df, "请选择聚合关键字段（编号或字段名）: ")
    values = ask_columns(df, "请选择需要合并的值字段（多个用逗号分隔）: ", exclude=[key])
    connector = ask_text("请输入值之间的连接符（如 ; 或 | ，回车留空）: ", allow_empty=True)
    prefix = ask_text("请输入前缀文本（回车留空）: ", allow_empty=True)
    suffix = ask_text("请输入后缀文本（回车留空）: ", allow_empty=True)
    cfg = TransformationConfig(connector=connector, prefix=prefix, suffix=suffix)
    result = row_to_column(df, key, values, cfg)
    store_result(state, "行转列", result)


def action_column_to_row(state: AppState) -> None:
    df = state.current_df()
    column = ask_column(df, "请选择需要逐行拆分的字段（编号或字段名）: ")
    delimiter = DELIMITER_MAP[ask_choice("请选择分隔符:", DELIMITER_LABELS)]
    marking = MARK_MAP[ask_choice("请选择文本标记方式:", MARK_LABELS)]
    prefix = ask_text("请输入前缀文本（回车留空）: ", allow_empty=True)
    suffix = ask_text("请输入后缀文本（回车留空）: ", allow_empty=True)
    cfg = TransformationConfig(delimiter=delimiter, prefix=prefix,
                               suffix=suffix, text_marking=marking)
    result = column_to_row(df, column, cfg)
    store_result(state, "列转行", result)


def menu_formatting(state: AppState) -> None:
    run_submenu(state, "数据格式化", {
        "1": "枚举值映射替换",
        "2": "数值格式化",
        "3": "日期标准化",
        "4": "字符串处理",
        "5": "按综合规则批量格式化",
        "0": "返回上级菜单",
    }, {
        "1": action_mapping,
        "2": action_numeric,
        "3": action_date,
        "4": action_string,
        "5": action_batch_format,
    })


def action_mapping(state: AppState) -> None:
    df = state.current_df()
    path = ask_file("请输入映射表路径(csv/xlsx，第一列为原值，第二列为新值): ",
                    extensions=(".csv", ".xlsx", ".xls"))
    mapping = formatter.load_mapping_table(path)
    print(f"已加载映射记录 {len(mapping)} 条。")
    column = ask_column(df, "请选择需要替换的字段（编号或字段名）: ")
    result = formatter.replace_enum_values(df, column, mapping)
    store_result(state, "枚举映射", result, replace=True)


def action_numeric(state: AppState) -> None:
    df = state.current_df()
    column = ask_column(df, "请选择数值型字段（编号或字段名）: ", numeric_only=True)
    decimals = ask_int("请输入小数位数(0-10): ", minimum=0, maximum=10)
    numeric = NUMERIC_MAP[ask_choice("请选择数值格式:", NUMERIC_LABELS)]
    result = formatter.format_numeric(df, column, decimals, numeric)
    store_result(state, "数值格式化", result, replace=True)


def action_date(state: AppState) -> None:
    df = state.current_df()
    column = ask_column(df, "请选择日期字段（编号或字段名）: ")
    while True:
        raw = ask_text("请输入日期格式（ISO 表示 YYYY-MM-DD，或自定义如 %Y/%m/%d）: ")
        try:
            date_format = formatter.validate_date_format(raw)
            break
        except ValueError as exc:
            print(exc)
    result = formatter.standardize_dates(df, column, date_format)
    store_result(state, "日期标准化", result, replace=True)


def action_string(state: AppState) -> None:
    df = state.current_df()
    column = ask_column(df, "请选择文本字段（编号或字段名）: ")
    mode = STRING_MAP[ask_choice("请选择字符串处理方式:", STRING_LABELS)]
    result = formatter.process_strings(df, column, mode)
    store_result(state, "字符串处理", result, replace=True)


def action_batch_format(state: AppState) -> None:
    df = state.current_df()
    rule = ask_formatting_rule()
    result = formatter.apply_formatting_rule(df, rule)
    store_result(state, "综合格式化", result, replace=True)


# ---------------------------------------------------------------- 3. 数据内容清洗

def menu_clean(state: AppState) -> None:
    run_submenu(state, "数据内容清洗", {
        "1": "缺失值统计",
        "2": "缺失值处理（删除/填充）",
        "3": "IQR 异常值检测",
        "4": "Z-score 标准化与异常标记",
        "5": "异常值处理（标记/替换/删除）",
        "0": "返回主菜单",
    }, {
        "1": action_missing_stats,
        "2": action_missing_handle,
        "3": action_iqr,
        "4": action_zscore,
        "5": action_outlier_handle,
    })


def action_missing_stats(state: AppState) -> None:
    df = state.current_df()
    print("按字段统计：")
    print(dp.missing_by_field(df).to_string(index=False))
    print("\n按记录统计：")
    for key, value in dp.missing_by_record(df).items():
        print(f"  {key}：{value}")


def action_missing_handle(state: AppState) -> None:
    df = state.current_df()
    mode = ask_choice("请选择处理方式:", {"1": "删除含缺失值的记录", "2": "填充缺失值"})
    if mode == "1":
        columns = ask_columns(df, "请选择参与判断的字段（多个用逗号分隔，回车表示全部字段）: ",
                              allow_empty=True)
        result = dp.delete_missing_rows(df, columns or None)
        operation = "删除缺失记录"
    else:
        column = ask_column(df, "请选择需要填充的字段（编号或字段名）: ")
        method_key = ask_choice("请选择填充方式:", {
            "1": "均值（数值型）", "2": "中位数（数值型）", "3": "众数", "4": "自定义值"})
        if method_key == "4":
            value = ask_text("请输入自定义填充值: ")
            method = f"custom:{value}"
        else:
            method = {"1": "mean", "2": "median", "3": "mode"}[method_key]
        result = dp.handle_missing_values_fill(df, column, method)
        operation = "缺失值填充"
    store_result(state, operation, result, replace=True)


def action_iqr(state: AppState) -> None:
    df = state.current_df()
    column = ask_column(df, "请选择数值型字段（编号或字段名）: ", numeric_only=True)
    outliers = analysis.detect_outliers_iqr(df, column)
    lower, upper = analysis.iqr_bounds(df[column])
    print(f"IQR 正常范围：[{lower:.4f}, {upper:.4f}]，异常记录数：{len(outliers)} / {len(df)}")
    if len(outliers):
        print(outliers.head(state.preview_rows).to_string())
        if ask_yes_no("是否保存异常记录结果?", True):
            save_output(state, f"IQR异常值_{column}", outliers)


def action_zscore(state: AppState) -> None:
    df = state.current_df()
    column = ask_column(df, "请选择数值型字段（编号或字段名）: ", numeric_only=True)
    threshold = ask_positive_float("请输入 Z-score 阈值（正数，常用 3）: ")
    result = dp.zscore_normalize(df, column, threshold)
    flag = f"{column}_z异常"
    print(f"|Z| 超过 {threshold} 的异常记录数：{int(result[flag].sum())}")
    store_result(state, "Z-score标准化", result, replace=True)


def action_outlier_handle(state: AppState) -> None:
    df = state.current_df()
    column = ask_column(df, "请选择数值型字段（编号或字段名）: ", numeric_only=True)
    method_key = ask_choice("请选择检测方法:", {"1": "IQR", "2": "Z-score"})
    threshold = None
    if method_key == "2":
        threshold = ask_positive_float("请输入 Z-score 阈值（正数，常用 3）: ")
    handling_key = ask_choice("请选择处理方式:", {
        "1": "标记异常值", "2": "替换异常值（截断至边界）", "3": "删除异常记录"})
    result = dp.handle_outliers(
        df, column,
        "iqr" if method_key == "1" else "zscore",
        {"1": "mark", "2": "cap", "3": "delete"}[handling_key],
        threshold,
    )
    store_result(state, "异常值处理", result, replace=True)


# ---------------------------------------------------------------- 4. 统计分析

def menu_analysis(state: AppState) -> None:
    run_submenu(state, "统计分析", {
        "1": "描述性统计",
        "2": "频数分布（分箱）",
        "3": "相关系数",
        "0": "返回主菜单",
    }, {
        "1": action_descriptive,
        "2": action_frequency,
        "3": action_correlation,
    })


def action_descriptive(state: AppState) -> None:
    df = state.current_df()
    column = ask_column(df, "请选择需要统计的字段（编号或字段名）: ")
    stats = analysis.get_descriptive_stats(df, column)
    if "mean" in stats:
        print(f"\n字段 {column} 描述性统计（数值型）：")
        print(f"  均值：{stats['mean']:.4f}")
        print(f"  中位数：{stats['median']:.4f}")
        print(f"  标准差：{stats['std']:.4f}")
        print(f"  极差：{stats['range']:.4f}")
        print(f"  下四分位数(25%)：{stats['quartiles']['25%']:.4f}")
        print(f"  上四分位数(75%)：{stats['quartiles']['75%']:.4f}")
    else:
        print(f"\n字段 {column} 描述性统计（分类型）：")
        print(f"  唯一值个数：{stats['unique_count']}")
        print(f"  众数：{stats['mode']}")
        rows = [{"取值": k, "频数": v, "频率": f"{stats['frequencies'][k] * 100:.2f}%"}
                for k, v in list(stats["counts"].items())[:50]]
        print(pd.DataFrame(rows).to_string(index=False))
        if stats["unique_count"] > 50:
            print("（仅显示前 50 个取值）")
    state.history.record("描述性统计", f"字段 {column}")


def action_frequency(state: AppState) -> None:
    df = state.current_df()
    column = ask_column(df, "请选择数值型字段（编号或字段名）: ", numeric_only=True)
    method = "width" if ask_choice("请选择分箱方式:", {"1": "等宽分箱", "2": "等频分箱"}) == "1" else "freq"
    bins = ask_int("请输入分箱数(2-100): ", minimum=2, maximum=100)
    table = analysis.frequency_distribution(df, column, method, bins)
    print(table.to_string(index=False))
    save_output(state, f"频数分布_{column}", table)


def action_correlation(state: AppState) -> None:
    df = state.current_df()
    columns = ask_columns(df, "请选择至少两个数值型字段（多个用逗号分隔）: ",
                          numeric_only=True, min_count=2)
    method = "pearson" if ask_choice("请选择相关系数方法:", {"1": "Pearson", "2": "Spearman"}) == "1" else "spearman"
    corr = analysis.correlation_matrix(df, columns, method)
    print(corr.to_string())
    save_output(state, f"相关系数_{method}", corr.reset_index().rename(columns={"index": "字段"}))


# ---------------------------------------------------------------- 5. 数据拆分与导出

def menu_export(state: AppState) -> None:
    run_submenu(state, "数据拆分与导出", {
        "1": "按分类字段拆分（仅预览）",
        "2": "拆分并导出为多个 Excel 文件",
        "3": "拆分并批量导出 CSV",
        "4": "导出当前数据为 CSV",
        "0": "返回主菜单",
    }, {
        "1": action_split_preview,
        "2": action_split_excel,
        "3": action_split_csv,
        "4": action_export_current_csv,
    })


def action_split_preview(state: AppState) -> None:
    ask_split(state)


def action_split_excel(state: AppState) -> None:
    field, groups = ask_split(state)
    rule = ask_formatting_rule() if ask_yes_no("导出时是否应用格式化规则?", False) else None
    default_dir = os.path.join(state.output_dir, "split_excel")
    out_dir = ask_path(f"请输入导出目录(回车默认 {default_dir}): ", default_dir)
    paths = exporter.export_split_to_excel(groups, out_dir, rule)
    print(f"已导出 {len(paths)} 个 Excel 文件至：{out_dir}")
    for path in paths:
        print(f"  {path}")
    state.history.record("拆分导出Excel", f"按字段 {field} 拆分为 {len(paths)} 个文件", out_dir)


def action_split_csv(state: AppState) -> None:
    field, groups = ask_split(state)
    delimiter = CSV_DELIMITER_MAP[ask_choice("请选择 CSV 分隔符:", CSV_DELIMITER_LABELS)]
    encoding = ask_encoding("请输入文件编码(回车默认 utf-8-sig): ", default="utf-8-sig")
    rule = ask_formatting_rule() if ask_yes_no("导出时是否应用格式化规则?", False) else None
    default_dir = os.path.join(state.output_dir, "split_csv")
    out_dir = ask_path(f"请输入导出目录(回车默认 {default_dir}): ", default_dir)
    paths = exporter.export_split_to_csv(groups, out_dir, delimiter, encoding, rule)
    print(f"已导出 {len(paths)} 个 CSV 文件至：{out_dir}")
    state.history.record("拆分导出CSV", f"按字段 {field} 拆分为 {len(paths)} 个文件", out_dir)


def action_export_current_csv(state: AppState) -> None:
    df = state.current_df()
    delimiter = CSV_DELIMITER_MAP[ask_choice("请选择 CSV 分隔符:", CSV_DELIMITER_LABELS)]
    encoding = ask_encoding("请输入文件编码(回车默认 utf-8-sig): ", default="utf-8-sig")
    default_path = os.path.join(state.output_dir, f"{safe_filename(state.current)}.csv")
    path = ask_path(f"请输入导出文件路径(回车默认 {default_path}): ", default_path)
    exporter.export_dataframe_csv(df, path, delimiter, encoding)
    print(f"数据已导出至：{path}")
    state.history.record("导出CSV", f"数据集 {state.current}", path)


# ---------------------------------------------------------------- 6. 操作历史

def menu_history(state: AppState) -> None:
    run_submenu(state, "操作历史", {
        "1": "查看历史记录",
        "2": "保存历史记录（JSON）",
        "3": "加载历史记录（JSON）",
        "4": "加载并预览历史结果文件",
        "0": "返回主菜单",
    }, {
        "1": action_history_view,
        "2": action_history_save,
        "3": action_history_load,
        "4": action_history_result,
    })


def action_history_view(state: AppState) -> None:
    print(state.history.format_table())


def action_history_save(state: AppState) -> None:
    default_path = os.path.join(state.output_dir, "history.json")
    path = ask_path(f"请输入保存路径(回车默认 {default_path}): ", default_path)
    state.history.save_json(path)
    print(f"历史记录已保存至：{path}")


def action_history_load(state: AppState) -> None:
    path = ask_file("请输入历史记录 JSON 文件路径: ", extensions=(".json",))
    count = state.history.load_json(path)
    print(f"已加载 {count} 条历史记录。")


def action_history_result(state: AppState) -> None:
    path = ask_file("请输入历史结果文件路径(csv/xlsx/xls): ", extensions=(".csv", ".xlsx", ".xls"))
    df = load_result(path)
    print(f"结果文件共 {df.shape[0]} 行 × {df.shape[1]} 列，预览如下：")
    print(df.head(state.preview_rows).to_string())


# ---------------------------------------------------------------- 主循环

def run() -> None:
    """程序主循环：管理主菜单、功能切换与全局异常处理。"""
    state = AppState()
    print("=" * 56)
    print("欢迎使用命令行数据预处理与分析工具")
    print("提示：在任意输入处输入 /m 返回主菜单，输入 /1 ~ /6 直接切换到对应功能。")
    print("=" * 56)
    handlers = {
        "1": menu_import,
        "2": menu_format,
        "3": menu_clean,
        "4": menu_analysis,
        "5": menu_export,
        "6": menu_history,
    }
    pending: str | None = None
    while True:
        try:
            choice = pending or ask_choice("\n===== 主菜单 =====", MAIN_MENU)
            pending = None
            if choice == "0":
                print("感谢使用，再见！")
                break
            state.current_menu = MAIN_MENU[choice]
            handlers[choice](state)
        except BackToMain:
            pending = None
        except JumpTo as jump:
            pending = jump.target
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            break
        except Exception as exc:
            print(f"操作失败：{exc}")
