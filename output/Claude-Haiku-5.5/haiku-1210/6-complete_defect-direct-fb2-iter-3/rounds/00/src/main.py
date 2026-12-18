"""Interactive command-line entry point.

Run from the project root with:  python -m src.main
Global shortcuts at any prompt: /m main menu, /h history, /q quit.
"""

import os
import re

import pandas as pd

from . import analysis
from . import data_processor as dp
from . import exporter
from .cli_utils import (
    BACK,
    NavigateSignal,
    ask,
    ask_choice,
    ask_column,
    ask_columns,
    ask_int,
    ask_path,
    ask_text,
    ask_yes_no,
    error,
    info,
    print_table,
)
from .data_io import DataImportError, list_sheets, preview, read_sheets
from .state import Session

MAIN_OPTIONS = [
    ("import", "数据导入与元数据"),
    ("format", "数据格式操作"),
    ("clean", "数据内容清洗"),
    ("stats", "统计分析"),
    ("export", "数据拆分与导出"),
    ("history", "操作历史记录"),
]

DATE_FORMAT_OPTIONS = [
    ("%Y-%m-%d", "2024-01-31（YYYY-MM-DD）"),
    ("%Y/%m/%d", "2024/01/31（YYYY/MM/DD）"),
    ("%Y年%m月%d日", "2024年01月31日"),
    ("%Y%m%d", "20240131（YYYYMMDD）"),
    ("custom", "自定义格式（strftime 语法）"),
]

DELIMITER_OPTIONS = [
    (",", "逗号 ,"),
    (";", "分号 ;"),
    ("\n", "换行符"),
    (" ", "空格"),
    ("|", "竖线 |"),
    ("custom", "自定义分隔符"),
]


# ------------------------------------------------------------------ helpers

def _require_df(session):
    if session.working_df is None:
        raise ValueError("尚未导入数据，请先执行“数据导入与元数据”中的导入操作。")
    return session.working_df


def _base_name(session):
    if session.file_path:
        name = os.path.splitext(os.path.basename(session.file_path))[0]
        if name:
            return name
    return "数据"


def _ensure_ext(path, ext):
    return path if path.lower().endswith(ext) else path + ext


def _commit(session, operation, summary, result):
    """Preview a result and optionally make it the working data."""
    print_table(result, title=f"【{operation}】结果预览", max_rows=20)
    if ask_yes_no("是否将该结果设为当前工作数据？", default=True):
        session.set_working(result)
        info("已更新当前工作数据。")
    session.add_history(operation, summary, result)
    info("已记录到操作历史。")


def _commit_format(session, operation, summary, result, rule):
    """Preview a formatting result; apply it, keep it only as an export rule, or discard."""
    print_table(result, title=f"【{operation}】结果预览", max_rows=20)
    choice = ask_choice(
        "请选择处理方式",
        [
            ("apply", "替换当前工作数据"),
            ("rule", "仅保存为导出格式规则（不修改当前数据）"),
            ("discard", "放弃本次操作"),
        ],
        allow_back=False,
    )
    if choice == "apply":
        session.set_working(result)
        session.add_history(operation, summary, result)
        info("已更新当前工作数据。")
    elif choice == "rule":
        session.format_rules.append(rule)
        session.add_history(operation, summary + "（已加入导出格式规则）", None)
        info(f"已加入导出格式规则：{dp.describe_rule(rule)}")
    else:
        info("已放弃本次操作。")


def _ask_sheet_selection(sheets):
    while True:
        raw = ask("请输入要导入的工作表编号（多个用逗号分隔，如 1,3；输入 all 表示全部）: ")
        if raw.lower() == "all":
            return list(sheets)
        tokens = [t for t in re.split(r"[,，\s]+", raw) if t]
        if not tokens:
            error("请输入工作表编号。")
            continue
        try:
            indexes = [int(t) for t in tokens]
        except ValueError:
            error("请输入数字编号。")
            continue
        if any(i < 1 or i > len(sheets) for i in indexes):
            error(f"工作表编号必须在 1 到 {len(sheets)} 之间。")
            continue
        chosen = []
        for i in indexes:
            name = sheets[i - 1]
            if name not in chosen:
                chosen.append(name)
        return chosen


def _stats_to_frame(stats):
    if "mean" in stats:
        quartiles = stats["quartiles"]
        rows = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差", stats["std"]),
            ("极差", stats["range"]),
            ("25%分位数", quartiles["25%"]),
            ("75%分位数", quartiles["75%"]),
        ]
        return pd.DataFrame(rows, columns=["指标", "值"])
    rows = [(str(k), v, stats["frequencies"][k]) for k, v in stats["counts"].items()]
    return pd.DataFrame(rows, columns=["取值", "频数", "频率"])


def run_submenu(session, title, actions):
    """actions: list of (key, label, handler(session))."""
    items = [(key, label) for key, label, _ in actions]
    handlers = {key: func for key, _, func in actions}
    while True:
        choice = ask_choice(title, items)
        if choice == BACK:
            return
        try:
            handlers[choice](session)
        except NavigateSignal:
            raise
        except Exception as exc:
            error(f"操作失败：{exc}")


# ------------------------------------------------------ 数据导入与元数据

def op_import_file(session):
    path = ask_path("请输入Excel文件路径（.xlsx/.xls）")
    sheets = list_sheets(path)
    print(f"共发现 {len(sheets)} 个工作表：")
    for i, name in enumerate(sheets, 1):
        print(f"  {i}. {name}")
    chosen = _ask_sheet_selection(sheets)
    data = read_sheets(path, chosen)

    if len(chosen) == 1:
        name = chosen[0]
        working = data[name]
        current = name
    else:
        frames = []
        for name in chosen:
            frame = data[name].copy()
            frame.insert(0, "来源工作表", name)
            frames.append(frame)
        working = pd.concat(frames, ignore_index=True, sort=False)
        current = "合并数据"

    session.load_workbook(path, data, working, current)
    info(f"导入成功：{len(session.working_df)} 行，{session.working_df.shape[1]} 列。")
    print_table(analysis.field_metadata(session.working_df), title="字段元数据")


def op_metadata(session):
    df = _require_df(session)
    meta = analysis.field_metadata(df)
    meta["缺失比例"] = meta["缺失比例"].map(lambda x: f"{x:.2%}")
    print(f"记录数：{len(df)}，字段数：{df.shape[1]}")
    print_table(meta, title="字段元数据", max_rows=200)


def op_preview(session):
    df = _require_df(session)
    n = ask_int("请输入预览行数", 1, 1000, default=session.preview_rows)
    session.preview_rows = n
    print_table(preview(df, n), title=f"前 {n} 行数据", max_rows=n)


def op_switch_sheet(session):
    if not session.workbook:
        raise ValueError("尚未导入数据。")
    names = list(session.workbook)
    print("已导入的工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    idx = ask_int("请输入要切换的工作表编号", 1, len(names))
    session.switch_sheet(names[idx - 1])
    info(f"已切换到工作表“{names[idx - 1]}”，当前数据已重置为该表原始内容。")


def op_reset(session):
    session.reset_working()
    info("已恢复为原始数据。")


# ------------------------------------------------------ 数据格式操作

def op_row_to_column(session):
    df = _require_df(session)
    key = ask_column(df, "请选择聚合键字段（编号或名称）: ")
    value = ask_column(df, "请选择需要合并的值字段（编号或名称）: ")
    delimiter = ask_choice("请选择分隔符", DELIMITER_OPTIONS, allow_back=False)
    if delimiter == "custom":
        delimiter = ask_text("请输入自定义分隔符")
    connector = ask_text("请输入连接符（可留空）", allow_empty=True)
    prefix = ask_text("请输入前缀文本（可留空）", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可留空）", allow_empty=True)

    result = dp.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    summary = f"聚合键={key}，值字段={value}，分隔符={delimiter!r}"
    _commit(session, "行转列", summary, result)


def op_column_to_row(session):
    df = _require_df(session)
    cols = ask_columns(df, "请选择需要转换为行的字段（可多选，如 1,2,3 或 all）: ")
    id_col = ask_column(df, "请选择标识字段（可留空跳过）: ", allow_empty=True)
    mark = ask_choice(
        "文本标记方式",
        [("none", "不加标记"), ("single", "单引号 '"), ("double", "双引号 \"")],
        allow_back=False,
    )
    prefix = ask_text("请输入前缀文本（可留空）", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可留空）", allow_empty=True)
    connector = ask_text("请输入连接符（可留空）", allow_empty=True)

    result = dp.column_to_row(df, cols, id_col, mark, prefix, suffix, connector)
    summary = f"转换字段={cols}，标识字段={id_col}，标记={mark}"
    _commit(session, "列转行", summary, result)


def op_enum_replace(session):
    df = _require_df(session)
    path = ask_path("请输入映射表文件路径（.csv/.xlsx/.xls，第1列原值，第2列新值）")
    col = ask_column(df, "请选择需要替换的字段（编号或名称）: ")
    mapping = dp.load_mapping_file(path)
    info(f"已读取 {len(mapping)} 条映射关系。")
    result = dp.replace_enum_values(df, col, mapping)
    rule = {"type": "mapping", "column": col, "mapping": mapping}
    _commit_format(session, "枚举值替换", f"字段={col}，映射表={path}", result, rule)


def op_numeric_format(session):
    df = _require_df(session)
    col = ask_column(df, "请选择需要格式化的数值字段（编号或名称）: ", numeric=True)
    decimals = ask_int("请输入小数位数（0-10）", 0, 10, default=2)
    mode = ask_choice("数值格式类型", list(dp.NUMERIC_MODES.items()), allow_back=False)
    result = dp.format_numeric(df, col, decimals, mode)
    rule = {"type": "numeric", "column": col, "decimals": decimals, "mode": mode}
    _commit_format(session, "数值格式化", f"字段={col}，{decimals}位，{mode}", result, rule)


def op_date_format(session):
    df = _require_df(session)
    col = ask_column(df, "请选择需要标准化的日期字段（编号或名称）: ")
    fmt = ask_choice("日期输出格式", DATE_FORMAT_OPTIONS, allow_back=False)
    if fmt == "custom":
        while True:
            fmt = ask_text("请输入日期格式（如 %d/%m/%Y）")
            if "%" in fmt:
                break
            error("日期格式必须包含以 % 开头的格式符。")
    result = dp.standardize_dates(df, col, fmt)
    rule = {"type": "date", "column": col, "fmt": fmt}
    _commit_format(session, "日期标准化", f"字段={col}，格式={fmt}", result, rule)


def op_string_process(session):
    df = _require_df(session)
    col = ask_column(df, "请选择需要处理的字段（编号或名称）: ")
    mode = ask_choice("字符串处理方式", list(dp.STRING_MODES.items()), allow_back=False)
    result = dp.string_process(df, col, mode)
    rule = {"type": "string", "column": col, "mode": mode}
    _commit_format(session, "字符串处理", f"字段={col}，{mode}", result, rule)


def op_manage_rules(session):
    if not session.format_rules:
        info("当前没有导出格式规则。")
        return
    print("当前导出格式规则：")
    for i, rule in enumerate(session.format_rules, 1):
        print(f"  {i}. {dp.describe_rule(rule)}")
    choice = ask_choice("规则管理", [("keep", "保留规则"), ("clear", "清空所有规则")],
                        allow_back=False)
    if choice == "clear":
        session.format_rules.clear()
        info("已清空导出格式规则。")


def format_menu(session):
    run_submenu(session, "数据格式操作", [
        ("row2col", "行转列（聚合）", op_row_to_column),
        ("col2row", "列转行（逐行模式）", op_column_to_row),
        ("enum", "枚举值替换（映射表）", op_enum_replace),
        ("numeric", "数值格式化", op_numeric_format),
        ("date", "日期标准化", op_date_format),
        ("string", "字符串处理", op_string_process),
        ("rules", "查看/清空导出格式规则", op_manage_rules),
    ])


# ------------------------------------------------------ 数据内容清洗

def op_missing_stats(session):
    df = _require_df(session)
    field, record = dp.missing_statistics(df)
    field_show = field.copy()
    field_show["缺失比例"] = field_show["缺失比例"].map(lambda x: f"{x:.2%}")
    print_table(field_show, title="按字段统计缺失值", max_rows=200)
    record_show = record.copy()
    record_show["占比"] = record_show["占比"].map(lambda x: f"{x:.2%}")
    print_table(record_show, title="按记录统计缺失字段数", max_rows=200)
    session.add_history("缺失值统计", f"总缺失单元格={int(field['缺失数量'].sum())}", field)


def op_missing_delete(session):
    df = _require_df(session)
    cols = ask_columns(df, "请选择判断缺失的字段（可多选，all 表示全部，直接回车同 all）: ",
                       allow_empty=True)
    how = ask_choice(
        "删除规则",
        [("any", "任一判断字段缺失即删除该记录"), ("all", "判断字段全部缺失才删除该记录")],
        allow_back=False,
    )
    before = len(df)
    result = dp.delete_missing(df, cols, how)
    info(f"删除前 {before} 行，删除后 {len(result)} 行。")
    _commit(session, "缺失值删除", f"字段={cols or '全部'}，规则={how}", result)


def op_missing_fill(session):
    df = _require_df(session)
    col = ask_column(df, "请选择需要填充的字段（编号或名称）: ")
    missing = int(df[col].isna().sum())
    info(f"字段“{col}”共有 {missing} 个缺失值。")
    method = ask_choice("填充方式", list(dp.FILL_METHODS.items()), allow_back=False)
    result = dp.handle_missing_values_fill(df, col, method)
    _commit(session, "缺失值填充", f"字段={col}，方式={method}", result)


def op_outlier_detect(session):
    df = _require_df(session)
    col = ask_column(df, "请选择数值字段（编号或名称）: ", numeric=True)
    lower, upper = analysis.iqr_bounds(df, col)
    outliers = analysis.detect_outliers_iqr(df, col)
    info(f"IQR 下界：{lower:.4f}，上界：{upper:.4f}")
    info(f"检测到异常值 {len(outliers)} 条（占比 {len(outliers) / len(df):.2%}）。")
    if not outliers.empty:
        print_table(outliers, title="异常值记录", max_rows=20)
    session.add_history("异常值检测", f"字段={col}，异常值数={len(outliers)}", outliers)


def op_outlier_handle(session):
    df = _require_df(session)
    col = ask_column(df, "请选择数值字段（编号或名称）: ", numeric=True)
    action = ask_choice(
        "异常值处理方式",
        [("mark", "标记异常值（新增标记列）"),
         ("clip", "截断为 IQR 边界值"),
         ("missing", "替换为缺失值")],
        allow_back=False,
    )
    result = dp.handle_outliers(df, col, action)
    _commit(session, "异常值处理", f"字段={col}，方式={action}", result)


def op_zscore(session):
    df = _require_df(session)
    col = ask_column(df, "请选择数值字段（编号或名称）: ", numeric=True)
    result = dp.zscore_normalize(df, col)
    _commit(session, "Z-score标准化", f"字段={col}", result)


def clean_menu(session):
    run_submenu(session, "数据内容清洗", [
        ("stats", "缺失值统计", op_missing_stats),
        ("delete", "缺失值删除", op_missing_delete),
        ("fill", "缺失值填充", op_missing_fill),
        ("detect", "异常值检测（IQR）", op_outlier_detect),
        ("handle", "异常值处理", op_outlier_handle),
        ("zscore", "Z-score 标准化", op_zscore),
    ])


# ------------------------------------------------------ 统计分析

def op_descriptive(session):
    df = _require_df(session)
    col = ask_column(df, "请选择需要统计的字段（编号或名称）: ")
    stats = analysis.get_descriptive_stats(df, col)
    table = _stats_to_frame(stats)
    print_table(table, title=f"字段“{col}”描述性统计", max_rows=500)
    if "mean" not in stats:
        info(f"众数：{stats['mode']}    唯一值个数：{stats['unique_count']}")
    session.add_history("描述性统计", f"字段={col}", table)


def op_frequency(session):
    df = _require_df(session)
    col = ask_column(df, "请选择数值字段（编号或名称）: ", numeric=True)
    bins = ask_int("请输入分箱数量（2-100）", 2, 100, default=10)
    method = ask_choice(
        "分箱方式",
        [("equal_width", "等宽分箱"), ("equal_frequency", "等频分箱")],
        allow_back=False,
    )
    result = analysis.frequency_distribution(df, col, bins, method)
    print_table(result, title=f"字段“{col}”频数分布", max_rows=200)
    session.add_history("频数分布", f"字段={col}，分箱数={bins}，方式={method}", result)


def op_correlation(session):
    df = _require_df(session)
    method = ask_choice(
        "相关系数方法",
        [("pearson", "Pearson 相关系数"), ("spearman", "Spearman 秩相关系数")],
        allow_back=False,
    )
    cols = ask_columns(df, "请选择参与计算的字段（可多选，all 表示全部，回车表示全部数值字段）: ",
                       allow_empty=True)
    result = analysis.correlation_matrix(df, method, cols)
    print_table(result, title=f"{method} 相关系数矩阵", max_rows=200)
    session.add_history("相关系数分析", f"方法={method}", result)


def stats_menu(session):
    run_submenu(session, "统计分析", [
        ("desc", "描述性统计", op_descriptive),
        ("freq", "数值字段频数分布", op_frequency),
        ("corr", "字段相关系数", op_correlation),
    ])


# ------------------------------------------------------ 数据拆分与导出

def op_split_export(session):
    df = _require_df(session)
    col = ask_column(df, "请选择用于拆分的字段（编号或名称）: ")
    n_unique = int(df[col].nunique(dropna=True))
    if n_unique == 0:
        raise ValueError("该字段没有有效取值，无法拆分。")
    if n_unique > 200 and not ask_yes_no(
            f"该字段共有 {n_unique} 个取值，将生成大量文件，是否继续？", default=False):
        info("已取消导出。")
        return
    out_dir = ask_text("请输入输出目录", default="./output")
    base = ask_text("请输入文件名前缀", default=_base_name(session))
    rules = list(session.format_rules)
    use_rules = bool(rules) and ask_yes_no("是否应用已配置的格式规则？", default=True)
    paths = exporter.export_split(df, col, out_dir, base, rules if use_rules else None)
    info(f"共导出 {len(paths)} 个文件：")
    for p in paths:
        print(f"  {p}")
    session.add_history("数据拆分导出", f"字段={col}，文件数={len(paths)}")


def op_export_current(session):
    df = _require_df(session)
    path = _ensure_ext(ask_text("请输入导出文件路径", default="./output/导出结果.xlsx"), ".xlsx")
    sheet = ask_text("请输入工作表名称", default="Sheet1")
    rules = list(session.format_rules)
    use_rules = bool(rules) and ask_yes_no("是否应用已配置的格式规则？", default=True)
    data = dp.apply_format_rules(df, rules) if use_rules else df
    exporter.write_workbook({sheet: data}, path)
    info(f"已导出到：{path}")
    session.add_history("导出当前数据", f"文件={path}")


def export_menu(session):
    run_submenu(session, "数据拆分与导出", [
        ("split", "按字段拆分并导出为多个Excel文件", op_split_export),
        ("current", "导出当前工作数据", op_export_current),
    ])


# ------------------------------------------------------ 操作历史记录

def op_history_list(session):
    if not session.history:
        info("暂无历史记录。")
        return
    rows = [{
        "编号": e.id,
        "时间": e.time,
        "操作": e.operation,
        "摘要": e.summary,
        "含结果表": "是" if e.result is not None else "否",
    } for e in session.history]
    print_table(pd.DataFrame(rows), title="操作历史", max_rows=500)


def op_history_view(session):
    if not session.history:
        info("暂无历史记录。")
        return
    entry_id = ask_int("请输入历史记录编号", 1)
    entry = session.find_history(entry_id)
    if entry is None:
        error(f"未找到编号为 {entry_id} 的历史记录。")
        return
    info(f"[{entry.id}] {entry.time}  {entry.operation}  {entry.summary}")
    if entry.result is None:
        info("该记录没有结果表。")
    else:
        print_table(entry.result, title="历史结果", max_rows=50)


def op_history_save(session):
    path = _ensure_ext(ask_text("请输入保存路径", default="./history.xlsx"), ".xlsx")
    session.save_history(path)
    info(f"历史记录已保存到：{path}")


def op_history_load(session):
    path = ask_path("请输入历史记录文件路径（.xlsx）")
    count = session.load_history(path)
    info(f"已加载 {count} 条历史记录。")


def op_history_export(session):
    if not session.history:
        info("暂无历史记录。")
        return
    entry_id = ask_int("请输入要导出的历史记录编号", 1)
    entry = session.find_history(entry_id)
    if entry is None:
        error(f"未找到编号为 {entry_id} 的历史记录。")
        return
    if entry.result is None:
        raise ValueError("该历史记录没有可导出的结果表。")
    path = _ensure_ext(
        ask_text("请输入导出路径", default=f"./output/历史结果_{entry_id}.xlsx"), ".xlsx")
    exporter.write_workbook({"历史结果": entry.result}, path)
    info(f"已导出到：{path}")


def history_menu(session):
    run_submenu(session, "操作历史记录", [
        ("list", "查看历史记录列表", op_history_list),
        ("view", "查看某条历史结果", op_history_view),
        ("save", "保存历史记录到文件", op_history_save),
        ("load", "从文件加载历史记录", op_history_load),
        ("export", "导出某条结果为Excel", op_history_export),
    ])


# ------------------------------------------------------ 数据导入菜单与主循环

def import_menu(session):
    run_submenu(session, "数据导入与元数据", [
        ("file", "导入Excel文件（选择工作表）", op_import_file),
        ("meta", "查看字段元数据", op_metadata),
        ("preview", "数据预览", op_preview),
        ("switch", "切换工作表", op_switch_sheet),
        ("reset", "恢复为原始数据", op_reset),
    ])


MENU_HANDLERS = {
    "import": import_menu,
    "format": format_menu,
    "clean": clean_menu,
    "stats": stats_menu,
    "export": export_menu,
    "history": history_menu,
}


def run():
    session = Session()
    print("==== 数据预处理与分析工具 ====")
    print("提示：在任意输入处可输入 /m 返回主菜单，/h 打开历史记录，/q 退出程序。")
    pending = None
    while True:
        try:
            if pending == "history":
                pending = None
                history_menu(session)
                continue
            choice = ask_choice("主菜单", MAIN_OPTIONS, back_label="退出程序")
            if choice == BACK:
                break
            MENU_HANDLERS[choice](session)
        except NavigateSignal as nav:
            if nav.target == "quit":
                break
            pending = "history" if nav.target == "history" else None
        except KeyboardInterrupt:
            print()
            break
        except Exception as exc:
            error(f"操作失败：{exc}")
    print("感谢使用，再见！")


if __name__ == "__main__":
    run()
</antml>
