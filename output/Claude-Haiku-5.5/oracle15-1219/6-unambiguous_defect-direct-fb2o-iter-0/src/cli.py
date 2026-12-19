"""Interactive command-line interface and menu system."""
import os

import pandas as pd

import analysis as an
import data_import as di
import data_processor as dp
import exporter as ex
import formatting as fm
import transform as tr
from history import HistoryManager
from validators import (NavigationRequest, ask_choice, ask_column, ask_columns,
                        ask_file_path, ask_float, ask_int, ask_text, ask_yes_no)

HISTORY_DIR = os.path.join(os.getcwd(), "history_data")
PROCESS_ERRORS = (ValueError, KeyError, TypeError, OSError, ImportError, IndexError, ZeroDivisionError)


class AppState:
    """Shared program state across all menus."""

    def __init__(self):
        self.source_path = None
        self.sheets = {}          # original worksheets: name -> DataFrame
        self.current_sheet = None
        self.df = None            # current working DataFrame
        self.format_rules = []    # list of (name, function(df) -> df) applied on export
        self.preview_rows = di.DEFAULT_PREVIEW_ROWS
        self.history = HistoryManager(HISTORY_DIR)


# ---------------------------------------------------------------- helpers

def _need_data(state):
    if state.df is None:
        print("尚未导入数据，请先在【数据导入】中导入 Excel 文件。")
        return False
    return True


def _safe(func, state):
    try:
        func(state)
    except PROCESS_ERRORS as exc:
        print(f"操作失败：{exc}")


def _loop(title, items, state):
    while True:
        print(f"\n========== {title} ==========")
        for i, (label, _) in enumerate(items, 1):
            print(f"  {i}. {label}")
        print("  0. 返回上级菜单")
        choice = ask_int("请输入功能编号", min_value=0, max_value=len(items))
        if choice == 0:
            return
        _safe(items[choice - 1][1], state)


def apply_change(state, operation, summary, new_df, rule=None):
    """Replace the working data, record history and optionally register an export rule."""
    state.df = new_df
    if rule is not None:
        state.format_rules.append((operation, rule))
    state.history.add(operation, summary, new_df)
    print(f"操作完成：{summary}")
    print("处理后数据预览：")
    print(new_df.head(state.preview_rows).to_string())


def _apply_rules(df, rules):
    result = df
    for name, func in rules:
        try:
            result = func(result)
        except PROCESS_ERRORS as exc:
            print(f"提示：格式化规则“{name}”未能应用（{exc}），已跳过。")
    return result


def _enum_rule(col, mapping):
    return lambda d: fm.replace_enum(d, col, mapping)


def _number_rule(col, decimals, mode):
    return lambda d: fm.format_numeric(d, col, decimals, mode)


def _date_rule(col, fmt):
    return lambda d: fm.standardize_dates(d, col, fmt)


def _string_rule(col, mode):
    return lambda d: fm.process_strings(d, col, mode)


def _print_stats(stats):
    if "mean" in stats:
        quartiles = stats["quartiles"]
        rows = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差（样本）", stats["std"]),
            ("极差", stats["range"]),
            ("25%分位数", quartiles["25%"]),
            ("75%分位数", quartiles["75%"]),
        ]
        for label, value in rows:
            print(f"  {label:<14}: {value:.4f}")
    else:
        print(f"  唯一值个数: {stats['unique_count']}")
        print(f"  众数: {', '.join(stats['mode']) if stats['mode'] else '无'}")
        table = pd.DataFrame({"频数": stats["counts"], "频率": stats["frequencies"]})
        table = table.sort_values("频数", ascending=False)
        table["频率"] = table["频率"].map(lambda x: f"{x:.2%}")
        print(table.to_string())


# ---------------------------------------------------------------- data import

def import_file(state):
    path = ask_file_path("请输入 Excel 文件路径（.xlsx/.xls）", extensions=(".xlsx", ".xls"))
    names = di.list_sheet_names(path)
    print(f"检测到 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    mode = ask_choice(["导入单个工作表", "批量导入多个工作表"], "请选择导入方式")
    if mode == 0:
        selected = [names[ask_choice(names, "请选择工作表")]]
    else:
        while True:
            raw = ask_text("请输入要导入的工作表序号或名称（逗号分隔，输入 all 表示全部）")
            if raw.lower() == "all":
                selected = list(names)
                break
            tokens = [t.strip() for t in raw.replace("，", ",").split(",") if t.strip()]
            chosen, bad = [], None
            for token in tokens:
                if token in names:
                    name = token
                elif token.isdigit() and 1 <= int(token) <= len(names):
                    name = names[int(token) - 1]
                else:
                    bad = token
                    break
                if name not in chosen:
                    chosen.append(name)
            if bad is not None:
                print(f"工作表不存在：{bad}，请重新输入。")
                continue
            if not chosen:
                print("请至少选择一个工作表。")
                continue
            selected = chosen
            break
    sheets = di.read_worksheets(path, selected)
    state.source_path = path
    state.sheets = sheets
    state.format_rules.clear()
    state.current_sheet = selected[0]
    if len(selected) > 1:
        state.current_sheet = selected[ask_choice(selected, "请选择当前工作表")]
    state.df = sheets[state.current_sheet].copy()
    state.history.add("数据导入", f"文件 {os.path.basename(path)}，工作表 {', '.join(selected)}")
    print(f"导入成功，当前工作表：{state.current_sheet}，"
          f"记录数 {len(state.df)}，字段数 {state.df.shape[1]}")


def show_metadata(state):
    if not _need_data(state):
        return
    print(f"工作表：{state.current_sheet}  记录数：{len(state.df)}  字段数：{state.df.shape[1]}")
    print(di.get_metadata(state.df).to_string(index=False))


def preview_data(state):
    if not _need_data(state):
        return
    n = ask_int("请输入预览行数", default=state.preview_rows, min_value=1, max_value=1000)
    state.preview_rows = n
    print(state.df.head(n).to_string())


def switch_sheet(state):
    if not state.sheets:
        print("当前没有已导入的工作表。")
        return
    names = list(state.sheets)
    name = names[ask_choice(names, "请选择工作表")]
    state.current_sheet = name
    state.df = state.sheets[name].copy()
    state.format_rules.clear()
    print(f"已切换到工作表：{name}")


def restore_original(state):
    if not state.sheets or state.current_sheet is None:
        print("当前没有可恢复的原始数据。")
        return
    state.df = state.sheets[state.current_sheet].copy()
    state.format_rules.clear()
    print(f"已恢复工作表 {state.current_sheet} 的原始数据。")


def import_menu(state):
    _loop("数据导入", [
        ("导入 Excel 文件（选择工作表）", import_file),
        ("查看数据元数据", show_metadata),
        ("数据预览", preview_data),
        ("切换当前工作表", switch_sheet),
        ("恢复当前工作表为原始数据", restore_original),
    ], state)


# ---------------------------------------------------------------- format operations

def format_enum(state):
    if not _need_data(state):
        return
    path = ask_file_path("请输入映射表文件路径（第一列原值，第二列新值）",
                         extensions=(".csv", ".xlsx", ".xls"))
    col = ask_column("请选择字段", list(state.df.columns))
    mapping = fm.load_mapping(path)
    new_df = fm.replace_enum(state.df, col, mapping)
    apply_change(state, "枚举值替换", f"字段 {col}，映射规则 {len(mapping)} 条",
                 new_df, _enum_rule(col, mapping))


def format_number(state):
    if not _need_data(state):
        return
    col = ask_column("请选择数值字段", list(state.df.columns))
    idx = ask_choice(["小数位数格式化（数值）", "百分比格式（文本）", "科学计数法（文本）"], "请选择格式类型")
    mode = fm.NUMBER_MODES[idx]
    decimals = ask_int("请输入保留小数位数", default=2, min_value=0, max_value=10)
    new_df = fm.format_numeric(state.df, col, decimals, mode)
    apply_change(state, "数值格式化", f"字段 {col}，模式 {mode}，小数位 {decimals}",
                 new_df, _number_rule(col, decimals, mode))


def format_date(state):
    if not _need_data(state):
        return
    col = ask_column("请选择日期字段", list(state.df.columns))
    idx = ask_choice(["ISO 8601 日期（YYYY-MM-DD）",
                      "ISO 8601 日期时间（YYYY-MM-DDTHH:MM:SS）",
                      "自定义格式"], "请选择日期格式")
    if idx == 0:
        fmt = "iso"
    elif idx == 1:
        fmt = "iso_datetime"
    else:
        fmt = ask_text("请输入自定义格式（如 %Y/%m/%d）", default="%Y/%m/%d")
    new_df = fm.standardize_dates(state.df, col, fmt)
    apply_change(state, "日期标准化", f"字段 {col}，格式 {fmt}", new_df, _date_rule(col, fmt))


def format_string(state):
    if not _need_data(state):
        return
    col = ask_column("请选择文本字段", list(state.df.columns))
    labels = ["转大写", "转小写", "首字母大写", "去除首尾空格", "去除所有空格", "过滤特殊字符"]
    idx = ask_choice(labels, "请选择处理方式")
    mode = fm.STRING_MODES[idx]
    new_df = fm.process_strings(state.df, col, mode)
    apply_change(state, "字符串处理", f"字段 {col}，方式 {labels[idx]}", new_df, _string_rule(col, mode))


def row_to_column_action(state):
    if not _need_data(state):
        return
    keys = ask_columns("请选择聚合（键）字段", list(state.df.columns))
    value_col = ask_column("请选择值字段", [c for c in state.df.columns if c not in keys])
    prefix = ask_text("请输入值前缀", default="", allow_empty=True)
    suffix = ask_text("请输入值后缀", default="", allow_empty=True)
    connector = ask_text("请输入连接符（用于生成列名）", default="_")
    result = tr.row_to_column(state.df, keys, value_col, prefix, suffix, connector)
    _confirm_structure_change(state, "行转列", f"聚合键 {keys}，值字段 {value_col}", result)


def column_to_row_action(state):
    if not _need_data(state):
        return
    col = ask_column("请选择要拆分的文本字段", list(state.df.columns))
    idx = ask_choice(["自动识别", "逗号", "分号", "空格", "Tab"], "请选择分隔符")
    delimiter = ["auto", "comma", "semicolon", "space", "tab"][idx]
    qidx = ask_choice(["不加文本标记", "全部加双引号", "按需加双引号（含分隔符或引号时）",
                       "非数字加双引号"], "请选择文本标记模式")
    quote_mode = ["none", "all", "minimal", "nonnumeric"][qidx]
    prefix = ask_text("请输入前缀文本", default="", allow_empty=True)
    suffix = ask_text("请输入后缀文本", default="", allow_empty=True)
    merge = ask_yes_no("是否将同一单元格拆分出的项合并回单个单元格", default=False)
    connector = " "
    if merge:
        connector = ask_text("请输入项之间的连接符", default=" ")
    result = tr.column_to_row(state.df, col, delimiter, quote_mode, prefix, suffix, connector, merge)
    _confirm_structure_change(state, "列转行", f"字段 {col}，分隔符 {delimiter}，标记 {quote_mode}", result)


def _confirm_structure_change(state, operation, summary, result):
    print(f"转换结果共 {len(result)} 行、{result.shape[1]} 列，预览：")
    print(result.head(state.preview_rows).to_string())
    if ask_yes_no("是否将结果设为当前工作数据", default=True):
        apply_change(state, operation, summary, result)
    else:
        state.history.add(operation, summary, result)
        print("结果已保存到历史记录，当前数据未改变。")


def transform_menu(state):
    _loop("行列转换", [
        ("行转列（按键聚合）", row_to_column_action),
        ("列转行（逐行拆分）", column_to_row_action),
    ], state)


def format_menu(state):
    _loop("数据格式操作", [
        ("枚举值替换", format_enum),
        ("数值格式化", format_number),
        ("日期标准化", format_date),
        ("字符串处理", format_string),
        ("行列转换", transform_menu),
    ], state)


# ---------------------------------------------------------------- data cleaning

def missing_stats(state):
    if not _need_data(state):
        return
    field, summary = dp.missing_statistics(state.df)
    print(field.to_string(index=False))
    print("\n按记录统计：")
    for key, value in summary.items():
        if isinstance(value, float):
            print(f"  {key}: {value:.2%}")
        else:
            print(f"  {key}: {value}")
    state.history.add("缺失值统计", f"含缺失记录 {summary['含缺失值的记录数']} 条")


def delete_missing(state):
    if not _need_data(state):
        return
    idx = ask_choice(["删除在所选字段中任一字段缺失的记录", "删除在所选字段中全部缺失的记录"], "请选择删除方式")
    how = ["any", "all"][idx]
    cols = ask_columns("请选择检查的字段（直接回车表示全部字段）", list(state.df.columns), allow_empty=True)
    result = dp.delete_missing_rows(state.df, cols or None, how)
    removed = len(state.df) - len(result)
    apply_change(state, "缺失值删除", f"删除 {removed} 条记录（方式 {how}）", result)


def fill_missing(state):
    if not _need_data(state):
        return
    col = ask_column("请选择字段", list(state.df.columns))
    labels = ["均值", "中位数", "众数", "填充为 0", "前值填充（ffill）", "后值填充（bfill）"]
    idx = ask_choice(labels, "请选择填充方法")
    method = dp.FILL_METHODS[idx]
    result = dp.handle_outliers if False else dp.handle_missing_values_fill(state.df, col, method)
    apply_change(state, "缺失值填充", f"字段 {col}，方法 {labels[idx]}", result)


def detect_outliers(state):
    if not _need_data(state):
        return
    col = ask_column("请选择数值字段", list(state.df.columns))
    q1, q3, lower, upper = an.iqr_bounds(state.df[col])
    outliers = an.detect_outliers_iqr(state.df, col)
    print(f"Q1={q1:.4f}  Q3={q3:.4f}  下界={lower:.4f}  上界={upper:.4f}")
    print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / max(len(state.df), 1):.2%}）")
    if not outliers.empty:
        print(outliers.head(state.preview_rows).to_string())
    state.history.add("IQR异常值检测", f"字段 {col}，异常值 {len(outliers)} 条", outliers)


def zscore_action(state):
    if not _need_data(state):
        return
    col = ask_column("请选择数值字段", list(state.df.columns))
    threshold = ask_float("请输入 Z 分数阈值", default=3.0, min_value=0.0001)
    result = an.zscore_column(state.df, col, threshold)
    flagged = int(result[f"{col}_Z异常"].sum())
    apply_change(state, "Z分数标准化", f"字段 {col}，阈值 {threshold}，异常 {flagged} 条", result)


def outlier_handle_action(state):
    if not _need_data(state):
        return
    col = ask_column("请选择数值字段", list(state.df.columns))
    idx = ask_choice(["标记异常值（新增标记列）", "截断到 IQR 边界", "替换为空值"], "请选择处理方式")
    action = dp.OUTLIER_ACTIONS[idx]
    result = dp.handle_outliers(state.df, col, action)
    apply_change(state, "异常值处理", f"字段 {col}，方式 {action}", result)


def clean_menu(state):
    _loop("数据内容清洗", [
        ("缺失值统计", missing_stats),
        ("缺失值删除", delete_missing),
        ("缺失值填充", fill_missing),
        ("IQR 异常值检测", detect_outliers),
        ("Z 分数标准化", zscore_action),
        ("异常值处理（标记/截断/置空）", outlier_handle_action),
    ], state)


# ---------------------------------------------------------------- statistics

def descriptive_action(state):
    if not _need_data(state):
        return
    col = ask_column("请选择字段", list(state.df.columns))
    stats = an.get_descriptive_stats(state.df, col)
    print(f"\n字段 {col} 的描述性统计：")
    _print_stats(stats)
    state.history.add("描述性统计", f"字段 {col}")


def distribution_action(state):
    if not _need_data(state):
        return
    col = ask_column("请选择数值字段", list(state.df.columns))
    bins = ask_int("请输入分箱数", default=10, min_value=1, max_value=200)
    idx = ask_choice(["等宽分箱", "等频分箱"], "请选择分箱方法")
    method = ["width", "frequency"][idx]
    table = an.frequency_distribution(state.df, col, bins, method)
    print(table.to_string(index=False))
    state.history.add("频数分布", f"字段 {col}，{bins} 箱，{method}", table)


def correlation_action(state):
    if not _need_data(state):
        return
    cols = ask_columns("请选择至少两个数值字段", list(state.df.columns))
    idx = ask_choice(["Pearson", "Spearman"], "请选择相关系数方法")
    method = ["pearson", "spearman"][idx]
    matrix = an.correlation_matrix(state.df, cols, method)
    print(matrix.round(4).to_string())
    state.history.add("相关系数", f"字段 {cols}，方法 {method}", matrix.reset_index())


def stats_menu(state):
    _loop("统计分析", [
        ("描述性统计", descriptive_action),
        ("数据分布分析（频数分布）", distribution_action),
        ("相关系数分析", correlation_action),
    ], state)


# ---------------------------------------------------------------- splitting & export

def _export_df(state):
    """Return the working data, with registered format rules applied if the user chooses."""
    if state.format_rules and ask_yes_no("是否应用已配置的格式化规则", default=True):
        return _apply_rules(state.df, state.format_rules)
    return state.df


def split_excel_action(state):
    if not _need_data(state):
        return
    col = ask_column("请选择拆分字段（分类字段）", list(state.df.columns))
    df = _export_df(state)
    groups = ex.split_by_column(df, col)
    default_path = os.path.join(os.getcwd(), f"split_{col}.xlsx")
    path = ask_text("请输入输出 Excel 文件路径", default=default_path)
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    ex.export_split_excel(groups, path)
    print(f"已导出 {len(groups)} 个工作表到：{path}")
    print("工作表：" + ", ".join(groups.keys()))
    state.history.add("拆分导出Excel", f"字段 {col}，{len(groups)} 个工作表，文件 {path}")


def csv_batch_action(state):
    if not _need_data(state):
        return
    idx = ask_choice(["整体导出为一个 CSV", "按字段拆分后批量导出 CSV"], "请选择导出方式")
    df = _export_df(state)
    if idx == 0:
        groups = {state.current_sheet or "导出数据": df}
    else:
        col = ask_column("请选择拆分字段", list(state.df.columns))
        groups = ex.split_by_column(df, col)
    eidx = ask_choice(["UTF-8 带 BOM（utf-8-sig）", "UTF-8", "GBK"], "请选择编码")
    encoding = ["utf-8-sig", "utf-8", "gbk"][eidx]
    sidx = ask_choice(["逗号 ,", "分号 ;", "制表符 Tab"], "请选择分隔符")
    sep = [",", ";", "\t"][sidx]
    out_dir = ask_text("请输入输出目录", default=os.path.join(os.getcwd(), "csv_export"))
    paths = ex.export_split_csv(groups, out_dir, encoding, sep)
    print(f"已导出 {len(paths)} 个 CSV 文件到目录：{out_dir}")
    state.history.add("批量导出CSV", f"{len(paths)} 个文件，目录 {out_dir}")


def export_current_excel(state):
    if not _need_data(state):
        return
    df = _export_df(state)
    path = ask_text("请输入输出 Excel 文件路径", default=os.path.join(os.getcwd(), "export.xlsx"))
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    ex.export_dataframe_excel(df, path, state.current_sheet or "Sheet1")
    print(f"已导出到：{path}")
    state.history.add("导出Excel", f"文件 {path}")


def export_menu(state):
    _loop("数据拆分与导出", [
        ("按字段拆分并导出为多工作表 Excel", split_excel_action),
        ("批量导出 CSV", csv_batch_action),
        ("导出当前数据为 Excel", export_current_excel),
    ], state)


# ---------------------------------------------------------------- history

def show_history(state):
    print(state.history.format_table())


def view_history_result(state):
    rid = ask_int("请输入历史记录编号", min_value=1)
    record = state.history.get_record(rid)
    print(f"[{record['id']}] {record['time']} {record['operation']}：{record['summary']}")
    result = state.history.load_result(rid)
    if result is None:
        print("该记录没有保存数据结果。")
    else:
        print(result.head(state.preview_rows).to_string())


def load_history_result_as_current(state):
    rid = ask_int("请输入历史记录编号", min_value=1)
    result = state.history.load_result(rid)
    if result is None:
        print("该记录没有保存数据结果，无法设为当前数据。")
        return
    state.df = result
    state.format_rules.clear()
    print(f"已将历史记录 {rid} 的结果设为当前数据（记录数 {len(result)}）。")


def export_history_result(state):
    rid = ask_int("请输入历史记录编号", min_value=1)
    result = state.history.load_result(rid)
    if result is None:
        print("该记录没有保存数据结果，无法导出。")
        return
    path = ask_text("请输入导出文件路径（.xlsx 或 .csv）",
                    default=os.path.join(os.getcwd(), f"history_result_{rid}.xlsx"))
    if path.lower().endswith(".csv"):
        ex.export_dataframe_csv(result, path)
    else:
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        ex.export_dataframe_excel(result, path, f"history_{rid}")
    print(f"已导出到：{path}")


def save_snapshot(state):
    if not _need_data(state):
        return
    state.history.add("保存数据快照", f"当前工作表 {state.current_sheet}，{len(state.df)} 条记录", state.df)
    print("当前数据已保存到历史记录。")


def save_history_file(state):
    path = ask_text("请输入历史记录保存路径（JSON）", default=os.path.join(os.getcwd(), "history_export.json"))
    state.history.save_history(path)
    print(f"历史记录已保存到：{path}")


def load_history_file(state):
    path = ask_file_path("请输入历史记录 JSON 文件路径", extensions=(".json",))
    count = state.history.load_history(path)
    print(f"已加载 {count} 条历史记录。")


def history_menu(state):
    _loop("历史记录", [
        ("查看历史记录列表", show_history),
        ("查看某条历史结果", view_history_result),
        ("将某条历史结果设为当前数据", load_history_result_as_current),
        ("导出某条历史结果", export_history_result),
        ("保存当前数据快照到历史", save_snapshot),
        ("保存历史记录到 JSON 文件", save_history_file),
        ("从 JSON 文件加载历史记录", load_history_file),
    ], state)


# ---------------------------------------------------------------- main menu

MAIN_ITEMS = [
    ("数据导入", import_menu),
    ("数据格式操作", format_menu),
    ("数据内容清洗", clean_menu),
    ("统计分析", stats_menu),
    ("数据拆分与导出", export_menu),
    ("历史记录", history_menu),
]


def run(state):
    pending = None
    while True:
        try:
            if pending is not None:
                choice = pending
                pending = None
            else:
                print("\n==================== 主菜单 ====================")
                for i, (label, _) in enumerate(MAIN_ITEMS, 1):
                    print(f"  {i}. {label}")
                print("  0. 退出程序")
                choice = ask_int("请输入功能编号", min_value=0, max_value=len(MAIN_ITEMS))
            if choice == 0:
                break
            MAIN_ITEMS[choice - 1][1](state)
        except NavigationRequest as nav:
            if nav.kind == "quit":
                break
            if nav.kind == "jump":
                if 1 <= nav.target <= len(MAIN_ITEMS):
                    pending = nav.target
                else:
                    print("无效的主功能编号。")
            # kind == "main": simply show the main menu again


def main():
    print("欢迎使用命令行数据预处理与分析工具")
    print("提示：在任意输入处可使用 #m 返回主菜单，#q 退出，#数字 直接跳转主功能。")
    state = AppState()
    try:
        run(state)
    except (EOFError, KeyboardInterrupt):
        print("\n检测到输入结束，程序已退出。")
    print("再见！")
