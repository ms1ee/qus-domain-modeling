"""命令行交互入口：菜单系统、输入校验与各功能流程。"""

from __future__ import annotations

import os

import pandas as pd

import analysis as an
import data_import as di
import data_processor as dp
import exporter as ex
import formatting as fm
import transform as tf
from history import OperationHistory, ResultStore

PREVIEW_MAX_ROWS = 50
PRINT_MAX_ROWS = 30
DEFAULT_OUTPUT_DIR = "output"

NAV_CODES = {"1": "import", "2": "format", "3": "clean",
             "4": "analysis", "5": "export", "6": "history"}
MAIN_ITEMS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史"),
]
NAV_HINT = "提示：输入 m 返回主菜单，输入 q 退出程序，输入 @编号 直接切换功能（如 @3 进入数据清洗）。"


class Navigate(Exception):
    """用于在任意输入位置切换菜单。"""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


class Session:
    def __init__(self):
        self.workbook = None
        self.worksheets: dict = {}
        self.active_sheet: str | None = None
        self.working_df: pd.DataFrame | None = None
        self.formatting_rule = fm.FormattingRule()
        self.history = OperationHistory(max_entries=100)
        self.store = ResultStore()

    def require_df(self) -> pd.DataFrame:
        if self.working_df is None:
            raise ValueError("请先在【数据导入】中导入数据。")
        return self.working_df

    def record(self, operation: str, params: dict, result=None) -> None:
        self.history.add(operation, params, result)


# ---------------------------------------------------------------- 输入与输出工具

def ask(prompt: str) -> str:
    raw = input(prompt).strip()
    low = raw.lower()
    if low in ("m", "主菜单"):
        raise Navigate("main")
    if low in ("q", "quit", "exit"):
        raise Navigate("exit")
    if raw.startswith("@") and raw[1:] in NAV_CODES:
        raise Navigate(NAV_CODES[raw[1:]])
    return raw


def ask_int(prompt: str, min_value=None, max_value=None, default=None) -> int:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：取值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：取值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {suffix}：").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_option(prompt: str, options: dict, default: str | None = None) -> str:
    """options: {编号: 标签}，返回所选编号。"""
    print("")
    for key, label in options.items():
        print(f"  {key}. {label}")
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        if raw in options:
            return raw
        print("输入无效：请从给定选项中选择。")


def ask_text(prompt: str, default: str = "", allow_empty: bool = True) -> str:
    while True:
        raw = ask(prompt)
        if raw == "":
            if default:
                return default
            if allow_empty:
                return ""
            print("输入不能为空。")
            continue
        return raw


def _candidate_columns(df: pd.DataFrame, numeric_only: bool) -> list:
    cols = list(df.columns)
    if numeric_only:
        cols = [c for c in cols if an.is_numeric_series(df[c])]
    return cols


def _show_columns(cols: list) -> None:
    print("可选字段：")
    for i, c in enumerate(cols, 1):
        print(f"  {i}. {c}")


def _match_column(raw: str, cols: list):
    if raw.isdigit() and 1 <= int(raw) <= len(cols):
        return cols[int(raw) - 1]
    for c in cols:
        if str(c) == raw:
            return c
    return None


def ask_column(df: pd.DataFrame, prompt: str, numeric_only: bool = False):
    cols = _candidate_columns(df, numeric_only)
    if not cols:
        raise ValueError("没有符合条件的字段。")
    _show_columns(cols)
    while True:
        raw = ask(prompt)
        match = _match_column(raw, cols)
        if match is not None:
            return match
        print("输入无效：请输入字段编号或字段名称。")


def ask_columns(df: pd.DataFrame, prompt: str, numeric_only: bool = False,
                allow_all: bool = False) -> list:
    cols = _candidate_columns(df, numeric_only)
    if not cols:
        raise ValueError("没有符合条件的字段。")
    _show_columns(cols)
    if allow_all:
        print("提示：输入 all 表示选择全部字段。")
    while True:
        raw = ask(prompt)
        if allow_all and raw.lower() == "all":
            return list(cols)
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        if not parts:
            print("输入不能为空。")
            continue
        chosen, bad = [], None
        for part in parts:
            match = _match_column(part, cols)
            if match is None:
                bad = part
                break
            if match not in chosen:
                chosen.append(match)
        if bad is not None:
            print(f"输入无效：找不到字段 {bad}。")
            continue
        return chosen


def _fmt_value(value) -> str:
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def print_obj(obj, indent: int = 0, max_items: int = 50) -> None:
    pad = "  " * indent
    if isinstance(obj, pd.DataFrame):
        if obj.empty:
            print(pad + "（空）")
            return
        print(obj.head(PRINT_MAX_ROWS).to_string())
        if len(obj) > PRINT_MAX_ROWS:
            print(f"... 共 {len(obj)} 行，仅显示前 {PRINT_MAX_ROWS} 行")
    elif isinstance(obj, dict):
        items = list(obj.items())
        for key, value in items[:max_items]:
            if isinstance(value, (dict, pd.DataFrame, list)):
                print(f"{pad}{key}:")
                print_obj(value, indent + 1, max_items)
            else:
                print(f"{pad}{key}: {_fmt_value(value)}")
        if len(items) > max_items:
            print(f"{pad}... 共 {len(items)} 项")
    elif isinstance(obj, (list, tuple)):
        for item in obj[:max_items]:
            if isinstance(item, (dict, pd.DataFrame, list)):
                print_obj(item, indent, max_items)
            else:
                print(pad + _fmt_value(item))
        if len(obj) > max_items:
            print(f"{pad}... 共 {len(obj)} 项")
    else:
        print(pad + _fmt_value(obj))


def print_menu(title: str, items: list, zero_label: str) -> None:
    print("\n" + "=" * 10 + f" {title} " + "=" * 10)
    for key, label in items:
        print(f"  {key}. {label}")
    print(f"  0. {zero_label}")
    print(NAV_HINT)


def run_menu(session: Session, title: str, items: list, zero_label: str = "返回主菜单") -> str:
    """items: [(编号, 名称, 处理函数)]，处理函数接收 session。"""
    handlers = {key: (label, func) for key, label, func in items}
    while True:
        print_menu(title, [(k, lbl) for k, lbl, _ in items], zero_label)
        choice = ask("请输入功能编号：")
        if choice == "0":
            return "main"
        if choice not in handlers:
            print("输入无效：请输入菜单中的编号。")
            continue
        try:
            handlers[choice][1](session)
        except Navigate:
            raise
        except (KeyboardInterrupt, EOFError):
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")


def _unescape(text: str) -> str:
    return text.replace("\\n", "\n").replace("\\t", "\t")


def _commit_result(s: Session, result: pd.DataFrame, operation: str, params: dict) -> None:
    print("\n结果预览：")
    print_obj(result)
    if ask_yes_no("是否将该结果替换当前工作数据？", default=True):
        s.working_df = result.reset_index(drop=True)
        print(f"已更新当前工作数据（{len(result)} 行，{result.shape[1]} 列）。")
    s.record(operation, params, result)


def _column_groups(df: pd.DataFrame):
    numeric, dates, strings = [], [], []
    for col in df.columns:
        dtype = di.detect_data_type(df[col])
        if dtype == di.NUMERICAL:
            numeric.append(col)
        elif dtype == di.DATE:
            dates.append(col)
        else:
            strings.append(col)
    return numeric, dates, strings


# ---------------------------------------------------------------- 数据导入

def do_open_file(s: Session) -> None:
    path = ask_text("请输入 Excel 文件路径（.xlsx / .xls）：", allow_empty=False)
    wb = di.open_workbook(path)
    print(f"文件：{wb.file_path}")
    print(f"格式：{wb.file_format}    工作表数量：{wb.sheet_count}")
    for i, name in enumerate(wb.sheet_names, 1):
        print(f"  {i}. {name}")
    print("请输入要导入的工作表编号（多个用逗号分隔，如 1,3；输入 all 批量导入全部）。")
    selected = _ask_sheet_selection(wb.sheet_names)
    loaded = di.load_worksheets(wb, selected)
    s.workbook = wb
    s.worksheets = loaded
    s.active_sheet = selected[0]
    s.working_df = loaded[selected[0]].copy()
    print(f"已导入 {len(loaded)} 个工作表，当前工作表：{s.active_sheet}")
    s.record("数据导入", {"filePath": wb.file_path, "sheets": selected})


def _ask_sheet_selection(names: list) -> list:
    while True:
        raw = ask("工作表选择：")
        if raw.lower() == "all":
            return list(names)
        chosen = []
        ok = True
        for part in [p.strip() for p in raw.split(",") if p.strip()]:
            if part.isdigit() and 1 <= int(part) <= len(names):
                name = names[int(part) - 1]
            elif part in names:
                name = part
            else:
                print(f"输入无效：工作表 {part} 不存在。")
                ok = False
                break
            if name not in chosen:
                chosen.append(name)
        if ok and chosen:
            return chosen
        if ok:
            print("输入不能为空。")


def do_switch_sheet(s: Session) -> None:
    if not s.worksheets:
        raise ValueError("尚未导入任何工作表。")
    names = list(s.worksheets)
    options = {str(i): n for i, n in enumerate(names, 1)}
    choice = ask_option("请选择工作表编号：", options)
    target = options[choice]
    if target == s.active_sheet:
        print("该工作表已是当前工作表。")
        return
    if s.working_df is not None and not ask_yes_no("切换工作表将丢弃当前工作数据的修改，是否继续？"):
        print("已取消切换。")
        return
    s.active_sheet = target
    s.working_df = s.worksheets[target].copy()
    print(f"当前工作表已切换为：{target}")


def do_preview(s: Session) -> None:
    df = s.require_df()
    n = ask_int(f"请输入预览行数（1-{PREVIEW_MAX_ROWS}，默认 5）：", 1, PREVIEW_MAX_ROWS, default=5)
    print(f"当前工作表：{s.active_sheet}（共 {len(df)} 行，{df.shape[1]} 列）")
    print(di.preview_rows(df, n).to_string())


def do_metadata(s: Session) -> None:
    df = s.require_df()
    report = di.build_metadata_report(s.active_sheet, df)
    print(f"工作表：{report.sheet_name}")
    print(f"行数：{report.row_count}    列数：{report.column_count}")
    print(f"整体缺失比例：{report.total_missing_ratio:.2%}")
    table = pd.DataFrame(report.fields)
    table = pd.DataFrame({
        "字段名": table["name"],
        "数据类型": table["dataTypeLabel"],
        "缺失比例": table["missingRatio"].map(lambda x: f"{x:.2%}"),
    })
    print(table.to_string(index=False))
    s.record("元数据解析", {"sheet": s.active_sheet},
             {"sheet": report.sheet_name, "fields": report.fields,
              "totalMissingRatio": report.total_missing_ratio})


def screen_import(s: Session) -> str:
    items = [
        ("1", "打开 Excel 文件并导入工作表", do_open_file),
        ("2", "切换当前工作表", do_switch_sheet),
        ("3", "数据预览", do_preview),
        ("4", "元数据解析", do_metadata),
    ]
    return run_menu(s, "数据导入", items)


# ---------------------------------------------------------------- 数据格式操作

def ask_transform_options(with_marking: bool) -> dict:
    delimiter = _unescape(ask_text("请输入分隔符（回车默认为逗号，支持 \\n、\\t）：", default=","))
    connector = ask_text("请输入连接符（可留空）：")
    prefix = ask_text("请输入前缀文本（可留空）：")
    suffix = ask_text("请输入后缀文本（可留空）：")
    marking = "none"
    if with_marking:
        choice = ask_option("请选择文本标记方式：", {"1": "无标记", "2": "单引号 '", "3": 'd双引号 "'.replace("d", "")},
                            default="1")
        marking = {"1": "none", "2": "single", "3": "double"}[choice]
    return {"delimiter": delimiter, "connector": connector, "prefix": prefix,
            "suffix": suffix, "marking": marking}


def do_row_to_column(s: Session) -> None:
    df = s.require_df()
    key = ask_column(df, "请选择聚合关键字段（编号或名称）：")
    value = ask_column(df, "请选择需要合并的值字段（编号或名称）：")
    opts = ask_transform_options(with_marking=False)
    t = tf.Transformation(mode="row_to_column", delimiter=opts["delimiter"],
                          connector=opts["connector"], prefix=opts["prefix"],
                          suffix=opts["suffix"], text_marking_mode="none")
    result = tf.apply_transformation(df, t, key_column=key, value_column=value)
    _commit_result(s, result, "行转列", {"key": str(key), "value": str(value), **opts})


def do_column_to_row(s: Session) -> None:
    df = s.require_df()
    cols = ask_columns(df, "请输入需要拼接的字段（逗号分隔）：", allow_all=True)
    opts = ask_transform_options(with_marking=True)
    t = tf.Transformation(mode="column_to_row", delimiter=opts["delimiter"],
                          connector=opts["connector"], prefix=opts["prefix"],
                          suffix=opts["suffix"], text_marking_mode=opts["marking"])
    result = tf.apply_transformation(df, t, value_columns=cols)
    params = {"columns": [str(c) for c in cols], **{k: v for k, v in opts.items() if k != "marking"},
              "textMarkingMode": opts["marking"]}
    _commit_result(s, result, "列转行（逐行模式）", params)


def do_enum_mapping(s: Session) -> None:
    df = s.require_df()
    col = ask_column(df, "请选择需要替换枚举值的字段：")
    path = ask_text("请输入映射表路径（.xlsx/.csv，首行为表头，第一列原值、第二列替换值）：", allow_empty=False)
    mapping = fm.load_mapping_table(path)
    print(f"已读取映射关系 {len(mapping)} 条。")
    result = fm.apply_mapping(df, col, mapping)
    s.formatting_rule.mapping_table = mapping
    _commit_result(s, result, "枚举值替换", {"column": str(col), "mappingFile": path})


def do_number_format(s: Session) -> None:
    df = s.require_df()
    cols = ask_columns(df, "请选择数值字段（逗号分隔）：", numeric_only=True, allow_all=True)
    rule = s.formatting_rule
    places = ask_int("请输入小数位数（0-10，默认 2）：", 0, 10, default=2)
    choice = ask_option("请选择数值格式：", {"1": "普通小数", "2": "百分比", "3": "科学计数法"}, default="1")
    number_format = {"1": "decimal", "2": "percent", "3": "scientific"}[choice]
    rule.decimal_places = places
    rule.number_format = number_format
    result = fm.format_numeric_columns(df, cols, places, number_format)
    _commit_result(s, result, "数值格式化",
                   {"columns": [str(c) for c in cols], "decimalPlaces": places, "numberFormat": number_format})


def do_date_standard(s: Session) -> None:
    df = s.require_df()
    cols = ask_columns(df, "请选择日期字段（逗号分隔）：")
    choice = ask_option("请选择日期格式：", {
        "1": "%Y-%m-%d", "2": "%Y/%m/%d", "3": "%Y年%m月%d日", "4": "%Y%m%d", "5": "自定义格式",
    }, default="1")
    if choice == "5":
        date_format = ask_text("请输入自定义日期格式（如 %d-%m-%Y）：", allow_empty=False)
    else:
        date_format = {"1": "%Y-%m-%d", "2": "%Y/%m/%d", "3": "%Y年%m月%d日", "4": "%Y%m%d"}[choice]
    s.formatting_rule.date_format = date_format
    result = fm.standardize_date_columns(df, cols, date_format)
    _commit_result(s, result, "日期标准化", {"columns": [str(c) for c in cols], "dateFormat": date_format})


def do_string_processing(s: Session) -> None:
    df = s.require_df()
    cols = ask_columns(df, "请选择字符串字段（逗号分隔）：", allow_all=True)
    choice = ask_option("请选择字符串处理方式：", {
        "1": "转为大写", "2": "转为小写", "3": "首字母大写",
        "4": "去除所有空格", "5": "过滤特殊字符",
    })
    mode = {"1": "upper", "2": "lower", "3": "title", "4": "strip_spaces", "5": "filter_special"}[choice]
    s.formatting_rule.string_processing_mode = mode
    result = fm.process_string_columns(df, cols, mode)
    _commit_result(s, result, "字符串处理", {"columns": [str(c) for c in cols], "mode": mode})


def do_rule_config(s: Session) -> None:
    rule = s.formatting_rule
    print("当前格式规则：")
    print(f"  小数位数：{rule.decimal_places}")
    print(f"  数值格式：{rule.number_format}")
    print(f"  日期格式：{rule.date_format}")
    print(f"  字符串处理：{rule.string_processing_mode}")
    print(f"  映射表：{'已加载 ' + str(len(rule.mapping_table)) + ' 条' if rule.mapping_table else '未设置'}")
    rule.decimal_places = ask_int(f"小数位数（0-10，回车保持 {rule.decimal_places}）：", 0, 10,
                                  default=rule.decimal_places)
    choice = ask_option("数值格式（回车保持当前）：", {"1": "decimal", "2": "percent", "3": "scientific"},
                        default="")
    if choice in ("1", "2", "3"):
        rule.number_format = {"1": "decimal", "2": "percent", "3": "scientific"}[choice]
    rule.date_format = ask_text(f"日期格式（回车保持 {rule.date_format}）：", default=rule.date_format)
    mode_choice = ask_option("字符串处理方式（回车保持当前）：", {
        "1": "none", "2": "upper", "3": "lower", "4": "title", "5": "strip_spaces", "6": "filter_special",
    }, default="")
    if mode_choice:
        rule.string_processing_mode = {"1": "none", "2": "upper", "3": "lower", "4": "title",
                                       "5": "strip_spaces", "6": "filter_special"}[mode_choice]
    path = ask_text("映射表路径（回车保持，输入 none 清除）：")
    if path.lower() == "none":
        rule.mapping_table = None
    elif path:
        rule.mapping_table = fm.load_mapping_table(path)
    rule.validate()
    print("格式规则已更新。")


def screen_format(s: Session) -> str:
    items = [
        ("1", "行转列（聚合合并）", do_row_to_column),
        ("2", "列转行（逐行拼接，支持文本标记）", do_column_to_row),
        ("3", "枚举值替换（映射表）", do_enum_mapping),
        ("4", "数值格式化", do_number_format),
        ("5", "日期标准化", do_date_standard),
        ("6", "字符串处理", do_string_processing),
        ("7", "查看/修改默认格式规则", do_rule_config),
    ]
    return run_menu(s, "数据格式操作", items)


# ---------------------------------------------------------------- 数据内容清洗

def do_missing_stats(s: Session) -> None:
    df = s.require_df()
    stats = dp.missing_statistics(df)
    print(f"整体缺失比例：{stats['total_missing_ratio']:.2%}；"
          f"存在缺失值的记录数：{stats['rows_with_missing']} / {len(df)}")
    print("\n按字段统计：")
    print_obj(stats["by_field"])
    by_record = stats["by_record"]
    with_missing = by_record[by_record["缺失数"] > 0]
    print(f"\n按记录统计（仅显示存在缺失的记录，共 {len(with_missing)} 条）：")
    print_obj(with_missing)
    s.record("缺失值统计", {"sheet": s.active_sheet}, stats["by_field"])


def do_delete_missing(s: Session) -> None:
    df = s.require_df()
    cols = None
    if ask_yes_no("是否仅针对指定字段判断缺失？", default=False):
        cols = ask_columns(df, "请选择字段（逗号分隔）：", allow_all=True)
    how = ask_option("删除规则：", {"1": "任一被检查字段缺失即删除整行", "2": "被检查字段全部缺失才删除整行"},
                     default="1")
    how_value = "any" if how == "1" else "all"
    result = dp.delete_missing_values(df, cols, how_value)
    print(f"删除前 {len(df)} 行，删除后 {len(result)} 行。")
    _commit_result(s, result, "删除缺失值",
                   {"columns": [str(c) for c in cols] if cols else "全部", "how": how_value})


def do_fill_missing(s: Session) -> None:
    df = s.require_df()
    col = ask_column(df, "请选择需要填充的字段：")
    choice = ask_option("请选择填充方式：", {
        "1": "均值（mean，仅数值字段）",
        "2": "中位数（median，仅数值字段）",
        "3": "众数（mode）",
        "4": "填充 0（仅数值字段）",
        "5": "前向填充（ffill）",
        "6": "后向填充（bfill）",
        "7": "指定常量（constant）",
    })
    names = {"1": "mean", "2": "median", "3": "mode", "4": "zero", "5": "ffill", "6": "bfill"}
    if choice == "7":
        value = ask_text("请输入常量值：", allow_empty=False)
        method = f"constant:{value}"
    else:
        method = names[choice]
    result = dp.handle_missing_values_fill(df, col, method)
    _commit_result(s, result, "填充缺失值", {"column": str(col), "method": method})


def do_iqr_detect(s: Session) -> None:
    df = s.require_df()
    col = ask_column(df, "请选择数值字段：", numeric_only=True)
    _, _, lower, upper = an.compute_iqr_bounds(df[col])
    outliers = an.detect_outliers_iqr(df, col)
    print(f"IQR 下界：{lower:.4f}    上界：{upper:.4f}")
    print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / len(df):.2%}）" if len(df) else "数据为空。")
    print_obj(outliers)
    s.record("IQR异常值检测", {"column": str(col), "lower": lower, "upper": upper}, outliers)


def do_outlier_handle(s: Session) -> None:
    df = s.require_df()
    col = ask_column(df, "请选择数值字段：", numeric_only=True)
    choice = ask_option("请选择异常值处理方式：", {
        "1": "标记异常值（新增标记列）",
        "2": "替换为 IQR 边界值",
        "3": "替换为非异常值中位数",
        "4": "删除异常行",
    })
    mode = {"1": "mark", "2": "clip", "3": "median", "4": "remove"}[choice]
    result = dp.handle_outliers(df, col, mode)
    _commit_result(s, result, "异常值处理", {"column": str(col), "mode": mode})


def do_zscore(s: Session) -> None:
    df = s.require_df()
    col = ask_column(df, "请选择数值字段：", numeric_only=True)
    new_name = ask_text(f"请输入新列名（回车默认 {col}_zscore）：", default=f"{col}_zscore")
    result, params = dp.zscore_normalize(df, col, new_name)
    print(f"均值：{params['mean']:.4f}    标准差：{params['standardDeviation']:.4f}")
    _commit_result(s, result, "Z-score标准化",
                   {"column": str(col), "newColumn": new_name, **params})


def screen_clean(s: Session) -> str:
    items = [
        ("1", "缺失值统计（按字段与记录）", do_missing_stats),
        ("2", "删除缺失值", do_delete_missing),
        ("3", "填充缺失值", do_fill_missing),
        ("4", "IQR 异常值检测", do_iqr_detect),
        ("5", "异常值处理（标记/替换/删除）", do_outlier_handle),
        ("6", "Z-score 标准化", do_zscore),
    ]
    return run_menu(s, "数据内容清洗", items)


# ---------------------------------------------------------------- 统计分析

def do_descriptive(s: Session) -> None:
    df = s.require_df()
    col = ask_column(df, "请选择字段：")
    stats = an.get_descriptive_stats(df, col)
    print(f"\n字段 {col} 的描述性统计：")
    print_obj(stats)
    s.record("描述性统计", {"column": str(col)}, stats)


def do_frequency(s: Session) -> None:
    df = s.require_df()
    col = ask_column(df, "请选择数值字段：", numeric_only=True)
    method = ask_option("请选择分箱方式：", {"1": "等宽分箱", "2": "等频分箱"}, default="1")
    method_value = {"1": "equal_width", "2": "equal_frequency"}[method]
    bins = ask_int("请输入分箱数（1-100，默认 10）：", 1, 100, default=10)
    table = an.frequency_distribution(df, col, method_value, bins)
    print(table.to_string(index=False))
    s.record("频数分布", {"column": str(col), "method": method_value, "binCount": bins}, table)


def do_correlation(s: Session) -> None:
    df = s.require_df()
    cols = ask_columns(df, "请选择至少两个数值字段（逗号分隔）：", numeric_only=True, allow_all=True)
    if len(cols) < 2:
        raise ValueError("至少需要选择两个数值字段。")
    choice = ask_option("请选择相关系数方法：", {"1": "Pearson", "2": "Spearman"}, default="1")
    method = {"1": "pearson", "2": "spearman"}[choice]
    matrix = an.correlation_matrix(df, cols, method)
    print(matrix.round(4).to_string())
    s.record("相关系数", {"columns": [str(c) for c in cols], "method": method}, matrix)


def screen_analysis(s: Session) -> str:
    items = [
        ("1", "描述性统计", do_descriptive),
        ("2", "频数分布（等宽/等频分箱）", do_frequency),
        ("3", "相关系数（Pearson/Spearman）", do_correlation),
    ]
    return run_menu(s, "统计分析", items)


# ---------------------------------------------------------------- 数据拆分与导出

def _ask_value_selection(unique_texts: list) -> list:
    while True:
        raw = ask("请输入要导出的取值编号或名称（逗号分隔）：")
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        chosen, ok = [], True
        for part in parts:
            if part.isdigit() and 1 <= int(part) <= len(unique_texts):
                value = unique_texts[int(part) - 1]
            elif part in unique_texts:
                value = part
            else:
                print(f"输入无效：取值 {part} 不存在。")
                ok = False
                break
            if value not in chosen:
                chosen.append(value)
        if ok and chosen:
            return chosen
        if ok:
            print("输入不能为空。")


def do_split_export(s: Session) -> None:
    df = s.require_df()
    field_name = ask_column(df, "请选择用于拆分的分类字段：")
    keys = df[field_name]
    unique_texts = list(dict.fromkeys(ex.to_text(v) for v in keys[keys.notna()]))
    if not unique_texts:
        raise ValueError("该字段没有可用于拆分的取值。")
    print(f"该字段共 {len(unique_texts)} 个取值：")
    for i, v in enumerate(unique_texts[:PREVIEW_MAX_ROWS], 1):
        print(f"  {i}. {v}")
    selected = None
    if not ask_yes_no("是否导出全部取值？", default=True):
        selected = _ask_value_selection(unique_texts)
    mode = ask_option("请选择导出方式：", {
        "1": "单个文件（每个取值对应一个工作表）",
        "2": "多个文件（每个取值对应一个 Excel 文件）",
    }, default="1")
    apply_fmt = ask_yes_no("导出时是否应用当前格式规则？", default=False)
    out_dir = ask_text(f"请输入输出目录（回车默认 {DEFAULT_OUTPUT_DIR}）：", default=DEFAULT_OUTPUT_DIR)
    base = ask_text("请输入输出文件名前缀（回车默认 split）：", default="split")

    splits = ex.split_by_field(df, field_name, selected)
    print("拆分结果（工作表名 → 行数）：")
    for name, sub in splits.items():
        print(f"  {name} → {len(sub)} 行")

    rule = s.formatting_rule if apply_fmt else None
    numeric, dates, strings = _column_groups(df)
    if mode == "1":
        info = ex.export_split_workbook(splits, os.path.join(out_dir, f"{base}.xlsx"),
                                        rule, numeric, dates, strings)
        outputs = [info]
    else:
        outputs = ex.export_split_files(splits, out_dir, base, rule, numeric, dates, strings)
    for info in outputs:
        names = ", ".join(sh["name"] for sh in info["sheets"])
        print(f"已导出：{info['filePath']}（工作表：{names}）")
    s.record("数据拆分与导出", {"field": str(field_name), "mode": mode,
                                "appliedFormatting": apply_fmt},
             {"outputs": outputs})


def screen_export(s: Session) -> str:
    items = [("1", "按分类字段拆分并导出", do_split_export)]
    return run_menu(s, "数据拆分与导出", items)


# ---------------------------------------------------------------- 操作历史

def _brief(params: dict) -> str:
    parts = [f"{k}={v}" for k, v in list(params.items())[:3]]
    return ", ".join(parts) if parts else "无"


def do_view_history(s: Session) -> None:
    entries = s.history.entries()
    if not entries:
        print("暂无操作历史记录。")
        return
    for i, e in enumerate(entries, 1):
        print(f"  {i}. [{e.timestamp:%Y-%m-%d %H:%M:%S}] {e.operation_type}  参数：{_brief(e.parameters)}")
    raw = ask_text("输入编号可查看该记录的详细结果（回车跳过）：")
    if not raw:
        return
    idx = ask_int("", 1, len(entries)) if not raw.isdigit() else int(raw)
    if not 1 <= idx <= len(entries):
        raise ValueError("记录编号无效。")
    entry = entries[idx - 1]
    if entry.result is None:
        print("该记录没有结果数据。")
    else:
        print_obj(entry.result)


def do_save_history_result(s: Session) -> None:
    entries = s.history.entries()
    if not entries:
        print("暂无操作历史记录。")
        return
    for i, e in enumerate(entries, 1):
        print(f"  {i}. [{e.timestamp:%Y-%m-%d %H:%M:%S}] {e.operation_type}")
    idx = ask_int("请输入要保存的记录编号：", 1, len(entries))
    entry = entries[idx - 1]
    if entry.result is None:
        raise ValueError("该记录没有可保存的结果。")
    name = ask_text("请输入保存名称（回车自动生成）：")
    saved = s.store.save(entry.operation_type, entry.result, name or None)
    entry.saved_results.append(saved)
    print(f"结果已保存：{saved.file_path}")


def do_load_result(s: Session) -> None:
    saved = s.store.list_saved()
    if not saved:
        print("暂无已保存的结果。")
        return
    for i, item in enumerate(saved, 1):
        print(f"  {i}. [{item.saved_at:%Y-%m-%d %H:%M:%S}] {item.result_type}  {item.file_path}")
    idx = ask_int("请输入要加载的结果编号：", 1, len(saved))
    loaded = s.store.load(saved[idx - 1].file_path)
    print_obj(loaded)


def do_clear_history(s: Session) -> None:
    if ask_yes_no("确认清空全部操作历史记录？", default=False):
        s.history.clear()
        print("操作历史已清空。")


def screen_history(s: Session) -> str:
    items = [
        ("1", "查看操作历史", do_view_history),
        ("2", "保存历史结果到文件", do_save_history_result),
        ("3", "加载并显示已保存结果", do_load_result),
        ("4", "清空操作历史", do_clear_history),
    ]
    return run_menu(s, "操作历史", items)


# ---------------------------------------------------------------- 主菜单与程序入口

def screen_main(s: Session) -> str:
    print_menu("主菜单", MAIN_ITEMS, "退出程序")
    choice = ask("请输入功能编号：")
    if choice == "0":
        return "exit"
    if choice in NAV_CODES:
        return NAV_CODES[choice]
    print("输入无效：请输入菜单中的编号。")
    return "main"


SCREENS = {
    "main": screen_main,
    "import": screen_import,
    "format": screen_format,
    "clean": screen_clean,
    "analysis": screen_analysis,
    "export": screen_export,
    "history": screen_history,
}


def main() -> None:
    session = Session()
    print("欢迎使用命令行数据预处理与分析工具。")
    target = "main"
    try:
        while target != "exit":
            try:
                target = SCREENS[target](session)
            except Navigate as nav:
                target = nav.target
    except (EOFError, KeyboardInterrupt):
        print("\n检测到输入结束，程序退出。")
    print("感谢使用，再见！")
