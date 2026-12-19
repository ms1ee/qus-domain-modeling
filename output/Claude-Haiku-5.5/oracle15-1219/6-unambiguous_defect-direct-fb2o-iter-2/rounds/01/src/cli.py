"""Interactive command-line menus and workflow orchestration."""

import codecs
import datetime
import os

import pandas as pd

import analysis as an
import data_io
import data_processor as dp
import exporter as ex
from state import AppState
from utils import (
    ReturnToMain,
    QuitProgram,
    SwitchModule,
    ask,
    ask_column,
    ask_file_path,
    ask_float,
    ask_from_list,
    ask_int,
    ask_multi_columns,
    ask_multi_from_list,
    ask_yes_no,
    menu_choice,
    print_title,
)

# ---------------------------------------------------------------------------
# Option mappings (display label -> internal value)
# ---------------------------------------------------------------------------
AGG_OPTIONS = {
    "求和": "sum", "平均值": "mean", "最大值": "max", "最小值": "min",
    "计数": "count", "取第一个": "first", "用连接符拼接": "join",
}
DELIMITER_OPTIONS = {
    "自动识别": "auto", "逗号 (,)": ",", "中文逗号 (，)": "，", "分号 (;)": ";",
    "中文分号 (；)": "；", "空格": " ", "Tab": "\t",
}
QUOTE_OPTIONS = {
    "不加引号": "none", "双引号 (\")": "double", "单引号 (')": "single",
    "反引号 (`)": "backtick", "中文引号 (“”)": "chinese", "按需加引号（含特殊字符时）": "minimal",
}
NUMERIC_MODE_OPTIONS = {"普通小数": "decimal", "百分比": "percent", "科学计数法": "scientific"}
STRING_MODE_OPTIONS = {
    "转大写": "upper", "转小写": "lower", "首字母大写": "title", "去除首尾空格": "strip",
    "去除所有空格": "remove_spaces", "过滤特殊字符": "remove_special",
}
DATE_FORMAT_OPTIONS = {
    "ISO 8601 日期 (YYYY-MM-DD)": "%Y-%m-%d",
    "ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)": "%Y-%m-%dT%H:%M:%S",
    "YYYY/MM/DD": "%Y/%m/%d",
    "DD/MM/YYYY": "%d/%m/%Y",
    "YYYY年MM月DD日": "%Y年%m月%d日",
    "自定义格式": None,
}
FILL_OPTIONS = {
    "均值 (仅数值)": "mean", "中位数 (仅数值)": "median", "众数": "mode",
    "补 0 (仅数值)": "zero", "前向填充": "ffill", "后向填充": "bfill",
}
DELETE_HOW_OPTIONS = {"任一字段缺失即删除": "any", "全部字段缺失才删除": "all"}
OUTLIER_METHOD_OPTIONS = {"IQR（四分位距）": "iqr", "Z-score": "zscore"}
OUTLIER_ACTION_OPTIONS = {
    "标记异常值（新增标记列）": "mark", "删除异常记录": "remove",
    "边界截断替换": "clip", "替换为中位数": "median",
}
SPLIT_SEP_OPTIONS = {"逗号 (,)": ",", "分号 (;)": ";", "Tab": "\t"}
BIN_METHOD_OPTIONS = {"等宽分箱": "width", "等频分箱": "frequency"}
CORR_METHOD_OPTIONS = {"Pearson": "pearson", "Spearman": "spearman"}

# ---------------------------------------------------------------------------
# Menus
# ---------------------------------------------------------------------------
MAIN_OPTIONS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "历史记录与状态管理"),
    ("0", "退出程序"),
]
IMPORT_OPTIONS = [
    ("1", "选择 Excel 文件并列出工作表"),
    ("2", "导入单个工作表"),
    ("3", "批量导入多个工作表"),
    ("4", "查看数据元信息（字段名/类型/缺失比例）"),
    ("5", "数据预览"),
    ("6", "切换当前数据集"),
    ("0", "返回主菜单"),
]
FORMAT_OPTIONS = [
    ("1", "行转列（聚合 / 展开）"),
    ("2", "列转行（按分隔符拆分）"),
    ("3", "枚举值替换（映射表）"),
    ("4", "数值格式化"),
    ("5", "日期标准化"),
    ("6", "字符串处理"),
    ("0", "返回主菜单"),
]
CLEAN_OPTIONS = [
    ("1", "缺失值统计（按字段 / 记录）"),
    ("2", "删除缺失值"),
    ("3", "缺失值填充"),
    ("4", "异常值检测（IQR）"),
    ("5", "异常值处理（IQR / Z-score）"),
    ("6", "Z-score 标准化（新增列）"),
    ("0", "返回主菜单"),
]
STATS_OPTIONS = [
    ("1", "描述性统计"),
    ("2", "数值字段频数分布"),
    ("3", "相关系数矩阵"),
    ("0", "返回主菜单"),
]
EXPORT_OPTIONS = [
    ("1", "按分类字段拆分预览"),
    ("2", "拆分导出为多个 Excel 文件（每个分类一个工作簿）"),
    ("3", "批量导出 CSV（每个分类一个文件）"),
    ("4", "导出当前数据（单个文件）"),
    ("0", "返回主菜单"),
]
HISTORY_OPTIONS = [
    ("1", "查看操作历史记录"),
    ("2", "加载历史结果为当前数据"),
    ("3", "查看导出格式规则"),
    ("4", "清空导出格式规则"),
    ("0", "返回主菜单"),
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def run_menu(title, options, actions, state):
    """Generic submenu loop. Operation errors are shown in Chinese and the loop continues."""
    while True:
        print_title(title)
        key = menu_choice(options)
        if key == "0":
            return
        try:
            actions[key](state)
        except Exception as exc:  # noqa: BLE001 - user-facing error report
            print(f"操作失败：{exc}")


def ask_mapped(prompt, mapping):
    label = ask_from_list(prompt, list(mapping.keys()))
    return mapping[label]


def require_data(state):
    if state.current_df is None:
        raise ValueError("尚未加载数据，请先在【数据导入】模块中导入数据。")
    return state.current_df


def require_file(state):
    if not state.file_path:
        raise ValueError("请先选择 Excel 文件。")


def show_table(df, max_rows=None):
    data = df.head(max_rows) if max_rows else df
    print(data.to_string())


def _print_status(state):
    if state.current_df is None:
        print("当前数据：未加载")
    else:
        rows, cols = state.current_df.shape
        print(f"当前数据：{state.current_name}（{rows} 行 × {cols} 列）")


def _finish(state, operation, result, summary):
    """Preview a transformation result, record it in history and optionally make it current."""
    print("\n结果预览：")
    show_table(result, state.preview_rows)
    print(f"结果共 {len(result)} 行，{result.shape[1]} 列。")
    state.record(operation, summary, df=result)
    if ask_yes_no("是否将结果设为当前数据？", default=True):
        state.set_current(state.current_name, result)
        print("已更新当前数据。")


def _ask_custom_date_format():
    while True:
        fmt = ask("请输入日期格式（strftime 语法，如 %d-%m-%Y）")
        try:
            datetime.datetime(2024, 1, 2, 3, 4, 5).strftime(fmt)
        except ValueError:
            print("输入无效：日期格式不合法，请重新输入。")
            continue
        return fmt


def _ask_rules(state):
    if not state.format_rules:
        print("提示：当前未配置导出格式规则，将按原始数据导出。")
        return None
    if ask_yes_no(f"是否应用已配置的 {len(state.format_rules)} 条导出格式规则？", default=True):
        return list(state.format_rules)
    return None


def _ask_dir(default):
    raw = ask(f"请输入输出目录（默认 {default}）", allow_empty=True)
    return raw or default


def _ask_optional_prefix_suffix():
    prefix = ask("请输入前缀文本（可留空）", allow_empty=True)
    suffix = ask("请输入后缀文本（可留空）", allow_empty=True)
    return prefix, suffix


# ---------------------------------------------------------------------------
# Module 1: data import
# ---------------------------------------------------------------------------
def _import_file(state):
    path = ask_file_path("请输入 Excel 文件路径 (.xlsx/.xls)", exts=(".xlsx", ".xls"))
    names = data_io.list_sheet_names(path)
    state.file_path = path
    state.sheet_names = names
    state.datasets = {}
    state.set_current(None, None)
    print(f"文件共包含 {len(names)} 个工作表：")
    for idx, name in enumerate(names, 1):
        print(f"  {idx}. {name}")
    state.record("选择文件", f"{path}，工作表 {len(names)} 个")


def _import_single(state):
    require_file(state)
    name = ask_from_list("请选择要导入的工作表", state.sheet_names)
    df = data_io.load_sheet(state.file_path, name)
    state.datasets[name] = df
    state.set_current(name, df)
    print(f"已导入工作表 '{name}'：{df.shape[0]} 行 × {df.shape[1]} 列。")
    state.record("导入工作表", f"{name}（{df.shape[0]}×{df.shape[1]}）")


def _import_batch(state):
    require_file(state)
    names = ask_multi_from_list("请选择要批量导入的工作表", state.sheet_names, min_count=1)
    loaded = data_io.load_sheets(state.file_path, names)
    state.datasets.update(loaded)
    state.set_current(names[0], loaded[names[0]])
    for name, df in loaded.items():
        print(f"  已导入 '{name}'：{df.shape[0]} 行 × {df.shape[1]} 列")
    print(f"当前数据集已设为 '{names[0]}'。")
    state.record("批量导入工作表", f"{', '.join(names)}")


def _show_metadata(state):
    df = require_data(state)
    print(f"数据集 '{state.current_name}'：共 {len(df)} 行，{df.shape[1]} 列")
    meta = data_io.build_metadata(df)
    show_table(meta)


def _preview(state):
    df = require_data(state)
    n = ask_int("请输入预览行数", default=state.preview_rows, min_value=1, max_value=1000)
    state.preview_rows = n
    show_table(data_io.preview_data(df, n))


def _switch_dataset(state):
    if not state.datasets:
        raise ValueError("尚未导入任何工作表。")
    name = ask_from_list("请选择数据集", list(state.datasets.keys()))
    state.set_current(name, state.datasets[name])
    print(f"当前数据集已切换为 '{name}'。")


IMPORT_ACTIONS = {
    "1": _import_file,
    "2": _import_single,
    "3": _import_batch,
    "4": _show_metadata,
    "5": _preview,
    "6": _switch_dataset,
}


# ---------------------------------------------------------------------------
# Module 2: data format operations
# ---------------------------------------------------------------------------
def _rows_to_columns(state):
    df = require_data(state)
    keys = ask_multi_columns(df, "请选择聚合键字段", min_count=1)
    candidates = [str(c) for c in df.columns if str(c) not in keys]
    if not candidates:
        raise ValueError("没有可用的值字段（值字段需与键字段不同）。")
    value = ask_from_list("请选择值字段", candidates)
    mode = ask_mapped("请选择转换模式", {"聚合（每个键一行）": "aggregate",
                                         "展开（每个键生成多列）": "spread"})
    agg = "first"
    if mode == "aggregate":
        agg = ask_mapped("请选择聚合方式", AGG_OPTIONS)
    connector = ask("请输入中间连接符（留空默认 ', '）", allow_empty=True) or ", "
    prefix, suffix = _ask_optional_prefix_suffix()
    result = dp.rows_to_columns(df, keys, value, mode=mode, agg=agg,
                                connector=connector, prefix=prefix, suffix=suffix)
    _finish(state, "行转列", result, f"键={keys}，值={value}，模式={mode}，聚合={agg}")


def _columns_to_rows(state):
    df = require_data(state)
    column = ask_column(df, "请选择要拆分的字段")
    delimiter = ask_mapped("请选择分隔符", DELIMITER_OPTIONS)
    quote_mode = ask_mapped("请选择文本标记模式", QUOTE_OPTIONS)
    prefix, suffix = _ask_optional_prefix_suffix()
    result = dp.columns_to_rows(df, column, delimiter, quote_mode, prefix, suffix)
    _finish(state, "列转行", result, f"字段={column}，分隔符={delimiter!r}，标记={quote_mode}")


def _enum_replace(state):
    df = require_data(state)
    column = ask_column(df, "请选择要替换的字段")
    path = ask_file_path("请输入映射文件路径（csv/xlsx，前两列为 原值、新值）",
                         exts=(".csv", ".xlsx", ".xls"))
    mapping = dp.load_mapping_file(path)
    result = dp.replace_enum(df, column, mapping)
    _finish(state, "枚举值替换", result, f"字段={column}，映射 {len(mapping)} 条")
    if ask_yes_no("是否将该映射加入导出格式规则？", default=False):
        state.format_rules.append({"type": "enum", "column": column, "mapping": mapping})
        print("已加入导出格式规则。")


def _numeric_format(state):
    df = require_data(state)
    column = ask_column(df, "请选择数值字段", numeric_only=True)
    mode = ask_mapped("请选择数值格式", NUMERIC_MODE_OPTIONS)
    decimals = ask_int("请输入小数位数", default=2, min_value=0, max_value=10)
    result = dp.format_numeric(df, column, decimals, mode)
    _finish(state, "数值格式化", result, f"字段={column}，格式={mode}，小数位={decimals}")
    if ask_yes_no("是否将该格式加入导出格式规则？", default=False):
        state.format_rules.append({"type": "numeric", "column": column,
                                   "mode": mode, "decimals": decimals})
        print("已加入导出格式规则。")


def _date_standardize(state):
    df = require_data(state)
    column = ask_column(df, "请选择日期字段")
    fmt = ask_mapped("请选择日期格式", DATE_FORMAT_OPTIONS)
    if fmt is None:
        fmt = _ask_custom_date_format()
    result = dp.standardize_dates(df, column, fmt)
    _finish(state, "日期标准化", result, f"字段={column}，格式={fmt}")
    if ask_yes_no("是否将该日期格式加入导出格式规则？", default=False):
        state.format_rules.append({"type": "date", "column": column, "format": fmt})
        print("已加入导出格式规则。")


def _string_process(state):
    df = require_data(state)
    column = ask_column(df, "请选择字段")
    mode = ask_mapped("请选择字符串处理方式", STRING_MODE_OPTIONS)
    result = dp.process_strings(df, column, mode)
    _finish(state, "字符串处理", result, f"字段={column}，方式={mode}")
    if ask_yes_no("是否将该字符串处理加入导出格式规则？", default=False):
        state.format_rules.append({"type": "string", "column": column, "mode": mode})
        print("已加入导出格式规则。")


FORMAT_ACTIONS = {
    "1": _rows_to_columns,
    "2": _columns_to_rows,
    "3": _enum_replace,
    "4": _numeric_format,
    "5": _date_standardize,
    "6": _string_process,
}


# ---------------------------------------------------------------------------
# Module 3: data content cleaning
# ---------------------------------------------------------------------------
def _missing_stats(state):
    df = require_data(state)
    field_df, record_df, rows_with_missing = dp.missing_summary(df)
    if len(df):
        ratio = rows_with_missing / len(df) * 100
        print(f"总记录数：{len(df)}，含缺失值的记录数：{rows_with_missing}（{ratio:.2f}%）")
    else:
        print("数据为空。")
    print("\n按字段统计：")
    show_table(field_df)
    print("\n按记录统计（每条记录的缺失字段数分布）：")
    show_table(record_df)
    state.record("缺失值统计", f"含缺失记录 {rows_with_missing} 条", df=field_df)


def _delete_missing(state):
    df = require_data(state)
    how = ask_mapped("请选择删除规则", DELETE_HOW_OPTIONS)
    columns = None
    if ask_yes_no("是否仅针对部分字段判断缺失？", default=False):
        columns = ask_multi_columns(df, "请选择字段")
    result = dp.delete_missing(df, how, columns)
    print(f"删除前 {len(df)} 行，删除后 {len(result)} 行。")
    _finish(state, "删除缺失值", result, f"规则={how}，字段={columns or '全部'}")


def _fill_missing(state):
    df = require_data(state)
    column = ask_column(df, "请选择要填充的字段")
    method = ask_mapped("请选择填充方法", FILL_OPTIONS)
    result = dp.handle_missing_values_fill(df, column, method)
    remaining = int(result[column].isna().sum())
    print(f"填充后字段 '{column}' 剩余缺失值：{remaining}")
    _finish(state, "缺失值填充", result, f"字段={column}，方法={method}")


def _iqr_detect(state):
    df = require_data(state)
    column = ask_column(df, "请选择数值字段", numeric_only=True)
    series = pd.to_numeric(df[column], errors="coerce")
    lower, upper = an.iqr_bounds(series)
    outliers = an.detect_outliers_iqr(df, column)
    print(f"IQR 下界：{lower:.4f}，上界：{upper:.4f}")
    ratio = len(outliers) / len(df) * 100 if len(df) else 0.0
    print(f"异常值数量：{len(outliers)}（{ratio:.2f}%）")
    if len(outliers):
        show_table(outliers, state.preview_rows)
    state.record("IQR异常值检测", f"字段={column}，异常值 {len(outliers)} 条", df=outliers)


def _outlier_handle(state):
    df = require_data(state)
    column = ask_column(df, "请选择数值字段", numeric_only=True)
    method = ask_mapped("请选择检测方法", OUTLIER_METHOD_OPTIONS)
    if method == "iqr":
        threshold = ask_float("请输入 IQR 倍数 k", default=1.5, min_value=0.0)
    else:
        threshold = ask_float("请输入 Z-score 阈值", default=3.0, min_value=0.0)
    action = ask_mapped("请选择异常值处理方式", OUTLIER_ACTION_OPTIONS)
    result = dp.handle_outliers(df, column, action, method, threshold)
    _finish(state, "异常值处理", result,
            f"字段={column}，方法={method}，阈值={threshold}，处理={action}")


def _zscore_normalize(state):
    df = require_data(state)
    column = ask_column(df, "请选择数值字段", numeric_only=True)
    result = dp.zscore_transform(df, column)
    _finish(state, "Z-score标准化", result, f"字段={column}，新增列={column}_Z值")


CLEAN_ACTIONS = {
    "1": _missing_stats,
    "2": _delete_missing,
    "3": _fill_missing,
    "4": _iqr_detect,
    "5": _outlier_handle,
    "6": _zscore_normalize,
}


# ---------------------------------------------------------------------------
# Module 4: statistical analysis
# ---------------------------------------------------------------------------
def _descriptive(state):
    df = require_data(state)
    column = ask_column(df, "请选择字段")
    stats = an.get_descriptive_stats(df, column)
    if "quartiles" in stats:
        q = stats["quartiles"]
        rows = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差（样本）", stats["std"]),
            ("极差", stats["range"]),
            ("25% 分位数", q["25%"]),
            ("75% 分位数", q["75%"]),
        ]
        result = pd.DataFrame(rows, columns=["指标", "数值"])
    else:
        counts = stats["counts"]
        freqs = stats["frequencies"]
        result = pd.DataFrame({
            "取值": list(counts.keys()),
            "频数": list(counts.values()),
            "频率(%)": [round(freqs[k] * 100, 2) for k in counts],
        })
        print(f"唯一值个数：{stats['unique_count']}")
        mode = stats["mode"]
        if mode is None:
            mode_text = "无"
        elif isinstance(mode, list):
            mode_text = ", ".join(map(str, mode))
        else:
            mode_text = str(mode)
        print(f"众数：{mode_text}")
    show_table(result, state.preview_rows)
    state.record("描述性统计", f"字段={column}", df=result)


def _frequency(state):
    df = require_data(state)
    column = ask_column(df, "请选择数值字段", numeric_only=True)
    method = ask_mapped("请选择分箱方式", BIN_METHOD_OPTIONS)
    bins = ask_int("请输入分箱数", default=10, min_value=1, max_value=1000)
    table = an.frequency_distribution(df, column, bins, method)
    show_table(table)
    state.record("频数分布", f"字段={column}，方式={method}，箱数={bins}", df=table)


def _correlation(state):
    df = require_data(state)
    cols = ask_multi_columns(df, "请选择数值字段（至少两个）", numeric_only=True, min_count=2)
    method = ask_mapped("请选择相关系数方法", CORR_METHOD_OPTIONS)
    corr = an.correlation_matrix(df, cols, method)
    table = corr.round(4).copy()
    table.insert(0, "字段", table.index)
    table = table.reset_index(drop=True)
    show_table(table)
    state.record("相关系数矩阵", f"字段={cols}，方法={method}", df=table)


STATS_ACTIONS = {
    "1": _descriptive,
    "2": _frequency,
    "3": _correlation,
}


# ---------------------------------------------------------------------------
# Module 5: splitting and export
# ---------------------------------------------------------------------------
def _split_preview(state):
    df = require_data(state)
    column = ask_column(df, "请选择分类字段")
    groups = ex.split_by_column(df, column)
    print(f"按字段 '{column}' 共拆分为 {len(groups)} 个分组：")
    for key, sub in groups.items():
        print(f"  {key}: {len(sub)} 行")


def _split_excel(state):
    df = require_data(state)
    column = ask_column(df, "请选择分类字段")
    groups = ex.split_by_column(df, column)
    out_dir = _ask_dir("output_excel")
    rules = _ask_rules(state)
    paths = ex.export_split_excel(groups, out_dir, rules)
    print(f"已导出 {len(paths)} 个 Excel 文件到：{os.path.abspath(out_dir)}")
    for path in paths:
        print(f"  {path}")
    state.record("拆分导出Excel", f"字段={column}，文件 {len(paths)} 个")


def _split_csv(state):
    df = require_data(state)
    column = ask_column(df, "请选择分类字段")
    sep = ask_mapped("请选择 CSV 分隔符", SPLIT_SEP_OPTIONS)
    encoding = ask("请输入文件编码（默认 utf-8-sig）", allow_empty=True) or "utf-8-sig"
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"无效的编码名称：{encoding}") from exc
    groups = ex.split_by_column(df, column)
    out_dir = _ask_dir("output_csv")
    rules = _ask_rules(state)
    paths = ex.export_split_csv(groups, out_dir, rules, sep, encoding)
    print(f"已导出 {len(paths)} 个 CSV 文件到：{os.path.abspath(out_dir)}")
    for path in paths:
        print(f"  {path}")
    state.record("批量导出CSV", f"字段={column}，文件 {len(paths)} 个")


def _export_current(state):
    df = require_data(state)
    path = ask("请输入输出文件路径（.xlsx 或 .csv）")
    if os.path.splitext(path)[1].lower() not in (".xlsx", ".csv"):
        raise ValueError("仅支持导出为 .xlsx 或 .csv 文件。")
    rules = _ask_rules(state)
    written = ex.export_dataframe(df, path, rules)
    print(f"已导出到：{os.path.abspath(written)}")
    state.record("导出当前数据", f"文件={written}")


EXPORT_ACTIONS = {
    "1": _split_preview,
    "2": _split_excel,
    "3": _split_csv,
    "4": _export_current,
}


# ---------------------------------------------------------------------------
# Module 6: history and state
# ---------------------------------------------------------------------------
def _history_view(state):
    if not state.history:
        print("暂无历史记录。")
        return
    table = pd.DataFrame([{
        "编号": e.get("id"),
        "时间": e.get("time"),
        "操作": e.get("operation"),
        "摘要": e.get("summary"),
        "结果文件": e.get("result_file") or "-",
    } for e in state.history])
    show_table(table)


def _history_load(state):
    if not state.history:
        raise ValueError("暂无历史记录可加载。")
    entry_id = ask_int("请输入要加载的记录编号", min_value=1)
    df = state.load_history_result(entry_id)
    print(f"已将记录 {entry_id} 的结果加载为当前数据（{len(df)} 行 × {df.shape[1]} 列）。")
    show_table(df, state.preview_rows)


def _rules_view(state):
    if not state.format_rules:
        print("当前没有导出格式规则。")
        return
    for idx, rule in enumerate(state.format_rules, 1):
        params = {k: v for k, v in rule.items() if k not in ("type", "column", "mapping")}
        extra = f"，映射 {len(rule['mapping'])} 条" if "mapping" in rule else ""
        print(f"  {idx}. 类型={rule.get('type')}，字段={rule.get('column')}，参数={params}{extra}")


def _rules_clear(state):
    if not state.format_rules:
        print("当前没有导出格式规则。")
        return
    if ask_yes_no("确定清空所有导出格式规则吗？", default=False):
        state.format_rules.clear()
        print("已清空导出格式规则。")


HISTORY_ACTIONS = {
    "1": _history_view,
    "2": _history_load,
    "3": _rules_view,
    "4": _rules_clear,
}


# ---------------------------------------------------------------------------
# Module handlers
# ---------------------------------------------------------------------------
def handle_import(state):
    run_menu("【模块一】数据导入与元信息解析", IMPORT_OPTIONS, IMPORT_ACTIONS, state)


def handle_format(state):
    run_menu("【模块二】数据格式操作", FORMAT_OPTIONS, FORMAT_ACTIONS, state)


def handle_cleaning(state):
    run_menu("【模块三】数据内容清洗", CLEAN_OPTIONS, CLEAN_ACTIONS, state)


def handle_stats(state):
    run_menu("【模块四】统计分析", STATS_OPTIONS, STATS_ACTIONS, state)


def handle_export(state):
    run_menu("【模块五】数据拆分与导出", EXPORT_OPTIONS, EXPORT_ACTIONS, state)


def handle_history(state):
    run_menu("【模块六】历史记录与状态管理", HISTORY_OPTIONS, HISTORY_ACTIONS, state)


HANDLERS = {
    "1": handle_import,
    "2": handle_format,
    "3": handle_cleaning,
    "4": handle_stats,
    "5": handle_export,
    "6": handle_history,
}


# ---------------------------------------------------------------------------
# Application loop
# ---------------------------------------------------------------------------
def run_app():
    state = AppState()
    print_title("命令行数据预处理与分析工具")
    target = None
    while True:
        try:
            if target is None:
                print_title("主菜单")
                _print_status(state)
                key = menu_choice(MAIN_OPTIONS)
                if key == "0":
                    break
                target = key
            HANDLERS[target](state)
            target = None
        except ReturnToMain:
            target = None
        except SwitchModule as signal:
            target = signal.target
        except QuitProgram:
            break
    print("感谢使用，再见！")
