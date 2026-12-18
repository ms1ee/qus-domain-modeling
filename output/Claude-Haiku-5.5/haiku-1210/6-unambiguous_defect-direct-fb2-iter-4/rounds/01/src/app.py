"""Interactive command-line menus: navigation, data import, formatting, cleaning,
statistics, export and history management."""
import os

import pandas as pd

import analysis as an
import data_processor as dp
import export as ex
import io_utils as iou
import transform as tf
from cli_utils import (
    HELP_TEXT,
    NavigateRequest,
    ask_choice,
    ask_columns,
    ask_float,
    ask_int,
    ask_path,
    ask_text,
    ask_yes_no,
    read_input,
    run_menu,
    ask_int as _ask_int,  # alias kept for readability of main menu
)
from state import AppState

CONNECTOR_ALIASES = {"空格": " ", "Tab": "\t", "无": ""}
DATE_LABELS = {
    "ISO 8601 日期 (YYYY-MM-DD)": "%Y-%m-%d",
    "ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)": "%Y-%m-%dT%H:%M:%S",
}
NUMBER_LABELS = {"定点小数": "fixed", "百分比": "percent", "科学计数法": "scientific"}
STRING_LABELS = {
    "转为大写": "upper",
    "转为小写": "lower",
    "首字母大写": "title",
    "去除首尾空格并合并中间空格": "trim",
    "去除所有空格": "remove_spaces",
    "过滤特殊字符": "remove_special",
}
DISTRIBUTION_LABELS = {"等宽分箱": "width", "等频分箱": "frequency"}
CORRELATION_LABELS = {"Pearson 相关系数": "pearson", "Spearman 秩相关系数": "spearman"}
DELETE_HOW_LABELS = {"任一字段缺失即删除记录": "any", "全部字段缺失才删除记录": "all"}
EXPORT_DECIMAL_LIMIT = 10


# ---------------------------------------------------------------- display helpers

def show_df(df, index=False, max_rows=50):
    if df.empty:
        print("（结果为空）")
        return
    print(df.head(max_rows).to_string(index=index))
    if len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")


def _fmt(value):
    if isinstance(value, float):
        return f"{value:.6f}"
    return str(value)


def show_result(result):
    if isinstance(result, pd.DataFrame):
        show_df(result, index=not isinstance(result.index, pd.RangeIndex))
    elif isinstance(result, dict):
        for key, value in result.items():
            if isinstance(value, dict):
                print(f"{key}:")
                for k2, v2 in value.items():
                    print(f"    {k2}: {_fmt(v2)}")
            elif isinstance(value, (list, tuple)):
                print(f"{key}: {'、'.join(str(v) for v in value)}")
            else:
                print(f"{key}: {_fmt(value)}")
    elif isinstance(result, (list, tuple)):
        for item in result:
            print(f"  - {item}")
    else:
        print(result)


def result_to_frame(result):
    if isinstance(result, pd.DataFrame):
        return result
    if isinstance(result, dict):
        rows = []
        for key, value in result.items():
            if isinstance(value, dict):
                for k2, v2 in value.items():
                    rows.append((f"{key}.{k2}", v2))
            elif isinstance(value, (list, tuple)):
                rows.append((key, "、".join(str(v) for v in value)))
            else:
                rows.append((key, value))
        return pd.DataFrame(rows, columns=["指标", "值"])
    if isinstance(result, (list, tuple)):
        return pd.DataFrame({"结果": [str(v) for v in result]})
    return pd.DataFrame({"结果": [str(result)]})


def commit_result(state, operation, detail, result, can_apply=False):
    """Show a result, store it in history and optionally make it the working data."""
    record = state.add_history(operation, detail, result)
    show_result(result)
    print(f"\n已保存至历史记录（编号 {record.index}）。")
    if can_apply and isinstance(result, pd.DataFrame):
        if ask_yes_no("是否将该结果设为当前工作数据？", default=True):
            state.df = result.reset_index(drop=True)
            print("当前工作数据已更新。")


def _pick_column(df, prompt, numeric=False):
    return ask_columns(df, prompt, numeric=numeric, single=True)[0]


# ---------------------------------------------------------------- 1. data import

def menu_import(state):
    run_menu("数据导入", [
        ("导入Excel文件（选择工作表或批量导入）", lambda: import_excel(state)),
        ("切换当前工作表", lambda: switch_sheet(state)),
        ("查看数据元信息（字段名/数据类型/缺失比例）", lambda: show_metadata(state)),
        ("数据预览", lambda: preview_data(state)),
    ])


def import_excel(state):
    path = ask_path("请输入Excel文件路径（.xlsx/.xls）")
    names = iou.list_sheet_names(path)
    print(f"检测到 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    mode = ask_choice("导入方式", ["单个工作表", "批量导入全部工作表"], default="单个工作表")
    if mode == "单个工作表":
        idx = ask_int("请选择工作表编号", default=1, minimum=1, maximum=len(names))
        selected = [names[idx - 1]]
    else:
        selected = names
    frames = iou.read_sheets(path, selected)
    state.set_loaded_sheets(path, frames)
    print(f"导入成功：当前工作表为 '{state.sheet_name}'，形状 {state.df.shape}。")
    if len(frames) > 1:
        print(f"已批量导入 {len(frames)} 个工作表，可使用“切换当前工作表”进行切换。")


def switch_sheet(state):
    if not state.loaded_sheets:
        raise ValueError("尚未导入数据，请先导入Excel文件。")
    name = ask_choice("请选择要使用的工作表", list(state.loaded_sheets), default=state.sheet_name)
    state.switch_sheet(name)
    print(f"当前工作表已切换为 '{name}'。")


def show_metadata(state):
    df = state.require_data()
    print(f"数据形状：{df.shape[0]} 行 × {df.shape[1]} 列")
    show_df(iou.metadata_table(df))


def preview_data(state):
    df = state.require_data()
    n = ask_int("预览行数", default=10, minimum=1, maximum=1000)
    show_df(iou.preview(df, n), max_rows=n)


# ---------------------------------------------------------------- 2. format operations

def menu_format(state):
    run_menu("数据格式操作", [
        ("行转列（聚合 / 透视）", lambda: format_row_to_column(state)),
        ("列转行（按分隔符拆分）", lambda: format_column_to_row(state)),
        ("枚举值替换（映射表）", lambda: format_enum(state)),
        ("数值格式化（小数位/百分比/科学计数法）", lambda: format_numeric_action(state)),
        ("日期标准化", lambda: format_date(state)),
        ("字符串处理", lambda: format_string(state)),
    ])


def _text_marking_options():
    quote_label = ask_choice("文本标记模式", list(tf.QUOTE_MODES), default="不加引号")
    quote = ask_text("引号字符", default='"')
    if len(quote) != 1:
        raise ValueError("引号字符必须为单个字符。")
    return tf.QUOTE_MODES[quote_label], quote


def format_row_to_column(state):
    df = state.require_data()
    keys = ask_columns(df, "请选择聚合关键字段")
    value_pool = [c for c in df.columns if c not in keys]
    if not value_pool:
        raise ValueError("没有可用于作为值的字段。")
    print("可选值字段：" + "、".join(str(c) for c in value_pool))
    value = _pick_column(df, "请选择值字段（单选）")
    if value in keys:
        raise ValueError("值字段不能与关键字段相同。")
    pivot = None
    if ask_yes_no("是否将某字段的取值转为新列（透视）？", default=False):
        pivot = _pick_column(df, "请选择透视字段（单选）")
        if pivot in keys or pivot == value:
            raise ValueError("透视字段不能与关键字段或值字段相同。")
    connector = CONNECTOR_ALIASES.get(ask_text("中间连接符（可输入 空格/Tab/无）", default=","), None)
    if connector is None:
        connector = ask_text("中间连接符", default=",")
    prefix = ask_text("前缀文本（留空则无）", default="")
    suffix = ask_text("后缀文本（留空则无）", default="")
    quote_mode, quote = _text_marking_options()
    result = tf.row_to_column(df, keys, value, pivot, connector, prefix, suffix, quote_mode, quote)
    detail = f"keys={keys}, value={value}, pivot={pivot}, connector={connector!r}"
    commit_result(state, "行转列", detail, result, can_apply=True)


def format_column_to_row(state):
    df = state.require_data()
    column = _pick_column(df, "请选择要拆分的字段")
    delim_label = ask_choice("分隔符选择", ["自动识别"] + list(tf.DELIMITER_OPTIONS), default="自动识别")
    delimiter = None if delim_label == "自动识别" else tf.DELIMITER_OPTIONS[delim_label]
    prefix = ask_text("前缀文本（留空则无）", default="")
    suffix = ask_text("后缀文本（留空则无）", default="")
    quote_mode, quote = _text_marking_options()
    result = tf.column_to_row(df, column, delimiter, prefix, suffix, quote_mode, quote)
    detail = f"column={column}, delimiter={delim_label}"
    commit_result(state, "列转行", detail, result, can_apply=True)


def format_enum(state):
    df = state.require_data()
    column = _pick_column(df, "请选择需要替换的字段")
    source = ask_choice("映射来源", [
        "从映射文件读取（第一列原值，第二列新值）",
        "手动输入映射关系",
    ])
    if source.startswith("从映射文件"):
        path = ask_path("请输入映射文件路径（.xlsx/.csv）")
        mapping = dp.load_mapping(path)
    else:
        mapping = dp.parse_mapping_text(ask_text("请输入映射（格式：原值=新值;原值=新值）"))
    result = dp.enum_replace(df, column, mapping)
    commit_result(state, "枚举值替换", f"column={column}, 映射数={len(mapping)}", result, can_apply=True)


def format_numeric_action(state):
    df = state.require_data()
    columns = ask_columns(df, "请选择数值字段（可多选）", numeric=True)
    mode_label = ask_choice("格式类型", list(NUMBER_LABELS), default="定点小数")
    decimals = ask_int("保留小数位数", default=2, minimum=0, maximum=10)
    result = df.copy()
    for col in columns:
        result = dp.format_numeric(result, col, decimals, NUMBER_LABELS[mode_label])
    commit_result(state, "数值格式化", f"columns={columns}, mode={mode_label}, decimals={decimals}",
                  result, can_apply=True)


def format_date(state):
    df = state.require_data()
    column = _pick_column(df, "请选择日期字段")
    label = ask_choice("日期输出格式", list(DATE_LABELS) + ["自定义格式"], default=list(DATE_LABELS)[0])
    if label == "自定义格式":
        fmt = ask_text("请输入日期格式字符串（如 %Y/%m/%d）")
    else:
        fmt = DATE_LABELS[label]
    result = dp.standardize_dates(df, column, fmt)
    commit_result(state, "日期标准化", f"column={column}, format={fmt}", result, can_apply=True)


def format_string(state):
    df = state.require_data()
    columns = ask_columns(df, "请选择字符串字段（可多选）")
    label = ask_choice("字符串处理方式", list(STRING_LABELS))
    result = df.copy()
    for col in columns:
        result = dp.process_strings(result, col, STRING_LABELS[label])
    commit_result(state, "字符串处理", f"columns={columns}, mode={label}", result, can_apply=True)


# ---------------------------------------------------------------- 3. cleaning

def menu_clean(state):
    run_menu("数据内容清洗", [
        ("缺失值统计（按字段 / 按记录）", lambda: clean_missing_stats(state)),
        ("删除缺失值", lambda: clean_delete_missing(state)),
        ("缺失值填充", lambda: clean_fill_missing(state)),
        ("异常值检测（IQR）", lambda: clean_iqr_detect(state)),
        ("Z-score 标准化与异常标记", lambda: clean_zscore(state)),
        ("异常值处理（标记 / 替换 / 截断）", lambda: clean_outlier_handle(state)),
    ])


def clean_missing_stats(state):
    df = state.require_data()
    print("【按字段统计】")
    show_df(dp.missing_by_field(df))
    print("\n【按记录统计】")
    show_df(dp.missing_by_record(df))


def clean_delete_missing(state):
    df = state.require_data()
    scope = ask_choice("删除范围", ["全部字段", "指定字段"], default="全部字段")
    columns = None
    if scope == "指定字段":
        columns = ask_columns(df, "请选择参与判断的字段（可多选）")
    how_label = ask_choice("删除规则", list(DELETE_HOW_LABELS), default="任一字段缺失即删除记录")
    result = dp.delete_missing(df, columns, DELETE_HOW_LABELS[how_label])
    print(f"删除前 {len(df)} 行，删除后 {len(result)} 行。")
    commit_result(state, "删除缺失值", f"columns={columns}, how={how_label}", result, can_apply=True)


def clean_fill_missing(state):
    df = state.require_data()
    columns = ask_columns(df, "请选择需要填充的字段（可多选）")
    labels = {v: k for k, v in dp.FILL_METHODS.items()}
    label = ask_choice("填充方式", list(labels))
    method = labels[label]
    result = df.copy()
    for col in columns:
        result = dp.handle_missing_values_fill(result, col, method)
    commit_result(state, "缺失值填充", f"columns={columns}, method={method}", result, can_apply=True)


def clean_iqr_detect(state):
    df = state.require_data()
    column = _pick_column(df, "请选择数值字段", numeric=True)
    lower, upper = an.iqr_bounds(df[column])
    outliers = an.detect_outliers_iqr(df, column)
    print(f"IQR 正常范围：[{lower:.4f}, {upper:.4f}]")
    print(f"检测到异常值 {len(outliers)} 条（共 {len(df)} 条）。")
    commit_result(state, "IQR异常值检测", f"column={column}", outliers, can_apply=False)


def clean_zscore(state):
    df = state.require_data()
    column = _pick_column(df, "请选择数值字段", numeric=True)
    threshold = ask_float("Z-score 异常阈值（绝对值超过该值视为异常）", default=3.0, minimum=0.1)
    result = dp.zscore_normalize(df, column, threshold)
    commit_result(state, "Z-score标准化", f"column={column}, threshold={threshold}", result, can_apply=True)


def clean_outlier_handle(state):
    df = state.require_data()
    column = _pick_column(df, "请选择数值字段", numeric=True)
    label = ask_choice("异常值处理方式", list(dp.OUTLIER_ACTIONS), default="标记异常值")
    action = {v: k for k, v in dp.OUTLIER_ACTIONS.items()}[label]
    result = dp.handle_outliers(df, column, action)
    commit_result(state, "异常值处理", f"column={column}, action={action}", result, can_apply=True)


# ---------------------------------------------------------------- 4. statistics

def menu_stats(state):
    run_menu("统计分析", [
        ("描述性统计", lambda: stats_descriptive(state)),
        ("数值字段频数分布（分箱）", lambda: stats_distribution(state)),
        ("字段相关系数", lambda: stats_correlation(state)),
    ])


def stats_descriptive(state):
    df = state.require_data()
    column = _pick_column(df, "请选择字段")
    stats = an.get_descriptive_stats(df, column)
    commit_result(state, "描述性统计", f"column={column}", stats, can_apply=False)


def stats_distribution(state):
    df = state.require_data()
    column = _pick_column(df, "请选择数值字段", numeric=True)
    label = ask_choice("分箱方式", list(DISTRIBUTION_LABELS), default="等宽分箱")
    bins = ask_int("分箱数量", default=10, minimum=1, maximum=100)
    table = an.frequency_distribution(df, column, bins, DISTRIBUTION_LABELS[label])
    commit_result(state, "频数分布", f"column={column}, method={label}, bins={bins}", table, can_apply=False)


def stats_correlation(state):
    df = state.require_data()
    columns = ask_columns(df, "请选择数值字段（至少2个）", numeric=True)
    if len(columns) < 2:
        raise ValueError("相关系数计算至少需要选择 2 个数值字段。")
    label = ask_choice("相关系数方法", list(CORRELATION_LABELS), default="Pearson 相关系数")
    matrix = an.correlation_matrix(df, columns, CORRELATION_LABELS[label])
    commit_result(state, "相关系数", f"columns={columns}, method={label}", matrix, can_apply=False)


# ---------------------------------------------------------------- 5. split & export

def menu_export(state):
    run_menu("数据拆分与导出", [
        ("按字段拆分并导出为独立 Excel 文件", lambda: export_excel_action(state)),
        ("按字段拆分并批量导出 CSV", lambda: export_csv_action(state)),
        ("配置导出格式规则", lambda: export_configure(state)),
        ("查看当前导出格式规则", lambda: export_show_rules(state)),
    ])


def _confirm_group_count(df, column):
    groups = df[column].nunique(dropna=False)
    print(f"字段 '{column}' 共有 {groups} 个取值，将生成 {groups} 个输出文件。")
    if groups > 50:
        if not ask_yes_no("文件数量较多，是否继续？", default=False):
            raise ValueError("已取消导出操作。")


def export_excel_action(state):
    df = state.require_data()
    column = _pick_column(df, "请选择拆分字段（分类型字段）")
    _confirm_group_count(df, column)
    out_dir = ask_text("输出目录", default=os.path.join(os.getcwd(), "output"))
    rules = state.export_rules if ask_yes_no("是否应用当前导出格式规则？", default=True) else None
    paths = ex.export_split_excel(df, column, out_dir, rules)
    commit_result(state, "拆分导出Excel", f"column={column}, dir={out_dir}", paths, can_apply=False)


def export_csv_action(state):
    df = state.require_data()
    column = _pick_column(df, "请选择拆分字段（分类型字段）")
    _confirm_group_count(df, column)
    sep_label = ask_choice("CSV 分隔符", ["逗号 ,", "分号 ;", "Tab"], default="逗号 ,")
    delimiter = {"逗号 ,": ",", "分号 ;": ";", "Tab": "\t"}[sep_label]
    quote_all = ask_yes_no("是否对所有字段加引号？", default=False)
    out_dir = ask_text("输出目录", default=os.path.join(os.getcwd(), "output_csv"))
    rules = state.export_rules if ask_yes_no("是否应用当前导出格式规则？", default=True) else None
    paths = ex.export_split_csv(df, column, out_dir, delimiter, quote_all, "utf-8-sig", rules)
    commit_result(state, "拆分导出CSV", f"column={column}, dir={out_dir}", paths, can_apply=False)


def export_configure(state):
    raw = ask_text("导出时数值保留小数位数（留空则不处理）", default="", allow_empty=True)
    if raw == "":
        decimals = None
    else:
        try:
            decimals = int(raw)
        except ValueError as exc:
            raise ValueError("小数位数必须为整数。") from exc
        if not 0 <= decimals <= EXPORT_DECIMAL_LIMIT:
            raise ValueError(f"小数位数应在 0 至 {EXPORT_DECIMAL_LIMIT} 之间。")
    date_label = ask_choice("导出时日期格式", ["不处理"] + list(DATE_LABELS) + ["自定义格式"], default="不处理")
    if date_label == "不处理":
        date_format = None
    elif date_label == "自定义格式":
        date_format = ask_text("请输入日期格式字符串（如 %Y/%m/%d）")
    else:
        date_format = DATE_LABELS[date_label]
    state.export_rules = {"decimals": decimals, "date_format": date_format}
    print("导出格式规则已更新。")


def export_show_rules(state):
    rules = state.export_rules
    print(f"数值保留小数位数：{rules['decimals'] if rules['decimals'] is not None else '不处理'}")
    print(f"日期格式：{rules['date_format'] if rules['date_format'] else '不处理'}")


# ---------------------------------------------------------------- 6. history

def menu_history(state):
    run_menu("历史记录", [
        ("查看历史记录列表", lambda: history_list(state)),
        ("查看某条历史结果", lambda: history_view(state)),
        ("保存某条历史结果到文件（.csv/.xlsx）", lambda: history_save(state)),
        ("从文件加载数据作为当前工作数据", lambda: history_load(state)),
    ])


def history_list(state):
    if not state.history:
        print("暂无历史记录。")
        return
    rows = [{"编号": r.index, "时间": r.time, "操作": r.operation, "参数": r.detail} for r in state.history]
    show_df(pd.DataFrame(rows), max_rows=200)


def _ask_history_index(state):
    if not state.history:
        raise ValueError("暂无历史记录。")
    return ask_int("请输入历史记录编号", minimum=1, maximum=len(state.history))


def history_view(state):
    record = state.get_history(_ask_history_index(state))
    print(f"--- 编号 {record.index} | {record.time} | {record.operation} | {record.detail} ---")
    show_result(record.result)


def history_save(state):
    record = state.get_history(_ask_history_index(state))
    path = ask_path("请输入保存路径（.csv 或 .xlsx）", must_exist=False)
    frame = result_to_frame(record.result)
    iou.save_table(frame, path)
    print(f"历史结果已保存至：{os.path.abspath(path)}")


def history_load(state):
    path = ask_path("请输入要加载的文件路径（.csv/.xlsx/.xls）")
    df = iou.load_table(path)
    state.df = df
    state.source_path = path
    state.sheet_name = os.path.basename(path)
    state.add_history("加载数据", f"path={path}", df)
    print(f"已加载数据，形状 {df.shape}，已设为当前工作数据。")


# ---------------------------------------------------------------- main loop

SECTIONS = {
    1: ("数据导入", menu_import),
    2: ("数据格式操作", menu_format),
    3: ("数据内容清洗", menu_clean),
    4: ("统计分析", menu_stats),
    5: ("数据拆分与导出", menu_export),
    6: ("历史记录", menu_history),
}


def read_main_choice():
    print("\n==================== 主菜单 ====================")
    for key, (label, _) in SECTIONS.items():
        print(f"{key}. {label}")
    print("0. 退出程序")
    print(HELP_TEXT)
    return _ask_int("请选择功能编号", minimum=0, maximum=len(SECTIONS))


def run_app():
    state = AppState()
    print("=" * 50)
    print("欢迎使用命令行数据预处理与分析工具")
    print("=" * 50)
    target = "main"
    while True:
        try:
            if target == "main":
                choice = read_main_choice()
                if choice == 0:
                    break
                target = choice
                continue
            SECTIONS[target][1](state)
            target = "main"
        except NavigateRequest as nav:
            if nav.target == "quit":
                break
            target = nav.target
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            break
    print("感谢使用，再见！")
