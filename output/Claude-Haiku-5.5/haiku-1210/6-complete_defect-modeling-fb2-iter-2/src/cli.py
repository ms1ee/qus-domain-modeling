"""命令行交互界面：主菜单、子菜单、输入校验与各功能流程。"""
from __future__ import annotations

import os
import re
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import pandas as pd

import analysis
import data_processor as dp
import excel_io
import exporter
from history import OperationHistory

NAV_COMMANDS = {
    "f1": "import",
    "f2": "format",
    "f3": "clean",
    "f4": "stats",
    "f5": "export",
    "f6": "history",
}

MAIN_MENU_ITEMS = [
    ("import", "数据导入与元数据解析"),
    ("format", "数据格式操作"),
    ("clean", "数据内容清洗"),
    ("stats", "统计分析"),
    ("export", "数据拆分与导出"),
    ("history", "操作历史记录"),
]

DELIMITER_CHOICES = [
    ("逗号 ,", ","),
    ("分号 ;", ";"),
    ("制表符 Tab", "\t"),
    ("竖线 |", "|"),
    ("空格", " "),
    ("换行符", "\n"),
]

TEXT_MARK_CHOICES = [
    ("无标记", "none"),
    ("单引号 '", "single"),
    ("双引号 \"", "double"),
]

FILL_CHOICES = [
    ("均值 (mean)", "mean"),
    ("中位数 (median)", "median"),
    ("众数 (mode)", "mode"),
    ("前值填充 (ffill)", "ffill"),
    ("后值填充 (bfill)", "bfill"),
    ("填充为 0 (zero)", "zero"),
    ("自定义常量 (constant)", "constant"),
]

NUMBER_FORMAT_CHOICES = [
    ("小数位数", "decimal"),
    ("百分比", "percent"),
    ("科学计数法", "scientific"),
]

DATE_FORMAT_CHOICES = [
    ("2024-01-31 (%Y-%m-%d)", "%Y-%m-%d"),
    ("2024/01/31 (%Y/%m/%d)", "%Y/%m/%d"),
    ("31/01/2024 (%d/%m/%Y)", "%d/%m/%Y"),
    ("2024年01月31日 (%Y年%m月%d日)", "%Y年%m月%d日"),
    ("自定义格式", "__custom__"),
]

STRING_MODE_CHOICES = [
    ("转大写", "upper"),
    ("转小写", "lower"),
    ("首字母大写", "title"),
    ("去除所有空格", "remove_spaces"),
    ("过滤特殊字符", "filter_special"),
]

OUTLIER_CHOICES = [
    ("标记异常值（新增标记列）", "mark"),
    ("截断至 IQR 边界", "clip"),
    ("替换为空值", "nan"),
    ("替换为中位数", "median"),
]


class Navigate(Exception):
    """页面跳转信号：main 返回主菜单，quit 退出，其它为直接切换的功能键。"""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


class Session:
    """会话状态：文件信息、数据集集合、当前数据集、格式化规则与历史记录。"""

    def __init__(self) -> None:
        self.file_path: Optional[str] = None
        self.file_format: Optional[str] = None
        self.sheet_names: List[str] = []
        self.datasets: Dict[str, pd.DataFrame] = {}
        self.active_name: Optional[str] = None
        self.preview_rows: int = 5
        self.rule: Dict[str, Any] = dp.default_formatting_rule()
        self.history = OperationHistory()
        self._derived_counter = 0

    def require_dataset(self) -> pd.DataFrame:
        if self.active_name is None or self.active_name not in self.datasets:
            raise ValueError("请先在“数据导入与元数据解析”中导入数据")
        return self.datasets[self.active_name]

    def require_file(self) -> None:
        if self.file_path is None:
            raise ValueError("请先导入 Excel 文件")

    def set_dataset(self, df: pd.DataFrame, operation: str) -> None:
        """将操作结果保存为新的派生数据集并设为当前数据集，同时记录历史。"""
        base = self.active_name or "数据集"
        self._derived_counter += 1
        name = f"{base}_{operation}#{self._derived_counter}"
        self.datasets[name] = df
        self.active_name = name
        self.history.record(operation, describe_frame(df))


# ---------------------------------------------------------------------------
# 输入工具
# ---------------------------------------------------------------------------

def check_navigation(text: str) -> None:
    low = text.strip().lower()
    if low == "m":
        raise Navigate("main")
    if low == "q":
        raise Navigate("quit")
    if low in NAV_COMMANDS:
        raise Navigate(NAV_COMMANDS[low])


def ask(prompt: str) -> str:
    try:
        text = input(prompt).strip()
    except EOFError:
        raise Navigate("quit")
    check_navigation(text)
    return text


def ask_choice(prompt: str, valid: Sequence[str]) -> str:
    while True:
        text = ask(prompt)
        if text in valid:
            return text
        print(f"输入无效，可选值为: {', '.join(valid)}，请重新输入。")


def ask_int(prompt: str, minimum: Optional[int] = None, maximum: Optional[int] = None,
            default: Optional[int] = None) -> int:
    while True:
        text = ask(prompt)
        if text == "" and default is not None:
            return default
        try:
            value = int(text)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
            print(f"输入无效，请输入 {minimum} 到 {maximum} 之间的整数。")
            continue
        return value


def ask_text(prompt: str, default: str = "") -> str:
    text = ask(prompt)
    return text if text != "" else default


def ask_non_empty(prompt: str) -> str:
    while True:
        text = ask(prompt)
        if text:
            return text
        print("输入不能为空，请重新输入。")


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    suffix = "[Y/n]: " if default else "[y/N]: "
    while True:
        text = ask(prompt + suffix).lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y 或 n。")


def ask_option(title: str, choices: Sequence[Tuple[str, Any]]) -> Any:
    print(title)
    for index, (label, _) in enumerate(choices, 1):
        print(f"  {index}. {label}")
    valid = [str(i) for i in range(1, len(choices) + 1)]
    selected = ask_choice(f"请输入编号 [1-{len(choices)}]: ", valid)
    return choices[int(selected) - 1][1]


def _candidate_columns(df: pd.DataFrame, numeric: bool) -> List[str]:
    return [
        c for c in df.columns
        if not numeric or analysis.infer_data_type(df[c]) == "numerical"
    ]


def _print_columns(df: pd.DataFrame, candidates: Sequence[str]) -> None:
    print("可选字段:")
    for index, col in enumerate(candidates, 1):
        print(f"  {index}. {col}  [{analysis.infer_data_type(df[col])}]")


def _resolve_column(text: str, candidates: Sequence[str]) -> Optional[str]:
    for col in candidates:
        if str(col) == text:
            return col
    if text.isdigit():
        index = int(text)
        if 1 <= index <= len(candidates):
            return candidates[index - 1]
    return None


def ask_column(df: pd.DataFrame, prompt: str = "请选择字段（编号或名称）: ", numeric: bool = False) -> str:
    candidates = _candidate_columns(df, numeric)
    if not candidates:
        raise ValueError("没有符合条件的字段")
    _print_columns(df, candidates)
    while True:
        text = ask(prompt)
        col = _resolve_column(text, candidates)
        if col is not None:
            return col
        print("字段输入无效，请输入列表中的编号或字段名。")


def ask_columns(df: pd.DataFrame, prompt: str, numeric: bool = False, min_count: int = 1) -> List[str]:
    candidates = _candidate_columns(df, numeric)
    if not candidates:
        raise ValueError("没有符合条件的字段")
    _print_columns(df, candidates)
    while True:
        text = ask(prompt)
        parts = [p.strip() for p in re.split(r"[,，]", text) if p.strip()]
        selected: List[str] = []
        valid = True
        for part in parts:
            col = _resolve_column(part, candidates)
            if col is None:
                print(f"字段 '{part}' 无效或不符合要求，请重新输入。")
                valid = False
                break
            if col not in selected:
                selected.append(col)
        if not valid:
            continue
        if len(selected) < min_count:
            print(f"至少需要选择 {min_count} 个字段，请重新输入。")
            continue
        return selected


def ask_delimiter(title: str) -> str:
    choices = list(DELIMITER_CHOICES) + [("自定义分隔符", None)]
    value = ask_option(title, choices)
    if value is None:
        return ask_non_empty("请输入自定义分隔符: ")
    return value


def describe_frame(df: pd.DataFrame) -> str:
    cols = ", ".join(map(str, df.columns))
    return f"{df.shape[0]}行 x {df.shape[1]}列 | 字段: {cols}"


def print_title(title: str) -> None:
    print("\n" + "=" * 60)
    print(f" {title}")
    print("=" * 60)


def print_frame(df: pd.DataFrame, limit: int = 20) -> None:
    if df.empty:
        print("(无数据)")
        return
    print(df.head(limit).to_string(index=False))
    if len(df) > limit:
        print(f"... 共 {len(df)} 行，仅显示前 {limit} 行")


# ---------------------------------------------------------------------------
# 主菜单与子菜单框架
# ---------------------------------------------------------------------------

def main_menu() -> str:
    print_title("命令行数据预处理与分析工具 - 主菜单")
    for index, (_, label) in enumerate(MAIN_MENU_ITEMS, 1):
        print(f"  {index}. {label}")
    print("  0. 退出程序")
    choice = ask_choice("请选择功能 [0-6]: ", [str(i) for i in range(len(MAIN_MENU_ITEMS) + 1)])
    if choice == "0":
        return "quit"
    return MAIN_MENU_ITEMS[int(choice) - 1][0]


def run_submenu(title: str, options: List[Tuple[str, Callable[[], None]]]) -> None:
    while True:
        print_title(title)
        for index, (label, _) in enumerate(options, 1):
            print(f"  {index}. {label}")
        print("  0. 返回主菜单")
        valid = [str(i) for i in range(len(options) + 1)]
        choice = int(ask_choice(
            f"请选择操作 [0-{len(options)}]（m=主菜单 q=退出 f1-f6=直接切换功能）: ", valid
        ))
        if choice == 0:
            return
        try:
            options[choice - 1][1]()
        except Navigate:
            raise
        except Exception as exc:  # 业务错误统一以中文提示反馈
            print(f"操作失败：{exc}")


# ---------------------------------------------------------------------------
# 数据导入与元数据
# ---------------------------------------------------------------------------

def import_file(session: Session) -> None:
    path = ask_non_empty("请输入 Excel 文件路径 (.xlsx/.xls): ").strip('"')
    fmt = excel_io.validate_excel_path(path)
    sheets = excel_io.list_worksheets(path)
    session.file_path = os.path.abspath(path)
    session.file_format = fmt
    session.sheet_names = sheets
    print(f"文件格式: {fmt}；工作表数量: {len(sheets)}")
    for index, name in enumerate(sheets, 1):
        print(f"  {index}. {name}")
    session.history.record("文件导入", f"{session.file_path} 共 {len(sheets)} 个工作表")
    select_worksheet(session)


def select_worksheet(session: Session) -> None:
    session.require_file()
    if not session.sheet_names:
        raise ValueError("文件中没有可用的工作表")
    for index, name in enumerate(session.sheet_names, 1):
        print(f"  {index}. {name}")
    index = ask_int(f"请选择工作表编号 [1-{len(session.sheet_names)}]: ", 1, len(session.sheet_names))
    name = session.sheet_names[index - 1]
    df = excel_io.read_worksheet(session.file_path, name)
    session.datasets[name] = df
    session.active_name = name
    print(f"已导入工作表 '{name}': {describe_frame(df)}")
    session.history.record("导入工作表", f"{name}: {describe_frame(df)}")


def batch_import(session: Session) -> None:
    session.require_file()
    if not session.sheet_names:
        raise ValueError("文件中没有可用的工作表")
    frames = excel_io.read_worksheets(session.file_path, session.sheet_names)
    session.datasets.update(frames)
    session.active_name = session.sheet_names[0]
    for name, df in frames.items():
        print(f"  工作表 '{name}': {df.shape[0]}行 x {df.shape[1]}列")
    print(f"批量导入完成，当前数据集为 '{session.active_name}'。")
    session.history.record("批量导入工作表", f"共 {len(frames)} 个工作表")


def show_metadata(session: Session) -> None:
    df = session.require_dataset()
    print_title("数据元数据")
    print(f"数据集: {session.active_name}")
    print(f"行数: {df.shape[0]}  列数: {df.shape[1]}")
    rows = [
        {"字段": m["name"], "数据类型": m["dataType"], "缺失比例": f"{m['missingValueRatio']:.2%}"}
        for m in dp.field_metadata(df)
    ]
    print(pd.DataFrame(rows, columns=["字段", "数据类型", "缺失比例"]).to_string(index=False))


def preview_data(session: Session) -> None:
    df = session.require_dataset()
    n = session.preview_rows
    print_title(f"数据预览（前 {n} 行）")
    print(excel_io.preview(df, n).to_string(index=False))
    print(f"（共 {len(df)} 行）")


def set_preview_rows(session: Session) -> None:
    session.preview_rows = ask_int("请输入预览行数 N (1-1000): ", 1, 1000)
    print(f"预览行数已设置为 {session.preview_rows}。")


def menu_import(session: Session) -> None:
    run_submenu("数据导入与元数据解析", [
        ("导入 Excel 文件（选择工作表）", lambda: import_file(session)),
        ("选择工作表作为当前数据集", lambda: select_worksheet(session)),
        ("批量导入所有工作表", lambda: batch_import(session)),
        ("查看数据元数据", lambda: show_metadata(session)),
        ("数据预览", lambda: preview_data(session)),
        ("设置预览行数 N", lambda: set_preview_rows(session)),
    ])


# ---------------------------------------------------------------------------
# 数据格式操作
# ---------------------------------------------------------------------------

def row_to_column_flow(session: Session) -> None:
    df = session.require_dataset()
    key = ask_column(df, "请选择聚合键字段（编号或名称）: ")
    value = ask_column(df, "请选择值字段（编号或名称）: ")
    delimiter = ask_delimiter("请选择值之间的分隔符")
    connector = ask_text("请输入键与内容之间的连接符（直接回车默认 =）: ", "=")
    prefix = ask_text("请输入每个值的前缀文本（可留空）: ")
    suffix = ask_text("请输入每个值的后缀文本（可留空）: ")
    result = dp.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    session.set_dataset(result, "行转列")
    print_frame(result)


def column_to_row_flow(session: Session) -> None:
    df = session.require_dataset()
    columns = ask_columns(df, "请选择需要按行合并的字段（多个用逗号分隔）: ")
    delimiter = ask_delimiter("请选择字段之间的分隔符")
    connector = ask_text("请输入字段名与值之间的连接符（直接回车默认 =）: ", "=")
    prefix = ask_text("请输入前缀文本（可留空）: ")
    suffix = ask_text("请输入后缀文本（可留空）: ")
    mark = ask_option("请选择文本标记方式", TEXT_MARK_CHOICES)
    result = dp.column_to_row(df, columns, delimiter, connector, prefix, suffix, mark)
    session.set_dataset(result, "列转行")
    print_frame(result)


def _manual_mapping() -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    print("请逐行输入映射关系，格式: 原值=新值，空行结束。")
    while True:
        text = ask("映射关系: ")
        if text == "":
            break
        if "=" not in text:
            print("格式错误，请使用 原值=新值 的格式。")
            continue
        old, new = text.split("=", 1)
        mapping[old.strip()] = new.strip()
    if not mapping:
        raise ValueError("未输入任何映射关系")
    return mapping


def mapping_flow(session: Session) -> None:
    df = session.require_dataset()
    column = ask_column(df, "请选择需要替换枚举值的字段: ")
    path = ask_text("请输入映射表文件路径（csv/xlsx，第一列原值、第二列新值；直接回车改为手动输入）: ").strip('"')
    mapping = dp.load_mapping_table(path) if path else _manual_mapping()
    result = dp.replace_enum_values(df, column, mapping)
    session.set_dataset(result, "枚举值替换")
    print(f"已应用 {len(mapping)} 条映射规则。")
    print_frame(result)


def numeric_format_flow(session: Session) -> None:
    df = session.require_dataset()
    columns = ask_columns(df, "请选择数值字段（多个用逗号分隔）: ", numeric=True)
    decimals = ask_int("请输入小数位数 (0-15): ", 0, 15)
    mode = ask_option("请选择数值格式", NUMBER_FORMAT_CHOICES)
    result = dp.format_numeric_columns(df, columns, decimals, mode)
    session.set_dataset(result, "数值格式化")
    print_frame(result)


def date_flow(session: Session) -> None:
    df = session.require_dataset()
    columns = ask_columns(df, "请选择日期字段（多个用逗号分隔）: ")
    fmt = ask_option("请选择日期输出格式", DATE_FORMAT_CHOICES)
    if fmt == "__custom__":
        while True:
            fmt = ask_non_empty("请输入自定义 strftime 格式（如 %Y-%m-%d）: ")
            try:
                pd.Timestamp(2024, 1, 31).strftime(fmt)
                break
            except ValueError:
                print("格式无效，请重新输入。")
    result = dp.standardize_dates(df, columns, fmt)
    session.set_dataset(result, "日期标准化")
    print_frame(result)


def string_flow(session: Session) -> None:
    df = session.require_dataset()
    columns = ask_columns(df, "请选择字符串字段（多个用逗号分隔）: ")
    mode = ask_option("请选择字符串处理方式", STRING_MODE_CHOICES)
    result = dp.process_strings(df, columns, mode)
    session.set_dataset(result, "字符串处理")
    print_frame(result)


def formatting_rule_flow(session: Session) -> None:
    rule = dict(session.rule)
    print_title("设置格式化规则（用于导出）")
    print(f"当前规则: {rule}")
    text = ask_text("请输入小数位数 (0-15，直接回车保持不设置): ")
    if text:
        if not text.isdigit() or not 0 <= int(text) <= 15:
            raise ValueError("小数位数必须是 0 到 15 之间的整数")
        rule["decimalPlaces"] = int(text)
    rule["numberFormat"] = ask_option("请选择数值格式", NUMBER_FORMAT_CHOICES)
    date_choices = [(label, None if v == "__custom__" else v) for label, v in DATE_FORMAT_CHOICES[:4]]
    date_choices.append(("不设置", None))
    rule["dateFormat"] = ask_option("请选择日期格式", date_choices)
    string_choices = list(STRING_MODE_CHOICES) + [("不设置", None)]
    rule["stringProcessingMode"] = ask_option("请选择字符串处理方式", string_choices)
    session.rule = rule
    print(f"格式化规则已保存: {rule}")
    session.history.record("设置格式化规则", str(rule))


def menu_format(session: Session) -> None:
    run_submenu("数据格式操作", [
        ("行转列（按键聚合）", lambda: row_to_column_flow(session)),
        ("列转行（逐行模式，支持文本标记）", lambda: column_to_row_flow(session)),
        ("枚举值替换（映射表）", lambda: mapping_flow(session)),
        ("数值格式化（小数位/百分比/科学计数法）", lambda: numeric_format_flow(session)),
        ("日期标准化", lambda: date_flow(session)),
        ("字符串处理（大小写/去空格/特殊字符过滤）", lambda: string_flow(session)),
        ("设置格式化规则（用于导出）", lambda: formatting_rule_flow(session)),
    ])


# ---------------------------------------------------------------------------
# 数据内容清洗
# ---------------------------------------------------------------------------

def missing_stats_flow(session: Session) -> None:
    df = session.require_dataset()
    stats = dp.missing_value_statistics(df)
    print_title("缺失值统计")
    field_rows = [{"字段": k, "缺失比例": f"{v:.2%}"} for k, v in stats["byField"].items()]
    print(pd.DataFrame(field_rows, columns=["字段", "缺失比例"]).to_string(index=False))
    missing_records = {i: r for i, r in stats["byRecord"].items() if r > 0}
    print(f"存在缺失值的记录数: {len(missing_records)} / {len(df)}")
    for index, ratio in list(missing_records.items())[:20]:
        print(f"  记录 {index}（0起始行号）缺失比例: {ratio:.2%}")
    session.history.record("缺失值统计", f"缺失记录 {len(missing_records)}/{len(df)}")


def delete_missing_flow(session: Session) -> None:
    df = session.require_dataset()
    mode = ask_option("请选择删除方式", [
        ("任一字段缺失即删除整行", "all"),
        ("仅指定字段缺失时删除整行", "subset"),
    ])
    subset = ask_columns(df, "请选择字段（多个用逗号分隔）: ") if mode == "subset" else None
    before = len(df)
    result = dp.delete_missing_rows(df, subset)
    print(f"已删除 {before - len(result)} 行，剩余 {len(result)} 行。")
    session.set_dataset(result, "删除缺失值")


def fill_missing_flow(session: Session) -> None:
    df = session.require_dataset()
    column = ask_column(df, "请选择需要填充的字段: ")
    method = ask_option("请选择填充方式", FILL_CHOICES)
    if method == "constant":
        value = ask_text("请输入填充常量: ")
        result = dp.fill_missing_with_value(df, column, value)
    else:
        result = dp.handle_missing_values_fill(df, column, method)
    session.set_dataset(result, "缺失值填充")
    print_frame(result)


def iqr_flow(session: Session) -> None:
    df = session.require_dataset()
    column = ask_column(df, "请选择数值字段: ", numeric=True)
    lower, upper, q1, q3 = analysis.compute_iqr_bounds(df, column)
    outliers = analysis.detect_outliers_iqr(df, column)
    print_title("IQR 异常值检测")
    print(f"Q1={q1:.4f}  Q3={q3:.4f}  下界={lower:.4f}  上界={upper:.4f}")
    print(f"异常值数量: {len(outliers)}")
    print_frame(outliers)
    session.history.record("IQR异常值检测", f"字段 {column} 异常值 {len(outliers)} 个")


def outlier_handling_flow(session: Session) -> None:
    df = session.require_dataset()
    column = ask_column(df, "请选择数值字段: ", numeric=True)
    mode = ask_option("请选择异常值处理方式", OUTLIER_CHOICES)
    result = dp.handle_outliers(df, column, mode)
    session.set_dataset(result, "异常值处理")
    print_frame(result)


def zscore_flow(session: Session) -> None:
    df = session.require_dataset()
    column = ask_column(df, "请选择数值字段: ", numeric=True)
    result, params = dp.zscore_normalize(df, column)
    print(f"均值={params['mean']:.6f}  标准差={params['standardDeviation']:.6f}")
    print(f"已新增列: {column}_zscore")
    session.set_dataset(result, "Z-score标准化")
    print_frame(result)


def menu_clean(session: Session) -> None:
    run_submenu("数据内容清洗", [
        ("缺失值统计（字段/记录维度）", lambda: missing_stats_flow(session)),
        ("删除缺失值", lambda: delete_missing_flow(session)),
        ("填充缺失值", lambda: fill_missing_flow(session)),
        ("IQR 异常值检测", lambda: iqr_flow(session)),
        ("异常值处理（标记/替换）", lambda: outlier_handling_flow(session)),
        ("Z-score 标准化", lambda: zscore_flow(session)),
    ])


# ---------------------------------------------------------------------------
# 统计分析
# ---------------------------------------------------------------------------

def descriptive_flow(session: Session) -> None:
    df = session.require_dataset()
    column = ask_column(df, "请选择字段（数值或分类）: ")
    stats = analysis.get_descriptive_stats(df, column)
    print_title(f"描述性统计: {column}")
    if "quartiles" in stats:
        print(f"均值(mean):     {stats['mean']:.6f}")
        print(f"中位数(median): {stats['median']:.6f}")
        print(f"标准差(std):    {stats['std']:.6f}")
        print(f"极差(range):    {stats['range']:.6f}")
        print(f"25% 分位数:     {stats['quartiles']['25%']:.6f}")
        print(f"75% 分位数:     {stats['quartiles']['75%']:.6f}")
    else:
        rows = [
            {"取值": k, "频数": stats["counts"][k], "频率": f"{stats['frequencies'][k]:.2%}"}
            for k in stats["counts"]
        ]
        print(pd.DataFrame(rows, columns=["取值", "频数", "频率"]).to_string(index=False))
        print(f"众数(mode): {stats['mode']}")
        print(f"唯一值数量: {stats['unique_count']}")
    session.history.record("描述性统计", f"字段 {column}")


def frequency_flow(session: Session) -> None:
    df = session.require_dataset()
    column = ask_column(df, "请选择数值字段: ", numeric=True)
    method = ask_option("请选择分箱方式", [("等宽分箱", "width"), ("等频分箱", "frequency")])
    bins = ask_int("请输入分箱数量 (2-100，直接回车默认 10): ", 2, 100, default=10)
    table = analysis.frequency_distribution(df, column, method, bins)
    print_title(f"频数分布: {column}")
    print(table.to_string(index=False))
    session.history.record("频数分布", f"字段 {column} {method} {bins}箱")


def correlation_flow(session: Session) -> None:
    df = session.require_dataset()
    columns = ask_columns(df, "请选择至少两个数值字段（逗号分隔）: ", numeric=True, min_count=2)
    method = ask_option("请选择相关系数方法", [("Pearson", "pearson"), ("Spearman", "spearman")])
    matrix = analysis.correlation_matrix(df, columns, method)
    print_title(f"相关系数矩阵（{method}）")
    print(matrix.round(4).to_string())
    session.history.record("相关系数分析", f"{method}: {', '.join(columns)}")


def menu_stats(session: Session) -> None:
    run_submenu("统计分析", [
        ("描述性统计", lambda: descriptive_flow(session)),
        ("数据分布分析（频数分布）", lambda: frequency_flow(session)),
        ("字段相关系数分析", lambda: correlation_flow(session)),
    ])


# ---------------------------------------------------------------------------
# 数据拆分与导出
# ---------------------------------------------------------------------------

def split_export_flow(session: Session) -> None:
    df = session.require_dataset()
    field = ask_column(df, "请选择用于拆分的分类字段: ")
    output_dir = ask_non_empty("请输入输出目录: ").strip('"')
    apply_rule = ask_yes_no("是否应用已配置的格式化规则导出？")
    if apply_rule:
        print(f"当前格式化规则: {session.rule}")
    check_name = ask_yes_no("是否检查并规范化字段值作为工作表名？", default=True)
    outputs = exporter.export_split(
        df, field, output_dir, session.rule if apply_rule else None, check_name
    )
    print_title("导出完成")
    for item in outputs:
        suffix = "（工作表名已规范化）" if item["renamed"] else ""
        print(f"  {item['filePath']}  工作表: {item['worksheetName']}{suffix}")
    session.history.record("数据拆分导出", f"字段 {field}，生成 {len(outputs)} 个文件")


def export_current_flow(session: Session) -> None:
    df = session.require_dataset()
    path = ask_non_empty("请输入导出的 Excel 文件路径 (.xlsx): ").strip('"')
    apply_rule = ask_yes_no("是否应用已配置的格式化规则导出？")
    saved = exporter.export_dataset(
        df, path, sheet_name=session.active_name or "Sheet1",
        rule=session.rule if apply_rule else None,
    )
    print(f"已导出至: {saved}")
    session.history.record("导出数据集", saved)


def menu_export(session: Session) -> None:
    run_submenu("数据拆分与导出", [
        ("按分类字段拆分并导出多个 Excel 文件", lambda: split_export_flow(session)),
        ("导出当前数据集为 Excel 文件", lambda: export_current_flow(session)),
    ])


# ---------------------------------------------------------------------------
# 历史记录
# ---------------------------------------------------------------------------

def history_show(session: Session) -> None:
    print_title("操作历史记录")
    print(session.history.display())


def history_save(session: Session) -> None:
    path = ask_text("请输入保存路径（直接回车默认 history.json）: ", "history.json").strip('"')
    saved = session.history.save(path)
    print(f"历史记录已保存至: {saved}")


def history_load(session: Session) -> None:
    path = ask_non_empty("请输入历史文件路径: ").strip('"')
    count = session.history.load(path)
    print(f"已加载 {count} 条历史记录。")
    history_show(session)


def history_clear(session: Session) -> None:
    if ask_yes_no("确认清空当前历史记录？"):
        session.history.clear()
        print("历史记录已清空。")


def menu_history(session: Session) -> None:
    run_submenu("操作历史记录", [
        ("查看历史记录", lambda: history_show(session)),
        ("保存历史记录", lambda: history_save(session)),
        ("加载历史记录", lambda: history_load(session)),
        ("清空历史记录", lambda: history_clear(session)),
    ])


# ---------------------------------------------------------------------------
# 程序入口
# ---------------------------------------------------------------------------

HANDLERS: Dict[str, Callable[[Session], None]] = {
    "import": menu_import,
    "format": menu_format,
    "clean": menu_clean,
    "stats": menu_stats,
    "export": menu_export,
    "history": menu_history,
}


def main() -> None:
    session = Session()
    print("欢迎使用命令行数据预处理与分析工具")
    print("提示：输入 m 返回主菜单，q 退出程序，f1~f6 直接切换到对应功能。")
    target: Optional[str] = None
    try:
        while True:
            try:
                if target is None:
                    target = main_menu()
                if target == "quit":
                    break
                HANDLERS[target](session)
                target = None
            except Navigate as nav:
                target = None if nav.target == "main" else nav.target
                if target == "quit":
                    break
    except KeyboardInterrupt:
        print("\n检测到中断，程序即将退出。")
    print("感谢使用，再见！")
