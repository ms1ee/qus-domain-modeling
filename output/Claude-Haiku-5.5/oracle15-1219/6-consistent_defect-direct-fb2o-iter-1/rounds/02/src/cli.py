"""命令行交互界面：菜单导航、输入校验与各功能操作流程。"""
from __future__ import annotations

import codecs
import json
import math
import os
import re
import unicodedata
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from . import analysis, data_io, data_processor as dp, exporter
from .history import HistoryManager

DEFAULT_PREVIEW_ROWS = 10
DEFAULT_OUTPUT_DIR = "output"

GROUP_DELIMITER_OPTIONS = [(",", "逗号 ,"), (";", "分号 ;"), ("|", "竖线 |"), (" ", "空格"), ("\t", "制表符")]
ROW_DELIMITER_OPTIONS = [(",", "逗号 ,"), (";", "分号 ;"), ("|", "竖线 |"), (" ", "空格"), ("\n", "换行")]
ENCODING_OPTIONS = ["utf-8-sig", "utf-8", "gbk", "gb18030"]
MARK_OPTIONS = [("none", "不加标记"), ("single", "单引号 '"), ("double", '双引号 "')]
STRING_MODE_OPTIONS = [
    ("upper", "转大写"),
    ("lower", "转小写"),
    ("title", "首字母大写"),
    ("trim", "去除首尾空格"),
    ("remove_spaces", "去除所有空格"),
    ("filter_special", "过滤特殊字符"),
]
DATE_OPTIONS = [("date", "date  (YYYY-MM-DD)"), ("datetime", "datetime  (YYYY-MM-DDTHH:MM:SS)")]
NUMERIC_MODE_OPTIONS = [("fixed", "小数位格式化"), ("percent", "百分比"), ("scientific", "科学计数法")]
DIST_METHOD_OPTIONS = [("width", "等宽分箱"), ("frequency", "等频分箱")]
CORR_METHOD_OPTIONS = [("pearson", "Pearson"), ("spearman", "Spearman")]
FILL_OPTIONS = [("mean", "均值"), ("median", "中位数"), ("mode", "众数"), ("custom", "自定义数值")]
OUTLIER_OPTIONS = [("mark", "标记异常值（新增标记列）"), ("clip", "替换为 IQR 边界值"), ("median", "替换为中位数")]
FIELD_TYPE_LABELS = {"numerical": "数值", "text": "文本", "date": "日期"}
KIND_LABELS = {"numerical": "数值型", "categorical": "分类型", "text": "文本型（非分类）", "date": "日期型"}


# ---------------------------------------------------------------------------
# 导航信号与输入校验
# ---------------------------------------------------------------------------

class NavigationSignal(Exception):
    """菜单导航信号基类（不被普通错误处理捕获）。"""


class BackToMainMenu(NavigationSignal):
    """返回主菜单。"""


class SwitchMenu(NavigationSignal):
    """直接跳转到主菜单中的某个功能（输入 :编号）。"""

    def __init__(self, index: int) -> None:
        super().__init__(index)
        self.index = index


class QuitApplication(NavigationSignal):
    """退出程序。"""


def print_error(message: str) -> None:
    print(f"【错误】{message}")


def print_info(message: str) -> None:
    print(f"【提示】{message}")


def _read_line(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError:
        raise QuitApplication() from None


def _check_navigation(raw: str) -> None:
    key = raw.strip()
    lowered = key.lower()
    if lowered == "q":
        raise QuitApplication()
    if lowered == "m":
        raise BackToMainMenu()
    if key.startswith(":"):
        body = key[1:].strip()
        if body.isdigit():
            raise SwitchMenu(int(body))
        raise ValueError("直接跳转格式为 :编号（例如 :3）。")


def ask(prompt: str) -> str:
    """读取一行输入（去除首尾空白），并处理导航命令（m 主菜单 / q 退出 / :编号 跳转）。"""
    raw = _read_line(prompt)
    _check_navigation(raw)
    return raw.strip()


def ask_text(prompt: str) -> str:
    """读取一行文本，保留首尾空格（用于连接符、前后缀等）。"""
    raw = _read_line(prompt)
    _check_navigation(raw)
    return raw


def ask_int(prompt: str, default: Optional[int] = None, minimum: Optional[int] = None,
            maximum: Optional[int] = None) -> int:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print_error("请输入有效的整数。")
            continue
        if minimum is not None and value < minimum:
            print_error(f"输入值不能小于 {minimum}。")
            continue
        if maximum is not None and value > maximum:
            print_error(f"输入值不能大于 {maximum}。")
            continue
        return value


def ask_float(prompt: str, default: Optional[float] = None, positive: bool = False) -> float:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print_error("请输入有效的数值。")
            continue
        if not math.isfinite(value):
            print_error("请输入有限的数值。")
            continue
        if positive and value <= 0:
            print_error("该值必须大于 0。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print_error("请输入 y 或 n。")


def ask_option(title: str, options: Sequence[Tuple[str, str]]) -> str:
    """展示选项列表并返回所选选项的值（options 为 (值, 标签) 元组列表）。"""
    print(title)
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}. {label}")
    while True:
        raw = ask("请输入选项编号: ")
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        print_error("请输入有效的选项编号。")


def _parse_selection(raw: str, candidates: Sequence[str]) -> Optional[List[str]]:
    selected: List[str] = []
    for token in re.split(r"[,，]", raw):
        token = token.strip()
        if not token:
            continue
        if token.isdigit() and 1 <= int(token) <= len(candidates):
            name = candidates[int(token) - 1]
        elif token in candidates:
            name = token
        else:
            return None
        if name not in selected:
            selected.append(name)
    return selected


def ask_selection(candidates: Sequence[str], prompt: str, allow_empty: bool = False,
                  max_count: Optional[int] = None, title: str = "可选项") -> List[str]:
    """从候选项中选择（支持编号或名称，多个用逗号分隔）。"""
    if not candidates:
        raise ValueError("没有可选的项目。")
    print(title)
    for i, name in enumerate(candidates, 1):
        print(f"  {i}. {name}")
    while True:
        raw = ask(prompt)
        if raw == "" and allow_empty:
            return []
        selected = _parse_selection(raw, candidates)
        if not selected:
            print_error("输入无效，请输入有效的编号或名称（多个用逗号分隔）。")
            continue
        if max_count is not None and len(selected) > max_count:
            print_error(f"最多只能选择 {max_count} 项。")
            continue
        return selected


def ask_column(df: pd.DataFrame, prompt: str, candidates: Optional[Sequence[str]] = None) -> str:
    cands = list(candidates) if candidates is not None else [str(c) for c in df.columns]
    return ask_selection(cands, prompt, max_count=1, title="可选字段：")[0]


def ask_yes(prompt: str) -> bool:
    return ask_yes_no(prompt, default=False)


def numeric_columns(df: pd.DataFrame) -> List[str]:
    return [str(c) for c in df.columns if analysis.classify_field_type(df[c]) == "numerical"]


# ---------------------------------------------------------------------------
# 输出辅助
# ---------------------------------------------------------------------------

def _display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in str(text))


def _fmt_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        if math.isnan(value):
            return "NaN"
        return f"{value:.4f}"
    return str(value)


def print_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> None:
    str_rows = [[_fmt_cell(c) for c in r] for r in rows]
    widths = [_display_width(h) for h in headers]
    for r in str_rows:
        for i, cell in enumerate(r):
            widths[i] = max(widths[i], _display_width(cell))

    def _line(cells: Sequence[str]) -> str:
        return " | ".join(
            str(c) + " " * (widths[i] - _display_width(c)) for i, c in enumerate(cells)
        )

    print(_line(list(headers)))
    print("-+-".join("-" * w for w in widths))
    for r in str_rows:
        print(_line(r))


def show_frame(df: pd.DataFrame, n: int) -> None:
    print(df.head(n).to_string(index=False))
    print_info(f"数据共 {len(df)} 行 × {df.shape[1]} 列（显示前 {min(n, len(df))} 行）")


def _error_text(exc: Exception) -> str:
    if isinstance(exc, KeyError) and exc.args:
        return str(exc.args[0])
    return str(exc) or exc.__class__.__name__


def describe_rule(rule: Dict[str, Any]) -> str:
    kind = rule.get("type")
    column = rule.get("column")
    if kind == "enum":
        pairs = "，".join(f"{k}={v}" for k, v in rule["mapping"].items())
        return f"枚举替换 [{column}]: {pairs}"
    if kind == "numeric":
        label = _label(NUMERIC_MODE_OPTIONS, rule.get("mode", "fixed"))
        return f"数值格式化 [{column}]: {label}，小数位 {rule.get('decimals', 2)}"
    if kind == "date":
        return f"日期标准化 [{column}]: {rule.get('fmt', 'date')}"
    if kind == "string":
        return f"字符串处理 [{column}]: {_label(STRING_MODE_OPTIONS, rule.get('mode', 'trim'))}"
    return f"未知规则 {rule}"


def _label(options: Sequence[Tuple[str, str]], value: str) -> str:
    for v, label in options:
        if v == value:
            return label
    return value


# ---------------------------------------------------------------------------
# 应用状态
# ---------------------------------------------------------------------------

class AppState:
    """保存整个会话的状态：已导入的工作表、当前工作数据、格式规则与历史记录。"""

    def __init__(self) -> None:
        self.file_path: Optional[str] = None
        self.sheets: Dict[str, pd.DataFrame] = {}
        self.sheet_names: List[str] = []
        self.current_sheet: Optional[str] = None
        self.df: Optional[pd.DataFrame] = None
        self.preview_rows: int = DEFAULT_PREVIEW_ROWS
        self.format_rules: List[Dict[str, Any]] = []
        self.history = HistoryManager()
        self.output_dir: str = os.path.abspath(DEFAULT_OUTPUT_DIR)

    def require_data(self) -> pd.DataFrame:
        if self.df is None:
            raise ValueError("尚未导入数据，请先执行【数据导入】功能。")
        return self.df

    def set_working_data(self, df: pd.DataFrame) -> None:
        self.df = df
        if self.current_sheet is not None:
            self.sheets[self.current_sheet] = df


def commit_result(state: AppState, operation: str, summary: str, result: pd.DataFrame) -> None:
    """展示操作结果，记录历史，并询问是否替换当前工作数据。"""
    show_frame(result, state.preview_rows)
    state.history.add(operation, summary, result)
    if ask_yes_no("是否将该结果设为当前工作数据？", default=True):
        state.set_working_data(result)
        print_info("已更新当前工作数据。")
    print_info(f"{operation}完成：{summary}")


def record_only(state: AppState, operation: str, summary: str, result: Optional[pd.DataFrame] = None) -> None:
    state.history.add(operation, summary, result)
    print_info(f"{operation}完成，已记录到操作历史（编号 {len(state.history.records())}）。")


def offer_rule(state: AppState, rule: Dict[str, Any]) -> None:
    if ask_yes_no("是否将该操作加入导出格式规则（导出时自动应用）？", default=False):
        state.format_rules.append(rule)
        print_info("已加入格式规则。")


# ---------------------------------------------------------------------------
# 菜单框架
# ---------------------------------------------------------------------------

def run_submenu(title: str, items: List[Tuple[str, Callable[[], None]]]) -> None:
    while True:
        print(f"\n===== {title} =====")
        for i, (label, _) in enumerate(items, 1):
            print(f"  {i}. {label}")
        print("  0. 返回上级菜单")
        raw = ask("请选择功能编号: ")
        if raw == "0":
            return
        if not raw.isdigit() or not 1 <= int(raw) <= len(items):
            print_error("请输入有效的菜单编号。")
            continue
        try:
            items[int(raw) - 1][1]()
        except NavigationSignal:
            raise
        except Exception as exc:  # 业务错误统一以中文提示反馈
            print_error(_error_text(exc))


MAIN_MENU = [
    "数据导入",
    "数据格式操作",
    "数据内容清洗",
    "统计分析",
    "数据拆分与导出",
    "操作历史",
]


def show_main_menu() -> None:
    print("\n==============================")
    print("   数据预处理与分析工具 - 主菜单")
    print("==============================")
    for i, label in enumerate(MAIN_MENU, 1):
        print(f"  {i}. {label}")
    print("  0. 退出程序")
    print("（任意输入界面可输入 m 返回主菜单，:编号 直接跳转功能，q 退出）")


def main_loop(state: AppState) -> None:
    handlers: List[Callable[[AppState], None]] = [
        menu_import,
        menu_format,
        menu_clean,
        menu_stats,
        menu_export,
        menu_history,
    ]
    selected: Optional[int] = None
    while True:
        if selected is None:
            show_main_menu()
            try:
                raw = ask("请输入功能编号: ")
            except BackToMainMenu:
                continue
            except SwitchMenu as exc:
                selected = exc.index
            except ValueError as exc:
                print_error(_error_text(exc))
                continue
            else:
                if raw == "0":
                    return
                if not raw.isdigit():
                    print_error("请输入有效的功能编号。")
                    continue
                selected = int(raw)

        if not 1 <= selected <= len(handlers):
            print_error("请输入有效的功能编号。")
            selected = None
            continue

        handler = handlers[selected - 1]
        selected = None
        try:
            handler(state)
        except BackToMainMenu:
            pass
        except SwitchMenu as exc:
            selected = exc.index
        except NavigationSignal:
            raise
        except Exception as exc:
            print_error(_error_text(exc))


# ---------------------------------------------------------------------------
# 数据导入
# ---------------------------------------------------------------------------

def menu_import(state: AppState) -> None:
    run_submenu("数据导入", [
        ("导入 Excel 文件（识别工作表并导入）", lambda: action_import_file(state)),
        ("切换当前工作表", lambda: action_select_sheet(state)),
        ("查看数据元数据", lambda: action_metadata(state)),
        ("数据预览", lambda: action_preview(state)),
        ("设置预览行数（当前 %d 行）" % state.preview_rows, lambda: action_set_preview(state)),
    ])


def action_import_file(state: AppState) -> None:
    raw = ask("请输入 Excel 文件路径（.xlsx/.xls）: ")
    path = data_io.validate_excel_path(raw)
    names = data_io.list_sheet_names(path)
    print_info(f"共识别到 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    mode = ask_option("请选择导入方式：", [
        ("single", "导入单个工作表"),
        ("all", "批量导入全部工作表"),
        ("multi", "选择多个工作表导入"),
    ])
    if mode == "all":
        selected = list(names)
    elif mode == "single":
        selected = ask_selection(names, "请输入要导入的工作表编号或名称: ", max_count=1, title="工作表：")
    else:
        selected = ask_selection(names, "请输入要导入的工作表编号（多个用逗号分隔）: ", title="工作表：")

    sheets = data_io.read_sheets(path, selected)
    state.file_path = path
    state.sheets = dict(sheets)
    state.sheet_names = list(selected)
    state.current_sheet = selected[0]
    state.set_working_data(sheets[selected[0]])
    df = state.require_data()
    print_info(f"导入成功：已导入 {len(selected)} 个工作表。")
    print_info(f"当前工作表：{state.current_sheet}，{len(df)} 行 × {df.shape[1]} 列")
    if len(selected) > 1:
        print_info("可通过【切换当前工作表】在多个工作表之间切换。")


def action_select_sheet(state: AppState) -> None:
    if not state.sheets:
        raise ValueError("尚未导入任何工作表。")
    names = state.sheet_names
    chosen = ask_selection(names, "请输入要切换的工作表编号或名称: ", max_count=1, title="已导入的工作表：")[0]
    state.current_sheet = chosen
    state.df = state.sheets[chosen]
    print_info(f"已切换到工作表：{chosen}")


def action_metadata(state: AppState) -> None:
    df = state.require_data()
    print_info(f"当前工作表：{state.current_sheet}，共 {len(df)} 行，{df.shape[1]} 个字段")
    meta = data_io.get_metadata(df)
    rows = [
        [m["field"],
         FIELD_TYPE_LABELS.get(m["type"], m["type"]),
         KIND_LABELS.get(m["kind"], m["kind"]),
         f"{m['missing_ratio'] * 100:.2f}%"]
        for m in meta
    ]
    print_table(["字段名", "数据类型", "统计类别", "缺失比例"], rows)


def action_preview(state: AppState) -> None:
    df = state.require_data()
    preview = data_io.preview_data(df, state.preview_rows)
    print(preview.to_string())
    print_info(f"预览前 {len(preview)} 行（共 {len(df)} 行）")


def action_set_preview(state: AppState) -> None:
    state.preview_rows = ask_int(
        f"请输入预览行数（默认 {DEFAULT_PREVIEW_ROWS}）: ",
        default=DEFAULT_PREVIEW_ROWS, minimum=1, maximum=10000,
    )
    print_info(f"预览行数已设置为 {state.preview_rows}。")


# ---------------------------------------------------------------------------
# 数据格式操作
# ---------------------------------------------------------------------------

def menu_format(state: AppState) -> None:
    run_submenu("数据格式操作", [
        ("行列转换", lambda: menu_transform(state)),
        ("数据格式化", lambda: menu_formatting(state)),
    ])


def menu_transform(state: AppState) -> None:
    run_submenu("行列转换", [
        ("行转列（按关键字段聚合值）", lambda: action_row_to_column(state)),
        ("列转行（逐行合并，逗号分隔）", lambda: action_column_to_row(state)),
    ])


def action_row_to_column(state: AppState) -> None:
    df = state.require_data()
    key = ask_column(df, "请选择聚合关键字段（编号或名称）: ")
    value = ask_column(df, "请选择需要合并的值字段（编号或名称）: ")
    if key == value:
        raise ValueError("关键字段与值字段不能相同。")
    delimiter = ask_option("请选择值之间的分隔符：", ROW_DELIMITER_OPTIONS)
    connector = ask_text("请输入中间连接符（可留空）: ")
    prefix = ask_text("请输入前缀文本（可留空）: ")
    suffix = ask_text("请输入后缀文本（可留空）: ")
    result = dp.transform_row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    summary = f"按“{key}”聚合“{value}”，分隔符 {repr(delimiter)}，共 {len(result)} 组"
    commit_result(state, "行转列", summary, result)


def action_column_to_row(state: AppState) -> None:
    df = state.require_data()
    columns = ask_selection([str(c) for c in df.columns],
                            "请选择需要逐行合并的字段（编号或名称，多个用逗号分隔）: ",
                            title="可选字段：")
    connector = ask_text("请输入中间连接符（可留空）: ")
    prefix = ask_text("请输入前缀文本（可留空）: ")
    suffix = ask_text("请输入后缀文本（可留空）: ")
    mark = ask_option("请选择文本标记方式：", MARK_OPTIONS)
    result = dp.transform_column_to_row(df, columns, connector, prefix, suffix, mark)
    summary = f"字段 {columns} 逐行合并（逗号分隔，标记：{mark}）"
    commit_result(state, "列转行", summary, result)


def menu_formatting(state: AppState) -> None:
    run_submenu("数据格式化", [
        ("枚举值替换（输入 原值=新值 映射）", lambda: action_enum_replace(state)),
        ("数值格式化（小数位/百分比/科学计数法）", lambda: action_numeric_format(state)),
        ("日期标准化（ISO 8601）", lambda: action_date_standardize(state)),
        ("字符串处理（大小写/空格/特殊字符）", lambda: action_string_process(state)),
    ])


def action_enum_replace(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择需要替换的字段（编号或名称）: ")
    text = ask_text("请输入映射关系（格式 原值=新值，多个用逗号分隔）: ")
    mapping = dp.parse_mapping(text)
    rule = {"type": "enum", "column": column, "mapping": mapping}
    result = dp.apply_format_rules(df, [rule])
    commit_result(state, "枚举值替换", f"字段“{column}”，{len(mapping)} 条映射", result)
    offer_rule(state, rule)


def action_numeric_format(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择数值字段（编号或名称）: ", candidates=numeric_columns(df))
    mode = ask_option("请选择格式化方式：", NUMERIC_MODE_OPTIONS)
    decimals = ask_int("请输入小数位数（0-15，默认 2）: ", default=2, minimum=0, maximum=15)
    rule = {"type": "numeric", "column": column, "decimals": decimals, "mode": mode}
    result = dp.apply_format_rules(df, [rule])
    commit_result(state, "数值格式化", f"字段“{column}”，{_label(NUMERIC_MODE_OPTIONS, mode)}，{decimals} 位小数", result)
    offer_rule(state, rule)


def action_date_standardize(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择日期字段（编号或名称）: ")
    fmt = ask_option("请选择 ISO 8601 输出格式：", DATE_OPTIONS)
    before_missing = int(df[column].isna().sum())
    rule = {"type": "date", "column": column, "fmt": fmt}
    result = dp.apply_format_rules(df, [rule])
    invalid = int(result[column].isna().sum()) - before_missing
    if invalid > 0:
        print_info(f"有 {invalid} 个值无法解析为日期，已置为空。")
    commit_result(state, "日期标准化", f"字段“{column}”，输出格式 {fmt}", result)
    offer_rule(state, rule)


def action_string_process(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择文本字段（编号或名称）: ")
    mode = ask_option("请选择字符串处理方式：", STRING_MODE_OPTIONS)
    rule = {"type": "string", "column": column, "mode": mode}
    result = dp.apply_format_rules(df, [rule])
    commit_result(state, "字符串处理", f"字段“{column}”，{_label(STRING_MODE_OPTIONS, mode)}", result)
    offer_rule(state, rule)


# ---------------------------------------------------------------------------
# 数据内容清洗
# ---------------------------------------------------------------------------

def menu_clean(state: AppState) -> None:
    run_submenu("数据内容清洗", [
        ("缺失值统计（按记录）", lambda: action_missing_stats(state)),
        ("删除缺失值记录", lambda: action_drop_missing(state)),
        ("缺失值填充（数值字段）", lambda: action_fill_missing(state)),
        ("异常值检测（IQR）", lambda: action_iqr_detect(state)),
        ("异常值处理（标记/替换）", lambda: action_outlier_handle(state)),
        ("Z-score 标准化与阈值标记", lambda: action_zscore(state)),
    ])


def action_missing_stats(state: AppState) -> None:
    df = state.require_data()
    stats = dp.missing_stats_by_record(df)
    print(f"总记录数：{stats['total_records']}")
    print(f"含缺失值的记录数：{stats['records_with_missing']}")
    print(f"完整记录数：{stats['complete_records']}")
    print(f"记录缺失比例：{stats['missing_ratio'] * 100:.2f}%")
    rows = [[k, v] for k, v in stats["missing_count_distribution"].items()]
    print_table(["缺失字段数", "记录数"], rows)
    frame = pd.DataFrame(rows, columns=["缺失字段数", "记录数"])
    record_only(state, "缺失值统计", f"记录缺失比例 {stats['missing_ratio'] * 100:.2f}%", frame)


def action_drop_missing(state: AppState) -> None:
    df = state.require_data()
    columns = ask_selection(
        [str(c) for c in df.columns],
        "请选择参与判断的字段（多个用逗号分隔，直接回车表示全部字段）: ",
        allow_empty=True, title="可选字段：",
    )
    before = len(df)
    result = dp.drop_missing_values(df, columns or None)
    removed = before - len(result)
    summary = f"删除含缺失值的记录 {removed} 条（判断字段：{'全部' if not columns else columns}）"
    commit_result(state, "删除缺失值", summary, result)


def action_fill_missing(state: AppState) -> None:
    df = state.require_data()
    numeric = numeric_columns(df)
    if not numeric:
        raise ValueError("当前数据中没有可用于填充的数值字段。")
    column = ask_column(df, "请选择需要填充的数值字段（编号或名称）: ", candidates=numeric)
    method = ask_option("请选择填充方式：", FILL_OPTIONS)
    if method == "custom":
        value_text = ask("请输入自定义填充值（数值）: ")
        method_arg = f"custom:{value_text}"
    else:
        method_arg = method
    result = dp.handle_missing_values_fill(df, column, method_arg)
    summary = f"字段“{column}”使用{_label(FILL_OPTIONS, method)}填充，填充前缺失 {int(df[column].isna().sum())} 个"
    commit_result(state, "缺失值填充", summary, result)


def action_iqr_detect(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择数值字段（编号或名称）: ", candidates=numeric_columns(df))
    series = analysis.numeric_series(df, column)
    low, high = analysis.get_iqr_bounds(series)
    outliers = analysis.detect_outliers_iqr(df, column)
    print_info(f"IQR 边界：[{low:.4f}, {high:.4f}]，异常值 {len(outliers)} 条（占 {len(outliers) / max(len(df), 1) * 100:.2f}%）")
    if not outliers.empty:
        print(outliers.head(state.preview_rows).to_string())
    record_only(state, "异常值检测", f"字段“{column}”IQR 异常值 {len(outliers)} 条",
                outliers.reset_index(drop=True) if not outliers.empty else None)


def action_outlier_handle(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择数值字段（编号或名称）: ", candidates=numeric_columns(df))
    method = ask_option("请选择异常值处理方式：", OUTLIER_OPTIONS)
    if method == "mark":
        result = dp.mark_outliers_iqr(df, column)
    else:
        result = dp.replace_outliers_iqr(df, column, method)
    count = len(analysis.detect_outliers_iqr(df, column))
    commit_result(state, "异常值处理", f"字段“{column}”，{_label(OUTLIER_OPTIONS, method)}，异常值 {count} 条", result)


def action_zscore(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择数值字段（编号或名称）: ", candidates=numeric_columns(df))
    threshold = ask_float("请输入 Z-score 阈值（大于 0，默认 3）: ", default=3.0, positive=True)
    result = dp.zscore_transform(df, column, threshold)
    flagged = int(result[f"{column}_Z异常"].sum())
    commit_result(state, "Z-score 标准化", f"字段“{column}”，阈值 {threshold}，超阈值 {flagged} 条", result)


# ---------------------------------------------------------------------------
# 统计分析
# ---------------------------------------------------------------------------

def menu_stats(state: AppState) -> None:
    run_submenu("统计分析", [
        ("描述统计", lambda: action_descriptive(state)),
        ("数值字段频数分布", lambda: action_frequency(state)),
        ("字段相关系数矩阵", lambda: action_correlation(state)),
    ])


def stats_to_frame(stats: Dict[str, Any]) -> pd.DataFrame:
    if "counts" in stats:
        keys = list(stats["counts"].keys())
        return pd.DataFrame({
            "取值": [str(k) for k in keys],
            "频数": [stats["counts"][k] for k in keys],
            "频率": [stats["frequencies"][k] for k in keys],
        })
    rows = []
    for key, value in stats.items():
        if isinstance(value, dict):
            for sub_key, sub_value in value.items():
                rows.append({"指标": f"{key}({sub_key})", "值": sub_value})
        else:
            rows.append({"指标": key, "值": value})
    return pd.DataFrame(rows)


def print_descriptive(stats: Dict[str, Any]) -> None:
    if "mean" in stats:
        quartiles = stats["quartiles"]
        print_table(["指标", "值"], [
            ["均值", stats["mean"]],
            ["中位数", stats["median"]],
            ["标准差", stats["std"]],
            ["极差", stats["range"]],
            ["25% 分位数", quartiles["25%"]],
            ["75% 分位数", quartiles["75%"]],
        ])
    elif "counts" in stats:
        rows = []
        for key, count in stats["counts"].items():
            rows.append([str(key), count, f"{stats['frequencies'][key] * 100:.2f}%"])
        print_table(["取值", "频数", "频率"], rows)
        print_info(f"众数：{stats['mode']}，唯一值个数：{stats['unique_count']}")
    else:
        print_table(["指标", "值"], [
            ["类别", KIND_LABELS.get(stats.get("kind", ""), stats.get("kind", ""))],
            ["唯一值个数", stats["unique_count"]],
            ["众数", stats["mode"]],
            ["缺失记录数", stats["missing_count"]],
        ])
        print_info("文本/日期字段不作为分类字段进行频率统计。")


def action_descriptive(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择需要统计的字段（编号或名称）: ")
    stats = analysis.get_descriptive_stats(df, column)
    print_descriptive(stats)
    record_only(state, "描述统计", f"字段“{column}”描述统计", stats_to_frame(stats))


def action_frequency(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择数值字段（编号或名称）: ", candidates=numeric_columns(df))
    method = ask_option("请选择分箱方式：", DIST_METHOD_OPTIONS)
    bins = ask_int("请输入分箱数（1-100，默认 10）: ", default=10, minimum=1, maximum=100)
    dist = analysis.frequency_distribution(df, column, bins, method)
    print_table(list(dist.columns), dist.values.tolist())
    record_only(state, "频数分布", f"字段“{column}”，{_label(DIST_METHOD_OPTIONS, method)}，{bins} 箱", dist)


def action_correlation(state: AppState) -> None:
    df = state.require_data()
    candidates = numeric_columns(df)
    if len(candidates) < 2:
        raise ValueError("数值字段不足 2 个，无法计算相关系数。")
    columns = ask_selection(candidates, "请选择参与计算的数值字段（多个用逗号分隔）: ", title="数值字段：")
    if len(columns) < 2:
        raise ValueError("至少需要选择 2 个数值字段。")
    method = ask_option("请选择相关系数方法：", CORR_METHOD_OPTIONS)
    corr = analysis.correlation_matrix(df, columns, method)
    result = corr.reset_index()
    result = result.rename(columns={result.columns[0]: "字段"})
    print_table(list(result.columns), result.values.tolist())
    record_only(state, "相关系数", f"{_label(CORR_METHOD_OPTIONS, method)} 相关，字段 {columns}", result)


# ---------------------------------------------------------------------------
# 数据拆分与导出
# ---------------------------------------------------------------------------

def menu_export(state: AppState) -> None:
    run_submenu("数据拆分与导出", [
        ("按字段拆分并导出为独立 Excel 文件", lambda: action_split_excel(state)),
        ("导出当前数据为单个 Excel 文件", lambda: action_export_excel(state)),
        ("批量导出为 CSV 文件", lambda: action_export_csv(state)),
        ("查看 / 管理导出格式规则", lambda: action_view_rules(state)),
    ])


def ask_output_dir(state: AppState) -> str:
    raw = ask(f"请输入输出目录（直接回车使用 {state.output_dir}）: ")
    path = os.path.abspath(raw) if raw else state.output_dir
    try:
        os.makedirs(path, exist_ok=True)
    except OSError as exc:
        raise ValueError(f"无法创建输出目录：{exc}") from exc
    state.output_dir = path
    return path


def ask_rules_applied(state: AppState) -> Optional[List[Dict[str, Any]]]:
    if not state.format_rules:
        return None
    if ask_yes_no(f"是否应用已配置的 {len(state.format_rules)} 条格式规则？", default=False):
        return list(state.format_rules)
    return None


def action_split_excel(state: AppState) -> None:
    df = state.require_data()
    column = ask_column(df, "请选择拆分字段（编号或名称）: ")
    groups = exporter.split_by_field(df, column)
    if not groups:
        raise ValueError("该字段没有有效取值，无法拆分。")
    print_info(f"按“{column}”拆分为 {len(groups)} 组：")
    rows = []
    for key, group in groups.items():
        sheet = exporter.sanitize_sheet_name(key)
        note = "" if sheet == key else f"（工作表名已合法化为：{sheet}）"
        rows.append([key, len(group), note])
    print_table(["取值", "记录数", "备注"], rows)
    rules = ask_rules_applied(state)
    outdir = ask_output_dir(state)
    paths = exporter.export_excel_split(groups, outdir, rules)
    for p in paths:
        print(f"  已生成：{p}")
    record_only(state, "拆分导出Excel", f"字段“{column}”拆分为 {len(groups)} 个文件，输出目录 {outdir}")


def action_export_excel(state: AppState) -> None:
    df = state.require_data()
    rules = ask_rules_applied(state)
    outdir = ask_output_dir(state)
    default_name = (state.current_sheet or "data") + ".xlsx"
    name = ask(f"请输入文件名（默认 {default_name}）: ") or default_name
    if not name.lower().endswith(".xlsx"):
        name += ".xlsx"
    path = os.path.join(outdir, exporter.sanitize_filename(name[:-5]) + ".xlsx")
    saved = exporter.export_excel_single(df, path, state.current_sheet or "Sheet1", rules)
    print_info(f"已导出：{saved}")
    record_only(state, "导出Excel", f"导出到 {saved}")


def action_export_csv(state: AppState) -> None:
    df = state.require_data()
    mode = ask_option("请选择导出方式：", [
        ("whole", "整体导出为一个 CSV 文件"),
        ("split", "按分类字段拆分后分别导出"),
    ])
    if mode == "whole":
        groups = {state.current_sheet or "data": df}
    else:
        column = ask_column(df, "请选择拆分字段（编号或名称）: ")
        groups = exporter.split_by_field(df, column)
        if not groups:
            raise ValueError("该字段没有有效取值，无法拆分。")
    delimiter = ask_option("请选择分隔符：", GROUP_DELIMITER_OPTIONS)
    encoding = ask_encoding()
    rules = ask_rules_applied(state)
    outdir = ask_output_dir(state)
    paths = exporter.export_csv_batch(groups, outdir, delimiter, encoding, rules)
    for p in paths:
        print(f"  已生成：{p}")
    record_only(state, "批量导出CSV", f"导出 {len(paths)} 个文件，编码 {encoding}，输出目录 {outdir}")


def ask_encoding() -> str:
    choice = ask_option("请选择文件编码：", [(e, e) for e in ENCODING_OPTIONS] + [("custom", "自定义编码")])
    if choice != "custom":
        return choice
    while True:
        name = ask("请输入编码名称（例如 utf-16）: ")
        try:
            codecs.lookup(name)
            return name
        except LookupError:
            print_error(f"不支持的编码：{name}")


def action_view_rules(state: AppState) -> None:
    if not state.format_rules:
        print_info("当前没有已配置的格式规则。")
        return
    for i, rule in enumerate(state.format_rules, 1):
        print(f"  {i}. {describe_rule(rule)}")
    if ask_yes_no("是否清空所有格式规则？", default=False):
        state.format_rules.clear()
        print_info("格式规则已清空。")


# ---------------------------------------------------------------------------
# 操作历史
# ---------------------------------------------------------------------------

def menu_history(state: AppState) -> None:
    run_submenu("操作历史", [
        ("查看历史记录列表", lambda: action_list_history(state)),
        ("查看某条记录的结果详情", lambda: action_history_detail(state)),
        ("保存历史记录（JSON，结果保存为 CSV）", lambda: action_save_history(state)),
        ("加载历史记录", lambda: action_load_history(state)),
    ])


def action_list_history(state: AppState) -> None:
    print(state.history.format_list())


def action_history_detail(state: AppState) -> None:
    records = state.history.records()
    if not records:
        raise ValueError("暂无历史记录。")
    record_id = ask_int("请输入历史记录编号: ", minimum=1)
    record = state.history.get(record_id)
    print(f"[{record['id']}] {record['time']}  {record['operation']}")
    print(f"摘要：{record['summary']}")
    result = record["result"]
    if isinstance(result, pd.DataFrame):
        show_frame(result, state.preview_rows)
    else:
        print_info("该记录没有结果数据。")


def action_save_history(state: AppState) -> None:
    raw = ask("请输入保存路径（默认 history.json）: ")
    path = state.history.save(raw or "history.json")
    print_info(f"历史记录已保存到：{path}")


def action_load_history(state: AppState) -> None:
    raw = ask("请输入历史记录文件路径（.json）: ")
    if not raw:
        raise ValueError("文件路径不能为空。")
    count = state.history.load(raw)
    print_info(f"已加载 {count} 条历史记录。")
