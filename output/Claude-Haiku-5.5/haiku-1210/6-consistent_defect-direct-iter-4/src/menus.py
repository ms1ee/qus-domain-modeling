"""Interactive command-line menus and the application workflow."""

import json

import pandas as pd

import analysis
import data_io
import data_processor
import exporter
from cli_utils import (
    JumpRequest,
    ask_choice,
    ask_column,
    ask_columns,
    ask_float,
    ask_index,
    ask_int,
    ask_text,
    ask_yes_no,
)
from history import HistoryManager

DEFAULT_PREVIEW_ROWS = 10
DELIMITERS = [(",", "逗号 ( , )"), (";", "分号 ( ; )"), ("|", "竖线 ( | )"),
              (" ", "空格"), ("\t", "制表符")]
ENCODINGS = [("utf-8-sig", "UTF-8（带BOM，便于Excel打开）"), ("utf-8", "UTF-8"), ("gbk", "GBK")]
QUOTE_OPTIONS = [("none", "不加标记"), ("single", "单引号 ' '"), ("double", "双引号 \" \"")]
NUMBER_MODE_OPTIONS = list(data_processor.NUMBER_MODE_LABELS.items())
DATE_OPTIONS = list(data_processor.DATE_LABELS.items())
STRING_MODE_OPTIONS = list(data_processor.STRING_MODE_LABELS.items())
MAIN_LABELS = ["数据导入", "数据格式操作", "数据内容清洗", "统计分析", "数据拆分与导出", "历史记录"]


class AppContext:
    """Holds the imported workbook, working copies, formatting rules and history."""

    def __init__(self):
        self.source_path = None
        self.sheet_names = []
        self.raw_data = {}
        self.working_data = {}
        self.active_sheet = None
        self.preview_rows = DEFAULT_PREVIEW_ROWS
        self.format_rules = []
        self.history = HistoryManager()

    def current_df(self):
        if self.active_sheet is None:
            raise RuntimeError("尚未导入数据，请先在「数据导入」中导入Excel文件。")
        return self.working_data[self.active_sheet]

    def set_working(self, df):
        if self.active_sheet is None:
            raise RuntimeError("尚未导入数据，请先在「数据导入」中导入Excel文件。")
        self.working_data[self.active_sheet] = df


def run_menu(title, items):
    """Generic menu loop. items: list of (label, callable)."""
    while True:
        print(f"\n---- {title} ----")
        for number, (label, _) in enumerate(items, 1):
            print(f"  {number}. {label}")
        print("  0. 返回主菜单")
        choice = ask_index("请选择功能编号", len(items))
        if choice == 0:
            return
        try:
            items[choice - 1][1]()
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # user-facing error report; menu keeps running
            print(f"操作失败：{exc}")


def _summarize(result):
    if isinstance(result, pd.DataFrame):
        return f"{len(result)}行×{len(result.columns)}列"
    if isinstance(result, dict):
        return f"包含 {len(result)} 项"
    return ""


def _offer_save(ctx, operation, result):
    if ask_yes_no("是否将该结果保存到历史记录", default=True):
        record = ctx.history.add(operation, result, summary=_summarize(result))
        print(f"已保存为历史记录 #{record['id']}。")


def _offer_apply(ctx, operation, result_df):
    """Preview a table result, optionally save it and optionally make it the working data."""
    print(f"\n【{operation}结果】共 {len(result_df)} 行，{len(result_df.columns)} 列，预览如下：")
    print(result_df.head(ctx.preview_rows).to_string(index=False))
    _offer_save(ctx, operation, result_df)
    if ask_yes_no("是否将该结果设为当前工作数据（原始数据仍可在数据导入中恢复）", default=False):
        ctx.set_working(result_df.reset_index(drop=True))
        print("已更新当前工作数据。")


# ---------------------------------------------------------------------------
# 1. Data import
# ---------------------------------------------------------------------------

def menu_data_import(ctx):
    run_menu("数据导入", [
        ("导入Excel文件（单个或批量工作表）", lambda: _import_excel(ctx)),
        ("查看数据元数据", lambda: _show_metadata(ctx)),
        ("数据预览", lambda: _preview(ctx)),
        ("切换当前工作表", lambda: _switch_sheet(ctx)),
        ("恢复当前工作表为原始数据", lambda: _restore_sheet(ctx)),
    ])


def _import_excel(ctx):
    path = ask_text("请输入Excel文件路径（.xlsx 或 .xls）").strip().strip('"').strip("'")
    names = data_io.list_sheet_names(path)
    print(f"该文件共有 {len(names)} 个工作表：")
    for number, name in enumerate(names, 1):
        print(f"  {number}. {name}")
    mode = ask_int("导入方式：1=选择单个工作表，2=批量导入全部工作表，0=取消", 0, 2)
    if mode == 0:
        print("已取消导入。")
        return
    if mode == 1:
        index = ask_int("请输入要导入的工作表编号", 1, len(names))
        selected = [names[index - 1]]
    else:
        selected = list(names)
    raw = {name: data_io.read_sheet(path, name) for name in selected}
    ctx.source_path = path
    ctx.sheet_names = selected
    ctx.raw_data = raw
    ctx.working_data = {name: df.copy() for name, df in raw.items()}
    ctx.active_sheet = selected[0]
    ctx.format_rules = []
    print("导入完成：")
    for name in selected:
        print(f"  {name}: {len(raw[name])} 行 × {len(raw[name].columns)} 列")
    print(f"当前工作表：{ctx.active_sheet}")


def _show_metadata(ctx):
    df = ctx.current_df()
    rows = data_io.get_metadata(df)
    meta = pd.DataFrame(rows, columns=data_io.META_COLUMNS)
    meta["缺失比例"] = meta["缺失比例"].map(lambda v: f"{v:.2%}")
    print(f"当前工作表：{ctx.active_sheet}（{len(df)} 行）")
    if meta.empty:
        print("该工作表没有字段。")
    else:
        print(meta.to_string(index=False))


def _preview(ctx):
    df = ctx.current_df()
    rows = ask_int("请输入预览行数", 1, 100000, default=ctx.preview_rows)
    ctx.preview_rows = rows
    print(df.head(rows).to_string(index=False))


def _switch_sheet(ctx):
    if len(ctx.sheet_names) <= 1:
        print("当前仅导入了一个工作表。")
        return
    for number, name in enumerate(ctx.sheet_names, 1):
        print(f"  {number}. {name}")
    index = ask_int("请选择工作表编号", 1, len(ctx.sheet_names))
    ctx.active_sheet = ctx.sheet_names[index - 1]
    print(f"已切换到工作表：{ctx.active_sheet}")


def _restore_sheet(ctx):
    ctx.current_df()
    ctx.set_working(ctx.raw_data[ctx.active_sheet].copy())
    print(f"工作表 {ctx.active_sheet} 已恢复为原始数据。")


# ---------------------------------------------------------------------------
# 2. Data format operations
# ---------------------------------------------------------------------------

def menu_format(ctx):
    run_menu("数据格式操作", [
        ("行列转换：行转列", lambda: _row_to_column(ctx)),
        ("行列转换：列转行（逐行合并，逗号分隔）", lambda: _column_to_row(ctx)),
        ("登记枚举值替换规则", lambda: _add_enum_rule(ctx)),
        ("登记数值格式化规则", lambda: _add_number_rule(ctx)),
        ("登记日期标准化规则（ISO 8601）", lambda: _add_date_rule(ctx)),
        ("登记字符串处理规则", lambda: _add_string_rule(ctx)),
        ("查看已登记的格式规则", lambda: _show_rules(ctx)),
        ("将已登记规则应用到当前数据", lambda: _apply_rules_to_working(ctx)),
        ("清空已登记的格式规则", lambda: _clear_rules(ctx)),
    ])


def _row_to_column(ctx):
    df = ctx.current_df()
    columns = list(df.columns)
    key = ask_column("请选择聚合键字段", columns)
    value_candidates = [c for c in columns if c != key]
    if not value_candidates:
        raise ValueError("至少需要两个字段才能进行行转列。")
    value = ask_column("请选择值字段", value_candidates)
    layout = ask_int("输出方式：1=按出现顺序展开为多列，2=合并为单个单元格", 1, 2, default=1)
    delimiter = ask_choice("请选择分隔符", DELIMITERS)
    connector = ask_text("中间连接符（仅合并模式生效，可留空）", allow_empty=True)
    prefix = ask_text("前缀文本（可留空）", allow_empty=True)
    suffix = ask_text("后缀文本（可留空）", allow_empty=True)
    result = data_processor.row_to_column(
        df, key, value,
        mode="wide" if layout == 1 else "merge",
        delimiter=delimiter, connector=connector, prefix=prefix, suffix=suffix)
    _offer_apply(ctx, "行转列", result)


def _column_to_row(ctx):
    df = ctx.current_df()
    selected = ask_columns("请选择需要按行合并的字段", list(df.columns))
    quote = ask_choice("请选择文本标记方式", QUOTE_OPTIONS)
    connector = ask_text("中间连接符（可留空）", allow_empty=True)
    prefix = ask_text("前缀文本（可留空）", allow_empty=True)
    suffix = ask_text("后缀文本（可留空）", allow_empty=True)
    result = data_processor.column_to_row(
        df, selected, quote=quote, connector=connector, prefix=prefix, suffix=suffix)
    _offer_apply(ctx, "列转行", result)


def _add_rule(ctx, rule):
    ctx.format_rules.append(rule)
    print(f"已登记规则：{data_processor.describe_rule(rule)}")


def _add_enum_rule(ctx):
    df = ctx.current_df()
    column = ask_column("请选择需要替换枚举值的字段", list(df.columns))
    text = ask_text("请输入映射规则（格式 原值=新值，多组用逗号分隔，例如 男=M,女=F）")
    mapping = data_processor.parse_mapping_text(text)
    _add_rule(ctx, {"type": "enum", "column": column, "mapping": mapping})


def _add_number_rule(ctx):
    df = ctx.current_df()
    numeric = analysis.numeric_columns(df)
    if not numeric:
        raise ValueError("当前数据中没有数值字段。")
    columns = ask_columns("请选择数值字段", numeric)
    mode = ask_choice("请选择数值格式类型", NUMBER_MODE_OPTIONS)
    decimals = ask_int("请输入小数位数（0-10）", 0, 10, default=2)
    _add_rule(ctx, {"type": "number", "columns": columns, "mode": mode, "decimals": decimals})


def _add_date_rule(ctx):
    df = ctx.current_df()
    column = ask_column("请选择日期字段", list(df.columns))
    fmt = ask_choice("请选择ISO 8601输出格式", DATE_OPTIONS)
    _add_rule(ctx, {"type": "date", "column": column, "fmt": fmt})


def _add_string_rule(ctx):
    df = ctx.current_df()
    column = ask_column("请选择文本字段", list(df.columns))
    mode = ask_choice("请选择字符串处理方式", STRING_MODE_OPTIONS)
    _add_rule(ctx, {"type": "string", "column": column, "mode": mode})


def _show_rules(ctx):
    if not ctx.format_rules:
        print("当前没有已登记的格式规则。")
        return
    for number, rule in enumerate(ctx.format_rules, 1):
        print(f"  {number}. {data_processor.describe_rule(rule)}")


def _apply_rules_to_working(ctx):
    df = ctx.current_df()
    if not ctx.format_rules:
        print("当前没有已登记的格式规则。")
        return
    result = data_processor.apply_rules(df, ctx.format_rules)
    ctx.set_working(result)
    ctx.format_rules = []
    print("规则已应用到当前工作数据，并已清空规则列表（避免重复应用）。")
    print(result.head(ctx.preview_rows).to_string(index=False))


def _clear_rules(ctx):
    ctx.format_rules = []
    print("已清空所有格式规则。")


# ---------------------------------------------------------------------------
# 3. Data content cleaning
# ---------------------------------------------------------------------------

def menu_cleaning(ctx):
    run_menu("数据内容清洗", [
        ("缺失值统计（按记录维度）", lambda: _missing_stats(ctx)),
        ("删除缺失记录", lambda: _drop_missing(ctx)),
        ("缺失值填充（仅数值字段）", lambda: _fill_missing(ctx)),
        ("异常值检测（IQR）", lambda: _detect_outliers(ctx)),
        ("异常值处理（IQR / Z-score，标记或替换）", lambda: _handle_outliers(ctx)),
    ])


def _missing_stats(ctx):
    df = ctx.current_df()
    stats = data_processor.missing_statistics(df)
    for key, value in stats.items():
        if isinstance(value, float):
            print(f"  {key}：{value:.2%}")
        else:
            print(f"  {key}：{value}")


def _drop_missing(ctx):
    df = ctx.current_df()
    columns = None
    if ask_yes_no("是否仅针对指定字段判断缺失", default=False):
        columns = ask_columns("请选择字段", list(df.columns))
    how = ask_choice("删除规则", [
        ("any", "任一指定字段缺失即删除该记录"),
        ("all", "所有指定字段均缺失才删除该记录"),
    ])
    result = data_processor.drop_missing_rows(df, columns, how)
    print(f"删除前 {len(df)} 行，删除后 {len(result)} 行。")
    _offer_apply(ctx, "删除缺失记录", result)


def _fill_missing(ctx):
    df = ctx.current_df()
    numeric = analysis.numeric_columns(df)
    candidates = [c for c in numeric if df[c].isna().any()]
    if not candidates:
        print("没有包含缺失值的数值字段。")
        return
    column = ask_column("请选择需要填充的数值字段", candidates)
    method = ask_choice("请选择填充方式", [
        ("mean", "均值"), ("median", "中位数"), ("mode", "众数"), ("custom", "自定义值")])
    if method == "custom":
        value_text = ask_text("请输入自定义填充值（数值）")
        try:
            float(value_text)
        except ValueError as exc:
            raise ValueError("自定义填充值必须为数值。") from exc
        method = f"custom:{value_text}"
    filled_count = int(df[column].isna().sum())
    result = data_processor.handle_missing_values_fill(df, column, method)
    print(f"字段 {column} 共填充 {filled_count} 个缺失值。")
    _offer_apply(ctx, "缺失值填充", result)


def _detect_outliers(ctx):
    df = ctx.current_df()
    numeric = analysis.numeric_columns(df)
    if not numeric:
        raise ValueError("当前数据中没有数值字段。")
    column = ask_column("请选择数值字段", numeric)
    q1, q3, lower, upper = analysis.compute_iqr_bounds(df[column])
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"Q1={q1:.4f}  Q3={q3:.4f}  下界={lower:.4f}  上界={upper:.4f}")
    print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / len(df):.2%}）" if len(df) else "数据为空。")
    if outliers.empty:
        print("未检测到异常值。")
        return
    print(outliers.head(ctx.preview_rows).to_string(index=False))
    _offer_save(ctx, "IQR异常值检测", outliers)


def _handle_outliers(ctx):
    df = ctx.current_df()
    numeric = analysis.numeric_columns(df)
    if not numeric:
        raise ValueError("当前数据中没有数值字段。")
    column = ask_column("请选择数值字段", numeric)
    method = ask_choice("请选择异常值检测方法", [("iqr", "IQR 四分位距方法"),
                                                 ("zscore", "Z-score 方法")])
    threshold = 3.0
    if method == "zscore":
        threshold = ask_float("请输入 Z-score 阈值（大于0，常用值 3）", minimum=0.0, default=3.0)
    action = ask_choice("请选择处理方式", [
        ("mark", "仅标记异常值（新增标记列）"),
        ("replace", "替换为边界值（截断）"),
    ])
    result = data_processor.handle_outliers(df, column, method=method, action=action,
                                            zscore_threshold=threshold)
    flag_column = f"{column}_异常标记"
    print(f"检测到异常值 {int(result[flag_column].sum())} 条。")
    _offer_apply(ctx, "异常值处理", result)


# ---------------------------------------------------------------------------
# 4. Statistical analysis
# ---------------------------------------------------------------------------

def menu_analysis(ctx):
    run_menu("统计分析", [
        ("描述性统计", lambda: _descriptive(ctx)),
        ("数值字段频数分布（等宽/等频分箱）", lambda: _distribution(ctx)),
        ("字段间相关系数（Pearson / Spearman）", lambda: _correlation(ctx)),
    ])


def _print_stats(column, stats):
    print(f"\n字段：{column}")
    if "mean" in stats:
        print(f"  均值：{stats['mean']:.4f}")
        print(f"  中位数：{stats['median']:.4f}")
        print(f"  标准差：{stats['std']:.4f}")
        print(f"  极差：{stats['range']:.4f}")
        print(f"  四分位数：25% = {stats['quartiles']['25%']:.4f}，75% = {stats['quartiles']['75%']:.4f}")
        return
    print(f"  唯一值数量：{stats['unique_count']}")
    print(f"  众数：{stats['mode']}")
    keys = list(stats["counts"].keys())
    table = pd.DataFrame({
        "取值": keys,
        "频数": [stats["counts"][k] for k in keys],
        "频率": [f"{stats['frequencies'][k]:.2%}" for k in keys],
    })
    print(table.to_string(index=False))


def _descriptive(ctx):
    df = ctx.current_df()
    if ask_yes_no("是否对全部字段计算描述性统计", default=True):
        targets = list(df.columns)
    else:
        targets = [ask_column("请选择字段", list(df.columns))]
    results = {}
    for column in targets:
        stats = analysis.get_descriptive_stats(df, column)
        results[str(column)] = stats
        _print_stats(column, stats)
    _offer_save(ctx, "描述性统计", results)


def _distribution(ctx):
    df = ctx.current_df()
    numeric = analysis.numeric_columns(df)
    if not numeric:
        raise ValueError("当前数据中没有数值字段。")
    column = ask_column("请选择数值字段", numeric)
    method = ask_choice("请选择分箱方式", [("width", "等宽分箱"), ("frequency", "等频分箱")])
    bins = ask_int("请输入分箱数量（2-100）", 2, 100, default=10)
    table = analysis.frequency_distribution(df, column, bins=bins, method=method)
    print(table.to_string(index=False))
    _offer_save(ctx, "频数分布", table)


def _correlation(ctx):
    df = ctx.current_df()
    numeric = analysis.numeric_columns(df)
    if len(numeric) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    method = ask_choice("请选择相关系数方法", [("pearson", "Pearson 线性相关"),
                                                ("spearman", "Spearman 秩相关")])
    use_all = ask_yes_no("是否使用全部数值字段", default=True)
    columns = None if use_all else ask_columns("请选择至少两个数值字段", numeric)
    matrix = analysis.correlation_matrix(df, columns, method=method)
    print(matrix.round(4).to_string())
    table = matrix.rename_axis("字段").reset_index()
    _offer_save(ctx, f"相关系数({method})", table)


# ---------------------------------------------------------------------------
# 5. Data splitting and export
# ---------------------------------------------------------------------------

def menu_export(ctx):
    run_menu("数据拆分与导出", [
        ("按字段拆分预览", lambda: _split_preview(ctx)),
        ("拆分导出为多工作表 Excel 文件", lambda: _export_split_excel(ctx)),
        ("拆分批量导出为 CSV 文件", lambda: _export_split_csv(ctx)),
        ("导出当前数据为单个 Excel 文件", lambda: _export_single_excel(ctx)),
    ])


def _ask_formatter(ctx):
    if not ctx.format_rules:
        return None
    if not ask_yes_no(f"是否应用已登记的 {len(ctx.format_rules)} 条格式规则到导出数据", default=True):
        return None
    rules = list(ctx.format_rules)
    return lambda frame: data_processor.apply_rules(frame, rules)


def _split_preview(ctx):
    df = ctx.current_df()
    column = ask_column("请选择用于拆分的分类字段", list(df.columns))
    parts = exporter.split_by_column(df, column)
    summary = pd.DataFrame([{"分组值": key, "记录数": len(part)} for key, part in parts.items()])
    print(f"字段 {column} 共拆分为 {len(parts)} 组：")
    print(summary.to_string(index=False))


def _export_split_excel(ctx):
    df = ctx.current_df()
    column = ask_column("请选择用于拆分的分类字段", list(df.columns))
    parts = exporter.split_by_column(df, column)
    path = ask_text("请输入导出文件路径", default="output/拆分结果.xlsx")
    formatter = _ask_formatter(ctx)
    mapping = exporter.export_split_excel(parts, path, formatter)
    print("导出完成，工作表对应关系：")
    for original, sheet in mapping:
        print(f"  {original} -> 工作表 {sheet}")


def _export_split_csv(ctx):
    df = ctx.current_df()
    column = ask_column("请选择用于拆分的分类字段", list(df.columns))
    parts = exporter.split_by_column(df, column)
    directory = ask_text("请输入导出目录", default="output/csv")
    delimiter = ask_choice("请选择CSV分隔符", DELIMITERS)
    encoding = ask_choice("请选择文件编码", ENCODINGS)
    formatter = _ask_formatter(ctx)
    paths = exporter.export_split_csv(parts, directory, delimiter=delimiter,
                                      encoding=encoding, formatter=formatter)
    print(f"已导出 {len(paths)} 个CSV文件：")
    for path in paths:
        print(f"  {path}")


def _export_single_excel(ctx):
    df = ctx.current_df()
    path = ask_text("请输入导出文件路径", default="output/当前数据.xlsx")
    formatter = _ask_formatter(ctx)
    written = exporter.export_excel(df, path, formatter)
    print(f"已导出到：{written}")


# ---------------------------------------------------------------------------
# 6. History
# ---------------------------------------------------------------------------

def menu_history(ctx):
    run_menu("历史记录", [
        ("查看历史记录列表", lambda: _list_history(ctx)),
        ("查看 / 加载某条历史结果", lambda: _view_history(ctx)),
    ])


def _list_history(ctx):
    records = ctx.history.records
    if not records:
        print("暂无历史记录。")
        return
    table = pd.DataFrame(records, columns=["id", "时间", "操作", "类型", "摘要"])
    print(table.to_string(index=False))


def _view_history(ctx):
    records = ctx.history.records
    if not records:
        print("暂无历史记录。")
        return
    max_id = max(r["id"] for r in records)
    record_id = ask_int("请输入历史记录编号", 1, max_id)
    obj = ctx.history.load(record_id)
    if isinstance(obj, pd.DataFrame):
        print(f"共 {len(obj)} 行，{len(obj.columns)} 列，预览如下：")
        print(obj.head(ctx.preview_rows).to_string(index=False))
        if ctx.active_sheet is not None and ask_yes_no("是否将该结果设为当前工作数据", default=False):
            ctx.set_working(obj)
            print("已更新当前工作数据。")
    else:
        print(json.dumps(obj, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------------------
# Main menu and entry point
# ---------------------------------------------------------------------------

SECTIONS = [menu_data_import, menu_format, menu_cleaning,
            menu_analysis, menu_export, menu_history]


def _print_main_menu():
    print("\n======== 主菜单 ========")
    for number, label in enumerate(MAIN_LABELS, 1):
        print(f"  {number}. {label}")
    print("  0. 退出程序")
    print("  提示：在任意菜单输入 /编号 可直接跳转到对应模块（如 /4），/0 退出。")


def main_menu(ctx):
    pending = None
    while True:
        try:
            if pending is not None:
                choice, pending = pending, None
            else:
                _print_main_menu()
                choice = ask_index("请选择功能编号", len(SECTIONS))
            if choice == 0:
                print("感谢使用，再见！")
                return
            SECTIONS[choice - 1](ctx)
        except JumpRequest as jump:
            pending = jump.target


def run():
    ctx = AppContext()
    print("=== 命令行数据预处理与分析工具 ===")
    try:
        main_menu(ctx)
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
