"""命令行交互层：主菜单、子菜单导航与各功能的交互流程。"""
import os
import re

import pandas as pd

from . import analysis, data_loader, data_processor, exporter
from .state import OperationHistory, export_record, format_record_data
from .utils import (
    AppError,
    ask,
    ask_choice,
    ask_column,
    ask_columns,
    ask_float,
    ask_int,
    ask_text,
    ask_yes_no,
    print_table,
)

EXIT_SIGNAL = "exit"
OUTPUT_DIR = "output"

NUMERIC_MODE_CHOICES = [
    ("decimal", "小数位数（四舍五入）"),
    ("percent", "百分比（如 12.35%）"),
    ("scientific", "科学计数法（如 1.23e+04）"),
]
DATE_FORMAT_CHOICES = [
    ("iso", "ISO 8601（YYYY-MM-DD）"),
    ("%Y/%m/%d", "YYYY/MM/DD"),
    ("%d/%m/%Y", "DD/MM/YYYY"),
    ("%Y年%m月%d日", "YYYY年MM月DD日"),
    ("custom", "自定义格式（strftime 格式字符串）"),
]
STRING_MODE_CHOICES = [
    ("upper", "转为大写"),
    ("lower", "转为小写"),
    ("title", "首字母大写"),
    ("strip", "去除首尾空格"),
    ("no_space", "去除所有空格"),
    ("filter_special", "过滤特殊字符"),
]
DELIMITER_CHOICES = [
    ("auto", "自动识别（逗号/分号/空格/Tab）"),
    (",", "逗号 ,"),
    (";", "分号 ;"),
    (" ", "空格"),
    ("\t", "Tab 制表符"),
    ("，", "中文逗号 ，"),
    ("；", "中文分号 ；"),
]
QUOTE_CHOICES = [
    ("none", "不加文本标记"),
    ("single", "单引号 '文本'"),
    ("double", "双引号 \"文本\""),
]
CSV_DELIMITER_CHOICES = [
    (",", "逗号 ,"),
    (";", "分号 ;"),
    ("\t", "Tab 制表符"),
    ("|", "竖线 |"),
]
CSV_ENCODING_CHOICES = [
    ("utf-8-sig", "utf-8-sig（推荐，Excel 可直接打开）"),
    ("utf-8", "utf-8"),
    ("gbk", "gbk"),
]


class Session:
    """会话状态：当前文件、工作表、工作数据、格式化规则与历史记录。"""

    def __init__(self):
        self.file_path = None
        self.sheet_names = []
        self.sheets = {}
        self.current_sheet = None
        self.df = None
        self.format_rules = {}
        self.history = OperationHistory()

    def require_data(self) -> pd.DataFrame:
        if self.df is None:
            raise AppError("请先在【数据导入】中导入数据。")
        return self.df


# ---------------------------------------------------------------------------
# 通用辅助
# ---------------------------------------------------------------------------

def _strip_path(raw: str) -> str:
    return raw.strip().strip('"').strip("'")


def _choose_value(prompt: str, pairs: list, default=None):
    """从 (值, 标签) 列表中选择，返回值。"""
    index = ask_choice(prompt, [label for _, label in pairs],
                       default=None if default is None else default)
    return pairs[index][0]


def _ask_output_path(prompt: str, default: str):
    path = _strip_path(ask_text(prompt, default=default))
    if os.path.exists(path) and not ask_yes_no(f"文件“{path}”已存在，是否覆盖？", default=False):
        print("已取消写入。")
        return None
    return path


def _offer_save(session: Session, operation: str, summary: str, data) -> None:
    if ask_yes_no("是否将本次结果保存到历史记录？", default=False):
        history_id = session.history.add(operation, summary, data)
        print(f"已保存为历史记录 #{history_id}。")


def _commit_table(session: Session, operation: str, new_df: pd.DataFrame, summary: str) -> None:
    print(f"处理完成：结果共 {len(new_df)} 行、{len(new_df.columns)} 列，预览如下：")
    print_table(new_df.head(20))
    if ask_yes_no("是否将结果应用为当前工作数据？", default=True):
        session.df = new_df.reset_index(drop=True)
        print("已应用为当前工作数据。")
    _offer_save(session, operation, summary, new_df.copy())


def _fmt_num(value) -> str:
    return "无有效数据" if value is None else f"{value:.4f}"


def _print_stats(column, stats: dict) -> None:
    print(f"\n【{column}】")
    if "mean" in stats:
        print(f"  均值: {_fmt_num(stats['mean'])}")
        print(f"  中位数: {_fmt_num(stats['median'])}")
        print(f"  标准差: {_fmt_num(stats['std'])}")
        print(f"  极差: {_fmt_num(stats['range'])}")
        print(f"  25%分位数(Q1): {_fmt_num(stats['quartiles']['25%'])}")
        print(f"  75%分位数(Q3): {_fmt_num(stats['quartiles']['75%'])}")
    else:
        print(f"  唯一值数量: {stats['unique_count']}")
        print(f"  众数: {stats['mode']}")
        counts = stats["counts"]
        table = pd.DataFrame({
            "取值": [str(k) for k in counts],
            "频数": list(counts.values()),
            "频率(%)": [round(f * 100, 2) for f in stats["frequencies"].values()],
        })
        print_table(table.head(50))


# ---------------------------------------------------------------------------
# 数据导入
# ---------------------------------------------------------------------------

def act_select_sheets(session: Session) -> None:
    if not session.file_path:
        raise AppError("请先导入Excel文件。")
    names = session.sheet_names
    print("可选工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    raw = ask_text("请输入要导入的工作表编号或名称（多个用逗号分隔，输入 all 导入全部）")
    if raw.lower() == "all":
        selected = list(names)
    else:
        selected = []
        for token in [t.strip() for t in re.split(r"[,，]+", raw) if t.strip()]:
            if token in names:
                name = token
            elif token.isdigit() and 1 <= int(token) <= len(names):
                name = names[int(token) - 1]
            else:
                raise AppError(f"工作表不存在：{token}")
            if name not in selected:
                selected.append(name)
        if not selected:
            raise AppError("未选择任何工作表。")
    loaded = data_loader.load_sheets(session.file_path, selected)
    session.sheets.update(loaded)
    if len(selected) == 1:
        active = selected[0]
    else:
        active = selected[ask_choice("请选择当前工作表（后续操作基于该表）", selected)]
    session.current_sheet = active
    session.df = session.sheets[active].copy()
    print(f"已导入 {len(selected)} 个工作表，当前工作表：{active}")


def act_load_file(session: Session) -> None:
    path = _strip_path(ask_text("请输入Excel文件路径（.xlsx 或 .xls）"))
    names = data_loader.list_sheet_names(path)
    session.file_path = path
    session.sheet_names = names
    session.sheets = {}
    session.df = None
    session.current_sheet = None
    print(f"文件共包含 {len(names)} 个工作表。")
    act_select_sheets(session)


def act_switch_sheet(session: Session) -> None:
    if not session.sheets:
        raise AppError("尚未导入任何工作表。")
    names = list(session.sheets)
    index = ask_choice("请选择要切换的工作表", names)
    target = names[index]
    if target == session.current_sheet:
        print("该工作表已是当前工作表。")
        return
    if not ask_yes_no("切换将丢弃当前工作数据中的处理结果，是否继续？", default=False):
        print("已取消切换。")
        return
    session.current_sheet = target
    session.df = session.sheets[target].copy()
    print(f"已切换到工作表：{target}")


def act_metadata(session: Session) -> None:
    df = session.require_data()
    print(f"当前工作表：{session.current_sheet}，记录数 {len(df)}，字段数 {len(df.columns)}")
    print_table(data_loader.build_metadata(df))


def act_preview(session: Session) -> None:
    df = session.require_data()
    n = ask_int("请输入预览行数", default=10, min_value=1, max_value=100000)
    print_table(data_loader.preview(df, n))


def act_reset(session: Session) -> None:
    if session.current_sheet is None:
        raise AppError("尚未导入任何工作表。")
    if ask_yes_no("确认恢复为原始数据（丢弃所有处理结果）？", default=False):
        session.df = session.sheets[session.current_sheet].copy()
        print("已恢复为原始数据。")


# ---------------------------------------------------------------------------
# 数据格式操作
# ---------------------------------------------------------------------------

def act_row_to_column(session: Session) -> None:
    df = session.require_data()
    keys = ask_columns(df, "请选择聚合关键字段（多个用逗号分隔）")
    value_col = ask_column(df, "请选择需要转为列的值字段")
    connector = ask_text("请输入中间连接符", default="_")
    prefix = ask_text("请输入前缀（可留空）", default="", allow_empty=True)
    suffix = ask_text("请输入后缀（可留空）", default="", allow_empty=True)
    result = data_processor.row_to_column(df, keys, value_col, connector, prefix, suffix)
    _commit_table(session, "行转列", result,
                  f"关键字段：{', '.join(map(str, keys))}；值字段：{value_col}")


def act_column_to_row(session: Session) -> None:
    df = session.require_data()
    col = ask_column(df, "请选择需要按分隔符拆分为多行的字段")
    delimiter_value = _choose_value("请选择分隔符模式", DELIMITER_CHOICES, default=0)
    delimiter = None if delimiter_value == "auto" else delimiter_value
    quote = _choose_value("请选择文本标记方式", QUOTE_CHOICES, default=0)
    prefix = ask_text("请输入前缀（可留空）", default="", allow_empty=True)
    suffix = ask_text("请输入后缀（可留空）", default="", allow_empty=True)
    connector = None
    if ask_yes_no("是否新增合并文本列（用连接符合并同一记录的拆分结果）？", default=False):
        connector = ask_text("请输入连接符", default=",")
    result = data_processor.split_column_to_rows(
        df, col, delimiter=delimiter, quote=quote, prefix=prefix, suffix=suffix,
        connector=connector)
    _commit_table(session, "列转行", result, f"字段：{col}；拆分后 {len(result)} 行")


def act_mapping(session: Session) -> None:
    df = session.require_data()
    col = ask_column(df, "请选择需要替换枚举值的字段")
    path = _strip_path(ask_text("请输入映射文件路径（csv/xlsx，第一列原值、第二列目标值）"))
    mapping = data_processor.load_mapping_file(path)
    print(f"已读取映射关系 {len(mapping)} 条。")
    keep = ask_yes_no("未在映射表中的值是否保留原值？", default=True)
    result = data_processor.map_values(df, col, mapping, keep_unmapped=keep)
    _commit_table(session, "枚举值替换", result, f"字段：{col}；映射 {len(mapping)} 条")


def act_numeric_format(session: Session) -> None:
    df = session.require_data()
    cols = ask_columns(df, "请选择需要格式化的数值字段", numeric_only=True)
    mode = _choose_value("请选择格式类型", NUMERIC_MODE_CHOICES, default=0)
    decimals = ask_int("请输入小数位数", default=2, min_value=0, max_value=15)
    result = data_processor.format_numeric_columns(df, cols, mode, decimals)
    _commit_table(session, "数值格式化", result,
                  f"字段：{', '.join(map(str, cols))}；格式：{mode}；小数位：{decimals}")


def _ask_date_format() -> str:
    value = _choose_value("请选择日期格式", DATE_FORMAT_CHOICES, default=0)
    if value == "custom":
        return ask_text("请输入 strftime 格式字符串（如 %Y%m%d）")
    return value


def act_date_standardize(session: Session) -> None:
    df = session.require_data()
    col = ask_column(df, "请选择日期字段")
    fmt = _ask_date_format()
    result = data_processor.standardize_dates(df, col, fmt)
    _commit_table(session, "日期标准化", result, f"字段：{col}；格式：{fmt}")


def act_string_process(session: Session) -> None:
    df = session.require_data()
    cols = ask_columns(df, "请选择需要处理的文本字段")
    mode = _choose_value("请选择字符串处理方式", STRING_MODE_CHOICES, default=3)
    result = data_processor.process_strings(df, cols, mode)
    _commit_table(session, "字符串处理", result,
                  f"字段：{', '.join(map(str, cols))}；方式：{mode}")


def act_set_format_rules(session: Session) -> None:
    df = session.require_data()
    rules = {}
    if ask_yes_no("是否配置数值格式化规则（导出时生效）？", default=False):
        cols = ask_columns(df, "请选择数值字段", numeric_only=True)
        rules["numeric_columns"] = cols
        rules["numeric_mode"] = _choose_value("请选择数值格式类型", NUMERIC_MODE_CHOICES, default=0)
        rules["decimals"] = ask_int("请输入小数位数", default=2, min_value=0, max_value=15)
    if ask_yes_no("是否配置日期标准化规则（导出时生效）？", default=False):
        rules["date_columns"] = ask_columns(df, "请选择日期字段")
        rules["date_format"] = _ask_date_format()
    if ask_yes_no("是否配置字符串处理规则（导出时生效）？", default=False):
        rules["string_columns"] = ask_columns(df, "请选择文本字段")
        rules["string_mode"] = _choose_value("请选择字符串处理方式", STRING_MODE_CHOICES, default=3)
    session.format_rules = rules
    print("格式化规则已保存，将在导出时生效。" if rules else "已清空格式化规则。")


# ---------------------------------------------------------------------------
# 数据内容清洗
# ---------------------------------------------------------------------------

def act_missing_stats(session: Session) -> None:
    df = session.require_data()
    print("按字段统计：")
    print_table(data_processor.missing_by_field(df))
    print("按记录统计：")
    for key, value in data_processor.missing_by_record(df).items():
        print(f"  {key}: {value}")


def act_missing_fill(session: Session) -> None:
    df = session.require_data()
    col = ask_column(df, "请选择需要处理缺失值的字段")
    choice = ask_choice("请选择缺失值处理方式",
                        ["删除该字段缺失的记录", "均值填充", "中位数填充", "众数填充", "自定义值填充"],
                        default=0)
    if choice == 4:
        value = ask_text("请输入自定义填充值")
        method = f"custom:{value}"
    else:
        method = ["drop", "mean", "median", "mode"][choice]
    before = int(df[col].isna().sum())
    result = data_processor.handle_missing_values_fill(df, col, method)
    after = int(result[col].isna().sum()) if col in result.columns else 0
    print(f"字段“{col}”缺失数：处理前 {before}，处理后 {after}。")
    _commit_table(session, "缺失值处理", result, f"字段：{col}；方式：{method}")


def act_outlier_detect(session: Session) -> None:
    df = session.require_data()
    col = ask_column(df, "请选择需要检测异常值的数值字段", numeric_only=True)
    values = analysis.to_numeric_series(df[col], str(col)).dropna()
    if values.empty:
        raise AppError("该字段没有有效数值。")
    low, high = analysis.iqr_bounds(values)
    outliers = analysis.detect_outliers_iqr(df, col)
    ratio = len(outliers) / len(values) * 100
    print(f"IQR 下界：{low:.4f}，上界：{high:.4f}")
    print(f"检测到异常值 {len(outliers)} 条（占有效值 {ratio:.2f}%）。")
    if len(outliers) > 0:
        print_table(outliers.head(50))
    _offer_save(session, "异常值检测（IQR）",
                f"字段：{col}；异常值 {len(outliers)} 条", outliers.copy())


def act_outlier_handle(session: Session) -> None:
    df = session.require_data()
    col = ask_column(df, "请选择需要处理异常值的数值字段", numeric_only=True)
    method = _choose_value("请选择异常值检测方法",
                           [("iqr", "IQR（四分位距）"), ("zscore", "Z-score")], default=0)
    threshold = None
    if method == "zscore":
        threshold = ask_float("请输入Z-score阈值", default=3.0, min_value=0.0001)
    action = _choose_value(
        "请选择异常值处理方式",
        [("mark", "仅标记（新增标记列）"),
         ("nan", "替换为空值"),
         ("clip", "截断到边界值"),
         ("median", "替换为中位数"),
         ("remove", "删除异常记录")],
        default=0)
    result = data_processor.handle_outliers(df, col, method, action, threshold)
    _commit_table(session, "异常值处理", result,
                  f"字段：{col}；检测：{method}；处理：{action}")


def act_zscore(session: Session) -> None:
    df = session.require_data()
    col = ask_column(df, "请选择需要进行Z-score标准化的数值字段", numeric_only=True)
    threshold = ask_float("请输入Z-score阈值（用于标记超出阈值的记录）", default=3.0, min_value=0.0001)
    result = data_processor.zscore_transform(df, col, threshold)
    _commit_table(session, "Z-score标准化", result, f"字段：{col}；阈值：{threshold}")


# ---------------------------------------------------------------------------
# 统计分析
# ---------------------------------------------------------------------------

def act_descriptive(session: Session) -> None:
    df = session.require_data()
    cols = ask_columns(df, "请选择需要统计的字段（多个用逗号分隔）")
    collected = {}
    for col in cols:
        stats = analysis.get_descriptive_stats(df, col)
        _print_stats(col, stats)
        collected[str(col)] = stats
    _offer_save(session, "描述性统计", f"字段：{', '.join(map(str, cols))}", collected)


def act_distribution(session: Session) -> None:
    df = session.require_data()
    col = ask_column(df, "请选择需要生成频数分布的数值字段", numeric_only=True)
    method = _choose_value("请选择分箱方式", [("width", "等宽分箱"), ("freq", "等频分箱")], default=0)
    bins = ask_int("请输入分箱数量", default=10, min_value=1, max_value=200)
    table = analysis.frequency_distribution(df, col, bins, method)
    print_table(table)
    _offer_save(session, "频数分布", f"字段：{col}；{method}；{bins} 组", table.copy())


def act_correlation(session: Session) -> None:
    df = session.require_data()
    cols = ask_columns(df, "请选择参与计算的数值字段（至少两个）", numeric_only=True)
    method = _choose_value("请选择相关系数方法",
                           [("pearson", "Pearson"), ("spearman", "Spearman")], default=0)
    corr = analysis.correlation_matrix(df, cols, method)
    print_table(corr, index=True)
    _offer_save(session, "相关系数", f"字段：{', '.join(map(str, cols))}；{method}",
                corr.reset_index().copy())


# ---------------------------------------------------------------------------
# 数据拆分与导出
# ---------------------------------------------------------------------------

def _export_prepare(session: Session):
    df = session.require_data()
    col = ask_column(df, "请选择拆分依据的分类字段")
    data = data_processor.apply_format_rules(df, session.format_rules) if session.format_rules else df
    groups = exporter.split_by_column(data, col)
    return col, groups


def act_split_preview(session: Session) -> None:
    _, groups = _export_prepare(session)
    table = pd.DataFrame([{"取值": key, "记录数": len(sub)} for key, sub in groups.items()])
    print_table(table)
    print(f"共拆分为 {len(groups)} 组。")


def act_export_sheets(session: Session) -> None:
    _, groups = _export_prepare(session)
    path = _ask_output_path("请输入Excel输出路径", os.path.join(OUTPUT_DIR, "拆分结果.xlsx"))
    if not path:
        return
    names = exporter.export_split_to_sheets(groups, path)
    print(f"已导出到 {path}，工作表：{', '.join(names)}")
    session.history.add("导出（Excel多工作表）", f"文件：{path}；工作表 {len(names)} 个", None)


def act_export_files(session: Session) -> None:
    _, groups = _export_prepare(session)
    directory = _strip_path(ask_text("请输入输出目录", default=os.path.join(OUTPUT_DIR, "split_excel")))
    paths = exporter.export_split_to_files(groups, directory)
    print(f"已导出 {len(paths)} 个独立Excel文件到目录：{directory}")
    session.history.add("导出（独立Excel文件）", f"目录：{directory}；文件 {len(paths)} 个", None)


def act_export_csv(session: Session) -> None:
    _, groups = _export_prepare(session)
    directory = _strip_path(ask_text("请输入输出目录", default=os.path.join(OUTPUT_DIR, "split_csv")))
    delimiter = _choose_value("请选择CSV分隔符", CSV_DELIMITER_CHOICES, default=0)
    encoding = _choose_value("请选择CSV编码", CSV_ENCODING_CHOICES, default=0)
    paths = exporter.export_split_to_csv(groups, directory, delimiter=delimiter, encoding=encoding)
    print(f"已批量导出 {len(paths)} 个CSV文件到目录：{directory}")
    session.history.add("导出（批量CSV）", f"目录：{directory}；文件 {len(paths)} 个", None)


def act_export_current(session: Session) -> None:
    df = session.require_data()
    data = data_processor.apply_format_rules(df, session.format_rules) if session.format_rules else df
    fmt = _choose_value("请选择导出格式", [("xlsx", "Excel (.xlsx)"), ("csv", "CSV")], default=0)
    if fmt == "xlsx":
        path = _ask_output_path("请输入输出文件路径", os.path.join(OUTPUT_DIR, "当前数据.xlsx"))
        if not path:
            return
        exporter.export_dataframe_excel(data, path)
    else:
        path = _ask_output_path("请输入输出文件路径", os.path.join(OUTPUT_DIR, "当前数据.csv"))
        if not path:
            return
        delimiter = _choose_value("请选择CSV分隔符", CSV_DELIMITER_CHOICES, default=0)
        encoding = _choose_value("请选择CSV编码", CSV_ENCODING_CHOICES, default=0)
        exporter.export_dataframe_csv(data, path, delimiter, encoding)
    print(f"已导出到：{path}")


# ---------------------------------------------------------------------------
# 历史记录
# ---------------------------------------------------------------------------

def act_history_list(session: Session) -> None:
    records = session.history.records()
    if not records:
        print("暂无历史记录。")
        return
    table = pd.DataFrame([
        {"编号": r["id"], "时间": r["time"], "操作": r["operation"], "说明": r["summary"]}
        for r in records
    ])
    print_table(table)


def act_history_show(session: Session) -> None:
    if len(session.history) == 0:
        raise AppError("暂无历史记录。")
    rid = ask_int("请输入要查看的历史记录编号", min_value=1)
    record = session.history.get(rid)
    print(f"编号 {record['id']} | {record['time']} | {record['operation']} | {record['summary']}")
    print(format_record_data(record["data"]))


def act_history_save_record(session: Session) -> None:
    if len(session.history) == 0:
        raise AppError("暂无历史记录。")
    rid = ask_int("请输入要保存的历史记录编号", min_value=1)
    record = session.history.get(rid)
    default_name = f"历史记录_{rid}.csv" if isinstance(record["data"], pd.DataFrame) else f"历史记录_{rid}.json"
    path = _ask_output_path("请输入保存路径", os.path.join(OUTPUT_DIR, default_name))
    if not path:
        return
    export_record(record, path)
    print(f"历史记录 #{rid} 已保存到：{path}")


def act_history_save_all(session: Session) -> None:
    if len(session.history) == 0:
        raise AppError("暂无历史记录。")
    path = _ask_output_path("请输入历史记录保存路径（json）", os.path.join(OUTPUT_DIR, "history.json"))
    if not path:
        return
    session.history.save(path)
    print(f"已保存 {len(session.history)} 条历史记录到：{path}")


def act_history_load(session: Session) -> None:
    path = _strip_path(ask_text("请输入历史记录文件路径（json）"))
    loaded = OperationHistory.load(path)
    for record in loaded.records():
        session.history.add(record["operation"], record["summary"], record["data"])
    print(f"已加载 {len(loaded)} 条历史记录（追加到当前列表）。")


def act_history_save_current(session: Session) -> None:
    df = session.require_data()
    summary = ask_text("请输入本次结果的说明", default="当前工作数据")
    history_id = session.history.add("保存当前数据", summary, df.copy())
    print(f"已保存为历史记录 #{history_id}。")


def act_history_clear(session: Session) -> None:
    if len(session.history) == 0:
        print("暂无历史记录。")
        return
    if ask_yes_no("确认清空全部历史记录？", default=False):
        session.history.clear()
        print("历史记录已清空。")


# ---------------------------------------------------------------------------
# 菜单系统
# ---------------------------------------------------------------------------

def build_menus() -> list:
    """构建主菜单：每项为 (模块名称, [(操作名称, 处理函数), ...])。"""
    return [
        ("数据导入", [
            ("导入Excel文件（读取工作表列表并选择导入）", act_load_file),
            ("选择/批量导入工作表", act_select_sheets),
            ("切换当前工作表", act_switch_sheet),
            ("查看数据元信息", act_metadata),
            ("数据预览", act_preview),
            ("恢复原始数据", act_reset),
        ]),
        ("数据格式操作", [
            ("行转列（透视）", act_row_to_column),
            ("列转行（按分隔符拆分为多行）", act_column_to_row),
            ("枚举值替换（映射文件）", act_mapping),
            ("数值格式化", act_numeric_format),
            ("日期标准化", act_date_standardize),
            ("字符串处理", act_string_process),
            ("设置导出时的格式化规则", act_set_format_rules),
        ]),
        ("数据内容清洗", [
            ("缺失值统计", act_missing_stats),
            ("缺失值处理（删除/填充）", act_missing_fill),
            ("异常值检测（IQR）", act_outlier_detect),
            ("异常值处理（标记/替换/截断/删除）", act_outlier_handle),
            ("Z-score标准化", act_zscore),
        ]),
        ("统计分析", [
            ("描述性统计", act_descriptive),
            ("频数分布（等宽/等频分箱）", act_distribution),
            ("相关系数（Pearson/Spearman）", act_correlation),
        ]),
        ("数据拆分与导出", [
            ("预览拆分结果", act_split_preview),
            ("导出Excel（多工作表，名称取自字段值）", act_export_sheets),
            ("导出Excel（每组一个独立文件）", act_export_files),
            ("批量导出CSV", act_export_csv),
            ("导出当前数据（Excel/CSV）", act_export_current),
        ]),
        ("历史记录", [
            ("查看历史记录列表", act_history_list),
            ("查看某条历史记录", act_history_show),
            ("保存某条历史记录到文件", act_history_save_record),
            ("保存全部历史记录（JSON）", act_history_save_all),
            ("加载历史记录（JSON）", act_history_load),
            ("将当前工作数据保存为历史记录", act_history_save_current),
            ("清空历史记录", act_history_clear),
        ]),
    ]


def _execute(func, session: Session) -> None:
    try:
        func(session)
    except AppError as exc:
        print(f"操作失败：{exc}")
    except Exception as exc:  # 兜底，避免程序因单个操作异常退出
        print(f"操作失败：发生错误 - {exc}")


def _run_submenu(menus: list, index: int, session: Session):
    """运行子菜单。返回 None（回到主菜单）、EXIT_SIGNAL（退出）或模块下标（直接切换）。"""
    name, actions = menus[index]
    while True:
        print(f"\n========== {name} ==========")
        for i, (label, _) in enumerate(actions, 1):
            print(f"  {i}. {label}")
        print("  0. 返回主菜单")
        print("  m编号. 直接切换到其他模块（例如 m3 切换到“数据内容清洗”）")
        print("  q. 退出程序")
        raw = ask("请输入操作编号: ").lower()
        if raw in ("", "0"):
            return None
        if raw == "q":
            return EXIT_SIGNAL
        match = re.fullmatch(r"m(\d+)", raw)
        if match:
            target = int(match.group(1))
            if 1 <= target <= len(menus):
                return target - 1
            print(f"输入错误：模块编号应在 1 到 {len(menus)} 之间。")
            continue
        if raw.isdigit() and 1 <= int(raw) <= len(actions):
            _execute(actions[int(raw) - 1][1], session)
            continue
        print("输入错误：无效的操作编号，请重新输入。")


def run_app() -> None:
    """程序主循环。"""
    session = Session()
    menus = build_menus()
    print("=" * 50)
    print("  欢迎使用 命令行数据预处理与分析工具")
    print("=" * 50)
    target = None
    while True:
        if target is None:
            print("\n========== 主菜单 ==========")
            for i, (name, _) in enumerate(menus, 1):
                print(f"  {i}. {name}")
            print("  0. 退出程序")
            raw = ask("请输入模块编号: ")
            if raw in ("0", "q", "Q"):
                break
            if not raw.isdigit() or not 1 <= int(raw) <= len(menus):
                print(f"输入错误：请输入 0 到 {len(menus)} 之间的编号。")
                continue
            index = int(raw) - 1
        else:
            index = target
        result = _run_submenu(menus, index, session)
        if result == EXIT_SIGNAL:
            break
        target = result
    print("感谢使用，再见！")
