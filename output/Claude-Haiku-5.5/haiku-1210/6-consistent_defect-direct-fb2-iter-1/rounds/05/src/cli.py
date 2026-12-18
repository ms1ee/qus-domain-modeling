"""命令行交互界面：菜单导航、功能流程与结果展示。"""

import os

import pandas as pd

from src import analysis, data_io, exporter
from src import data_processor as dp
from src.state import AppState
from src.validators import (
    InputError,
    ask_choice,
    ask_existing_file,
    ask_float,
    ask_int,
    ask_mapping,
    ask_output_path,
    ask_selection,
    ask_yes_no,
)

QUIT = "__quit__"
RESULT_ROWS = 50

GROUP_TITLES = {
    "1": "数据导入",
    "2": "数据格式操作",
    "3": "数据内容清洗",
    "4": "统计分析",
    "5": "数据拆分与导出",
    "6": "历史记录",
}

DELIMITER_OPTIONS = {
    "1": (",", "逗号"),
    "2": (";", "分号"),
    "3": ("|", "竖线"),
    "4": (" ", "空格"),
    "5": ("\n", "换行"),
    "6": ("\t", "制表符"),
}
QUOTE_OPTIONS = {
    "1": ("single", "单引号"),
    "2": ("double", "双引号"),
    "3": ("none", "不加标记"),
}
NUMBER_OPTIONS = {
    "1": ("decimal", "小数位数格式化"),
    "2": ("percent", "百分比"),
    "3": ("scientific", "科学计数法"),
}
NUMBER_RULE_OPTIONS = {**NUMBER_OPTIONS, "4": (None, "不进行数值格式化")}
STRING_OPTIONS = {
    "1": ("upper", "转换为大写"),
    "2": ("lower", "转换为小写"),
    "3": ("title", "首字母大写"),
    "4": ("trim", "去除首尾及多余空格"),
    "5": ("remove_spaces", "去除所有空格"),
    "6": ("filter_special", "过滤特殊字符"),
}
STRING_RULE_OPTIONS = {**STRING_OPTIONS, "7": (None, "不进行字符串处理")}
BIN_OPTIONS = {
    "1": ("equal_width", "等宽分箱"),
    "2": ("equal_frequency", "等频分箱"),
}
CORRELATION_OPTIONS = {
    "1": ("pearson", "Pearson"),
    "2": ("spearman", "Spearman"),
}
ENCODING_OPTIONS = {
    "1": ("utf-8-sig", "UTF-8（带BOM，Excel 友好）"),
    "2": ("utf-8", "UTF-8"),
    "3": ("gbk", "GBK"),
}
CSV_DELIMITER_OPTIONS = {
    "1": (",", "逗号"),
    "2": (";", "分号"),
    "3": ("|", "竖线"),
    "4": ("\t", "制表符"),
}


# ---------------------------------------------------------------------------
# 通用辅助函数
# ---------------------------------------------------------------------------

def print_title(text):
    print("\n" + "=" * 60)
    print(text)
    print("=" * 60)


def print_df(df, max_rows=RESULT_ROWS):
    if df is None:
        return
    with pd.option_context("display.max_columns", None, "display.width", 200,
                           "display.max_colwidth", 40):
        print(df.head(max_rows).to_string(index=False))
    if len(df) > max_rows:
        print(f"（仅显示前 {max_rows} 行，共 {len(df)} 行）")


def require_data(state):
    if not state.has_data():
        print("当前没有可用数据，请先执行【1.1 导入Excel数据】。")
        return None
    return state.get_df()


def _is_numeric_series(series):
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def pick_column(df, prompt, numeric_only=False, allow_multiple=False):
    """让用户选择字段，返回字段名（或字段名列表）。"""
    candidates = [c for c in df.columns if not numeric_only or _is_numeric_series(df[c])]
    if not candidates:
        raise InputError("没有符合条件的字段。")
    names = [str(c) for c in candidates]
    lookup = dict(zip(names, candidates))
    chosen = ask_selection(prompt, names, allow_multiple=allow_multiple)
    result = [lookup[name] for name in chosen]
    return result if allow_multiple else result[0]


def choose_option(title, options, default=None):
    """展示选项并返回选中项的值。"""
    print(f"{title}：")
    for key, (_, label) in options.items():
        print(f"  {key}. {label}")
    key = ask_choice("请输入编号: ", list(options), default=default)
    return options[key][0]


def offer_save(state, operation, summary, result):
    """询问是否保存结果文件，并记录历史。"""
    if ask_yes_no("是否将本次结果保存到 outputs 目录？", default=False):
        entry = state.record(operation, summary, result)
        print(f"结果已保存：{entry['result_file']}")
    else:
        state.record(operation, summary)


def commit_change(state, new_df, operation, summary):
    """将处理结果写回当前数据集并记录历史。"""
    state.set_df(new_df)
    state.record(operation, summary)
    print("操作完成，当前数据已更新。预览：")
    print_df(new_df, 10)


def choose_active_sheet(state):
    names = list(state.datasets)
    if len(names) <= 1:
        return
    print("可用工作表：")
    chosen = ask_selection("请选择当前工作表（编号或名称）: ", names)
    state.current_sheet = chosen[0]


def ask_apply_formatting(state):
    """询问导出时是否应用格式化规则，返回配置或 None。"""
    if not state.formatting_config:
        print("尚未配置格式化规则，将按原始数据导出（可在【5.4】中配置）。")
        return None
    if ask_yes_no("是否应用已配置的格式化规则？", default=True):
        return state.formatting_config
    return None


# ---------------------------------------------------------------------------
# 1. 数据导入
# ---------------------------------------------------------------------------

def import_excel(state):
    path = ask_existing_file("请输入 Excel 文件路径（.xlsx/.xls）: ", data_io.EXCEL_EXTENSIONS)
    sheets = data_io.list_sheet_names(path)
    print(f"检测到 {len(sheets)} 个工作表：")
    for index, name in enumerate(sheets, 1):
        print(f"  {index}. {name}")
    print("导入方式：1. 选择单个工作表  2. 选择多个工作表  3. 全部导入")
    mode = ask_choice("请选择导入方式 (1-3，默认3): ", ["1", "2", "3"], default="3")
    if mode == "3":
        selected = sheets
    else:
        selected = ask_selection("请选择工作表（编号或名称，多个用逗号分隔）: ",
                                 sheets, allow_multiple=(mode == "2"))
    datasets = data_io.read_excel_sheets(path, selected)
    state.load_workbook(path, datasets)
    if len(datasets) > 1:
        choose_active_sheet(state)
    for name, df in datasets.items():
        print(f"  工作表“{name}”：{df.shape[0]} 行 × {df.shape[1]} 列")
    state.record("导入数据", f"导入文件 {os.path.basename(path)}，工作表：{', '.join(selected)}")
    print("数据导入成功。")


def show_metadata(state):
    df = require_data(state)
    if df is None:
        return
    if len(state.datasets) > 1 and ask_yes_no("是否切换当前工作表？", default=False):
        choose_active_sheet(state)
        df = state.get_df()
    print(f"当前工作表：{state.current_sheet}，记录数：{len(df)}，字段数：{df.shape[1]}")
    meta = data_io.build_metadata(df)
    meta["缺失比例"] = meta["缺失比例"].map(lambda value: f"{value:.2%}")
    print(meta.to_string(index=False))


def preview_data(state):
    df = require_data(state)
    if df is None:
        return
    if len(state.datasets) > 1 and ask_yes_no("是否切换当前工作表？", default=False):
        choose_active_sheet(state)
        df = state.get_df()
    n = ask_int("请输入预览行数（默认10）: ", min_value=1, default=10)
    print(data_io.preview_data(df, n).to_string(index=False))


# ---------------------------------------------------------------------------
# 2. 数据格式操作
# ---------------------------------------------------------------------------

def transform_rows_columns(state):
    df = require_data(state)
    if df is None:
        return
    print("1. 行转列（按关键字段分组，合并值字段）")
    print("2. 列转行（逐行将所选字段合并为一个字符串，固定使用逗号分隔）")
    op = ask_choice("请选择转换方式 (1/2): ", ["1", "2"])
    if op == "1":
        key = pick_column(df, "请选择聚合关键字段（编号或名称）: ")
        value = pick_column(df, "请选择要合并的值字段: ")
        delimiter = choose_option("请选择分隔符", DELIMITER_OPTIONS, default="1")
        connector = input("请输入中间连接符（可留空）: ")
        prefix = input("请输入前缀文本（可留空）: ")
        suffix = input("请输入后缀文本（可留空）: ")
        result = dp.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
        operation = "行转列"
        summary = f"关键字段={key}，值字段={value}，分组数={len(result)}"
    else:
        columns = pick_column(df, "请选择要转换的字段（多个用逗号分隔）: ", allow_multiple=True)
        quote = choose_option("请选择文本标记方式", QUOTE_OPTIONS, default="3")
        connector = input("请输入中间连接符（可留空）: ")
        prefix = input("请输入前缀文本（可留空）: ")
        suffix = input("请输入后缀文本（可留空）: ")
        result = dp.column_to_row(df, columns, quote, connector, prefix, suffix)
        operation = "列转行"
        summary = f"字段={', '.join(map(str, columns))}，行数={len(result)}，标记={quote}"
    print("转换结果预览：")
    print_df(result)
    offer_save(state, operation, summary, result)


def format_data(state):
    df = require_data(state)
    if df is None:
        return
    print("1. 枚举值替换（输入 原值=新值）")
    print("2. 数值格式化（小数位数 / 百分比 / 科学计数法）")
    print("3. 日期标准化（ISO 8601）")
    print("4. 字符串处理（大小写、空格、特殊字符）")
    op = ask_choice("请选择操作 (1-4): ", ["1", "2", "3", "4"])
    if op == "1":
        column = pick_column(df, "请选择要替换的字段（编号或名称）: ")
        mapping = ask_mapping("请输入映射规则（格式：原值=新值，多组用逗号或分号分隔）: ")
        new_df = dp.map_enum_values(df, column, mapping)
        operation = "枚举值替换"
        summary = f"字段={column}，规则数={len(mapping)}"
    elif op == "2":
        columns = pick_column(df, "请选择数值字段（多个用逗号分隔）: ",
                              numeric_only=True, allow_multiple=True)
        decimals = ask_int("请输入小数位数（0-15，默认2）: ", 0, 15, default=2)
        number_format = choose_option("请选择数值格式", NUMBER_OPTIONS, default="1")
        new_df = df
        for column in columns:
            new_df = dp.format_numeric(new_df, column, decimals, number_format)
        operation = "数值格式化"
        summary = f"字段={', '.join(map(str, columns))}，格式={number_format}，小数位={decimals}"
    elif op == "3":
        columns = pick_column(df, "请选择日期字段（多个用逗号分隔）: ", allow_multiple=True)
        new_df = df
        for column in columns:
            new_df = dp.standardize_dates(new_df, column)
        operation = "日期标准化"
        summary = f"字段={', '.join(map(str, columns))}，格式=ISO 8601"
    else:
        columns = pick_column(df, "请选择文本字段（多个用逗号分隔）: ", allow_multiple=True)
        mode = choose_option("请选择字符串处理方式", STRING_OPTIONS, default="1")
        new_df = df
        for column in columns:
            new_df = dp.process_strings(new_df, column, mode)
        operation = "字符串处理"
        summary = f"字段={', '.join(map(str, columns))}，方式={mode}"
    commit_change(state, new_df, operation, summary)


# ---------------------------------------------------------------------------
# 3. 数据内容清洗
# ---------------------------------------------------------------------------

def missing_value_stats(state):
    df = require_data(state)
    if df is None:
        return
    stats = dp.missing_statistics(df)
    print("按记录维度的缺失统计：")
    for key, value in stats.items():
        if isinstance(value, float):
            print(f"  {key}：{value:.2%}")
        else:
            print(f"  {key}：{value}")
    rows_with_missing = df[df.isna().any(axis=1)]
    if not rows_with_missing.empty:
        print("含缺失值的记录（最多显示前 10 条）：")
        print_df(rows_with_missing, 10)


def handle_missing(state):
    df = require_data(state)
    if df is None:
        return
    print("1. 删除含缺失值的记录")
    print("2. 填充数值字段的缺失值")
    op = ask_choice("请选择处理方式 (1/2): ", ["1", "2"])
    if op == "1":
        scoped = ask_yes_no("是否仅考虑部分字段？", default=False)
        columns = pick_column(df, "请选择字段（多个用逗号分隔）: ",
                              allow_multiple=True) if scoped else None
        new_df = dp.delete_missing_rows(df, columns)
        operation = "删除缺失记录"
        summary = f"记录数：{len(df)} -> {len(new_df)}"
    else:
        columns = pick_column(df, "请选择需要填充的数值字段（多个用逗号分隔）: ",
                              numeric_only=True, allow_multiple=True)
        print("填充方式：1. 均值  2. 中位数  3. 众数  4. 自定义值")
        choice = ask_choice("请选择填充方式 (1-4): ", ["1", "2", "3", "4"])
        if choice == "4":
            method = str(ask_float("请输入自定义填充值: "))
        else:
            method = {"1": "mean", "2": "median", "3": "mode"}[choice]
        new_df = df
        for column in columns:
            new_df = dp.handle_missing_values_fill(new_df, column, method)
        operation = "缺失值填充"
        summary = f"字段={', '.join(map(str, columns))}，方式={method}"
    commit_change(state, new_df, operation, summary)


def _choose_outlier_method():
    print("检测方法：1. IQR（四分位距）  2. Z-score（需指定阈值）")
    method = ask_choice("请选择检测方法 (1/2，默认1): ", ["1", "2"], default="1")
    if method == "1":
        return "iqr", 3.0
    threshold = ask_float("请输入 Z-score 阈值（默认3）: ", min_value=0.0001, default=3.0)
    return "zscore", threshold


def detect_outliers(state):
    df = require_data(state)
    if df is None:
        return
    column = pick_column(df, "请选择数值字段（编号或名称）: ", numeric_only=True)
    method, threshold = _choose_outlier_method()
    series = df[column]
    if method == "iqr":
        low, high = analysis.iqr_bounds(series)
        print(f"IQR 边界：下界 {low:.4f}，上界 {high:.4f}")
        outliers = analysis.detect_outliers_iqr(df, column)
    else:
        mask = analysis.outlier_mask(series, "zscore", threshold)
        outliers = df.loc[mask]
    total = len(df)
    count = len(outliers)
    print(f"检测到 {count} 条异常记录（占比 {(count / total if total else 0):.2%}）")
    print_df(outliers, 20)
    state.record("异常值检测", f"字段={column}，方法={method}，阈值={threshold}，异常数={count}")


def zscore_standardize(state):
    df = require_data(state)
    if df is None:
        return
    column = pick_column(df, "请选择数值字段（编号或名称）: ", numeric_only=True)
    threshold = ask_float("请输入 Z-score 阈值（默认3）: ", min_value=0.0001, default=3.0)
    new_df = dp.zscore_normalize(df, column, threshold)
    commit_change(state, new_df, "Z-score标准化",
                  f"字段={column}，阈值={threshold}，新增列：标准化分数与异常标记")


def process_outliers(state):
    df = require_data(state)
    if df is None:
        return
    column = pick_column(df, "请选择数值字段（编号或名称）: ", numeric_only=True)
    method, threshold = _choose_outlier_method()
    print("处理方式：1. 标记异常值  2. 中位数替换  3. 均值替换  4. 边界截断")
    action_key = ask_choice("请选择处理方式 (1-4): ", ["1", "2", "3", "4"])
    action = {"1": "mark", "2": "median", "3": "mean", "4": "clip"}[action_key]
    new_df = dp.handle_outliers(df, column, method, threshold, action)
    commit_change(state, new_df, "异常值处理",
                  f"字段={column}，检测={method}，处理={action}")


# ---------------------------------------------------------------------------
# 4. 统计分析
# ---------------------------------------------------------------------------

def descriptive_statistics(state):
    df = require_data(state)
    if df is None:
        return
    column = pick_column(df, "请选择字段（编号或名称）: ")
    stats = analysis.get_descriptive_stats(df, column)
    if analysis.is_numerical_column(df, column):
        labels = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差", stats["std"]),
            ("极差", stats["range"]),
            ("25%分位数", stats["quartiles"]["25%"]),
            ("75%分位数", stats["quartiles"]["75%"]),
        ]
        result = pd.DataFrame({"指标": [label for label, _ in labels],
                               "数值": [value for _, value in labels]})
        print(f"字段“{column}”为数值字段，描述统计结果：")
        print_df(result)
        summary = f"数值字段描述统计：字段={column}"
    else:
        keys = list(stats["counts"].keys())
        result = pd.DataFrame({
            "取值": [str(k) for k in keys],
            "频数": [stats["counts"][k] for k in keys],
            "频率": [stats["frequencies"][k] for k in keys],
        })
        print(f"字段“{column}”为分类字段，频数统计结果：")
        print_df(result)
        print(f"众数：{stats['mode']}")
        print(f"唯一值数量：{stats['unique_count']}")
        summary = f"分类字段统计：字段={column}，众数={stats['mode']}，唯一值={stats['unique_count']}"
    offer_save(state, "描述性统计", summary, result)


def frequency_analysis(state):
    df = require_data(state)
    if df is None:
        return
    column = pick_column(df, "请选择数值字段（编号或名称）: ", numeric_only=True)
    bins = ask_int("请输入分箱数量（默认10）: ", min_value=1, max_value=1000, default=10)
    method = choose_option("请选择分箱方式", BIN_OPTIONS, default="1")
    table = analysis.frequency_distribution(df, column, bins, method)
    print_df(table)
    offer_save(state, "频数分布", f"字段={column}，分箱数={bins}，方式={method}", table)


def correlation_analysis(state):
    df = require_data(state)
    if df is None:
        return
    method = choose_option("请选择相关系数方法", CORRELATION_OPTIONS, default="1")
    corr = analysis.correlation_matrix(df, method).round(4)
    table = corr.reset_index()
    table = table.rename(columns={table.columns[0]: "字段"})
    print_df(table)
    offer_save(state, "相关系数分析", f"方法={method}，字段数={corr.shape[0]}", table)


# ---------------------------------------------------------------------------
# 5. 数据拆分与导出
# ---------------------------------------------------------------------------

def _split_preview(parts):
    names = list(parts.keys())
    shown = ", ".join(names[:20])
    suffix = " ..." if len(names) > 20 else ""
    print(f"共拆分为 {len(parts)} 个子集：{shown}{suffix}")


def export_split_workbook_menu(state):
    df = require_data(state)
    if df is None:
        return
    column = pick_column(df, "请选择拆分字段（分类字段）: ")
    parts = exporter.split_by_column(df, column)
    _split_preview(parts)
    config = ask_apply_formatting(state)
    default_path = os.path.join(
        state.output_dir, f"拆分_{exporter.sanitize_name(column, max_length=50)}.xlsx")
    path = ask_output_path(f"请输入输出文件路径（默认 {default_path}）: ", default_path)
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    mapping = exporter.export_split_workbook(parts, path, config)
    for original, sheet in mapping:
        if original != sheet:
            print(f"工作表名称已调整：“{original}” -> “{sheet}”")
    print(f"已导出：{os.path.abspath(path)}")
    state.record("拆分导出Excel工作簿",
                 f"字段={column}，子集数={len(parts)}，文件={path}")


def export_split_files_menu(state):
    df = require_data(state)
    if df is None:
        return
    column = pick_column(df, "请选择拆分字段（分类字段）: ")
    parts = exporter.split_by_column(df, column)
    _split_preview(parts)
    config = ask_apply_formatting(state)
    default_dir = os.path.join(
        state.output_dir, f"拆分文件_{exporter.sanitize_name(column, max_length=50)}")
    output_dir = ask_output_path(f"请输入输出目录（默认 {default_dir}）: ", default_dir)
    paths = exporter.export_split_files(parts, output_dir, config)
    print(f"已生成 {len(paths)} 个独立 Excel 文件，目录：{os.path.abspath(output_dir)}")
    state.record("拆分导出独立Excel文件",
                 f"字段={column}，文件数={len(paths)}，目录={output_dir}")


def export_csv_menu(state):
    df = require_data(state)
    if df is None:
        return
    if ask_yes_no("是否按字段拆分后分别导出？", default=True):
        column = pick_column(df, "请选择拆分字段（分类字段）: ")
        parts = exporter.split_by_column(df, column)
        _split_preview(parts)
        label = exporter.sanitize_name(column, max_length=50)
    else:
        parts = {exporter.sanitize_name(state.current_sheet or "数据"): df}
        label = "全部数据"
    delimiter = choose_option("请选择 CSV 分隔符", CSV_DELIMITER_OPTIONS, default="1")
    encoding = choose_option("请选择文件编码", ENCODING_OPTIONS, default="1")
    config = ask_apply_formatting(state)
    default_dir = os.path.join(state.output_dir, f"csv_{label}")
    output_dir = ask_output_path(f"请输入输出目录（默认 {default_dir}）: ", default_dir)
    paths = exporter.export_csv_batch(parts, output_dir, delimiter, encoding, config)
    print(f"已批量导出 {len(paths)} 个 CSV 文件，目录：{os.path.abspath(output_dir)}")
    state.record("批量导出CSV", f"文件数={len(paths)}，编码={encoding}，目录={output_dir}")


def configure_format_rules(state):
    config = dict(state.formatting_config)
    print("当前格式化规则：" + (str(config) if config else "未配置"))
    if ask_yes_no("是否配置数值格式化规则？", default=False):
        config["decimals"] = ask_int("请输入小数位数（0-15，默认2）: ", 0, 15, default=2)
        config["number_format"] = choose_option("请选择数值格式", NUMBER_RULE_OPTIONS, default="4")
    if ask_yes_no("是否启用日期 ISO 8601 标准化？", default=False):
        config["standardize_dates"] = True
    else:
        config.pop("standardize_dates", None)
    if ask_yes_no("是否配置字符串处理规则？", default=False):
        config["string_mode"] = choose_option("请选择字符串处理方式",
                                              STRING_RULE_OPTIONS, default="7")
    if ask_yes_no("是否添加枚举值替换规则？", default=False):
        df = state.get_df()
        if df is None:
            print("当前没有数据，无法添加枚举替换规则。")
        else:
            column = pick_column(df, "请选择要替换的字段（编号或名称）: ")
            mapping = ask_mapping("请输入映射规则（原值=新值，多组用逗号或分号分隔）: ")
            mappings = dict(config.get("mappings") or {})
            mappings[str(column)] = mapping
            config["mappings"] = mappings
    state.formatting_config = {key: value for key, value in config.items() if value is not None}
    print("格式化规则已保存，将在导出时应用（若选择应用）。")
    state.record("配置格式化规则", str(state.formatting_config))


# ---------------------------------------------------------------------------
# 6. 历史记录
# ---------------------------------------------------------------------------

def view_history(state):
    if not state.history:
        print("暂无历史记录。")
        return
    table = pd.DataFrame(state.history)
    table = table[["id", "time", "operation", "summary", "result_file"]]
    table.columns = ["编号", "时间", "操作", "摘要", "结果文件"]
    print_df(table, 100)


def load_history_result(state):
    if not state.history:
        print("暂无历史记录。")
        return
    view_history(state)
    entry_id = ask_int("请输入要加载的历史记录编号: ", min_value=1)
    entry = state.find_history(entry_id)
    if entry is None:
        print("未找到该历史记录。")
        return
    if not entry.get("result_file"):
        print("该历史记录没有可加载的结果文件。")
        return
    df = state.load_history_result(entry)
    name = f"历史结果_{entry_id}"
    state.add_dataset(name, df)
    print(f"已加载为工作表“{name}”，当前数据已切换。预览：")
    print_df(df, 10)
    state.record("加载历史结果", f"加载记录 {entry_id} 为工作表 {name}")


def save_current_result(state):
    df = require_data(state)
    if df is None:
        return
    summary = f"工作表“{state.current_sheet}”，{len(df)} 行 × {df.shape[1]} 列"
    entry = state.record("保存当前结果", summary, df)
    print(f"已保存：{entry['result_file']}")


# ---------------------------------------------------------------------------
# 菜单与主流程
# ---------------------------------------------------------------------------

FUNCTIONS = {
    "1.1": ("导入Excel数据", import_excel),
    "1.2": ("查看数据元数据", show_metadata),
    "1.3": ("数据预览", preview_data),
    "2.1": ("行列转换", transform_rows_columns),
    "2.2": ("数据格式化", format_data),
    "3.1": ("缺失值统计", missing_value_stats),
    "3.2": ("缺失值处理", handle_missing),
    "3.3": ("异常值检测", detect_outliers),
    "3.4": ("Z-score标准化", zscore_standardize),
    "3.5": ("异常值处理", process_outliers),
    "4.1": ("描述性统计", descriptive_statistics),
    "4.2": ("频数分布分析", frequency_analysis),
    "4.3": ("相关系数分析", correlation_analysis),
    "5.1": ("拆分导出为Excel工作簿", export_split_workbook_menu),
    "5.2": ("拆分导出为独立Excel文件", export_split_files_menu),
    "5.3": ("批量导出CSV", export_csv_menu),
    "5.4": ("配置导出格式化规则", configure_format_rules),
    "6.1": ("查看操作历史", view_history),
    "6.2": ("加载历史结果", load_history_result),
    "6.3": ("保存当前结果", save_current_result),
}


def select_group(group):
    """显示某菜单组的功能列表。返回功能编号，或 None 表示返回主菜单。"""
    print_title(f"{group}. {GROUP_TITLES[group]}")
    for code, (name, _) in FUNCTIONS.items():
        if code.split(".")[0] == group:
            print(f"  {code}  {name}")
    print("  0  返回主菜单")
    while True:
        raw = input("请选择功能编号: ").strip()
        if raw == "0":
            return None
        if raw in FUNCTIONS:
            return raw
        print("无效的功能编号，请重新输入（输入 0 返回主菜单）。")


def select_main_menu():
    """显示主菜单。返回功能编号、None（返回主菜单）或 QUIT（退出）。"""
    print_title("数据预处理与分析工具 - 主菜单")
    for group, title in GROUP_TITLES.items():
        print(f"  {group}. {title}")
    print("  0. 退出程序")
    print("提示：可直接输入功能编号（如 2.1）进入对应功能。")
    while True:
        raw = input("请选择: ").strip()
        if raw == "0":
            return QUIT
        if raw in GROUP_TITLES:
            return select_group(raw)
        if raw in FUNCTIONS:
            return raw
        print("输入无效，请输入 0-6 的菜单编号或有效的功能编号。")


def after_function():
    """功能执行完毕后，允许直接切换到其他功能。"""
    print("\n输入功能编号可直接切换功能（如 3.2）；直接回车返回主菜单；输入 0 退出程序。")
    while True:
        raw = input("> ").strip()
        if raw == "":
            return None
        if raw == "0":
            return QUIT
        if raw in FUNCTIONS:
            return raw
        print("无效的功能编号，请重新输入（回车返回主菜单）。")


def run_function(code, state):
    name, handler = FUNCTIONS[code]
    print_title(f"{code} {name}")
    try:
        handler(state)
    except (EOFError, KeyboardInterrupt):
        raise
    except Exception as exc:  # 捕获业务异常，保证程序继续运行
        print(f"操作失败：{exc}")


def main():
    state = AppState()
    try:
        print_title("欢迎使用数据预处理与分析命令行工具")
        target = select_main_menu()
        while target != QUIT:
            if target is None:
                target = select_main_menu()
                continue
            run_function(target, state)
            target = after_function()
    except (EOFError, KeyboardInterrupt):
        print("\n程序已退出。")
        return
    print("程序已退出。")
