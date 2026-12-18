"""Interactive command-line interface. All prompts and messages are in Chinese."""
from __future__ import annotations

import os
from typing import Dict, List, Tuple

import pandas as pd

from src import analysis, data_io, data_processor, exporter
from src.data_io import DATE_TYPE, NUMERIC_TYPE, TEXT_TYPE
from src.history import OperationHistory
from src.models import FormattingRule
from src.validators import (prompt_choice, prompt_column, prompt_columns, prompt_float,
                            prompt_int, prompt_mapping, prompt_text, prompt_yes_no)

MODULE_NAMES = {
    "1": "数据导入",
    "2": "数据格式操作",
    "3": "数据内容清洗",
    "4": "统计分析",
    "5": "数据拆分与导出",
    "6": "操作历史",
}
DELIMITERS = {",": "逗号 ,", ";": "分号 ;", "|": "竖线 |", "\t": "制表符", " ": "空格"}
MARKING_CHOICES = {
    data_processor.MARK_NONE: "不加标记",
    data_processor.MARK_SINGLE: "单引号 '",
    data_processor.MARK_DOUBLE: '双引号 "',
}
STRING_CHOICES = {
    "none": "不处理",
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "strip_spaces": "去除所有空白字符",
    "filter_special": "过滤特殊字符（仅保留文字、数字、下划线与空白）",
}


# ---------------------------------------------------------------- navigation

class SwitchMenu(Exception):
    """Jump directly to another functional module."""

    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


class ReturnMain(Exception):
    """Return to the main menu."""


class ExitApp(Exception):
    """Exit the program."""


class AppState:
    def __init__(self) -> None:
        self.data_file = None
        self.datasets: Dict[str, pd.DataFrame] = {}
        self.current = None
        self.rule = FormattingRule()
        self.rule_configured = False
        self.history = OperationHistory()
        self.preview_rows = data_io.DEFAULT_PREVIEW_ROWS

    def current_df(self):
        if self.current is None:
            return None
        return self.datasets.get(self.current)

    def new_dataset_name(self, base: str) -> str:
        name = base
        index = 2
        while name in self.datasets:
            name = f"{base}_{index}"
            index += 1
        return name

    def store(self, name: str, df: pd.DataFrame) -> None:
        self.datasets[name] = df
        self.current = name


def show_menu(title: str, options: List[Tuple[str, str]]) -> str:
    print(f"\n===== {title} =====")
    for key, label in options:
        print(f"  {key}. {label}")
    print("  m. 返回主菜单    #编号 直接切换功能模块（如 #3）    q. 退出程序")
    valid = {k for k, _ in options}
    while True:
        raw = input("请选择操作: ").strip().lower()
        if raw == "m":
            raise ReturnMain()
        if raw == "q":
            raise ExitApp()
        if raw.startswith("#") and raw[1:] in MODULE_NAMES:
            raise SwitchMenu(raw[1:])
        if raw in valid:
            return raw
        print("输入无效：请输入菜单中列出的编号。")


def _run_action(func, state: AppState) -> None:
    try:
        func(state)
    except (ValueError, KeyError, FileNotFoundError, ImportError, OSError,
            ZeroDivisionError) as exc:
        message = exc.args[0] if exc.args else str(exc)
        print(f"操作失败：{message}")


def _submenu(state: AppState, title: str, actions: Dict[str, Tuple[str, object]]) -> None:
    options = [(k, label) for k, (label, _) in actions.items()]
    while True:
        key = show_menu(title, options)
        _run_action(actions[key][1], state)


def _require_df(state: AppState) -> pd.DataFrame:
    df = state.current_df()
    if df is None:
        print("尚未导入数据，请先在【数据导入】中导入 Excel 文件。")
        raise SwitchMenu("1")
    return df


def _log(state: AppState, operation: str, summary: str, result=None) -> None:
    state.history.record(operation, state.current or "", summary, result)


def _show_result(state: AppState, operation: str, result: pd.DataFrame, summary: str) -> None:
    """Replace the current dataset with result and preview it."""
    state.datasets[state.current] = result
    print(f"\n结果预览（前 {state.preview_rows} 行，共 {len(result)} 行）：")
    print(result.head(state.preview_rows).to_string(index=False))
    _log(state, operation, summary, result)
    print("操作完成。")


def _maybe_rule(state: AppState):
    if prompt_yes_no("导出时是否应用已配置的格式规则?", default=False):
        if not state.rule_configured:
            print("提示：尚未配置格式规则，将使用默认规则（小数位 2 位等）。")
        return state.rule
    return None


# ---------------------------------------------------------------- 1. data import

def action_import(state: AppState) -> None:
    path = prompt_text("请输入 Excel 文件路径(.xlsx/.xls): ")
    data_file = data_io.open_excel_file(path)
    state.data_file = data_file
    print(f"文件：{data_file.file_name}，共 {data_file.worksheet_count} 个工作表：")
    for ws in data_file.worksheets:
        print(f"  [{ws.index + 1}] {ws.name}")
    mode = prompt_choice("请选择导入方式", {
        "single": "选择单个工作表导入",
        "batch": "批量导入全部工作表",
    })
    if mode == "single":
        idx = prompt_int("请输入工作表编号: ", min_value=1,
                         max_value=data_file.worksheet_count) - 1
        targets = [data_file.worksheets[idx]]
    else:
        targets = list(data_file.worksheets)
    first = True
    for ws in targets:
        ws.selected = True
        df = data_io.read_worksheet(data_file, ws.name)
        name = state.new_dataset_name(ws.name)
        state.store(name, df) if first else state.datasets.__setitem__(name, df)
        if first:
            state.current = name
            first = False
        summary = f"工作表 {ws.name}：{len(df)} 行 × {len(df.columns)} 列"
        print(f"已导入数据集 '{name}'（{summary}）")
        _log(state, "数据导入", summary, None)


def action_preview(state: AppState) -> None:
    df = _require_df(state)
    n = prompt_int(f"请输入预览行数(默认 {state.preview_rows}): ",
                   default=state.preview_rows, min_value=1, max_value=100000)
    state.preview_rows = n
    print(df.head(n).to_string(index=False))


def action_metadata(state: AppState) -> None:
    df = _require_df(state)
    print(f"数据集 '{state.current}'：{len(df)} 行 × {len(df.columns)} 列")
    print(data_io.build_field_metadata(df).to_string(index=False))
    summary = data_io.record_missing_summary(df)
    print(f"含缺失值的记录数：{summary['with_missing']} / {summary['total']}"
          f"（比例 {summary['ratio']:.2%}）")


def action_switch_dataset(state: AppState) -> None:
    if not state.datasets:
        raise ValueError("当前没有已导入的数据集。")
    choice = prompt_choice("请选择当前数据集", {n: n for n in state.datasets},
                           default=state.current)
    state.current = choice
    print(f"当前数据集已切换为：{choice}")


def module_import(state: AppState) -> None:
    _submenu(state, "1. 数据导入", {
        "1": ("导入 Excel 文件（选择工作表或批量导入）", action_import),
        "2": ("数据预览", action_preview),
        "3": ("查看数据元信息", action_metadata),
        "4": ("切换当前数据集", action_switch_dataset),
    })


# ---------------------------------------------------------------- 2. data format operations

def action_row_column(state: AppState) -> None:
    df = _require_df(state)
    mode = prompt_choice("请选择转换方向", {
        "row2col": "行转列（按键字段聚合）",
        "col2row": "列转行（逐行输出，逗号分隔）",
    })
    connector = prompt_text("请输入中间连接符（可留空）: ", allow_empty=True)
    prefix = prompt_text("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = prompt_text("请输入后缀文本（可留空）: ", allow_empty=True)
    if mode == "row2col":
        key = prompt_column(df, "请选择聚合键字段: ")
        value = prompt_column(df, "请选择值字段: ")
        delimiter = prompt_choice("请选择分隔符", DELIMITERS)
        result = data_processor.row_to_column(df, key, value, delimiter,
                                              connector, prefix, suffix)
        label = "行转列"
    else:
        cols = prompt_columns(df, "请选择要转换的字段（编号或名称，逗号分隔）: ")
        marking = prompt_choice("请选择文本标记方式", MARKING_CHOICES)
        result = data_processor.column_to_row(df, cols, connector, prefix, suffix, marking)
        label = "列转行"
    name = state.new_dataset_name(f"{state.current}_{label}")
    state.store(name, result)
    print(f"已生成新数据集 '{name}'")
    print(result.head(state.preview_rows).to_string(index=False))
    _log(state, f"行列转换({label})", f"生成数据集 {name}", result)


def action_enum_mapping(state: AppState) -> None:
    df = _require_df(state)
    column = prompt_column(df, "请选择要替换枚举值的字段: ")
    mapping = prompt_mapping("请输入映射关系（格式 原值=新值，多组用分号分隔）: ")
    result = data_processor.replace_enum_values(df, column, mapping)
    state.rule.mappings[column] = mapping
    state.rule_configured = True
    _show_result(state, "枚举值替换", result, f"字段 {column}，映射 {mapping}")


def action_format_numeric(state: AppState) -> None:
    df = _require_df(state)
    columns = prompt_columns(df, "请选择数值字段（编号或名称，逗号分隔）: ", kinds={NUMERIC_TYPE})
    decimals = prompt_int("请输入小数位数(0-10，默认 2): ", default=2, min_value=0, max_value=10)
    percentage = prompt_yes_no("是否按百分比显示（乘以100并加%）?", default=False)
    scientific = False if percentage else prompt_yes_no("是否使用科学计数法?", default=False)
    result = data_processor.format_numeric(df, columns, decimals, percentage, scientific)
    _show_result(state, "数值格式化", result, f"字段 {columns}，小数位 {decimals}")


def action_format_date(state: AppState) -> None:
    df = _require_df(state)
    columns = prompt_columns(df, "请选择日期字段（编号或名称，逗号分隔）: ", kinds={DATE_TYPE})
    include_time = prompt_yes_no("是否保留时间部分（ISO 8601 完整格式）?", default=False)
    result = data_processor.standardize_dates(df, columns, include_time)
    _show_result(state, "日期标准化", result, f"字段 {columns}")


def action_format_string(state: AppState) -> None:
    df = _require_df(state)
    columns = prompt_columns(df, "请选择文本字段（编号或名称，逗号分隔）: ", kinds={TEXT_TYPE})
    mode = prompt_choice("请选择字符串处理方式", {k: v for k, v in STRING_CHOICES.items()
                                                  if k != "none"})
    result = data_processor.process_strings(df, columns, mode)
    _show_result(state, "字符串处理", result, f"字段 {columns}，方式 {mode}")


def action_configure_rule(state: AppState) -> None:
    rule = state.rule
    rule.decimal_places = prompt_int(f"请输入小数位数(0-10，默认 {rule.decimal_places}): ",
                                     default=rule.decimal_places, min_value=0, max_value=10)
    rule.percentage = prompt_yes_no("导出时数值是否按百分比显示?", default=rule.percentage)
    rule.scientific_notation = False if rule.percentage else prompt_yes_no(
        "导出时数值是否使用科学计数法?", default=rule.scientific_notation)
    rule.date_include_time = prompt_yes_no("导出时日期是否保留时间部分?",
                                           default=rule.date_include_time)
    mode = prompt_choice("导出时的字符串处理方式", STRING_CHOICES,
                         default=rule.string_processing_mode or "none")
    rule.string_processing_mode = None if mode == "none" else mode
    state.rule_configured = True
    print("格式规则已保存，可在数据导出时选择应用。")


def module_format(state: AppState) -> None:
    _submenu(state, "2. 数据格式操作", {
        "1": ("行列转换（行转列 / 列转行）", action_row_column),
        "2": ("枚举值替换（key=value 映射）", action_enum_mapping),
        "3": ("数值格式化（小数位 / 百分比 / 科学计数法）", action_format_numeric),
        "4": ("日期标准化（ISO 8601）", action_format_date),
        "5": ("字符串处理（大小写 / 去空格 / 过滤特殊字符）", action_format_string),
        "6": ("配置格式规则（用于导出）", action_configure_rule),
    })


# ---------------------------------------------------------------- 3. data cleaning

def action_missing_stats(state: AppState) -> None:
    df = _require_df(state)
    summary = data_io.record_missing_summary(df)
    print(f"总记录数：{summary['total']}")
    print(f"含缺失值的记录数：{summary['with_missing']}")
    print(f"缺失记录比例：{summary['ratio']:.2%}")
    _log(state, "缺失值统计", f"含缺失记录 {summary['with_missing']}/{summary['total']}")


def action_missing_handle(state: AppState) -> None:
    df = _require_df(state)
    method = prompt_choice("请选择缺失值处理方式", {
        "delete": "删除含缺失值的记录",
        "fill": "填充数值字段的缺失值",
    })
    if method == "delete":
        result = data_processor.drop_missing_rows(df)
        summary = f"删除含缺失值记录，剩余 {len(result)} 行"
    else:
        column = prompt_column(df, "请选择要填充的数值字段: ", kinds={NUMERIC_TYPE})
        fill = prompt_choice("请选择填充方式", {
            "mean": "均值",
            "median": "中位数",
            "mode": "众数",
            "custom": "自定义数值",
        })
        if fill == "custom":
            value = prompt_float("请输入自定义填充数值: ")
            fill_method = f"custom:{value}"
        else:
            fill_method = fill
        result = data_processor.handle_missing_values_fill(df, column, fill_method)
        summary = f"字段 {column} 使用 {fill_method} 填充"
    _show_result(state, "缺失值处理", result, summary)


def action_outlier_iqr(state: AppState) -> None:
    df = _require_df(state)
    column = prompt_column(df, "请选择数值字段: ", kinds={NUMERIC_TYPE})
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"IQR 方法检测到异常值 {len(outliers)} 个（共 {len(df)} 条记录）")
    if len(outliers):
        print(outliers.head(state.preview_rows).to_string(index=False))
    mode = prompt_choice("请选择异常值处理方式", {
        "none": "仅检测，不修改数据",
        "mark": "标记异常值（新增标记列）",
        "replace": "替换异常值",
    })
    if mode == "none":
        _log(state, "异常值检测", f"字段 {column}，异常值 {len(outliers)} 个")
        return
    if mode == "mark":
        result = analysis.mark_outliers_iqr(df, column)
        summary = f"字段 {column} 标记异常值"
    else:
        strategy = prompt_choice("请选择替换策略", {
            "median": "替换为非异常值的中位数",
            "bound": "截断为 IQR 边界",
            "missing": "替换为缺失值",
        })
        result, count = analysis.replace_outliers(df, column, "iqr", strategy=strategy)
        print(f"已替换异常值 {count} 个")
        summary = f"字段 {column} 替换异常值（{strategy}）"
    _show_result(state, "异常值处理", result, summary)


def action_zscore(state: AppState) -> None:
    df = _require_df(state)
    column = prompt_column(df, "请选择数值字段: ", kinds={NUMERIC_TYPE})
    threshold = prompt_float("请输入 Z-score 阈值(默认 3.0，需大于 0): ",
                             default=3.0, min_value=0.0)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    result = analysis.zscore_transform(df, column, threshold)
    flagged = int(result[f"{column}{analysis.OUTLIER_FLAG_SUFFIX}"].sum())
    print(f"|Z| > {threshold} 的记录数：{flagged}")
    _show_result(state, "Z-score转换", result, f"字段 {column}，阈值 {threshold}")


def module_cleaning(state: AppState) -> None:
    _submenu(state, "3. 数据内容清洗", {
        "1": ("缺失值统计（按记录）", action_missing_stats),
        "2": ("缺失值处理（删除 / 填充）", action_missing_handle),
        "3": ("异常值检测与处理（IQR）", action_outlier_iqr),
        "4": ("Z-score 标准化转换", action_zscore),
    })


# ---------------------------------------------------------------- 4. statistics

def action_descriptive(state: AppState) -> None:
    df = _require_df(state)
    columns = prompt_columns(df, "请选择统计字段（编号或名称，逗号分隔）: ")
    for col in columns:
        stats = analysis.get_descriptive_stats(df, col)
        print(f"\n字段：{col}")
        if "mean" in stats:
            print(f"  均值: {stats['mean']:.4f}")
            print(f"  中位数: {stats['median']:.4f}")
            print(f"  标准差: {stats['std']:.4f}")
            print(f"  极差: {stats['range']:.4f}")
            print(f"  Q1(25%): {stats['quartiles']['25%']:.4f}")
            print(f"  Q3(75%): {stats['quartiles']['75%']:.4f}")
        else:
            print(f"  唯一值数量: {stats['unique_count']}")
            print(f"  众数: {stats['mode']}")
            for i, (value, count) in enumerate(stats["counts"].items()):
                if i >= 50:
                    print("  ...（仅显示前 50 个取值）")
                    break
                print(f"  {value}: 频数 {count}, 频率 {stats['frequencies'][value]:.2%}")
    _log(state, "描述性统计", f"字段 {columns}")


def action_frequency(state: AppState) -> None:
    df = _require_df(state)
    column = prompt_column(df, "请选择数值字段: ", kinds={NUMERIC_TYPE})
    method = prompt_choice("请选择分箱方式", {
        "equal_width": "等宽分箱",
        "equal_frequency": "等频分箱",
    })
    bins = prompt_int("请输入分箱数量(默认 10): ", default=10, min_value=1, max_value=500)
    table = analysis.frequency_distribution(df, column, method, bins)
    print(table.to_string(index=False))
    _log(state, "频数分布", f"字段 {column}，{method}，{bins} 箱", table)


def action_correlation(state: AppState) -> None:
    df = _require_df(state)
    columns = prompt_columns(df, "请选择数值字段（至少两个，逗号分隔）: ", kinds={NUMERIC_TYPE})
    method = prompt_choice("请选择相关系数方法", {
        "pearson": "Pearson 相关系数",
        "spearman": "Spearman 秩相关系数",
    })
    corr = analysis.correlation_matrix(df, columns, method)
    print(corr.round(4).to_string())
    _log(state, "相关系数", f"字段 {columns}，{method}", corr.reset_index())


def module_statistics(state: AppState) -> None:
    _submenu(state, "4. 统计分析", {
        "1": ("描述性统计", action_descriptive),
        "2": ("频数分布（等宽 / 等频分箱）", action_frequency),
        "3": ("字段相关系数（Pearson / Spearman）", action_correlation),
    })


# ---------------------------------------------------------------- 5. split & export

def action_split_excel(state: AppState) -> None:
    df = _require_df(state)
    field = prompt_column(df, "请选择拆分字段: ")
    subsets = exporter.split_by_field(df, field)
    print(f"按字段 {field} 共拆分为 {len(subsets)} 个子集")
    for key in subsets:
        if not exporter.is_legal_sheet_name(key):
            print(f"提示：取值 '{key}' 不能直接作为工作表名，已自动调整。")
    out_dir = prompt_text("请输入输出目录(默认 output): ", default="output")
    base = prompt_text(f"请输入文件名前缀(默认 {state.current}): ", default=state.current)
    rule = _maybe_rule(state)
    results = exporter.export_split_excel(subsets, out_dir, base, rule)
    for item in results:
        note = "（工作表名已调整）" if item["renamed"] else ""
        print(f"已导出：{item['path']}  工作表：{item['sheet']} {note}")
    _log(state, "数据拆分导出", f"字段 {field}，生成 {len(results)} 个 Excel 文件")


def action_csv_export(state: AppState) -> None:
    df = _require_df(state)
    mode = prompt_choice("请选择导出范围", {
        "single": "导出当前数据集",
        "split": "按字段拆分后批量导出",
    })
    delimiter = prompt_choice("请选择 CSV 分隔符", DELIMITERS)
    encoding = prompt_text("请输入编码(默认 utf-8-sig): ", default="utf-8-sig")
    out_dir = prompt_text("请输入输出目录(默认 output): ", default="output")
    rule = _maybe_rule(state)
    if mode == "single":
        frames = {"data": df}
        paths = exporter.export_csv(frames, out_dir, delimiter, encoding, rule,
                                    base_name=state.current)
    else:
        field = prompt_column(df, "请选择拆分字段: ")
        frames = exporter.split_by_field(df, field)
        paths = exporter.export_csv(frames, out_dir, delimiter, encoding, rule,
                                    base_name=state.current)
    for path in paths:
        print(f"已导出：{path}")
    _log(state, "CSV批量导出", f"生成 {len(paths)} 个 CSV 文件")


def action_export_excel(state: AppState) -> None:
    df = _require_df(state)
    default_path = os.path.join("output", f"{state.current}.xlsx")
    path = prompt_text(f"请输入导出文件路径(默认 {default_path}): ", default=default_path)
    rule = _maybe_rule(state)
    saved = exporter.export_excel(df, path, sheet_name=state.current, rule=rule)
    print(f"已导出：{saved}")
    _log(state, "Excel导出", f"导出到 {saved}")


def module_export(state: AppState) -> None:
    _submenu(state, "5. 数据拆分与导出", {
        "1": ("按字段拆分并导出 Excel（每个取值一个文件）", action_split_excel),
        "2": ("批量导出 CSV（指定分隔符与编码）", action_csv_export),
        "3": ("导出当前数据为 Excel", action_export_excel),
    })


# ---------------------------------------------------------------- 6. history

def action_history_show(state: AppState) -> None:
    state.history.show()


def action_history_view(state: AppState) -> None:
    index = prompt_int("请输入历史记录编号: ", min_value=1)
    df = state.history.load_result(index)
    print(f"历史结果（共 {len(df)} 行）：")
    print(df.head(state.preview_rows).to_string(index=False))


def action_history_save_result(state: AppState) -> None:
    df = _require_df(state)
    path = state.history.save_result(df, f"手动保存_{state.current}")
    state.history.record("手动保存结果", state.current, "手动保存当前数据", None, path)
    print(f"结果已保存：{path}")


def action_history_save_session(state: AppState) -> None:
    default_path = os.path.join(state.history.base_dir, f"session_{state.history.session_id}.json")
    path = prompt_text(f"请输入保存路径(默认 {default_path}): ", default=default_path)
    saved = state.history.save_session(path)
    print(f"历史会话已保存：{saved}")


def action_history_load_session(state: AppState) -> None:
    path = prompt_text("请输入历史会话文件路径(.json): ")
    count = state.history.load_session(path)
    print(f"已加载 {count} 条历史记录。")


def action_history_load_dataset(state: AppState) -> None:
    index = prompt_int("请输入要载入的历史结果编号: ", min_value=1)
    df = state.history.load_result(index)
    name = state.new_dataset_name(f"历史结果_{index}")
    state.store(name, df)
    print(f"已将历史结果载入为数据集 '{name}'（{len(df)} 行）")


def module_history(state: AppState) -> None:
    _submenu(state, "6. 操作历史", {
        "1": ("查看操作历史记录", action_history_show),
        "2": ("查看历史结果预览", action_history_view),
        "3": ("保存当前数据为历史结果", action_history_save_result),
        "4": ("保存历史会话到文件", action_history_save_session),
        "5": ("加载历史会话文件", action_history_load_session),
        "6": ("将历史结果载入为数据集", action_history_load_dataset),
    })


# ---------------------------------------------------------------- main loop

def _main_menu() -> str:
    print("\n===== 主菜单 =====")
    for key, label in MODULE_NAMES.items():
        print(f"  {key}. {label}")
    print("  q. 退出程序")
    while True:
        raw = input("请选择功能编号: ").strip().lower()
        if raw == "q":
            raise ExitApp()
        if raw in MODULE_NAMES:
            return raw
        print("输入无效：请输入主菜单中的编号。")


HANDLERS = {
    "1": module_import,
    "2": module_format,
    "3": module_cleaning,
    "4": module_statistics,
    "5": module_export,
    "6": module_history,
}


def run() -> None:
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具")
    target = None
    while True:
        try:
            if target is None:
                key = _main_menu()
            else:
                key, target = target, None
            HANDLERS[key](state)
        except SwitchMenu as exc:
            target = exc.key
        except ReturnMain:
            target = None
        except ExitApp:
            print("程序已退出。")
            return
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            return
        except (ValueError, KeyError, FileNotFoundError, ImportError, OSError) as exc:
            message = exc.args[0] if exc.args else str(exc)
            print(f"操作失败：{message}")
            target = None
