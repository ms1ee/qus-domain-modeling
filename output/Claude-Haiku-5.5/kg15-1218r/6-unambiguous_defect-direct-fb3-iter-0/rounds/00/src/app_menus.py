"""交互式菜单模块：将各功能模块组织为命令行操作流程，并处理用户输入。"""
import os

import pandas as pd
from pandas.api import types as ptypes

import analysis
import data_io
import data_processor as dp
import exporter
from cli_utils import (
    NavigationRequest,
    ask,
    ask_choice,
    ask_column,
    ask_float,
    ask_index_list,
    ask_int,
    ask_nonempty,
    ask_yes_no,
    print_df,
    print_title,
)

DEFAULT_PREVIEW_ROWS = 10

MAIN_MENU_ITEMS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "历史记录"),
]

FILL_METHOD_ITEMS = [
    ("mean", "均值（数值型）"),
    ("median", "中位数（数值型）"),
    ("mode", "众数"),
    ("zero", "填充 0（数值型）"),
    ("unknown", "填充 '未知'"),
    ("ffill", "向前填充"),
    ("bfill", "向后填充"),
    ("constant", "自定义常量"),
]

DATE_FORMAT_ITEMS = [
    ("ISO 8601 日期 (YYYY-MM-DD)", "%Y-%m-%d"),
    ("ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)", "%Y-%m-%dT%H:%M:%S"),
    ("YYYY/MM/DD", "%Y/%m/%d"),
    ("DD/MM/YYYY", "%d/%m/%Y"),
    ("YYYY年MM月DD日", "%Y年%m月%d日"),
    ("自定义格式", None),
]

STRING_MODE_ITEMS = [
    ("转大写", "upper"),
    ("转小写", "lower"),
    ("首字母大写", "title"),
    ("去除所有空格", "remove_spaces"),
    ("去除首尾空格并压缩中间空格", "trim"),
    ("过滤特殊字符（保留字母、数字、汉字）", "filter_special"),
]

NUMERIC_MODE_ITEMS = [
    ("四舍五入保留小数位", "decimal"),
    ("百分比格式（字符串）", "percent"),
    ("科学计数法（字符串）", "scientific"),
]

ROW_CONNECTOR_ITEMS = [
    ("逗号 ,", ","),
    ("分号 ;", ";"),
    ("空格", " "),
    ("换行", "\n"),
    ("竖线 |", "|"),
    ("自定义", None),
]

CSV_SEP_ITEMS = [("逗号 ,", ","), ("分号 ;", ";"), ("制表符 Tab", "\t")]
CSV_ENCODING_ITEMS = ["utf-8-sig（Excel 兼容）", "utf-8", "gbk"]
CSV_ENCODING_VALUES = ["utf-8-sig", "utf-8", "gbk"]


# ---------------------------------------------------------------------------
# 通用辅助
# ---------------------------------------------------------------------------

def require_data(state) -> bool:
    if state.data is None:
        print("尚未导入数据，请先执行【数据导入】。")
        return False
    return True


def run_submenu(title: str, options: list, state) -> None:
    """通用子菜单循环。options: [(标签, 处理函数(state))]。输入 0 返回上级。"""
    while True:
        print_title(title)
        for i, (label, _) in enumerate(options, 1):
            print(f"  {i}. {label}")
        print("  0. 返回上级菜单（:m 主菜单 / :q 退出 / :1~:6 直接切换功能）")
        choice = ask_int("请选择操作编号", min_value=0, max_value=len(options))
        if choice == 0:
            return
        try:
            options[choice - 1][1](state)
        except NavigationRequest:
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")


def offer_save(state, operation: str, summary: str, df=None) -> None:
    """询问是否将本次结果保存到历史记录。"""
    if ask_yes_no("是否保存本次结果到历史记录", False):
        record = state.history.add(operation, summary, df)
        print(f"已保存历史记录，编号 {record['id']}。")


def _numeric_columns(df: pd.DataFrame) -> list:
    return [c for c in df.columns
            if ptypes.is_numeric_dtype(df[c]) and not ptypes.is_bool_dtype(df[c])]


def _pick_numeric(state, prompt: str):
    columns = _numeric_columns(state.data)
    if not columns:
        print("当前数据中没有数值型字段。")
        return None
    return ask_column(prompt, columns)


def _ask_file_path(prompt: str) -> str:
    while True:
        raw = ask_nonempty(prompt).strip().strip('"').strip("'")
        try:
            data_io.validate_excel_path(raw)
            return raw
        except (FileNotFoundError, ValueError) as exc:
            print(f"输入无效：{exc}")


def _ask_output_dir(default: str) -> str:
    return ask_nonempty("请输入输出目录", default)


# ---------------------------------------------------------------------------
# 1. 数据导入
# ---------------------------------------------------------------------------

def import_data_action(state) -> None:
    path = _ask_file_path("请输入 Excel 文件路径（.xlsx/.xls）")
    sheets = data_io.list_sheets(path)
    print_title(f"共发现 {len(sheets)} 个工作表")
    for i, name in enumerate(sheets, 1):
        print(f"  {i}. {name}")
    mode = ask_choice("请选择导入方式", ["导入单个工作表", "导入多个工作表", "导入全部工作表"])
    if mode == 0:
        indices = [ask_choice("请选择工作表", sheets)]
    elif mode == 1:
        indices = ask_index_list("请输入要导入的工作表编号", sheets, allow_all=False)
    else:
        indices = list(range(len(sheets)))
    selected = [sheets[i] for i in indices]
    frames = data_io.read_sheets(path, selected)
    state.sheets = frames
    state.source_path = path
    state.set_active(selected[0])
    print(f"已导入 {len(selected)} 个工作表：{', '.join(selected)}")
    if len(selected) > 1:
        idx = ask_choice("请选择当前工作表", selected, default=1)
        state.set_active(selected[idx])
    print(f"当前工作表：{state.active_sheet}，共 {len(state.data)} 行 x {len(state.data.columns)} 列。")


def show_metadata_action(state) -> None:
    if not require_data(state):
        return
    meta = data_io.get_metadata(state.data)
    print_title(f"数据元信息（工作表：{state.active_sheet}，{len(state.data)} 行）")
    print_df(meta, max_rows=None)
    offer_save(state, "数据元信息", f"工作表{state.active_sheet}元信息", meta)


def preview_action(state) -> None:
    if not require_data(state):
        return
    n = ask_int("请输入预览行数", default=DEFAULT_PREVIEW_ROWS, min_value=1, max_value=10000)
    print_title(f"数据预览（前 {n} 行）")
    print_df(data_io.preview_data(state.data, n), max_rows=None)


def switch_sheet_action(state) -> None:
    if len(state.sheets) <= 1:
        print("当前仅导入了一个工作表，无需切换。")
        return
    names = list(state.sheets.keys())
    idx = ask_choice("请选择要切换的工作表", names)
    state.set_active(names[idx])
    print(f"已切换到工作表：{state.active_sheet}")


def menu_import(state) -> None:
    run_submenu("数据导入", [
        ("导入工作表", import_data_action),
        ("查看数据元信息", show_metadata_action),
        ("数据预览", preview_action),
        ("切换当前工作表", switch_sheet_action),
    ], state)


# ---------------------------------------------------------------------------
# 2. 数据格式操作
# ---------------------------------------------------------------------------

def _choose_connector() -> str:
    idx = ask_choice("请选择中间连接符", [label for label, _ in ROW_CONNECTOR_ITEMS], default=1)
    value = ROW_CONNECTOR_ITEMS[idx][1]
    if value is None:
        value = ask_nonempty("请输入自定义连接符")
    return value


def row_to_column_action(state) -> None:
    if not require_data(state):
        return
    df = state.data
    columns = list(df.columns)
    key_idx = ask_index_list("请选择聚合关键字段", columns, allow_all=False)
    keys = [columns[i] for i in key_idx]
    remaining = [c for c in columns if c not in keys]
    if not remaining:
        print("没有可作为值字段的剩余字段。")
        return
    value_col = ask_column("请选择值字段", remaining)
    connector = _choose_connector()
    prefix = ask("请输入每个值的前缀文本（可留空）", default="")
    suffix = ask("请输入每个值的后缀文本（可留空）", default="")
    result = dp.row_to_column(df, keys, value_col, connector, prefix, suffix)
    print_title(f"行转列结果（共 {len(result)} 组）")
    print_df(result.head(DEFAULT_PREVIEW_ROWS), max_rows=None)
    if ask_yes_no("是否用转换结果替换当前数据", True):
        state.data = result
        print("当前数据已更新。")
        offer_save(state, "行转列", f"关键字段={keys}, 值字段={value_col}", result)


def column_to_row_action(state) -> None:
    if not require_data(state):
        return
    df = state.data
    column = ask_column("请选择要拆分的字段", list(df.columns))
    detected = dp.detect_delimiter(df[column])
    print(f"自动识别的分隔符：{dp.DELIMITER_LABELS[detected]}")
    delimiter_keys = list(dp.DELIMITER_LABELS.keys())
    options = ["自动识别（推荐）"] + [dp.DELIMITER_LABELS[k] for k in delimiter_keys]
    idx = ask_choice("请选择分隔符", options, default=1)
    delimiter = None if idx == 0 else delimiter_keys[idx - 1]
    quote_keys = list(dp.QUOTE_MODE_LABELS.keys())
    q_idx = ask_choice("请选择文本标记方式", [dp.QUOTE_MODE_LABELS[k] for k in quote_keys], default=1)
    quote_mode = quote_keys[q_idx]
    prefix = ask("请输入每个值的前缀文本（可留空）", default="")
    suffix = ask("请输入每个值的后缀文本（可留空）", default="")
    result = dp.column_to_row(df, column, delimiter, prefix, suffix, quote_mode)
    print_title(f"列转行结果（共 {len(result)} 行）")
    print_df(result.head(DEFAULT_PREVIEW_ROWS), max_rows=None)
    if ask_yes_no("是否用转换结果替换当前数据", True):
        state.data = result
        print("当前数据已更新。")
        offer_save(state, "列转行", f"字段={column}", result)


def menu_transform(state) -> None:
    run_submenu("行列转换", [
        ("行转列（按关键字段聚合）", row_to_column_action),
        ("列转行（逐行拆分）", column_to_row_action),
    ], state)


def _manual_mapping() -> dict:
    mapping = {}
    print("请逐行输入映射，格式：原值=新值，输入空行结束。")
    while True:
        raw = ask("映射")
        if raw == "":
            break
        if "=" not in raw:
            print("格式错误：请使用 原值=新值 的格式。")
            continue
        old, new = raw.split("=", 1)
        mapping[old.strip()] = new.strip()
    if not mapping:
        raise ValueError("未输入任何映射记录")
    return mapping


def _configure_rule(state, rule: dict) -> None:
    """配置格式规则：可立即应用到当前数据，或保存为导出时应用的规则。"""
    if ask_yes_no("是否立即应用到当前数据（选否则仅保存为导出时的格式规则）", True):
        state.data = dp.apply_rule(state.data, rule)
        print("格式规则已应用到当前数据。")
        print_df(state.data.head(DEFAULT_PREVIEW_ROWS), max_rows=None)
    else:
        state.format_rules.append(rule)
        print("已保存为导出时应用的格式规则。")


def enum_replace_action(state) -> None:
    if not require_data(state):
        return
    column = ask_column("请选择要替换的字段", list(state.data.columns))
    source = ask_choice("请选择映射来源", ["手动输入映射", "从映射文件读取（首行表头，前两列为原值/新值）"], default=1)
    if source == 0:
        mapping = _manual_mapping()
    else:
        path = ask_nonempty("请输入映射文件路径（.xlsx/.xls/.csv）").strip('"').strip("'")
        mapping = dp.load_mapping_file(path)
    print(f"已加载 {len(mapping)} 条映射记录。")
    _configure_rule(state, {"type": "enum", "column": column, "mapping": mapping})


def numeric_format_action(state) -> None:
    if not require_data(state):
        return
    columns = _numeric_columns(state.data)
    if not columns:
        print("当前数据中没有数值型字段。")
        return
    column = ask_column("请选择要格式化的数值字段", columns)
    idx = ask_choice("请选择格式化方式", [label for label, _ in NUMERIC_MODE_ITEMS], default=1)
    mode = NUMERIC_MODE_ITEMS[idx][1]
    decimals = ask_int("请输入小数位数", default=2, min_value=0, max_value=15)
    _configure_rule(state, {"type": "numeric", "column": column, "mode": mode, "decimals": decimals})


def date_format_action(state) -> None:
    if not require_data(state):
        return
    column = ask_column("请选择要标准化的字段", list(state.data.columns))
    idx = ask_choice("请选择日期格式", [label for label, _ in DATE_FORMAT_ITEMS], default=1)
    fmt = DATE_FORMAT_ITEMS[idx][1]
    if fmt is None:
        fmt = ask_nonempty("请输入日期格式（如 %Y-%m-%d）")
    _configure_rule(state, {"type": "date", "column": column, "format": fmt})


def string_process_action(state) -> None:
    if not require_data(state):
        return
    column = ask_column("请选择要处理的字段", list(state.data.columns))
    idx = ask_choice("请选择字符串处理方式", [label for label, _ in STRING_MODE_ITEMS], default=1)
    mode = STRING_MODE_ITEMS[idx][1]
    _configure_rule(state, {"type": "string", "column": column, "mode": mode})


def describe_rule(rule: dict) -> str:
    kind = rule["type"]
    if kind == "enum":
        return f"枚举替换 字段[{rule['column']}] 映射{len(rule['mapping'])}项"
    if kind == "numeric":
        return f"数值格式化 字段[{rule['column']}] 方式={rule['mode']} 小数位={rule['decimals']}"
    if kind == "date":
        return f"日期标准化 字段[{rule['column']}] 格式={rule['format']}"
    if kind == "string":
        return f"字符串处理 字段[{rule['column']}] 方式={rule['mode']}"
    return str(rule)


def show_rules_action(state) -> None:
    if not state.format_rules:
        print("当前没有已配置的导出格式规则。")
        return
    print_title("已配置的导出格式规则")
    for i, rule in enumerate(state.format_rules, 1):
        print(f"  {i}. {describe_rule(rule)}")
    if ask_yes_no("是否清空所有格式规则", False):
        state.format_rules = []
        print("已清空格式规则。")


def menu_formatting(state) -> None:
    run_submenu("数据格式化", [
        ("枚举值替换", enum_replace_action),
        ("数值格式化", numeric_format_action),
        ("日期标准化", date_format_action),
        ("字符串处理", string_process_action),
        ("查看/清空导出格式规则", show_rules_action),
    ], state)


def menu_format(state) -> None:
    run_submenu("数据格式操作", [
        ("行列转换", menu_transform),
        ("数据格式化", menu_formatting),
    ], state)


# ---------------------------------------------------------------------------
# 3. 数据内容清洗
# ---------------------------------------------------------------------------

def missing_statistics_action(state) -> None:
    if not require_data(state):
        return
    field_df, record_df = dp.missing_statistics(state.data)
    print_title("字段维度缺失统计")
    print_df(field_df, max_rows=None)
    print_title("记录维度缺失统计")
    print_df(record_df, max_rows=None)
    offer_save(state, "缺失值统计", "字段与记录维度缺失统计", field_df)


def delete_missing_action(state) -> None:
    if not require_data(state):
        return
    df = state.data
    scope = ask_choice("请选择删除范围", ["任一字段缺失即删除整条记录", "仅针对指定字段判断"], default=1)
    subset = None
    if scope == 1:
        columns = list(df.columns)
        idx = ask_index_list("请选择用于判断缺失的字段", columns)
        subset = [columns[i] for i in idx]
    before = len(df)
    state.data = dp.delete_missing(df, subset)
    print(f"删除完成：删除前 {before} 行，删除后 {len(state.data)} 行。")


def fill_missing_action(state) -> None:
    if not require_data(state):
        return
    df = state.data
    column = ask_column("请选择要填充的字段", list(df.columns))
    idx = ask_choice("请选择填充方式", [label for _, label in FILL_METHOD_ITEMS], default=1)
    method = FILL_METHOD_ITEMS[idx][0]
    before = int(df[column].isna().sum())
    if method == "constant":
        raw = ask_nonempty("请输入填充常量")
        value = raw
        if ptypes.is_numeric_dtype(df[column]):
            try:
                value = float(raw)
            except ValueError:
                print("输入的不是数字，将按文本填充。")
        state.data = dp.fill_missing_constant(df, column, value)
    else:
        state.data = dp.handle_missing_values_fill(df, column, method)
    after = int(state.data[column].isna().sum())
    print(f"填充完成：字段 {column} 缺失数由 {before} 变为 {after}。")


def missing_handling_action(state) -> None:
    run_submenu("缺失值处理", [
        ("删除含缺失值的记录", delete_missing_action),
        ("填充缺失值", fill_missing_action),
    ], state)


def iqr_detect_action(state) -> None:
    if not require_data(state):
        return
    column = _pick_numeric(state, "请选择要检测的数值字段")
    if column is None:
        return
    bounds = analysis.iqr_bounds(state.data, column)
    print(f"Q1={bounds['q1']:.4f}  Q3={bounds['q3']:.4f}  IQR={bounds['iqr']:.4f}  "
          f"下界={bounds['lower']:.4f}  上界={bounds['upper']:.4f}")
    outliers = analysis.detect_outliers_iqr(state.data, column)
    print(f"检测到异常记录 {len(outliers)} 条：")
    print_df(outliers, max_rows=None)
    offer_save(state, "IQR异常值检测", f"字段{column}: 异常记录{len(outliers)}条", outliers)


def iqr_mark_action(state) -> None:
    if not require_data(state):
        return
    column = _pick_numeric(state, "请选择要标记异常值的数值字段")
    if column is None:
        return
    state.data = analysis.mark_outliers_iqr(state.data, column)
    flagged = int(state.data[f"{column}_IQR异常"].sum())
    print(f"已新增标记列 {column}_IQR异常，共标记 {flagged} 条异常记录。")


def iqr_replace_action(state) -> None:
    if not require_data(state):
        return
    column = _pick_numeric(state, "请选择要处理异常值的数值字段")
    if column is None:
        return
    keys = ["clip", "median", "nan"]
    idx = ask_choice("请选择处理方式", ["截断到 IQR 上下界", "替换为中位数", "替换为缺失值"], default=1)
    state.data = analysis.replace_outliers_iqr(state.data, column, keys[idx])
    print("异常值处理完成。")


def zscore_action(state) -> None:
    if not require_data(state):
        return
    column = _pick_numeric(state, "请选择要进行 Z-score 标准化的数值字段")
    if column is None:
        return
    threshold = ask_float("请输入 Z-score 异常阈值", default=3.0, min_value=0.1, max_value=100)
    state.data = analysis.zscore_normalize(state.data, column, threshold)
    flagged = int(state.data[f"{column}_Z异常"].sum())
    print(f"已新增列 {column}_Z分数 与 {column}_Z异常，阈值 {threshold}，异常记录 {flagged} 条。")


def menu_outlier(state) -> None:
    run_submenu("异常值检测与处理", [
        ("IQR 检测并显示异常行", iqr_detect_action),
        ("IQR 标记异常值（新增标记列）", iqr_mark_action),
        ("IQR 异常值替换处理", iqr_replace_action),
        ("Z-score 标准化并标记异常", zscore_action),
    ], state)


def menu_clean(state) -> None:
    run_submenu("数据内容清洗", [
        ("缺失值统计", missing_statistics_action),
        ("缺失值处理（删除/填充）", missing_handling_action),
        ("异常值检测与处理", menu_outlier),
    ], state)


# ---------------------------------------------------------------------------
# 4. 统计分析
# ---------------------------------------------------------------------------

def _stats_to_frame(stats: dict) -> pd.DataFrame:
    if "quartiles" in stats:
        rows = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差（样本）", stats["std"]),
            ("极差", stats["range"]),
            ("25%分位数", stats["quartiles"]["25%"]),
            ("75%分位数", stats["quartiles"]["75%"]),
        ]
        return pd.DataFrame(rows, columns=["指标", "值"])
    rows = [{"取值": str(k), "频数": stats["counts"][k],
             "频率(%)": round(stats["frequencies"][k] * 100, 2)} for k in stats["counts"]]
    return pd.DataFrame(rows, columns=["取值", "频数", "频率(%)"])


def _stats_summary(column: str, stats: dict) -> str:
    if "quartiles" in stats:
        return (f"{column}: 均值={stats['mean']:.4f}, 中位数={stats['median']:.4f}, "
                f"标准差={stats['std']:.4f}, 极差={stats['range']:.4f}")
    modes = ", ".join(str(m) for m in stats["mode"])
    return f"{column}: 唯一值数={stats['unique_count']}, 众数={modes}"


def descriptive_stats_action(state) -> None:
    if not require_data(state):
        return
    columns = list(state.data.columns)
    indices = ask_index_list("请选择要统计的字段", columns)
    for i in indices:
        column = columns[i]
        stats = analysis.get_descriptive_stats(state.data, column)
        print_title(f"描述性统计：{column}")
        frame = _stats_to_frame(stats)
        print_df(frame, max_rows=None)
        if "quartiles" not in stats:
            modes = ", ".join(str(m) for m in stats["mode"])
            print(f"众数：{modes}    唯一值数量：{stats['unique_count']}")
        offer_save(state, "描述性统计", _stats_summary(column, stats), frame)


def frequency_distribution_action(state) -> None:
    if not require_data(state):
        return
    column = _pick_numeric(state, "请选择数值字段")
    if column is None:
        return
    bins = ask_int("请输入分箱数", default=10, min_value=1, max_value=1000)
    idx = ask_choice("请选择分箱方式", ["等宽分箱", "等频分箱"], default=1)
    method = ["width", "frequency"][idx]
    table = analysis.frequency_distribution(state.data, column, bins, method)
    print_title(f"频数分布：{column}")
    print_df(table, max_rows=None)
    offer_save(state, "频数分布", f"字段{column}, 分箱数{bins}, 方式{method}", table)


def correlation_action(state) -> None:
    if not require_data(state):
        return
    numeric = _numeric_columns(state.data)
    if len(numeric) < 2:
        print("相关分析至少需要两个数值型字段。")
        return
    indices = ask_index_list("请选择参与相关分析的数值字段（至少两个）", numeric)
    if len(indices) < 2:
        print("请至少选择两个字段。")
        return
    columns = [numeric[i] for i in indices]
    idx = ask_choice("请选择相关系数方法", ["Pearson 线性相关", "Spearman 秩相关"], default=1)
    method = ["pearson", "spearman"][idx]
    corr = analysis.correlation_matrix(state.data, columns, method)
    print_title(f"相关系数矩阵（{method}）")
    print_df(corr.round(4), max_rows=None)
    frame = corr.round(4).reset_index().rename(columns={"index": "字段"})
    offer_save(state, "相关分析", f"方法={method}, 字段={columns}", frame)


def menu_stats(state) -> None:
    run_submenu("统计分析", [
        ("描述性统计", descriptive_stats_action),
        ("数据分布分析（频数分布）", frequency_distribution_action),
        ("相关系数分析", correlation_action),
    ], state)


# ---------------------------------------------------------------------------
# 5. 数据拆分与导出
# ---------------------------------------------------------------------------

def _ask_apply_rules(state) -> list:
    if state.format_rules and ask_yes_no("是否应用已配置的格式规则", True):
        return list(state.format_rules)
    return []


def split_excel_action(state) -> None:
    if not require_data(state):
        return
    column = ask_column("请选择拆分依据字段", list(state.data.columns))
    groups = exporter.split_by_column(state.data, column)
    print(f"按字段 '{column}' 共拆分为 {len(groups)} 组。")
    output_dir = _ask_output_dir("output")
    rules = _ask_apply_rules(state)
    paths = exporter.export_split_excel(groups, output_dir, rules)
    print_title("导出完成")
    for path in paths:
        print(f"  {os.path.abspath(path)}")


def split_csv_action(state) -> None:
    if not require_data(state):
        return
    column = ask_column("请选择拆分依据字段", list(state.data.columns))
    groups = exporter.split_by_column(state.data, column)
    print(f"按字段 '{column}' 共拆分为 {len(groups)} 组。")
    enc_idx = ask_choice("请选择编码格式", CSV_ENCODING_ITEMS, default=1)
    sep_idx = ask_choice("请选择分隔符", [label for label, _ in CSV_SEP_ITEMS], default=1)
    output_dir = _ask_output_dir("output_csv")
    rules = _ask_apply_rules(state)
    paths = exporter.export_split_csv(groups, output_dir, rules,
                                      CSV_ENCODING_VALUES[enc_idx], CSV_SEP_ITEMS[sep_idx][1])
    print_title("批量导出完成")
    for path in paths:
        print(f"  {os.path.abspath(path)}")


def export_current_excel_action(state) -> None:
    if not require_data(state):
        return
    path = ask_nonempty("请输入输出 Excel 文件路径", os.path.join("output", "result.xlsx"))
    rules = _ask_apply_rules(state)
    data = dp.apply_rules(state.data, rules)
    saved = data_io.export_excel({state.active_sheet or "Sheet1": data}, path)
    print(f"已导出到：{os.path.abspath(saved)}")


def export_current_csv_action(state) -> None:
    if not require_data(state):
        return
    path = ask_nonempty("请输入输出 CSV 文件路径", os.path.join("output", "result.csv"))
    enc_idx = ask_choice("请选择编码格式", CSV_ENCODING_ITEMS, default=1)
    sep_idx = ask_choice("请选择分隔符", [label for label, _ in CSV_SEP_ITEMS], default=1)
    rules = _ask_apply_rules(state)
    data = dp.apply_rules(state.data, rules)
    saved = data_io.export_csv(data, path, CSV_ENCODING_VALUES[enc_idx], CSV_SEP_ITEMS[sep_idx][1])
    print(f"已导出到：{os.path.abspath(saved)}")


def menu_export(state) -> None:
    run_submenu("数据拆分与导出", [
        ("按字段拆分并导出为独立 Excel 文件", split_excel_action),
        ("按字段拆分并批量导出 CSV", split_csv_action),
        ("导出当前数据为 Excel", export_current_excel_action),
        ("导出当前数据为 CSV", export_current_csv_action),
    ], state)


# ---------------------------------------------------------------------------
# 6. 历史记录
# ---------------------------------------------------------------------------

def show_history_action(state) -> None:
    records = state.history.records
    if not records:
        print("暂无历史记录。")
        return
    frame = pd.DataFrame(records, columns=["id", "time", "operation", "summary", "file"])
    print_title("历史记录列表")
    print_df(frame, max_rows=None)


def view_history_action(state) -> None:
    if not state.history.records:
        print("暂无历史记录。")
        return
    record_id = ask_int("请输入历史记录编号", min_value=1)
    record = state.history.get(record_id)
    print_title(f"历史记录 #{record['id']}")
    print(f"时间：{record['time']}\n操作：{record['operation']}\n摘要：{record['summary']}\n结果文件：{record['file']}")
    if record.get("file"):
        frame = state.history.load_dataframe(record_id)
        print_df(frame.head(DEFAULT_PREVIEW_ROWS), max_rows=None)


def load_history_action(state) -> None:
    if not state.history.records:
        print("暂无历史记录。")
        return
    record_id = ask_int("请输入要加载的历史记录编号", min_value=1)
    frame = state.history.load_dataframe(record_id)
    state.data = frame
    state.active_sheet = f"历史记录#{record_id}"
    print(f"已将历史记录 #{record_id} 加载为当前数据，共 {len(frame)} 行。")


def menu_history(state) -> None:
    run_submenu("历史记录", [
        ("查看历史记录列表", show_history_action),
        ("查看某条记录详情", view_history_action),
        ("加载历史结果为当前数据", load_history_action),
    ], state)


MAIN_HANDLERS = {
    "1": menu_import,
    "2": menu_format,
    "3": menu_clean,
    "4": menu_stats,
    "5": menu_export,
    "6": menu_history,
}


def print_main_menu(state) -> None:
    print_title("命令行数据预处理与分析工具 - 主菜单")
    if state.data is not None:
        print(f"当前数据：{state.active_sheet}（{len(state.data)} 行 x {len(state.data.columns)} 列）")
    else:
        print("当前数据：未导入")
    for key, label in MAIN_MENU_ITEMS:
        print(f"  {key}. {label}")
    print("  7. 退出程序")
    print("提示：任意输入处可输入 :1~:6 直接切换功能，:h 历史记录，:m 返回主菜单，:q 退出。")
