"""Interactive command-line menus and workflow orchestration."""
import os
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd

from src import analysis, data_io
from src import data_processor as dp
from src import splitter
from src.state import HistoryManager, load_dataframe
from src.utils import (
    BackToMain,
    JumpTo,
    NAV_HINT,
    ask_int,
    ask_value,
    ask_yes_no,
    choose_item,
    choose_items,
    print_error,
    print_info,
    print_title,
    read_menu_choice,
)

DATE_FORMAT_OPTIONS = [
    ("YYYY-MM-DD", "%Y-%m-%d"),
    ("YYYY/MM/DD", "%Y/%m/%d"),
    ("YYYY年MM月DD日", "%Y年%m月%d日"),
    ("YYYYMMDD", "%Y%m%d"),
    ("自定义格式", None),
]
DELIMITER_OPTIONS = [
    ("逗号 ,", ","),
    ("分号 ;", ";"),
    ("空格", " "),
    ("换行符", "\n"),
    ("竖线 |", "|"),
    ("自定义", None),
]
FILL_OPTIONS = [
    ("均值 (mean)", "mean"),
    ("中位数 (median)", "median"),
    ("众数 (mode)", "mode"),
    ("前向填充 (ffill)", "ffill"),
    ("后向填充 (bfill)", "bfill"),
    ("填充为0 (zero)", "zero"),
]
STRING_OPTIONS = [
    ("转大写", "upper"),
    ("转小写", "lower"),
    ("首字母大写", "title"),
    ("去除首尾空格", "strip"),
    ("去除所有空格", "remove_spaces"),
    ("过滤特殊字符", "filter_special"),
]
NUMERIC_MODE_OPTIONS = [
    ("固定小数位", "fixed"),
    ("百分比", "percent"),
    ("科学计数法", "scientific"),
]
QUOTE_OPTIONS = [
    ("不标记", "none"),
    ("单引号 'value'", "single"),
    ('双引号 "value"', "double"),
]
OUTLIER_OPTIONS = [
    ("标记异常值(新增标记列)", "mark"),
    ("中位数替换", "median"),
    ("IQR边界截断", "boundary"),
    ("置为空值", "null"),
]


class Session:
    """Holds the state shared by all menus."""

    def __init__(self) -> None:
        self.workbook_path: Optional[str] = None
        self.sheet_names: List[str] = []
        self.sheets: Dict[str, pd.DataFrame] = {}
        self.active_sheet: Optional[str] = None
        self.export_rules: List[dict] = []
        self.history = HistoryManager()

    def require_df(self) -> pd.DataFrame:
        if self.active_sheet is None or self.active_sheet not in self.sheets:
            raise ValueError("当前没有可用数据，请先在“数据导入”中加载工作表。")
        return self.sheets[self.active_sheet]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _select_option(title: str, labels: List[str]) -> int:
    print_info(title)
    for i, label in enumerate(labels, 1):
        print_info(f"  {i}. {label}")
    return read_menu_choice(list(range(1, len(labels) + 1)), "请输入选项编号: ") - 1


def _select_value(title: str, options: List[Tuple[str, Any]]) -> Any:
    idx = _select_option(title, [label for label, _ in options])
    return options[idx][1]


def _require_workbook(session: Session) -> None:
    if not session.workbook_path:
        raise ValueError("请先选择Excel文件。")


def _numeric_candidates(df: pd.DataFrame) -> List[str]:
    types = data_io.column_types(df)
    return [c for c in df.columns if types[c] == "numerical"]


def _pick_columns(df: pd.DataFrame, prompt: str, numeric_only: bool = False) -> List[str]:
    candidates = _numeric_candidates(df) if numeric_only else list(df.columns)
    return choose_items(candidates, prompt, multiple=True, allow_all=True)


def _pick_one_numeric(df: pd.DataFrame, prompt: str) -> str:
    candidates = _numeric_candidates(df)
    if not candidates:
        raise ValueError("当前数据没有数值型字段。")
    return choose_item(candidates, prompt)


def _offer_rule(session: Session, rule: dict) -> None:
    if ask_yes_no("是否将该格式化规则加入导出规则集？(y/n): "):
        session.export_rules.append(rule)
        print_info(f"已加入导出规则集，当前共 {len(session.export_rules)} 条规则。")


def apply_result(session: Session, result: pd.DataFrame, operation: str,
                 description: str, confirm: bool = False) -> None:
    """Record a result in history and update the active worksheet data."""
    session.history.add(operation, description, data=result)
    if confirm:
        print_info("处理结果预览:")
        print_info(result.head(10).to_string())
        if not ask_yes_no("是否用处理结果替换当前工作表数据？(y/n): "):
            print_info("已保留原数据；结果已记入历史记录，可在“历史记录”中查看或保存。")
            return
    session.sheets[session.active_sheet] = result.reset_index(drop=True)
    print_info(f"当前工作表已更新，共 {result.shape[0]} 行 {result.shape[1]} 列。")


def _ask_delimiter() -> str:
    value = _select_value("请选择分隔符:", DELIMITER_OPTIONS)
    if value is None:
        custom = ask_value("请输入自定义分隔符: ")
        if not custom:
            raise ValueError("自定义分隔符不能为空。")
        return custom
    return value


def _print_stats(stats: dict) -> None:
    for key, value in stats.items():
        if isinstance(value, dict):
            print_info(f"{key}:")
            for sub_key, sub_value in value.items():
                print_info(f"  {sub_key}: {sub_value}")
        else:
            print_info(f"{key}: {value}")


def _stats_frame(stats: dict) -> pd.DataFrame:
    rows = []
    for key, value in stats.items():
        if isinstance(value, dict):
            for sub_key, sub_value in value.items():
                rows.append((f"{key}[{sub_key}]", sub_value))
        else:
            rows.append((key, value))
    return pd.DataFrame(rows, columns=["指标", "值"])


# ---------------------------------------------------------------------------
# 1. Data import
# ---------------------------------------------------------------------------

def action_open_file(session: Session) -> None:
    raw = ask_value("请输入Excel文件路径(.xlsx/.xls): ")
    path = data_io.validate_excel_path(raw)
    names = data_io.list_sheet_names(path)
    if not names:
        raise ValueError("该文件中没有工作表。")
    session.workbook_path = path
    session.sheet_names = names
    session.sheets = {}
    session.active_sheet = None
    print_info(f"文件读取成功，共 {len(names)} 个工作表:")
    for i, name in enumerate(names, 1):
        print_info(f"  {i}. {name}")
    session.history.add("文件读取", f"读取文件 {os.path.basename(path)}，工作表 {len(names)} 个")


def action_load_one(session: Session) -> None:
    _require_workbook(session)
    name = choose_item(session.sheet_names, "请选择要加载的工作表(输入编号或名称): ")
    df = data_io.load_sheet(session.workbook_path, name)
    session.sheets[name] = df
    session.active_sheet = name
    print_info(f"已加载工作表 '{name}'，{df.shape[0]} 行 {df.shape[1]} 列。")
    session.history.add("数据导入", f"加载工作表 '{name}'", data=df)


def action_load_many(session: Session) -> None:
    _require_workbook(session)
    names = choose_items(session.sheet_names, "请选择要批量加载的工作表(可多选，all为全部): ",
                         multiple=True, allow_all=True)
    for name in names:
        session.sheets[name] = data_io.load_sheet(session.workbook_path, name)
        print_info(f"已加载工作表 '{name}'，{session.sheets[name].shape[0]} 行 "
                   f"{session.sheets[name].shape[1]} 列。")
    session.active_sheet = names[0]
    session.history.add("批量导入", f"加载工作表: {', '.join(names)}")


def action_switch_sheet(session: Session) -> None:
    loaded = list(session.sheets)
    if not loaded:
        raise ValueError("尚未加载任何工作表。")
    session.active_sheet = choose_item(loaded, "请选择要设为当前工作表的编号或名称: ")
    print_info(f"当前工作表已切换为 '{session.active_sheet}'。")


def action_metadata(session: Session) -> None:
    df = session.require_df()
    meta = data_io.get_metadata(df)
    print_info(f"工作表 '{session.active_sheet}': {df.shape[0]} 行 {df.shape[1]} 列")
    print_info(meta.to_string(index=False))
    session.history.add("元数据查看", f"工作表 '{session.active_sheet}' 元数据", data=meta)


def action_preview(session: Session) -> None:
    df = session.require_df()
    n = ask_int("请输入预览行数(1-100，默认5): ", 1, 100, default=5)
    print_info(data_io.preview(df, n).to_string())


def import_menu(session: Session) -> None:
    run_submenu("一、数据导入", [
        ("选择Excel文件并识别工作表", action_open_file),
        ("加载单个工作表", action_load_one),
        ("批量加载多个工作表", action_load_many),
        ("切换当前工作表", action_switch_sheet),
        ("查看数据元数据", action_metadata),
        ("数据预览", action_preview),
    ], session)


# ---------------------------------------------------------------------------
# 2. Data format operations
# ---------------------------------------------------------------------------

def action_row_to_column(session: Session) -> None:
    df = session.require_df()
    key = choose_item(list(df.columns), "请选择聚合关键字段(Key): ")
    value = choose_item([c for c in df.columns if c != key], "请选择值字段: ")
    delimiter = _ask_delimiter()
    connector = ask_value("请输入前缀与值之间的连接符(可留空): ")
    prefix = ask_value("请输入前缀文本(可留空): ")
    suffix = ask_value("请输入后缀文本(可留空): ")
    result = dp.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    apply_result(session, result, "行转列",
                 f"按 {key} 聚合 {value}，分隔符={delimiter!r}", confirm=True)


def action_column_to_row(session: Session) -> None:
    df = session.require_df()
    ids = choose_items(list(df.columns), "请选择保留的标识列(可多选，直接回车表示不保留): ",
                       multiple=True, allow_empty=True)
    value_candidates = [c for c in df.columns if c not in ids]
    values = choose_items(value_candidates, "请选择需要转为行的字段(可多选，all为全部): ",
                          multiple=True, allow_all=True)
    quote = _select_value("请选择文本标记方式(逐行模式):", QUOTE_OPTIONS)
    connector = ask_value("请输入前缀与值之间的连接符(可留空): ")
    prefix = ask_value("请输入前缀文本(可留空): ")
    suffix = ask_value("请输入后缀文本(可留空): ")
    result = dp.column_to_row(df, ids, values, quote_mode=quote, prefix=prefix,
                              suffix=suffix, connector=connector)
    apply_result(session, result, "列转行",
                 f"标识列 {ids}，转换字段 {values}，标记方式={quote}", confirm=True)


def action_enum_replace(session: Session) -> None:
    df = session.require_df()
    column = choose_item(list(df.columns), "请选择需要替换枚举值的字段: ")
    path = ask_value("请输入映射文件路径(csv/xlsx，第一列为原值，第二列为新值): ")
    mapping = dp.load_mapping_file(path)
    result = dp.replace_enum(df, column, mapping)
    apply_result(session, result, "枚举值替换", f"字段 {column}，映射 {len(mapping)} 条")
    _offer_rule(session, {"type": "enum", "column": column, "mapping": mapping})


def action_numeric_format(session: Session) -> None:
    df = session.require_df()
    cols = _pick_columns(df, "请选择需要格式化的数值字段(可多选，all为全部数值字段): ",
                         numeric_only=True)
    decimals = ask_int("请输入小数位数(0-10，默认2): ", 0, 10, default=2)
    mode = _select_value("请选择数值格式化方式:", NUMERIC_MODE_OPTIONS)
    result = dp.format_numeric(df, cols, decimals, mode)
    apply_result(session, result, "数值格式化", f"字段 {cols}，方式={mode}，小数位={decimals}")
    _offer_rule(session, {"type": "numeric", "columns": cols, "decimals": decimals, "mode": mode})


def action_date_format(session: Session) -> None:
    df = session.require_df()
    cols = _pick_columns(df, "请选择日期字段(可多选，all为全部字段): ")
    fmt = _select_value("请选择日期输出格式:", DATE_FORMAT_OPTIONS)
    if fmt is None:
        fmt = ask_value("请输入自定义日期格式(如 %Y-%m-%d): ")
        if not fmt:
            raise ValueError("日期格式不能为空。")
    result = dp.standardize_dates(df, cols, fmt)
    apply_result(session, result, "日期标准化", f"字段 {cols}，格式={fmt}")
    _offer_rule(session, {"type": "date", "columns": cols, "format": fmt})


def action_string_process(session: Session) -> None:
    df = session.require_df()
    cols = _pick_columns(df, "请选择需要处理的字段(可多选，all为全部字段): ")
    mode = _select_value("请选择字符串处理方式:", STRING_OPTIONS)
    result = dp.process_strings(df, cols, mode)
    apply_result(session, result, "字符串处理", f"字段 {cols}，方式={mode}")
    _offer_rule(session, {"type": "string", "columns": cols, "mode": mode})


def format_menu(session: Session) -> None:
    run_submenu("二、数据格式操作", [
        ("行转列(聚合)", action_row_to_column),
        ("列转行(逐行模式)", action_column_to_row),
        ("枚举值替换(映射表)", action_enum_replace),
        ("数值格式化", action_numeric_format),
        ("日期标准化", action_date_format),
        ("字符串处理", action_string_process),
    ], session)


# ---------------------------------------------------------------------------
# 3. Data content cleaning
# ---------------------------------------------------------------------------

def action_missing_stats(session: Session) -> None:
    df = session.require_df()
    field_df, record_df = dp.missing_statistics(df)
    print_info("按字段统计缺失值:")
    print_info(field_df.to_string(index=False))
    print_info("按记录统计缺失值:")
    print_info(record_df.to_string(index=False))
    session.history.add("缺失值统计", f"工作表 '{session.active_sheet}' 缺失值统计", data=field_df)


def action_delete_missing(session: Session) -> None:
    df = session.require_df()
    mode = _select_value("请选择删除方式:", [
        ("任意字段缺失则删除该记录", "any"),
        ("仅指定字段缺失时删除", "subset"),
    ])
    subset = None
    if mode == "subset":
        subset = choose_items(list(df.columns), "请选择判断缺失的字段(可多选，all为全部): ",
                              multiple=True, allow_all=True)
    result = dp.delete_missing_rows(df, subset)
    removed = len(df) - len(result)
    apply_result(session, result, "删除缺失值", f"删除 {removed} 条含缺失值的记录", confirm=True)


def action_fill_missing(session: Session) -> None:
    df = session.require_df()
    column = choose_item(list(df.columns), "请选择需要填充缺失值的字段: ")
    method = _select_value("请选择填充方式:", FILL_OPTIONS)
    result = dp.handle_missing_values_fill(df, column, method)
    apply_result(session, result, "缺失值填充", f"字段 {column}，方式={method}")


def action_iqr_detect(session: Session) -> None:
    df = session.require_df()
    column = _pick_one_numeric(df, "请选择需要检测异常值的数值字段: ")
    lower, upper = analysis.iqr_bounds(df, column)
    outliers = analysis.detect_outliers_iqr(df, column)
    print_info(f"IQR异常值边界: 下界={lower:.4f}，上界={upper:.4f}")
    print_info(f"异常值记录数: {len(outliers)}")
    if not outliers.empty:
        print_info(outliers.head(50).to_string())
    session.history.add("IQR异常值检测",
                        f"字段 {column}，边界[{lower:.4f}, {upper:.4f}]，异常 {len(outliers)} 条",
                        data=outliers)


def action_zscore(session: Session) -> None:
    df = session.require_df()
    column = _pick_one_numeric(df, "请选择需要Z-score标准化的数值字段: ")
    result = analysis.zscore_normalize(df, column)
    apply_result(session, result, "Z-score标准化", f"字段 {column}，新增列 {column}_zscore")


def action_outlier_handle(session: Session) -> None:
    df = session.require_df()
    column = _pick_one_numeric(df, "请选择需要处理异常值的数值字段: ")
    mode = _select_value("请选择异常值处理方式:", OUTLIER_OPTIONS)
    if mode == "mark":
        result = analysis.mark_outliers(df, column)
    else:
        result = analysis.replace_outliers(df, column, strategy=mode)
    apply_result(session, result, "异常值处理", f"字段 {column}，方式={mode}")


def clean_menu(session: Session) -> None:
    run_submenu("三、数据内容清洗", [
        ("缺失值统计", action_missing_stats),
        ("删除缺失值", action_delete_missing),
        ("缺失值填充", action_fill_missing),
        ("IQR异常值检测", action_iqr_detect),
        ("Z-score标准化", action_zscore),
        ("异常值标记/替换", action_outlier_handle),
    ], session)


# ---------------------------------------------------------------------------
# 4. Statistical analysis
# ---------------------------------------------------------------------------

def action_descriptive(session: Session) -> None:
    df = session.require_df()
    column = choose_item(list(df.columns), "请选择需要统计的字段: ")
    stats = analysis.get_descriptive_stats(df, column)
    print_info(f"字段 '{column}' 描述性统计:")
    _print_stats(stats)
    session.history.add("描述性统计", f"字段 {column}", data=_stats_frame(stats))


def action_frequency(session: Session) -> None:
    df = session.require_df()
    column = _pick_one_numeric(df, "请选择需要分布分析的数值字段: ")
    bins = ask_int("请输入分箱数(1-100，默认10): ", 1, 100, default=10)
    method = _select_value("请选择分箱方式:", [
        ("等宽分箱", "width"),
        ("等频分箱", "frequency"),
    ])
    table = analysis.frequency_distribution(df, column, bins, method)
    print_info(table.to_string(index=False))
    session.history.add("频数分布", f"字段 {column}，{bins} 箱，方式={method}", data=table)


def action_correlation(session: Session) -> None:
    df = session.require_df()
    candidates = _numeric_candidates(df)
    if len(candidates) < 2:
        raise ValueError("数据中数值型字段不足两个，无法计算相关系数。")
    cols = choose_items(candidates, "请选择需要计算相关系数的数值字段(可多选，all为全部): ",
                        multiple=True, allow_all=True)
    if len(cols) < 2:
        raise ValueError("至少需要选择两个数值字段。")
    method = _select_value("请选择相关系数方法:", [
        ("Pearson", "pearson"),
        ("Spearman", "spearman"),
    ])
    matrix = analysis.correlation_matrix(df, cols, method)
    print_info(matrix.to_string())
    session.history.add("相关系数", f"字段 {cols}，方法={method}",
                        data=matrix.rename_axis("字段").reset_index())


def stats_menu(session: Session) -> None:
    run_submenu("四、统计分析", [
        ("描述性统计", action_descriptive),
        ("频数分布(分箱)", action_frequency),
        ("相关系数矩阵", action_correlation),
    ], session)


# ---------------------------------------------------------------------------
# 5. Data splitting and export
# ---------------------------------------------------------------------------

def action_split_export(session: Session) -> None:
    df = session.require_df()
    column = choose_item(list(df.columns), "请选择拆分依据字段: ")
    groups = splitter.split_by_column(df, column)
    print_info(f"共拆分为 {len(groups)} 个分组:")
    for key, group in groups.items():
        print_info(f"  {key}: {len(group)} 行")
    mode = _select_value("请选择导出方式:", [
        ("每个分组输出为独立Excel文件", "files"),
        ("所有分组输出到同一工作簿的多个工作表", "workbook"),
    ])
    rules = None
    if session.export_rules and ask_yes_no("是否应用已配置的格式化规则？(y/n): "):
        rules = session.export_rules
    output_dir = ask_value("请输入导出目录(留空默认 output): ") or "output"
    base = ask_value("请输入文件基础名称(留空默认 拆分结果): ") or "拆分结果"
    paths = splitter.export_split(groups, output_dir, base, mode=mode, rules=rules)
    print_info("导出完成，生成文件:")
    for path in paths:
        print_info(f"  {os.path.abspath(path)}")
    session.history.add("数据拆分导出",
                        f"字段 {column}，{len(groups)} 个分组，模式={mode}，文件 {len(paths)} 个")


def action_export_current(session: Session) -> None:
    df = session.require_df()
    path = ask_value("请输入导出文件路径(留空默认 output/导出数据.xlsx): ")
    if not path:
        path = os.path.join("output", "导出数据.xlsx")
    rules = None
    if session.export_rules and ask_yes_no("是否应用已配置的格式化规则？(y/n): "):
        rules = session.export_rules
    saved = splitter.export_dataframe(df, path, sheet_name=session.active_sheet or "数据",
                                      rules=rules)
    print_info(f"已导出到: {os.path.abspath(saved)}")
    session.history.add("导出数据", f"工作表 '{session.active_sheet}' 导出到 {saved}")


def split_menu(session: Session) -> None:
    run_submenu("五、数据拆分与导出", [
        ("按字段拆分并导出", action_split_export),
        ("导出当前数据", action_export_current),
    ], session)


# ---------------------------------------------------------------------------
# 6. History
# ---------------------------------------------------------------------------

def action_show_history(session: Session) -> None:
    lines = session.history.format_entries()
    if not lines:
        print_info("暂无历史记录。")
        return
    for line in lines:
        print_info(line)


def action_save_entry(session: Session) -> None:
    entry_id = ask_int("请输入要保存的历史记录编号: ", 1)
    path = ask_value("请输入保存路径(.xlsx/.csv): ")
    if not path:
        raise ValueError("保存路径不能为空。")
    saved = session.history.save_result(entry_id, path)
    print_info(f"历史结果已保存到: {os.path.abspath(saved)}")


def action_load_result(session: Session) -> None:
    path = ask_value("请输入要加载的结果文件路径(.xlsx/.csv): ").strip('"').strip("'")
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在: {path}")
    df = load_dataframe(path)
    entry_id = session.history.add("加载结果文件", f"加载 {os.path.basename(path)}", data=df)
    print_info(f"结果已加载并记入历史记录(编号 {entry_id})，共 {df.shape[0]} 行 {df.shape[1]} 列。")
    if ask_yes_no("是否将该结果设为当前工作表数据？(y/n): "):
        key = f"历史结果#{entry_id}"
        session.sheets[key] = df.reset_index(drop=True)
        session.active_sheet = key
        print_info(f"当前工作表已切换为 '{key}'。")


def action_export_log(session: Session) -> None:
    path = ask_value("请输入历史日志保存路径(留空默认 output/历史记录.json): ")
    if not path:
        path = os.path.join("output", "历史记录.json")
    saved = session.history.export_log(path)
    print_info(f"历史日志已导出到: {os.path.abspath(saved)}")


def history_menu(session: Session) -> None:
    run_submenu("六、历史记录", [
        ("查看历史记录", action_show_history),
        ("保存某条历史结果到文件", action_save_entry),
        ("加载结果文件", action_load_result),
        ("导出历史日志(JSON)", action_export_log),
    ], session)


# ---------------------------------------------------------------------------
# Menu runner and main loop
# ---------------------------------------------------------------------------

def _run_action(func: Callable[[Session], None], session: Session) -> None:
    try:
        func(session)
    except (BackToMain, JumpTo):
        raise
    except Exception as exc:
        print_error(str(exc) or type(exc).__name__)


def run_submenu(title: str, actions: List[Tuple[str, Callable[[Session], None]]],
                session: Session) -> None:
    """Run a submenu until the user returns to the main menu."""
    while True:
        print_title(title)
        for i, (label, _) in enumerate(actions, 1):
            print(f"{i}. {label}")
        print("0. 返回主菜单")
        print(NAV_HINT)
        choice = read_menu_choice(list(range(0, len(actions) + 1)), "请输入功能编号: ")
        if choice == 0:
            return
        _run_action(actions[choice - 1][1], session)


MAIN_OPTIONS = [
    (1, "数据导入"),
    (2, "数据格式操作"),
    (3, "数据内容清洗"),
    (4, "统计分析"),
    (5, "数据拆分与导出"),
    (6, "历史记录"),
]

SECTIONS: Dict[int, Callable[[Session], None]] = {
    1: import_menu,
    2: format_menu,
    3: clean_menu,
    4: stats_menu,
    5: split_menu,
    6: history_menu,
}


def _print_main_menu() -> None:
    print_title("命令行数据预处理与分析工具 - 主菜单")
    for num, label in MAIN_OPTIONS:
        print(f"{num}. {label}")
    print("0. 退出程序")
    print(NAV_HINT)


def run() -> None:
    """Application main loop."""
    session = Session()
    pending: Optional[int] = None
    try:
        while True:
            try:
                if pending is None:
                    _print_main_menu()
                    choice = read_menu_choice([0] + [n for n, _ in MAIN_OPTIONS],
                                              "请输入功能编号: ")
                else:
                    choice = pending
                    pending = None
                if choice == 0:
                    break
                SECTIONS[choice](session)
            except BackToMain:
                pending = None
            except JumpTo as jump:
                if jump.target in SECTIONS:
                    pending = jump.target
                else:
                    print_error("无效的跳转编号，请输入 @1 至 @6 之间的数字。")
                    pending = None
    except KeyboardInterrupt:
        print("\n程序已中断。")
    print("程序已退出。")
