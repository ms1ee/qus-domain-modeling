"""命令行交互界面：菜单导航、各功能模块的交互流程。"""

import functools

from src import analysis, data_processor, exporter, io_handler
from src.history import HistoryManager
from src.utils import (
    check_sheet_name,
    print_dataframe,
    prompt_choice,
    prompt_column,
    prompt_float,
    prompt_int,
    prompt_text,
    prompt_yes_no,
    safe_filename,
)

NAV_KEYS = ("0", "1", "2", "3", "4", "5", "6")
DEFAULT_OUTPUT_DIR = "output"

DELIMITER_OPTIONS = [(",", "逗号 ,"), (";", "分号 ;"), ("|", "竖线 |"),
                     ("\t", "制表符"), (" ", "空格")]
ENCODING_OPTIONS = [("utf-8-sig", "UTF-8（带BOM，便于Excel打开）"),
                    ("utf-8", "UTF-8"), ("gbk", "GBK")]
MARKING_OPTIONS = [("none", "无标记"), ("single", "单引号 '"), ("double", '双引号 "')]
NUMERIC_OPTIONS = [("fixed", "定点小数"), ("percent", "百分比"), ("scientific", "科学计数法")]
DATE_OPTIONS = [("date", "YYYY-MM-DD（ISO 8601日期）"),
                ("datetime", "YYYY-MM-DDTHH:MM:SS（ISO 8601日期时间）")]
STRING_OPTIONS = [("upper", "转大写"), ("lower", "转小写"), ("title", "首字母大写"),
                  ("strip", "去除首尾空格"), ("remove_spaces", "去除所有空格"),
                  ("filter_special", "过滤特殊字符")]
FILL_OPTIONS = [("mean", "均值"), ("median", "中位数"), ("mode", "众数"),
                ("custom", "自定义数值")]


class AppState:
    """应用全局状态：原始工作表、当前工作数据、导出格式规则与操作历史。"""

    def __init__(self):
        self.sheets = {}
        self.current_sheet = None
        self.source_path = None
        self.df = None
        self.format_config = {"enum": {}, "numeric": {}, "date": {}, "string": {}}
        self.history = HistoryManager()

    def require_data(self):
        if self.df is None:
            print("请先在【数据导入】模块导入并选择工作表。")
            return False
        return True


def guarded(func):
    """统一捕获操作异常并以中文提示，保证程序不会因单次操作而退出。"""
    @functools.wraps(func)
    def wrapper(state):
        try:
            return func(state)
        except (KeyError, ValueError, TypeError, OSError, ImportError,
                ZeroDivisionError, IndexError) as exc:
            print(f"操作失败：{exc}")
        return None
    return wrapper


def numeric_columns(df):
    return [c for c in df.columns if analysis.is_numeric_column(df[c])]


def select_option(title, items):
    """显示子菜单并读取选择。返回功能字母、'0'（返回主菜单）或 '1'-'6'（直接切换模块）。"""
    print(f"\n========== {title} ==========")
    for key, label in items:
        print(f"  {key}. {label}")
    print("  0. 返回主菜单    （也可直接输入 1-6 切换到其他模块）")
    valid = {key for key, _ in items}
    while True:
        raw = input("请选择功能: ").strip().lower()
        if raw in NAV_KEYS or raw in valid:
            return raw
        print("输入无效，请输入功能字母、0 或 1-6。")


def run_menu(state, title, items, actions):
    while True:
        choice = select_option(title, items)
        if choice in NAV_KEYS:
            return choice
        actions[choice](state)


def confirm_result(state, result, operation, summary):
    """预览处理结果，并询问是否应用为当前工作数据；同时记录历史。"""
    print("\n处理结果预览（前10行）：")
    print_dataframe(result, max_rows=10)
    if prompt_yes_no("是否将结果应用为当前工作数据？", default=True):
        state.df = result
        print("已应用为当前工作数据。")
    state.history.record(operation, summary, result)


def offer_rule(state, group, key, value):
    """询问是否将格式化规则保存为导出时使用的规则。"""
    if prompt_yes_no("是否将该规则保存为导出时的格式化规则？", default=False):
        state.format_config[group][key] = value
        print("已保存导出格式化规则。")


def select_sheet(state, name):
    state.current_sheet = name
    state.df = state.sheets[name].copy()
    print(f"已选择工作表：{name}（{state.df.shape[0]} 行 × {state.df.shape[1]} 列）")


# ---------------------------------------------------------------- 模块1：数据导入

@guarded
def import_file(state):
    path = prompt_text("请输入Excel文件路径（.xlsx/.xls）: ").strip('"').strip("'")
    sheets = io_handler.load_excel(path)
    state.sheets = sheets
    state.source_path = path
    print(f"读取成功，共 {len(sheets)} 个工作表：")
    for index, (name, sheet_df) in enumerate(sheets.items(), 1):
        print(f"  {index}. {name}（{sheet_df.shape[0]} 行 × {sheet_df.shape[1]} 列）")
    select_sheet(state, io_handler.get_sheet_names(sheets)[0])
    if len(sheets) > 1:
        print("提示：可使用【选择工作表】切换，或使用【批量合并导入】合并全部工作表。")


@guarded
def choose_sheet(state):
    if not state.sheets:
        print("请先导入Excel文件。")
        return
    names = io_handler.get_sheet_names(state.sheets)
    options = [(n, f"{n}（{state.sheets[n].shape[0]} 行 × {state.sheets[n].shape[1]} 列）")
               for n in names]
    name = prompt_choice("请选择工作表：", options)
    select_sheet(state, name)


@guarded
def merge_sheets(state):
    if not state.sheets:
        print("请先导入Excel文件。")
        return
    frames = []
    for name, sheet_df in state.sheets.items():
        part = sheet_df.copy()
        part.insert(0, "工作表", name)
        frames.append(part)
    import pandas as pd
    merged = pd.concat(frames, ignore_index=True, sort=False)
    state.current_sheet = "全部工作表（合并）"
    state.df = merged
    print(f"已批量合并 {len(frames)} 个工作表，共 {merged.shape[0]} 行 × {merged.shape[1]} 列。")


@guarded
def show_metadata(state):
    if not state.require_data():
        return
    meta = io_handler.get_metadata(state.df)
    print(f"\n当前工作表：{state.current_sheet}  总行数：{len(state.df)}")
    print_dataframe(meta)


@guarded
def preview_data(state):
    if not state.require_data():
        return
    n = prompt_int("请输入预览行数（默认10）: ", default=10, min_value=1)
    print_dataframe(io_handler.preview(state.df, n))


def module_import(state):
    items = [("a", "导入Excel文件"), ("b", "查看数据元信息"), ("c", "数据预览"),
             ("d", "选择工作表"), ("e", "批量合并导入全部工作表")]
    actions = {"a": import_file, "b": show_metadata, "c": preview_data,
               "d": choose_sheet, "e": merge_sheets}
    return run_menu(state, "数据导入", items, actions)


# ---------------------------------------------------------------- 模块2：数据格式操作

@guarded
def action_row_to_column(state):
    if not state.require_data():
        return
    df = state.df
    key = prompt_column(df.columns, "请选择聚合键字段（输入编号或字段名）: ")
    value = prompt_column(df.columns, "请选择值字段（输入编号或字段名）: ")
    delimiter = prompt_choice("请选择值之间的分隔符：", DELIMITER_OPTIONS)
    connector = prompt_text("请输入中间连接符（可留空直接回车）: ", allow_empty=True)
    prefix = prompt_text("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = prompt_text("请输入后缀文本（可留空）: ", allow_empty=True)
    result = data_processor.transform_row_to_column(
        df, key, value, delimiter=delimiter, connector=connector,
        prefix=prefix, suffix=suffix)
    confirm_result(state, result, "行转列",
                   f"键={key}, 值={value}, 分隔符={delimiter!r}, 连接符={connector!r}")


@guarded
def action_column_to_row(state):
    if not state.require_data():
        return
    df = state.df
    value = prompt_column(df.columns, "请选择要拆分的字段（输入编号或字段名）: ")
    marking = prompt_choice("请选择文本标记方式：", MARKING_OPTIONS)
    prefix = prompt_text("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = prompt_text("请输入后缀文本（可留空）: ", allow_empty=True)
    print("提示：列转行固定使用逗号作为分隔符。")
    result = data_processor.transform_column_to_row(
        df, value, prefix=prefix, suffix=suffix, marking=marking)
    confirm_result(state, result, "列转行", f"字段={value}, 标记={marking}")


@guarded
def action_enum_replace(state):
    if not state.require_data():
        return
    df = state.df
    column = prompt_column(df.columns, "请选择要替换的字段（输入编号或字段名）: ")
    while True:
        raw = prompt_text("请输入映射（格式：原值=新值，多组用逗号或分号分隔）: ")
        try:
            mapping = data_processor.parse_mapping_text(raw)
            break
        except ValueError as exc:
            print(f"输入无效：{exc}")
    result = data_processor.replace_enum_values(df, column, mapping)
    confirm_result(state, result, "枚举值替换", f"字段={column}, 映射={mapping}")
    offer_rule(state, "enum", column, mapping)


@guarded
def action_numeric_format(state):
    if not state.require_data():
        return
    df = state.df
    columns = numeric_columns(df)
    if not columns:
        print("当前数据没有数值型字段。")
        return
    column = prompt_column(columns, "请选择数值字段（输入编号或字段名）: ")
    decimals = prompt_int("请输入小数位数（0-10，默认2）: ", default=2,
                          min_value=0, max_value=10)
    mode = prompt_choice("请选择数值格式：", NUMERIC_OPTIONS)
    result = data_processor.format_numeric(df, column, decimals=decimals, mode=mode)
    confirm_result(state, result, "数值格式化",
                   f"字段={column}, 小数位={decimals}, 模式={mode}")
    offer_rule(state, "numeric", column, {"decimals": decimals, "mode": mode})


@guarded
def action_date_standardize(state):
    if not state.require_data():
        return
    df = state.df
    column = prompt_column(df.columns, "请选择日期字段（输入编号或字段名）: ")
    precision = prompt_choice("请选择ISO 8601日期格式：", DATE_OPTIONS)
    result = data_processor.standardize_dates(df, column, precision=precision)
    confirm_result(state, result, "日期标准化", f"字段={column}, 格式={precision}")
    offer_rule(state, "date", column, precision)


@guarded
def action_string_process(state):
    if not state.require_data():
        return
    df = state.df
    column = prompt_column(df.columns, "请选择字符串字段（输入编号或字段名）: ")
    mode = prompt_choice("请选择字符串处理模式：", STRING_OPTIONS)
    result = data_processor.process_strings(df, column, mode)
    confirm_result(state, result, "字符串处理", f"字段={column}, 模式={mode}")
    offer_rule(state, "string", column, mode)


def module_format(state):
    items = [("a", "行转列"), ("b", "列转行（逐行模式）"), ("c", "枚举值替换"),
             ("d", "数值格式化"), ("e", "日期标准化（ISO 8601）"), ("f", "字符串处理")]
    actions = {"a": action_row_to_column, "b": action_column_to_row,
               "c": action_enum_replace, "d": action_numeric_format,
               "e": action_date_standardize, "f": action_string_process}
    return run_menu(state, "数据格式操作", items, actions)


# ---------------------------------------------------------------- 模块3：数据内容清洗

@guarded
def action_missing_stats(state):
    if not state.require_data():
        return
    stats = data_processor.missing_record_stats(state.df)
    print("\n缺失值统计（按记录维度）：")
    for key, value in stats.items():
        if isinstance(value, dict):
            print(f"{key}：")
            for missing_count, record_count in value.items():
                print(f"    缺失 {missing_count} 个字段的记录：{record_count} 条")
        elif isinstance(value, float):
            print(f"{key}：{value:.2%}")
        else:
            print(f"{key}：{value}")
    state.history.record("缺失值统计", f"含缺失值记录数={stats['含缺失值记录数']}")


@guarded
def action_drop_missing(state):
    if not state.require_data():
        return
    df = state.df
    if not prompt_yes_no("确定删除所有包含缺失值的记录吗？", default=False):
        print("已取消。")
        return
    result = data_processor.drop_missing_rows(df)
    print(f"删除前 {len(df)} 行，删除后 {len(result)} 行。")
    confirm_result(state, result, "删除缺失记录", f"删除 {len(df) - len(result)} 行")


@guarded
def action_fill_missing(state):
    if not state.require_data():
        return
    df = state.df
    columns = numeric_columns(df)
    if not columns:
        print("当前数据没有数值型字段，缺失值填充仅适用于数值型字段。")
        return
    column = prompt_column(columns, "请选择数值字段（输入编号或字段名）: ")
    method = prompt_choice("请选择填充方式：", FILL_OPTIONS)
    if method == "custom":
        method_text = str(prompt_float("请输入自定义填充值: "))
    else:
        method_text = method
    print(f"字段 '{column}' 填充前缺失值：{int(df[column].isna().sum())} 个")
    result = data_processor.handle_missing_values_fill(df, column, method_text)
    confirm_result(state, result, "缺失值填充", f"字段={column}, 方式={method_text}")


@guarded
def action_iqr_detect(state):
    if not state.require_data():
        return
    df = state.df
    columns = numeric_columns(df)
    if not columns:
        print("当前数据没有数值型字段。")
        return
    column = prompt_column(columns, "请选择数值字段（输入编号或字段名）: ")
    lower, upper = analysis.iqr_bounds(analysis.require_numeric_column(df, column).dropna())
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"IQR 异常值边界：下界={lower:.4f}，上界={upper:.4f}")
    print(f"检测到异常记录 {len(outliers)} 条：")
    print_dataframe(outliers, max_rows=10)
    state.history.record("IQR异常检测", f"字段={column}, 异常记录数={len(outliers)}", outliers)


@guarded
def action_zscore_transform(state):
    if not state.require_data():
        return
    df = state.df
    columns = numeric_columns(df)
    if not columns:
        print("当前数据没有数值型字段。")
        return
    column = prompt_column(columns, "请选择数值字段（输入编号或字段名）: ")
    threshold = prompt_float("请输入Z-score异常阈值（如 3）: ", positive=True)
    result = data_processor.zscore_transform(df, column, threshold)
    confirm_result(state, result, "Z-score标准化转换", f"字段={column}, 阈值={threshold}")


@guarded
def action_outlier_handle(state):
    if not state.require_data():
        return
    df = state.df
    columns = numeric_columns(df)
    if not columns:
        print("当前数据没有数值型字段。")
        return
    column = prompt_column(columns, "请选择数值字段（输入编号或字段名）: ")
    method = prompt_choice("请选择异常检测方法：", [("iqr", "IQR算法"),
                                                   ("zscore", "Z-score（需指定阈值）")])
    threshold = 3.0
    if method == "zscore":
        threshold = prompt_float("请输入Z-score异常阈值（如 3）: ", positive=True)
    action = prompt_choice("请选择处理方式：", [("mark", "仅标记异常值"),
                                                ("replace", "替换异常值")])
    strategy = "bounds"
    if action == "replace":
        strategy = prompt_choice("请选择替换策略：", [("bounds", "截断至边界值"),
                                                      ("median", "替换为中位数"),
                                                      ("nan", "替换为空值")])
    result = data_processor.handle_outliers(df, column, method=method, action=action,
                                            threshold=threshold, strategy=strategy)
    confirm_result(state, result, "异常值处理",
                   f"字段={column}, 方法={method}, 处理={action}, 策略={strategy}")


def module_cleaning(state):
    items = [("a", "缺失值统计（按记录）"), ("b", "删除缺失值记录"),
             ("c", "缺失值填充（数值字段）"), ("d", "IQR异常检测"),
             ("e", "Z-score标准化转换"), ("f", "异常值标记或替换")]
    actions = {"a": action_missing_stats, "b": action_drop_missing,
               "c": action_fill_missing, "d": action_iqr_detect,
               "e": action_zscore_transform, "f": action_outlier_handle}
    return run_menu(state, "数据内容清洗", items, actions)


# ---------------------------------------------------------------- 模块4：统计分析

@guarded
def action_descriptive(state):
    if not state.require_data():
        return
    df = state.df
    column = prompt_column(df.columns, "请选择字段（输入编号或字段名）: ")
    stats = analysis.get_descriptive_stats(df, column)
    print(f"\n字段 '{column}' 描述性统计：")
    if "mean" in stats:
        print(f"  均值：{stats['mean']:.6g}")
        print(f"  中位数：{stats['median']:.6g}")
        print(f"  标准差：{stats['std']:.6g}")
        print(f"  极差：{stats['range']:.6g}")
        print(f"  25% 分位数：{stats['quartiles']['25%']:.6g}")
        print(f"  75% 分位数：{stats['quartiles']['75%']:.6g}")
        state.history.record("描述性统计", f"字段={column}, 类型=数值")
    elif "counts" in stats:
        print(f"  唯一值数量：{stats['unique_count']}")
        print(f"  众数：{stats['mode']}")
        table = pd_frame_from_counts(stats)
        print_dataframe(table, max_rows=30)
        state.history.record("描述性统计", f"字段={column}, 类型=分类", table)
    else:
        print(f"  唯一值数量：{stats['unique_count']}")
        print(f"  众数：{stats['mode']}")
        state.history.record("描述性统计", f"字段={column}, 类型=文本/日期")


def pd_frame_from_counts(stats):
    import pandas as pd
    return pd.DataFrame({
        "取值": list(stats["counts"].keys()),
        "频数": list(stats["counts"].values()),
        "频率": [stats["frequencies"][k] for k in stats["counts"].keys()],
    })


@guarded
def action_frequency(state):
    if not state.require_data():
        return
    df = state.df
    columns = numeric_columns(df)
    if not columns:
        print("当前数据没有数值型字段。")
        return
    column = prompt_column(columns, "请选择数值字段（输入编号或字段名）: ")
    bins = prompt_int("请输入分箱数量（默认10）: ", default=10, min_value=1, max_value=1000)
    method = prompt_choice("请选择分箱方式：", [("equal_width", "等宽分箱"),
                                                ("equal_frequency", "等频分箱")])
    table = analysis.frequency_distribution(df, column, bins=bins, method=method)
    print(f"\n字段 '{column}' 频数分布：")
    print_dataframe(table)
    state.history.record("频数分布", f"字段={column}, 分箱数={bins}, 方式={method}", table)


@guarded
def action_correlation(state):
    if not state.require_data():
        return
    df = state.df
    if len(numeric_columns(df)) < 2:
        print("至少需要两个数值型字段才能计算相关系数。")
        return
    method = prompt_choice("请选择相关系数方法：", [("pearson", "Pearson"),
                                                    ("spearman", "Spearman")])
    corr = analysis.correlation_matrix(df[numeric_columns(df)], method=method).round(4)
    print(f"\n{method} 相关系数矩阵：")
    print(corr.to_string())
    table = corr.reset_index().rename(columns={"index": "字段"})
    state.history.record("相关系数", f"方法={method}", table)


def module_analysis(state):
    items = [("a", "描述性统计"), ("b", "数值字段频数分布"), ("c", "相关系数计算")]
    actions = {"a": action_descriptive, "b": action_frequency, "c": action_correlation}
    return run_menu(state, "统计分析", items, actions)


# ---------------------------------------------------------------- 模块5：数据拆分与导出

def _output_dir():
    raw = prompt_text(f"请输入输出目录（默认 {DEFAULT_OUTPUT_DIR}，直接回车使用默认）: ",
                      allow_empty=True)
    return raw or DEFAULT_OUTPUT_DIR


@guarded
def action_split_excel(state):
    if not state.require_data():
        return
    df = state.df
    field = prompt_column(df.columns, "请选择拆分的分类字段（输入编号或字段名）: ")
    groups, notices = exporter.split_by_field(df, field)
    for notice in notices:
        print(f"提示：{notice}")
    print(f"按 '{field}' 共拆分为 {len(groups)} 组：")
    for name, subset in groups.items():
        print(f"  {name}：{len(subset)} 行")
    output_dir = _output_dir()
    format_config = None
    if prompt_yes_no("导出时是否应用已配置的格式化规则？", default=True):
        format_config = state.format_config
    files = exporter.export_split_excel(groups, output_dir, format_config)
    print("已生成以下Excel文件：")
    for path in files:
        print(f"  {path}")
    state.history.record("拆分导出Excel", f"字段={field}, 文件数={len(files)}, 目录={output_dir}")


@guarded
def action_csv_export(state):
    if not state.require_data():
        return
    df = state.df
    mode = prompt_choice("请选择导出范围：", [("split", "按分类字段拆分，每组一个文件"),
                                              ("whole", "整体导出当前数据")])
    delimiter = prompt_choice("请选择分隔符：", DELIMITER_OPTIONS)
    encoding = prompt_choice("请选择编码：", ENCODING_OPTIONS)
    output_dir = _output_dir()
    format_config = None
    if prompt_yes_no("导出时是否应用已配置的格式化规则？", default=True):
        format_config = state.format_config
    if mode == "split":
        field = prompt_column(df.columns, "请选择拆分的分类字段（输入编号或字段名）: ")
        groups, notices = exporter.split_by_field(df, field)
        for notice in notices:
            print(f"提示：{notice}")
        files = exporter.export_split_csv(groups, output_dir, delimiter, encoding, format_config)
        print("已生成以下CSV文件：")
        for path in files:
            print(f"  {path}")
        state.history.record("批量导出CSV", f"字段={field}, 文件数={len(files)}")
    else:
        name = prompt_text("请输入文件名（不含扩展名）: ")
        path = exporter.export_csv(df, f"{output_dir}/{safe_filename(name)}.csv",
                                   delimiter, encoding, format_config)
        print(f"已导出：{path}")
        state.history.record("导出CSV", f"文件={path}")


@guarded
def action_export_excel(state):
    if not state.require_data():
        return
    df = state.df
    path = prompt_text("请输入导出Excel文件路径（如 output/result.xlsx）: ")
    sheet = prompt_text("请输入工作表名称（直接回车默认 Sheet1）: ", allow_empty=True) or "Sheet1"
    ok, reason = check_sheet_name(sheet)
    if not ok:
        print(f"工作表名称无效：{reason}")
        return
    format_config = None
    if prompt_yes_no("导出时是否应用已配置的格式化规则？", default=True):
        format_config = state.format_config
    written = exporter.export_excel(df, path, sheet_name=sheet, format_config=format_config)
    print(f"已导出：{written}")
    state.history.record("导出Excel", f"文件={written}, 工作表={sheet}")


def module_export(state):
    items = [("a", "按分类字段拆分并导出Excel（独立文件）"),
             ("b", "批量导出CSV"), ("c", "导出当前数据为Excel")]
    actions = {"a": action_split_excel, "b": action_csv_export, "c": action_export_excel}
    return run_menu(state, "数据拆分与导出", items, actions)


# ---------------------------------------------------------------- 模块6：操作历史

@guarded
def show_history(state):
    print()
    state.history.show()


@guarded
def load_history_result(state):
    records = state.history.list_records()
    records = [r for r in records if r.get("result_file")]
    if not records:
        print("暂无可加载的历史结果数据。")
        return
    print("可加载的历史结果：")
    for r in records:
        print(f"  {r['id']}. {r['time']}  {r['operation']}  {r['summary']}")
    valid_ids = [r["id"] for r in records]
    while True:
        record_id = prompt_int("请输入要加载的历史编号: ")
        if record_id in valid_ids:
            break
        print("编号无效，请从上方列表中选择。")
    df = state.history.load_result(record_id)
    print(f"历史结果 #{record_id}（前10行）：")
    print_dataframe(df, max_rows=10)
    if prompt_yes_no("是否将该结果设为当前工作数据？", default=False):
        state.df = df
        state.current_sheet = f"历史结果#{record_id}"
        print("已设为当前工作数据。")


@guarded
def save_current_result(state):
    if not state.require_data():
        return
    summary = prompt_text("请输入该结果的描述: ")
    entry = state.history.record("手动保存", summary, state.df)
    print(f"已保存为历史结果，编号：{entry['id']}")


def module_history(state):
    items = [("a", "查看操作历史"), ("b", "加载历史结果并显示"),
             ("c", "保存当前数据为历史结果")]
    actions = {"a": show_history, "b": load_history_result, "c": save_current_result}
    return run_menu(state, "操作历史", items, actions)


# ---------------------------------------------------------------- 主菜单与主循环

MODULES = {
    "1": module_import,
    "2": module_format,
    "3": module_cleaning,
    "4": module_analysis,
    "5": module_export,
    "6": module_history,
}

MAIN_ITEMS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史"),
]


def _status_line(state):
    if state.df is None:
        return "当前状态：尚未导入数据"
    return (f"当前状态：{state.current_sheet}（{state.df.shape[0]} 行 × "
            f"{state.df.shape[1]} 列）")


def main_menu(state):
    print("\n==================== 数据预处理与分析工具 ====================")
    print(_status_line(state))
    for key, label in MAIN_ITEMS:
        print(f"  {key}. {label}")
    print("  0. 退出程序")
    while True:
        raw = input("请选择模块编号: ").strip()
        if raw in MODULES or raw == "0":
            return raw
        print("输入无效，请输入 0-6 之间的模块编号。")


def run():
    """程序主循环。返回退出码。"""
    state = AppState()
    print("欢迎使用数据预处理与分析工具。")
    current = None
    try:
        while True:
            if current is None:
                choice = main_menu(state)
                if choice == "0":
                    print("感谢使用，再见！")
                    return 0
                current = choice
            result = MODULES[current](state)
            current = result if result in MODULES else None
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
        return 0
