"""命令行交互界面：菜单系统与状态管理。"""
from __future__ import annotations

import os

import pandas as pd

from src import analysis, data_io, data_processor, splitter, transformer
from src.history import OperationHistory
from src.models import FormattingRule
from src.validators import (
    JumpRequest,
    ask_choice,
    ask_column,
    ask_columns,
    ask_directory,
    ask_encoding,
    ask_existing_file,
    ask_float,
    ask_int,
    ask_mapping,
    ask_nonempty,
    ask_optional_int,
    ask_text,
    ask_yes_no,
)

MAIN_TITLES = {
    "1": "数据导入",
    "2": "数据格式操作",
    "3": "数据内容清洗",
    "4": "统计分析",
    "5": "数据拆分与导出",
    "6": "操作历史",
}
KIND_LABELS = {"any": "", "numeric": "数值", "text": "文本", "date": "日期"}
DEFAULT_OUTPUT_DIR = "output"
CSV_DELIMITERS = {"1": ",", "2": ";", "3": "\t", "4": "|"}
JUMP_HINT = "提示：任意输入处可输入 /编号 直接跳转到其他功能（例如 /3），/0 退出程序。"


class AppState:
    """应用全局状态：已载入文件、工作表、当前工作数据、预览设置、格式化规则与历史。"""

    def __init__(self) -> None:
        self.data_file = None
        self.sheet_names: list[str] = []
        self.workbook: dict[str, pd.DataFrame] = {}
        self.current_sheet: str | None = None
        self.df: pd.DataFrame | None = None
        self.preview_rows = 10
        self.formatting_rule = FormattingRule()
        self.history = OperationHistory()


# ---------------- 通用显示与校验辅助 ----------------

def _show_frame(df: pd.DataFrame | None, limit: int | None = None) -> None:
    if df is None or df.empty:
        print("（无数据）")
        return
    shown = df.head(limit) if limit else df
    print(shown.to_string(index=False))
    if limit and len(df) > limit:
        print(f"（仅显示前 {limit} 行，共 {len(df)} 行）")


def _require_df(state: AppState) -> bool:
    if state.df is None:
        print("尚未载入数据，请先在“数据导入”中载入 Excel 文件。")
        return False
    return True


def _candidate_columns(df: pd.DataFrame, kind: str) -> list[str]:
    cols = []
    for col in df.columns:
        data_type = data_io.classify_column(df[col])
        if kind == "any":
            cols.append(col)
        elif kind == "numeric" and data_type == "numerical":
            cols.append(col)
        elif kind == "text" and data_type == "text":
            cols.append(col)
        elif kind == "date" and data_type == "date":
            cols.append(col)
    return cols


def _print_columns(columns: list[str]) -> None:
    print("可选字段：")
    for i, col in enumerate(columns, 1):
        print(f"  {i}. {col}")


def _pick_column(state: AppState, prompt: str, kind: str = "any") -> str:
    cols = _candidate_columns(state.df, kind)
    if not cols:
        raise ValueError(f"当前数据中没有可用的{KIND_LABELS[kind]}字段。")
    _print_columns(cols)
    return ask_column(prompt, cols)


def _commit(state: AppState, operation: str, description: str, result: pd.DataFrame) -> None:
    state.df = result
    state.history.add(operation, description, result)
    print(f"操作完成：当前工作数据共 {len(result)} 行、{len(result.columns)} 列。")
    _show_frame(result, state.preview_rows)


def _fmt_num(value) -> str:
    if value is None:
        return "无"
    return f"{value:.4f}"


def _ask_join_delimiter() -> str:
    options = {"1": "逗号 ,", "2": "分号 ;", "3": "竖线 |", "4": "空格", "5": "自定义"}
    choice = ask_choice("请选择值之间的分隔符：", options)
    if choice == "5":
        return ask_nonempty("请输入自定义分隔符：")
    return {"1": ",", "2": ";", "3": "|", "4": " "}[choice]


def _ask_csv_delimiter() -> str:
    options = {"1": "逗号 ,", "2": "分号 ;", "3": "制表符 (\\t)", "4": "竖线 |"}
    return CSV_DELIMITERS[ask_choice("请选择 CSV 分隔符：", options)]


def _maybe_rule(state: AppState) -> FormattingRule | None:
    if ask_yes_no("是否应用已配置的格式化规则？", False):
        return state.formatting_rule
    return None


def _maybe_apply(state: AppState, df: pd.DataFrame) -> pd.DataFrame:
    if ask_yes_no("是否应用已配置的格式化规则？", False):
        return data_processor.apply_formatting_rule(df, state.formatting_rule)
    return df


def _run_submenu(title: str, items: list, state: AppState) -> None:
    handlers = {key: func for key, _, func in items}
    options = {key: label for key, label, _ in items}
    options["0"] = "返回主菜单"
    while True:
        print(f"\n========== {title} ==========")
        for key, label in options.items():
            print(f"  {key}. {label}")
        print(JUMP_HINT)
        choice = ask_choice("请选择操作编号：", options, show=False)
        if choice == "0":
            return
        try:
            handlers[choice](state)
        except (JumpRequest, EOFError):
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")


# ---------------- 数据导入 ----------------

def _switch_sheet(state: AppState, name: str) -> None:
    if (state.df is not None and state.current_sheet in state.workbook
            and not state.df.equals(state.workbook[state.current_sheet])):
        if not ask_yes_no("当前工作数据已修改，切换工作表将丢弃这些修改，是否继续？", False):
            return
    if name not in state.workbook:
        state.workbook[name] = data_io.load_worksheet(state.data_file, name)
    state.current_sheet = name
    state.df = state.workbook[name].copy()
    print(f"已切换到工作表“{name}”，共 {len(state.df)} 行、{len(state.df.columns)} 列。")


def do_import_file(state: AppState) -> None:
    path = ask_existing_file("请输入 Excel 文件路径（.xlsx / .xls）：")
    data_file = data_io.open_data_file(path)
    names = data_io.list_worksheets(data_file)
    if not names:
        raise ValueError("该文件中没有工作表。")
    print(f"文件“{data_file.file_name}”共包含 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    if len(names) == 1:
        selected = list(names)
    else:
        mode = ask_choice("请选择导入方式：", {"1": "导入单个工作表", "2": "批量导入全部工作表"})
        if mode == "1":
            idx = ask_int("请输入工作表编号：", 1, len(names))
            selected = [names[idx - 1]]
        else:
            selected = list(names)
    state.data_file = data_file
    state.sheet_names = list(names)
    state.workbook = {}
    for name in selected:
        state.workbook[name] = data_io.load_worksheet(data_file, name)
    state.current_sheet = selected[0]
    state.df = state.workbook[selected[0]].copy()
    print(f"已导入 {len(selected)} 个工作表，当前工作表：“{selected[0]}”。")
    state.history.add("数据导入", f"导入文件 {data_file.file_name}，工作表：{', '.join(selected)}")


def do_select_sheet(state: AppState) -> None:
    if not state.sheet_names:
        print("请先载入 Excel 文件。")
        return
    print("工作表列表：")
    for i, name in enumerate(state.sheet_names, 1):
        print(f"  {i}. {name}")
    idx = ask_int("请输入工作表编号：", 1, len(state.sheet_names))
    _switch_sheet(state, state.sheet_names[idx - 1])
    state.history.add("选择工作表", f"切换到工作表 {state.current_sheet}")


def do_show_metadata(state: AppState) -> None:
    if not _require_df(state):
        return
    infos = data_io.build_field_infos(state.df)
    rows = [
        {
            "字段名": info.name,
            "数据类型": data_io.TYPE_LABELS[info.data_type],
            "缺失率": f"{info.missing_rate:.2%}",
            "唯一值个数": info.distinct_count,
            "是否分类字段": "是" if info.is_categorical else "否",
        }
        for info in infos
    ]
    print(f"工作表：{state.current_sheet}  记录数：{len(state.df)}  字段数：{len(state.df.columns)}")
    _show_frame(pd.DataFrame(rows))
    summary = data_io.missing_record_summary(state.df)
    print(f"含缺失值的记录：{summary['records_with_missing']} 条，"
          f"占比 {summary['missing_record_ratio']:.2%}")


def do_preview(state: AppState) -> None:
    if not _require_df(state):
        return
    n = ask_int(f"请输入预览行数（直接回车使用默认 {state.preview_rows} 行）：",
                1, 100000, default=state.preview_rows)
    _show_frame(state.df.head(n))


def do_set_preview_rows(state: AppState) -> None:
    state.preview_rows = ask_int("请输入默认预览行数（1-1000）：", 1, 1000)
    print(f"默认预览行数已设置为 {state.preview_rows}。")


# ---------------- 数据格式操作 ----------------

def do_transform(state: AppState) -> None:
    if not _require_df(state):
        return
    mode = ask_choice("请选择转换方式：", {
        "1": "行转列（按聚合关键字段合并值）",
        "2": "列转行（逐行合并，分隔符固定为逗号）",
    })
    if mode == "1":
        key = _pick_column(state, "请输入聚合关键字段（字段名或序号）：")
        others = [c for c in state.df.columns if c != key]
        _print_columns(others)
        values = ask_columns("请输入需要聚合的值字段（多个用逗号分隔）：", others)
        delimiter = _ask_join_delimiter()
        connector = ask_text("请输入中间连接符（可留空）：")
        prefix = ask_text("请输入前缀文本（可留空）：")
        suffix = ask_text("请输入后缀文本（可留空）：")
        result = transformer.row_to_column(state.df, key, values, delimiter, connector, prefix, suffix)
        _commit(state, "行列转换-行转列",
                f"关键字段={key}，值字段={','.join(values)}，分隔符={delimiter!r}", result)
    else:
        _print_columns(list(state.df.columns))
        values = ask_columns("请输入需要合并的字段（多个用逗号分隔）：", list(state.df.columns))
        connector = ask_text("请输入中间连接符（可留空）：")
        prefix = ask_text("请输入前缀文本（可留空）：")
        suffix = ask_text("请输入后缀文本（可留空）：")
        marking = {"1": "none", "2": "single", "3": "double"}[ask_choice("请选择文本标记方式：", {
            "1": "无标记", "2": "单引号 '", "3": "双引号 \""})]
        result = transformer.column_to_row(state.df, values, connector, prefix, suffix, marking)
        _commit(state, "行列转换-列转行",
                f"字段={','.join(values)}，文本标记={marking}", result)


def do_enum_replace(state: AppState) -> None:
    if not _require_df(state):
        return
    col = _pick_column(state, "请输入需要替换枚举值的字段：")
    print("请输入映射关系，格式：原值=新值，多组用英文逗号分隔，例如：男=M,女=F")
    mapping = ask_mapping("映射关系：")
    result = data_processor.replace_enum_values(state.df, col, mapping)
    _commit(state, "枚举值替换", f"字段={col}，映射={mapping}", result)


def do_number_format(state: AppState) -> None:
    if not _require_df(state):
        return
    col = _pick_column(state, "请选择需要格式化的数值字段：", "numeric")
    dp = ask_optional_int("请输入小数位数（0-15，直接回车表示不修改）：", 0, 15)
    number_format = {"1": "none", "2": "percent", "3": "scientific"}[ask_choice("请选择数字格式：", {
        "1": "普通数值", "2": "百分比", "3": "科学计数法"})]
    if dp is None and number_format == "none":
        print("未做任何修改。")
        return
    result = data_processor.format_numeric(state.df, col, dp, number_format)
    _commit(state, "数字格式化", f"字段={col}，小数位={dp}，格式={number_format}", result)


def do_date_standardize(state: AppState) -> None:
    if not _require_df(state):
        return
    col = _pick_column(state, "请选择需要标准化的日期字段：", "any")
    with_time = ask_yes_no("是否保留时间部分（ISO 8601 完整格式，如 2024-01-01T08:00:00）？", False)
    result = data_processor.standardize_dates(state.df, col, with_time)
    _commit(state, "日期标准化", f"字段={col}，保留时间={with_time}", result)


def do_string_process(state: AppState) -> None:
    if not _require_df(state):
        return
    col = _pick_column(state, "请选择需要处理的文本字段：", "text")
    mode = {
        "1": "upper", "2": "lower", "3": "title",
        "4": "trim", "5": "remove_spaces", "6": "filter_special",
    }[ask_choice("请选择字符串处理方式：", {
        "1": "转大写", "2": "转小写", "3": "首字母大写",
        "4": "去除首尾及多余空格", "5": "去除全部空格", "6": "过滤特殊字符"})]
    result = data_processor.process_strings(state.df, col, mode)
    _commit(state, "字符串处理", f"字段={col}，方式={mode}", result)


def do_configure_rule(state: AppState) -> None:
    dp = ask_optional_int("请输入数值小数位数（0-15，直接回车表示不设置）：", 0, 15)
    number_format = {"1": "none", "2": "percent", "3": "scientific"}[ask_choice("请选择数字格式：", {
        "1": "不设置", "2": "百分比", "3": "科学计数法"})]
    date_format = {"1": "none", "2": "date", "3": "datetime"}[ask_choice("请选择日期格式：", {
        "1": "不设置", "2": "ISO 8601 日期（YYYY-MM-DD）",
        "3": "ISO 8601 日期时间（YYYY-MM-DDTHH:MM:SS）"})]
    string_mode = {
        "1": "none", "2": "upper", "3": "lower", "4": "title",
        "5": "trim", "6": "remove_spaces", "7": "filter_special",
    }[ask_choice("请选择字符串处理方式：", {
        "1": "不设置", "2": "转大写", "3": "转小写", "4": "首字母大写",
        "5": "去除首尾及多余空格", "6": "去除全部空格", "7": "过滤特殊字符"})]
    mapping: dict = {}
    if ask_yes_no("是否配置枚举值映射（应用于文本字段）？", False):
        mapping = ask_mapping("映射关系（原值=新值，逗号分隔）：")
    state.formatting_rule = FormattingRule(
        decimal_places=dp,
        number_format=number_format,
        date_format=date_format,
        string_processing_mode=string_mode,
        enum_mapping=mapping,
    )
    print("格式化规则已保存，将在导出时按需应用。")
    state.history.add("配置格式化规则", f"小数位={dp}，数字格式={number_format}，"
                                       f"日期格式={date_format}，字符串处理={string_mode}")


# ---------------- 数据内容清洗 ----------------

def do_missing_stats(state: AppState) -> None:
    if not _require_df(state):
        return
    summary = data_io.missing_record_summary(state.df)
    print(f"总记录数：{summary['total_records']}")
    print(f"含缺失值的记录数：{summary['records_with_missing']}")
    print(f"完整记录数：{summary['complete_records']}")
    print(f"含缺失值记录占比：{summary['missing_record_ratio']:.2%}")


def do_delete_missing(state: AppState) -> None:
    if not _require_df(state):
        return
    before = len(state.df)
    result = data_processor.delete_missing_records(state.df)
    removed = before - len(result)
    if removed == 0:
        print("没有包含缺失值的记录，无需删除。")
        return
    print(f"将删除 {removed} 条包含缺失值的记录。")
    _commit(state, "删除缺失记录", f"删除 {removed} 条记录", result)


def do_fill_missing(state: AppState) -> None:
    if not _require_df(state):
        return
    col = _pick_column(state, "请选择需要填充的数值字段：", "numeric")
    choice = ask_choice("请选择填充方式：", {
        "1": "均值（mean）", "2": "中位数（median）", "3": "众数（mode）", "4": "自定义数值"})
    if choice == "4":
        method = str(ask_float("请输入自定义填充数值："))
    else:
        method = {"1": "mean", "2": "median", "3": "mode"}[choice]
    result = data_processor.handle_missing_values_fill(state.df, col, method)
    _commit(state, "缺失值填充", f"字段={col}，方式={method}", result)


def do_iqr_outliers(state: AppState) -> None:
    if not _require_df(state):
        return
    col = _pick_column(state, "请选择需要检测异常值的数值字段：", "numeric")
    low, high = analysis.iqr_bounds(state.df[col])
    outliers = analysis.detect_outliers_iqr(state.df, col)
    print(f"IQR 正常范围：[{low:.4f}, {high:.4f}]，检测到异常值记录 {len(outliers)} 条。")
    if outliers.empty:
        print("未检测到异常值。")
        return
    _show_frame(outliers, 20)
    choice = ask_choice("请选择异常值处理方式：", {
        "1": "仅标记（新增异常标记列）",
        "2": "替换（截断到 IQR 边界）",
        "3": "不处理",
    })
    if choice == "3":
        return
    if choice == "1":
        result = data_processor.mark_outliers(state.df, col, "iqr")
        _commit(state, "异常值标记-IQR", f"字段={col}", result)
    else:
        result = data_processor.replace_outliers(state.df, col, "iqr")
        _commit(state, "异常值替换-IQR", f"字段={col}", result)


def do_zscore_outliers(state: AppState) -> None:
    if not _require_df(state):
        return
    col = _pick_column(state, "请选择数值字段：", "numeric")
    threshold = ask_float("请输入 Z-score 阈值（大于 0，常用值 3）：", minimum=0, exclusive_min=True)
    mask = analysis.mark_outliers_zscore(state.df, col, threshold)
    print(f"Z-score 阈值 {threshold}，检测到异常值 {int(mask.sum())} 条。")
    choice = ask_choice("请选择处理方式：", {
        "1": "仅标记（新增异常标记列）",
        "2": "替换（截断到阈值边界）",
        "3": "仅新增 Z-score 标准化列",
    })
    if choice == "1":
        result = data_processor.mark_outliers(state.df, col, "zscore", threshold)
        _commit(state, "异常值标记-Zscore", f"字段={col}，阈值={threshold}", result)
    elif choice == "2":
        result = data_processor.replace_outliers(state.df, col, "zscore", threshold)
        _commit(state, "异常值替换-Zscore", f"字段={col}，阈值={threshold}", result)
    else:
        result = data_processor.add_zscore_column(state.df, col)
        _commit(state, "Z-score标准化", f"字段={col}", result)


def do_restore_original(state: AppState) -> None:
    if state.current_sheet is None or state.current_sheet not in state.workbook:
        print("没有可恢复的原始数据。")
        return
    state.df = state.workbook[state.current_sheet].copy()
    state.history.add("恢复原始数据", f"恢复工作表 {state.current_sheet}")
    print(f"已恢复工作表“{state.current_sheet}”的原始数据。")


# ---------------- 统计分析 ----------------

def do_descriptive(state: AppState) -> None:
    if not _require_df(state):
        return
    col = _pick_column(state, "请选择需要统计的字段：")
    stats = analysis.get_descriptive_stats(state.df, col)
    print(f"字段“{col}”描述性统计：")
    if "mean" in stats:
        print(f"  均值：{_fmt_num(stats['mean'])}")
        print(f"  中位数：{_fmt_num(stats['median'])}")
        print(f"  标准差：{_fmt_num(stats['std'])}")
        print(f"  极差：{_fmt_num(stats['range'])}")
        print(f"  25% 分位数（Q1）：{_fmt_num(stats['quartiles']['25%'])}")
        print(f"  75% 分位数（Q3）：{_fmt_num(stats['quartiles']['75%'])}")
    else:
        print(f"  唯一值个数：{stats['unique_count']}")
        print(f"  众数：{stats['mode']}")
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [f"{stats['frequencies'][k]:.2%}" for k in stats["counts"]],
        })
        _show_frame(table)
    state.history.add("统计分析-描述性统计", f"字段={col}")


def do_distribution(state: AppState) -> None:
    if not _require_df(state):
        return
    col = _pick_column(state, "请选择需要分析分布的数值字段：", "numeric")
    binning = {"1": "equal_width", "2": "equal_frequency"}[ask_choice("请选择分箱方式：", {
        "1": "等宽分箱", "2": "等频分箱"})]
    bins = ask_int("请输入分箱个数（2-100，直接回车默认 5）：", 2, 100, default=5)
    table = analysis.frequency_distribution(state.df, col, binning, bins)
    table = table.rename(columns={"lower": "区间下限", "upper": "区间上限", "count": "频数"})
    print(f"字段“{col}”频数分布：")
    _show_frame(table)
    state.history.add("统计分析-频数分布", f"字段={col}，方式={binning}，分箱数={bins}",
                      table)


def do_correlation(state: AppState) -> None:
    if not _require_df(state):
        return
    numeric_cols = _candidate_columns(state.df, "numeric")
    if len(numeric_cols) < 2:
        raise ValueError("相关系数分析至少需要两个数值字段。")
    method = {"1": "pearson", "2": "spearman"}[ask_choice("请选择相关系数方法：", {
        "1": "Pearson", "2": "Spearman"})]
    scope = ask_choice("请选择计算范围：", {"1": "全部数值字段相关矩阵", "2": "指定两个字段"})
    if scope == "1":
        matrix = analysis.correlation_matrix(state.df, method)
        print(matrix.round(4).to_string())
        result = matrix.reset_index().rename(columns={"index": "字段"})
        state.history.add("统计分析-相关矩阵", f"方法={method}", result)
    else:
        _print_columns(numeric_cols)
        a = ask_column("请输入第一个字段：", numeric_cols)
        b = ask_column("请输入第二个字段：", numeric_cols)
        coef = analysis.correlation_between(state.df, a, b, method)
        print(f"{a} 与 {b} 的 {method} 相关系数：{coef:.4f}")
        state.history.add("统计分析-相关系数", f"{a}与{b}，方法={method}，系数={coef:.4f}")


# ---------------- 数据拆分与导出 ----------------

def do_split_excel(state: AppState) -> None:
    if not _require_df(state):
        return
    field = _pick_column(state, "请选择拆分字段（建议选择分类字段）：")
    missing = int(state.df[field].isna().sum())
    groups = splitter.split_by_field(state.df, field)
    if missing:
        print(f"注意：字段“{field}”中有 {missing} 条缺失记录，不参与拆分。")
    print(f"将生成 {len(groups)} 个独立 Excel 文件。")
    if len(groups) > 200 and not ask_yes_no("拆分数量较多，是否继续？", False):
        return
    out_dir = ask_directory(f"请输入输出目录（直接回车使用 {DEFAULT_OUTPUT_DIR}）：", DEFAULT_OUTPUT_DIR)
    rule = _maybe_rule(state)
    paths = splitter.export_split_excel(groups, out_dir, rule)
    print("已导出以下文件：")
    for path in paths:
        print(f"  {path}")
    state.history.add("数据拆分-Excel", f"字段={field}，文件数={len(paths)}，目录={out_dir}")


def do_batch_csv(state: AppState) -> None:
    if not _require_df(state):
        return
    scope = ask_choice("请选择导出范围：", {"1": "当前工作数据", "2": "全部工作表"})
    datasets: dict[str, pd.DataFrame] = {}
    if scope == "1":
        datasets[state.current_sheet or "数据"] = state.df
    else:
        for name in state.sheet_names:
            if name == state.current_sheet:
                datasets[name] = state.df
            else:
                if name not in state.workbook:
                    state.workbook[name] = data_io.load_worksheet(state.data_file, name)
                datasets[name] = state.workbook[name]
    delimiter = _ask_csv_delimiter()
    encoding = ask_encoding("请输入编码（直接回车默认 utf-8-sig）：", "utf-8-sig")
    out_dir = ask_directory(f"请输入输出目录（直接回车使用 {DEFAULT_OUTPUT_DIR}）：", DEFAULT_OUTPUT_DIR)
    rule = _maybe_rule(state)
    paths = splitter.batch_export_csv(datasets, out_dir, delimiter, encoding, rule)
    print("已导出以下 CSV 文件：")
    for path in paths:
        print(f"  {path}")
    state.history.add("批量导出CSV", f"文件数={len(paths)}，目录={out_dir}")


def do_export_current(state: AppState) -> None:
    if not _require_df(state):
        return
    fmt = ask_choice("请选择导出格式：", {"1": "Excel（.xlsx）", "2": "CSV（.csv）"})
    if fmt == "1":
        path = ask_text("请输入导出文件路径（直接回车默认 output/导出数据.xlsx）：") \
            or os.path.join(DEFAULT_OUTPUT_DIR, "导出数据.xlsx")
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        frame = _maybe_apply(state, state.df)
        data_io.save_excel(path, {state.current_sheet or "数据": frame})
    else:
        path = ask_text("请输入导出文件路径（直接回车默认 output/导出数据.csv）：") \
            or os.path.join(DEFAULT_OUTPUT_DIR, "导出数据.csv")
        if not path.lower().endswith(".csv"):
            path += ".csv"
        frame = _maybe_apply(state, state.df)
        delimiter = _ask_csv_delimiter()
        encoding = ask_encoding("请输入编码（直接回车默认 utf-8-sig）：", "utf-8-sig")
        data_io.save_csv(frame, path, delimiter, encoding)
    print(f"已导出：{os.path.abspath(path)}")
    state.history.add("数据导出", f"导出到 {os.path.abspath(path)}")


# ---------------- 操作历史 ----------------

def do_show_history(state: AppState) -> None:
    if len(state.history) == 0:
        print("暂无操作历史记录。")
        return
    _show_frame(state.history.to_table())


def do_show_history_result(state: AppState) -> None:
    if len(state.history) == 0:
        print("暂无操作历史记录。")
        return
    number = ask_int("请输入历史记录编号：", 1, len(state.history))
    result = state.history.load_result(number)
    print(f"历史记录 {number} 的结果（共 {len(result)} 行）：")
    _show_frame(result, state.preview_rows)


def do_save_history(state: AppState) -> None:
    path = ask_text("请输入保存路径（直接回车默认 history.json）：") or "history.json"
    state.history.save(path)
    print(f"历史记录已保存到：{os.path.abspath(path)}")


def do_load_history(state: AppState) -> None:
    path = ask_existing_file("请输入历史记录文件路径（JSON）：")
    count = state.history.load(path)
    print(f"已加载 {count} 条历史记录。")


# ---------------- 菜单定义与主循环 ----------------

def menu_import(state: AppState) -> None:
    _run_submenu("数据导入", [
        ("1", "载入 Excel 文件（自动识别工作表）", do_import_file),
        ("2", "选择工作表", do_select_sheet),
        ("3", "查看字段元数据与缺失率", do_show_metadata),
        ("4", "数据预览", do_preview),
        ("5", "设置默认预览行数", do_set_preview_rows),
    ], state)


def menu_format(state: AppState) -> None:
    _run_submenu("数据格式操作", [
        ("1", "行列转换", do_transform),
        ("2", "枚举值替换", do_enum_replace),
        ("3", "数字格式化", do_number_format),
        ("4", "日期标准化（ISO 8601）", do_date_standardize),
        ("5", "字符串处理", do_string_process),
        ("6", "配置导出用格式化规则", do_configure_rule),
    ], state)


def menu_clean(state: AppState) -> None:
    _run_submenu("数据内容清洗", [
        ("1", "缺失值统计（按记录）", do_missing_stats),
        ("2", "删除缺失记录", do_delete_missing),
        ("3", "缺失值填充（数值字段）", do_fill_missing),
        ("4", "IQR 异常值检测与处理", do_iqr_outliers),
        ("5", "Z-score 异常值检测与标准化", do_zscore_outliers),
        ("6", "恢复为原始工作表数据", do_restore_original),
    ], state)


def menu_stats(state: AppState) -> None:
    _run_submenu("统计分析", [
        ("1", "描述性统计", do_descriptive),
        ("2", "数值字段频数分布（分箱）", do_distribution),
        ("3", "相关系数分析", do_correlation),
    ], state)


def menu_split(state: AppState) -> None:
    _run_submenu("数据拆分与导出", [
        ("1", "按字段拆分并导出为独立 Excel 文件", do_split_excel),
        ("2", "批量导出 CSV", do_batch_csv),
        ("3", "导出当前工作数据", do_export_current),
    ], state)


def menu_history(state: AppState) -> None:
    _run_submenu("操作历史", [
        ("1", "查看历史记录", do_show_history),
        ("2", "查看某条历史结果", do_show_history_result),
        ("3", "保存历史记录到文件", do_save_history),
        ("4", "加载历史记录文件", do_load_history),
    ], state)


MAIN_HANDLERS = {
    "1": menu_import,
    "2": menu_format,
    "3": menu_clean,
    "4": menu_stats,
    "5": menu_split,
    "6": menu_history,
}


def _print_main_menu() -> None:
    print("\n==================================================")
    print("          命令行数据预处理与分析工具")
    print("==================================================")
    for key, title in MAIN_TITLES.items():
        print(f"  {key}. {title}")
    print("  0. 退出程序")
    print(JUMP_HINT)


def main() -> None:
    """程序主循环。"""
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具。")
    pending: str | None = None
    try:
        while True:
            try:
                if pending is not None:
                    choice, pending = pending, None
                else:
                    _print_main_menu()
                    choice = ask_choice("请输入功能编号：", {"0": "退出", **MAIN_TITLES}, show=False)
                if choice == "0":
                    break
                MAIN_HANDLERS[choice](state)
            except JumpRequest as jump:
                if jump.target == "0" or jump.target in MAIN_HANDLERS:
                    pending = jump.target
                else:
                    print("无效的功能编号，请输入 0-6 之间的编号。")
            except EOFError:
                raise
            except Exception as exc:
                print(f"操作失败：{exc}")
    except (EOFError, KeyboardInterrupt):
        print()
    print("程序已退出，再见！")
