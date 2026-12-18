"""命令行交互界面：菜单、输入校验与各功能的交互流程。"""
from __future__ import annotations

import os
import re
from typing import Callable, Optional

import pandas as pd

from src import analysis, data_io
from src import data_processor as dp
from src import exporter
from src.state import SessionState

MenuAction = Callable[[SessionState], None]


class NavigateTo(Exception):
    """用于在任意输入处直接切换到其他功能。"""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


PASS_THROUGH = (NavigateTo, EOFError, KeyboardInterrupt)


# ---------------------------------------------------------------------------
# 基础输入工具
# ---------------------------------------------------------------------------

def read_input(prompt: str) -> str:
    """读取用户输入，并处理全局快捷指令：/1-/5 切换功能，/6 历史，/m 主菜单，/q 退出。"""
    raw = input(prompt).strip()
    lowered = raw.lower()
    jumps = {"/m": "main", "/q": "quit", "/h": "history", "/6": "history"}
    for i in range(1, 6):
        jumps[f"/{i}"] = f"func{i}"
    if lowered in jumps:
        raise NavigateTo(jumps[lowered])
    return raw


def ask_int(prompt: str, minimum: Optional[int] = None, maximum: Optional[int] = None,
            default: Optional[int] = None) -> int:
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = read_input(f"{prompt}{hint}: ")
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入无效：请输入不小于 {minimum} 的整数。")
            continue
        if maximum is not None and value > maximum:
            print(f"输入无效：请输入不大于 {maximum} 的整数。")
            continue
        return value


def ask_text(prompt: str, default: str = "") -> str:
    hint = f"（默认 {default}）" if default else "（直接回车表示留空）" if default == "" else ""
    raw = read_input(f"{prompt}{hint}: ")
    return default if raw == "" else raw


def ask_yes_no(prompt: str) -> bool:
    while True:
        raw = read_input(f"{prompt}（y/n）: ").lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_option(prompt: str, options: list[tuple[str, str]]) -> str:
    keys = [k for k, _ in options]
    print(prompt)
    for key, label in options:
        print(f"  {key}. {label}")
    while True:
        raw = read_input("请输入编号: ")
        if raw in keys:
            return raw
        print(f"输入无效：请输入 {' / '.join(keys)} 中的编号。")


def ask_file(prompt: str, exts: Optional[tuple[str, ...]] = None) -> str:
    while True:
        raw = read_input(f"{prompt}: ").strip().strip('"').strip("'")
        if not os.path.isfile(raw):
            print("输入无效：文件不存在，请重新输入。")
            continue
        if exts and os.path.splitext(raw)[1].lower() not in exts:
            print(f"输入无效：仅支持 {', '.join(exts)} 格式的文件。")
            continue
        return raw


def ask_column(session: SessionState, prompt: str, numeric: bool = False,
               exclude: Optional[str] = None) -> str:
    df = session.df
    cols = [c for c in df.columns if c != exclude]
    if numeric:
        cols = [c for c in cols if data_io.infer_column_type(df[c]) == data_io.NUMERIC]
    if not cols:
        raise ValueError("没有符合条件的可选字段")

    print("可选字段：")
    for i, col in enumerate(cols, 1):
        print(f"  {i}. {col}")
    while True:
        raw = read_input(f"{prompt}（输入编号或字段名）: ")
        if raw in cols:
            return raw
        if raw.isdigit() and 1 <= int(raw) <= len(cols):
            return cols[int(raw) - 1]
        print("输入无效：请输入列表中的字段编号或字段名。")


def ensure_data(session: SessionState) -> bool:
    if session.df is None:
        print("尚未导入数据，请先在“数据导入”中加载Excel文件。")
        return False
    return True


def show_df(df: Optional[pd.DataFrame], limit: int = 20, index: bool = False) -> None:
    if df is None or df.empty:
        print("（无数据）")
        return
    print(df.head(limit).to_string(index=index))
    if len(df) > limit:
        print(f"... 共 {len(df)} 行，仅显示前 {limit} 行")


def default_output(*parts: str) -> str:
    return os.path.join(os.getcwd(), "output", *parts)


def maybe_add_rule(session: SessionState, rule: dict) -> None:
    if ask_yes_no("是否将该操作加入导出格式规则（导出时自动应用）"):
        session.format_rules.append(rule)
        print(f"已加入格式规则，当前共 {len(session.format_rules)} 条。")


def run_submenu(title: str, session: SessionState,
                items: list[tuple[str, str, MenuAction]]) -> None:
    while True:
        print(f"\n===== {title} =====")
        for key, label, _ in items:
            print(f"{key}. {label}")
        print("0. 返回主菜单")
        choice = read_input("请选择功能编号: ")
        if choice == "0":
            return
        matched = [fn for key, _, fn in items if key == choice]
        if not matched:
            print("输入无效：请输入菜单中列出的编号。")
            continue
        try:
            matched[0](session)
        except PASS_THROUGH:
            raise
        except Exception as exc:  # noqa: BLE001
            print(f"操作失败：{exc}")


# ---------------------------------------------------------------------------
# 数据导入
# ---------------------------------------------------------------------------

def parse_sheet_selection(text: str, names: list[str]) -> list[str]:
    parts = [p for p in re.split(r"[,，\s]+", text.strip()) if p]
    if not parts:
        raise ValueError("请输入至少一个工作表编号")
    selected: list[str] = []
    for part in parts:
        if not part.isdigit() or not 1 <= int(part) <= len(names):
            raise ValueError(f"无效的工作表编号：{part}")
        name = names[int(part) - 1]
        if name not in selected:
            selected.append(name)
    return selected


def menu_load_excel(session: SessionState) -> None:
    path = ask_file("请输入Excel文件路径", exts=data_io.SUPPORTED_EXTENSIONS)
    names = data_io.list_sheet_names(path)
    print(f"检测到 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")

    mode = ask_option("导入方式", [
        ("1", "导入单个工作表"),
        ("2", "批量导入多个工作表"),
        ("3", "导入全部工作表"),
    ])
    if mode == "1":
        idx = ask_int("请输入工作表编号", 1, len(names))
        selected = [names[idx - 1]]
    elif mode == "2":
        while True:
            raw = read_input("请输入要导入的工作表编号（多个用逗号分隔）: ")
            try:
                selected = parse_sheet_selection(raw, names)
                break
            except ValueError as exc:
                print(f"输入无效：{exc}")
    else:
        selected = list(names)

    sheets = data_io.read_worksheets(path, selected)
    session.load_sheets(path, sheets)
    session.record("导入Excel", f"{path}; 工作表: {', '.join(selected)}")
    print(f"已导入 {len(selected)} 个工作表，当前工作表：{session.current_sheet}")


def menu_switch_sheet(session: SessionState) -> None:
    if not session.sheets:
        print("尚未导入任何工作表。")
        return
    names = list(session.sheets.keys())
    print("已导入的工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    idx = ask_int("请输入要切换的工作表编号", 1, len(names))
    session.set_sheet(names[idx - 1])
    print(f"当前工作表已切换为：{session.current_sheet}")


def menu_metadata(session: SessionState) -> None:
    if not ensure_data(session):
        return
    meta = data_io.get_metadata(session.df)
    show_df(meta, limit=len(meta))
    session.record("查看元数据", session.current_sheet or "")


def menu_preview(session: SessionState) -> None:
    if not ensure_data(session):
        return
    n = ask_int("请输入预览行数", 1, 1000, default=10)
    show_df(data_io.preview_data(session.df, n), limit=n)


def import_menu(session: SessionState) -> None:
    run_submenu("数据导入", session, [
        ("1", "加载Excel文件（单个/批量工作表）", menu_load_excel),
        ("2", "切换当前工作表", menu_switch_sheet),
        ("3", "查看数据元数据", menu_metadata),
        ("4", "数据预览", menu_preview),
    ])


# ---------------------------------------------------------------------------
# 数据格式操作
# ---------------------------------------------------------------------------

def menu_row_to_column(session: SessionState) -> None:
    if not ensure_data(session):
        return
    key = ask_column(session, "请选择聚合键字段")
    value = ask_column(session, "请选择值字段", exclude=key)
    delimiter = ask_text("请输入值之间的分隔符", default=", ")
    connector = ask_text("请输入键与合并值之间的连接符", default="")
    prefix = ask_text("请输入每个值的前缀", default="")
    suffix = ask_text("请输入每个值的后缀", default="")
    result = dp.row_to_column(session.df, key, value, delimiter, connector, prefix, suffix)
    session.set_result(result, "行转列结果")
    session.record("行转列", f"键={key}, 值={value}, 分隔符={delimiter!r}")
    show_df(result)


def menu_column_to_row(session: SessionState) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session, "请选择要转换的字段")
    mark_key = ask_option("文本标记方式", [
        ("1", "不加标记"),
        ("2", "单引号 'value'"),
        ("3", "双引号 \"value\""),
    ])
    mark = {"1": "none", "2": "single", "3": "double"}[mark_key]
    split = ask_text("按分隔符拆分单元格（直接回车表示不拆分）", default="")
    prefix = ask_text("请输入每行前缀", default="")
    suffix = ask_text("请输入每行后缀", default="")
    connector = ask_text("请输入行间连接符（追加在每行末尾，最后一行除外）", default="")
    result = dp.column_to_row(session.df, column, mark, split or None, prefix, suffix, connector)
    session.set_result(result, "列转行结果")
    session.record("列转行", f"字段={column}, 标记={mark}")
    show_df(result)


def menu_mapping(session: SessionState) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session, "请选择要替换的字段")
    path = ask_file("请输入映射表路径（第一列原值，第二列新值）",
                    exts=(".xlsx", ".xls", ".csv"))
    mapping = dp.load_mapping_file(path)
    print(f"已加载映射关系 {len(mapping)} 条。")
    session.df = dp.replace_by_mapping(session.df, column, mapping)
    session.record("枚举值替换", f"字段={column}, 映射文件={path}")
    print("替换完成。")
    show_df(session.df[[column]])
    maybe_add_rule(session, {"op": "mapping", "column": column, "mapping": mapping})


def menu_numeric_format(session: SessionState) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session, "请选择数值字段", numeric=True)
    mode = ask_option("数值格式", [
        ("1", "保留小数位"),
        ("2", "百分比"),
        ("3", "科学计数法"),
    ])
    mode_name = {"1": "decimal", "2": "percent", "3": "scientific"}[mode]
    decimals = ask_int("请输入小数位数（0-15）", 0, 15, default=2)
    session.df = dp.format_numeric(session.df, column, mode_name, decimals)
    session.record("数值格式化", f"字段={column}, 方式={mode_name}, 小数位={decimals}")
    print("格式化完成。")
    show_df(session.df[[column]])
    maybe_add_rule(session, {"op": "numeric", "column": column,
                             "mode": mode_name, "decimals": decimals})


DATE_FORMATS = [
    ("1", "%Y-%m-%d"),
    ("2", "%Y/%m/%d"),
    ("3", "%Y年%m月%d日"),
    ("4", "%Y%m%d"),
]


def menu_date_format(session: SessionState) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session, "请选择日期字段")
    options = [(k, v) for k, v in DATE_FORMATS] + [("5", "自定义格式")]
    choice = ask_option("日期格式", [(k, v) for k, v in options])
    if choice == "5":
        fmt = ask_text("请输入自定义格式（如 %Y-%m-%d）", default="%Y-%m-%d")
    else:
        fmt = dict(DATE_FORMATS)[choice]
    session.df = dp.standardize_dates(session.df, column, fmt)
    session.record("日期标准化", f"字段={column}, 格式={fmt}")
    print("日期标准化完成。")
    show_df(session.df[[column]])
    maybe_add_rule(session, {"op": "date", "column": column, "fmt": fmt})


STRING_MODE_OPTIONS = [
    ("1", "转大写", "upper"),
    ("2", "转小写", "lower"),
    ("3", "首字母大写", "title"),
    ("4", "去除首尾空格", "strip"),
    ("5", "去除所有空格", "remove_spaces"),
    ("6", "过滤特殊字符（保留字母、数字、汉字）", "filter_special"),
]


def menu_string_process(session: SessionState) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session, "请选择字段")
    key = ask_option("字符串处理方式", [(k, label) for k, label, _ in STRING_MODE_OPTIONS])
    mode = next(m for k, _, m in STRING_MODE_OPTIONS if k == key)
    session.df = dp.process_strings(session.df, column, mode)
    session.record("字符串处理", f"字段={column}, 方式={mode}")
    print("字符串处理完成。")
    show_df(session.df[[column]])
    maybe_add_rule(session, {"op": "string", "column": column, "mode": mode})


def format_menu(session: SessionState) -> None:
    run_submenu("数据格式操作", session, [
        ("1", "行转列（按键聚合合并）", menu_row_to_column),
        ("2", "列转行（逐行输出，可加文本标记）", menu_column_to_row),
        ("3", "枚举值替换（映射表）", menu_mapping),
        ("4", "数值格式化", menu_numeric_format),
        ("5", "日期标准化", menu_date_format),
        ("6", "字符串处理", menu_string_process),
    ])


# ---------------------------------------------------------------------------
# 数据内容清洗
# ---------------------------------------------------------------------------

def menu_missing_stats(session: SessionState) -> None:
    if not ensure_data(session):
        return
    field_stats, record_stats = dp.missing_statistics(session.df)
    print("按字段统计：")
    show_df(field_stats, limit=len(field_stats))
    print("\n按记录统计：")
    show_df(record_stats, limit=len(record_stats))
    session.set_result(field_stats, "缺失值统计")
    session.record("缺失值统计", session.current_sheet or "")


def menu_delete_missing(session: SessionState) -> None:
    if not ensure_data(session):
        return
    scope = ask_option("删除范围", [
        ("1", "删除任一字段存在缺失值的记录"),
        ("2", "删除指定字段存在缺失值的记录"),
    ])
    before = len(session.df)
    if scope == "1":
        session.df = dp.delete_missing(session.df)
        detail = "全部字段"
    else:
        column = ask_column(session, "请选择字段")
        session.df = dp.delete_missing(session.df, column)
        detail = f"字段={column}"
    session.record("删除缺失值", f"{detail}, 删除 {before - len(session.df)} 行")
    print(f"删除完成，剩余 {len(session.df)} 行（原 {before} 行）。")


def menu_fill_missing(session: SessionState) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session, "请选择要填充的字段")
    method = ask_option("填充方式", [
        ("1", "均值（mean，数值字段）"),
        ("2", "中位数（median，数值字段）"),
        ("3", "众数（mode）"),
        ("4", "前向填充（ffill）"),
        ("5", "后向填充（bfill）"),
        ("6", "填充为0"),
    ])
    method_name = {"1": "mean", "2": "median", "3": "mode",
                   "4": "ffill", "5": "bfill", "6": "zero"}[method]
    session.df = dp.handle_missing_values_fill(session.df, column, method_name)
    session.record("填充缺失值", f"字段={column}, 方式={method_name}")
    print("填充完成。")
    show_df(session.df[[column]])


def menu_detect_outliers(session: SessionState) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session, "请选择数值字段", numeric=True)
    lower, upper = analysis.iqr_bounds(session.df[column])
    outliers = analysis.detect_outliers_iqr(session.df, column)
    print(f"IQR 正常范围：[{lower:.4f}, {upper:.4f}]")
    print(f"异常值数量：{len(outliers)}")
    show_df(outliers)
    session.set_result(outliers, f"{column}_异常值明细")
    session.record("异常值检测", f"字段={column}, 异常值数={len(outliers)}")


def menu_handle_outliers(session: SessionState) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session, "请选择数值字段", numeric=True)
    action = ask_option("异常值处理方式", [
        ("1", "标记（新增异常标记列）"),
        ("2", "以非异常中位数替换"),
        ("3", "截断至IQR边界"),
        ("4", "删除异常值所在行"),
    ])
    action_name = {"1": "mark", "2": "replace_median", "3": "clip", "4": "remove"}[action]
    before = len(session.df)
    session.df = dp.handle_outliers(session.df, column, action_name)
    session.record("异常值处理", f"字段={column}, 方式={action_name}")
    print(f"处理完成（处理前 {before} 行，处理后 {len(session.df)} 行）。")
    show_df(session.df.head(10))


def menu_zscore(session: SessionState) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session, "请选择数值字段", numeric=True)
    session.df = dp.zscore_normalize(session.df, column)
    session.record("Z-score标准化", f"字段={column}")
    print(f"已新增列：{column}_zscore")
    show_df(session.df[[column, f"{column}_zscore"]])


def clean_menu(session: SessionState) -> None:
    run_submenu("数据内容清洗", session, [
        ("1", "缺失值统计（按字段/记录）", menu_missing_stats),
        ("2", "删除缺失值", menu_delete_missing),
        ("3", "填充缺失值", menu_fill_missing),
        ("4", "异常值检测（IQR）", menu_detect_outliers),
        ("5", "异常值处理（标记/替换/截断/删除）", menu_handle_outliers),
        ("6", "Z-score标准化", menu_zscore),
    ])


# ---------------------------------------------------------------------------
# 统计分析
# ---------------------------------------------------------------------------

def print_stats(stats: dict) -> None:
    if "mean" in stats:
        print(f"均值      : {stats['mean']:.4f}")
        print(f"中位数    : {stats['median']:.4f}")
        print(f"标准差    : {stats['std']:.4f}")
        print(f"极差      : {stats['range']:.4f}")
        q = stats["quartiles"]
        print(f"四分位数  : 25% = {q['25%']:.4f}, 75% = {q['75%']:.4f}")
    else:
        print(f"唯一值数量: {stats['unique_count']}")
        print(f"众数      : {stats['mode']}")
        rows = [
            {"取值": str(k), "频数": stats["counts"][k],
             "频率": f"{stats['frequencies'][k]:.2%}"}
            for k in stats["counts"]
        ]
        show_df(pd.DataFrame(rows), limit=50)


def menu_descriptive(session: SessionState) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session, "请选择字段")
    stats = analysis.get_descriptive_stats(session.df, column)
    print(f"\n字段“{column}”描述性统计：")
    print_stats(stats)
    session.record("描述性统计", f"字段={column}")


def menu_frequency(session: SessionState) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session, "请选择数值字段", numeric=True)
    bins = ask_int("请输入分组数", 2, 1000, default=10)
    method_key = ask_option("分箱方式", [("1", "等宽分箱"), ("2", "等频分箱")])
    method = "width" if method_key == "1" else "frequency"
    table = analysis.frequency_distribution(session.df, column, bins, method)
    print(f"\n字段“{column}”频数分布：")
    show_df(table, limit=len(table))
    session.set_result(table, f"{column}_频数分布")
    session.record("频数分布", f"字段={column}, 分组数={bins}, 方式={method}")


def menu_correlation(session: SessionState) -> None:
    if not ensure_data(session):
        return
    method_key = ask_option("相关系数方法", [("1", "Pearson"), ("2", "Spearman")])
    method = "pearson" if method_key == "1" else "spearman"
    matrix = analysis.correlation_matrix(session.df, None, method)
    print(f"\n{method.capitalize()} 相关系数矩阵：")
    show_df(matrix.round(4), limit=len(matrix), index=True)
    session.set_result(matrix, f"相关性_{method}")
    session.record("相关性分析", f"方法={method}")


def stats_menu(session: SessionState) -> None:
    run_submenu("统计分析", session, [
        ("1", "描述性统计", menu_descriptive),
        ("2", "数值字段频数分布", menu_frequency),
        ("3", "相关性分析", menu_correlation),
    ])


# ---------------------------------------------------------------------------
# 数据拆分与导出
# ---------------------------------------------------------------------------

def menu_export_split(session: SessionState) -> None:
    if not ensure_data(session):
        return
    column = ask_column(session, "请选择拆分字段")
    mode_key = ask_option("导出方式", [
        ("1", "单个工作簿（每个字段值为一个工作表）"),
        ("2", "每个字段值输出一个独立Excel文件"),
    ])
    mode = "workbook" if mode_key == "1" else "separate"
    output_dir = ask_text("请输入输出目录", default=default_output("export"))
    use_rules = False
    if session.format_rules:
        use_rules = ask_yes_no(f"是否应用已配置的格式规则（当前 {len(session.format_rules)} 条）")
    rules = session.format_rules if use_rules else None
    paths = exporter.export_split(session.df, column, output_dir, mode, rules)
    print("导出完成，生成文件：")
    for path in paths:
        print(f"  {path}")
        session.record("拆分导出", f"字段={column}", path)


def menu_view_rules(session: SessionState) -> None:
    if not session.format_rules:
        print("当前没有格式规则。")
        return
    for i, rule in enumerate(session.format_rules, 1):
        print(f"  {i}. {rule}")


def menu_clear_rules(session: SessionState) -> None:
    session.format_rules.clear()
    print("格式规则已清空。")


def export_menu(session: SessionState) -> None:
    run_submenu("数据拆分与导出", session, [
        ("1", "按字段拆分并导出", menu_export_split),
        ("2", "查看格式规则", menu_view_rules),
        ("3", "清空格式规则", menu_clear_rules),
    ])


# ---------------------------------------------------------------------------
# 历史记录与结果管理
# ---------------------------------------------------------------------------

def menu_show_history(session: SessionState) -> None:
    if not session.history:
        print("暂无操作历史记录。")
        return
    show_df(pd.DataFrame(session.history), limit=len(session.history))


def menu_save_history(session: SessionState) -> None:
    path = ask_text("请输入保存路径（JSON）", default=default_output("history.json"))
    session.save_history(path)
    print(f"历史记录已保存至：{path}")


def menu_load_history(session: SessionState) -> None:
    path = ask_file("请输入历史记录JSON文件路径", exts=(".json",))
    count = session.load_history(path)
    print(f"已加载 {count} 条历史记录。")


def menu_save_result(session: SessionState) -> None:
    if session.last_result is None:
        print("当前没有可保存的结果。")
        return
    directory = ask_text("请输入结果保存目录", default=default_output("results"))
    path = session.save_result(directory)
    print(f"结果已保存至：{path}")


def menu_load_result(session: SessionState) -> None:
    path = ask_file("请输入结果Excel文件路径", exts=(".xlsx",))
    df = session.load_result(path)
    print("结果已加载：")
    show_df(df)
    if ask_yes_no("是否将该结果设为当前工作数据"):
        session.df = df.copy()
        print("已设为当前工作数据。")


def history_menu(session: SessionState) -> None:
    run_submenu("历史记录与结果管理", session, [
        ("1", "查看操作历史", menu_show_history),
        ("2", "保存操作历史（JSON）", menu_save_history),
        ("3", "加载操作历史（JSON）", menu_load_history),
        ("4", "保存当前结果（Excel）", menu_save_result),
        ("5", "加载结果文件（Excel）", menu_load_result),
    ])


# ---------------------------------------------------------------------------
# 主菜单与主循环
# ---------------------------------------------------------------------------

FUNC_HANDLERS: dict[str, MenuAction] = {
    "func1": import_menu,
    "func2": format_menu,
    "func3": clean_menu,
    "func4": stats_menu,
    "func5": export_menu,
}

MAIN_MENU_ITEMS = [
    ("1", "数据导入", "func1"),
    ("2", "数据格式操作", "func2"),
    ("3", "数据内容清洗", "func3"),
    ("4", "统计分析", "func4"),
    ("5", "数据拆分与导出", "func5"),
    ("6", "历史记录与结果管理", "history"),
]


def print_status(session: SessionState) -> None:
    source = session.source_path or "未加载"
    sheet = session.current_sheet or "无"
    rows = len(session.df) if session.df is not None else 0
    print(f"当前文件：{source}  |  当前工作表：{sheet}  |  当前行数：{rows}")


def main_menu(session: SessionState) -> str:
    print("\n================ 主菜单 ================")
    print_status(session)
    for key, label, _ in MAIN_MENU_ITEMS:
        print(f"{key}. {label}")
    print("0. 退出程序")
    print("（任意输入处可用 /1-/6 直接切换功能，/m 返回主菜单，/q 退出）")
    choice = read_input("请选择功能编号: ")
    if choice == "0":
        return "quit"
    for key, _, target in MAIN_MENU_ITEMS:
        if choice == key:
            return target
    print("输入无效：请输入菜单中列出的编号。")
    return "main"


def run() -> None:
    session = SessionState()
    print("欢迎使用命令行数据预处理与分析工具")
    target = "main"
    while True:
        try:
            if target == "main":
                target = main_menu(session)
            elif target == "quit":
                break
            elif target == "history":
                history_menu(session)
                target = "main"
            elif target in FUNC_HANDLERS:
                FUNC_HANDLERS[target](session)
                target = "main"
            else:
                target = "main"
        except NavigateTo as nav:
            target = nav.target
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            return
    print("感谢使用，再见！")
