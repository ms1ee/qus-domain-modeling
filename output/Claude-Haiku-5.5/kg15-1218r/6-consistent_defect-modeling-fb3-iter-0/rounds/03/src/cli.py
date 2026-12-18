"""命令行交互层：主菜单、功能模块子菜单、应用状态管理与各功能操作。"""

import os

import pandas as pd

from . import analysis
from . import data_processor as dp
from . import export
from .data_import import (
    build_field_info,
    field_info_table,
    list_worksheets,
    load_worksheets,
    open_data_source,
    parse_sheet_selection,
)
from .history import OperationHistory
from .utils import (
    BackToMain,
    ExitApp,
    InputError,
    JumpRequest,
    ask_float,
    ask_int,
    ask_text,
    ask_yes_no,
    choose_from_list,
    coerce_numeric,
    is_categorical_field,
    parse_index_list,
    print_frame,
    print_title,
    read_input,
)


class AppState:
    """应用运行状态：当前数据源、工作表数据集、格式化规则、操作历史等。"""

    def __init__(self):
        self.source = None
        self.datasets = {}
        self.current_name = None
        self.formatting = dp.FormattingConfig()
        self.history = OperationHistory()
        self.output_dir = os.path.join(os.getcwd(), "output")
        self.preview_rows = 10

    def require_data(self):
        if not self.datasets or self.current_name is None:
            raise InputError("请先在【数据导入】中导入 Excel 数据")

    @property
    def df(self):
        return self.datasets[self.current_name]


# ---------------------------------------------------------------- 通用辅助

def _labels(pairs):
    return [label for _, label in pairs]


def _candidate_columns(df, numeric_only=False, categorical_only=False):
    columns = list(df.columns)
    if numeric_only:
        columns = [c for c in columns if coerce_numeric(df[c]) is not None]
    if categorical_only:
        columns = [c for c in columns if is_categorical_field(df[c])]
    if not columns:
        raise InputError("当前数据集中没有符合条件的字段")
    return columns


def pick_column(df, title, numeric_only=False, categorical_only=False):
    columns = _candidate_columns(df, numeric_only, categorical_only)
    return columns[choose_from_list(title, [str(c) for c in columns])]


def pick_columns(df, title, numeric_only=False):
    columns = _candidate_columns(df, numeric_only=numeric_only)
    print(title)
    for i, column in enumerate(columns, 1):
        print(f"  {i}. {column}")
    indices = parse_index_list(ask_text("请输入编号（多个用逗号分隔）"), len(columns))
    return [columns[i] for i in indices]


def register_dataset(state, name, df, operation):
    """将结果作为新数据集加入并切换为当前工作表。"""
    base = name
    counter = 1
    while name in state.datasets:
        name = f"{base}_{counter}"
        counter += 1
    state.datasets[name] = df
    state.current_name = name
    state.history.record(operation)
    print(f"结果已生成为新数据集：{name}")


def commit(state, df, operation):
    """将修改后的结果写回当前工作表。"""
    state.datasets[state.current_name] = df
    state.history.record(operation)
    print("操作完成，当前工作表已更新。")


def offer_save(state, df, label):
    if ask_yes_no("是否将本次结果保存为 Excel 文件", default=False):
        path = export.save_result_file(df, state.output_dir, label)
        state.history.record(f"保存分析结果：{label}", path)
        print(f"结果已保存：{path}")


# ---------------------------------------------------------------- 模块1：数据导入

def do_import(state):
    path = ask_text("请输入 Excel 文件路径（.xlsx / .xls）")
    source = open_data_source(path)
    print(f"已识别文件：{source.filePath}")
    print(f"文件格式：{source.fileFormat}，工作表数量：{source.worksheetCount}")
    for worksheet in list_worksheets(source):
        print(f"  {worksheet.index + 1}. {worksheet.name}")
    print("请输入要导入的工作表编号（多个用逗号分隔，如 1,3）；输入 all 批量导入全部工作表。")
    names = parse_sheet_selection(ask_text("请选择工作表"), source)
    datasets = load_worksheets(source, names)
    state.source = source
    state.datasets = datasets
    state.current_name = names[0]
    state.history.record("数据导入")
    print(f"已导入 {len(names)} 个工作表，当前工作表：{state.current_name}")


def show_metadata(state):
    state.require_data()
    df = state.df
    print(f"当前工作表：{state.current_name}    记录数：{len(df)}    字段数：{len(df.columns)}")
    print_frame(field_info_table(build_field_info(df)), max_rows=500)


def preview_data(state):
    state.require_data()
    rows = ask_int("请输入预览行数", default=state.preview_rows, min_value=1, max_value=1000)
    state.preview_rows = rows
    print_frame(state.df.head(rows))


def switch_sheet(state):
    state.require_data()
    names = list(state.datasets.keys())
    index = choose_from_list("可切换的工作表：", names)
    state.current_name = names[index]
    print(f"当前工作表已切换为：{state.current_name}")


# ---------------------------------------------------------------- 模块2：数据格式操作

def menu_transform(state):
    state.require_data()
    df = state.df
    mode = choose_from_list(
        "请选择转换方式：",
        ["行转列（按关键字段聚合，同组值合并到一个单元格）", "列转行（逐行合并，分隔符固定为逗号）"],
    )
    prefix = ask_text("前缀文本（无则直接回车）", allow_empty=True)
    suffix = ask_text("后缀文本（无则直接回车）", allow_empty=True)
    connector = ask_text("中间连接符（无则直接回车）", allow_empty=True)
    if mode == 0:
        key = pick_column(df, "请选择聚合关键字段：")
        value = pick_column(df, "请选择需要合并的值字段：")
        delimiter = dp.DELIMITERS[choose_from_list("请选择分隔符：", _labels(dp.DELIMITERS))][0]
        result = dp.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
        name = f"{state.current_name}_行转列"
        operation = f"行转列：{key} / {value}"
    else:
        columns = pick_columns(df, "请选择需要转换的字段：")
        mark = dp.TEXT_MARKS[choose_from_list("请选择文本标记方式：", _labels(dp.TEXT_MARKS))][0]
        result = dp.column_to_row(df, columns, connector, prefix, suffix, mark)
        name = f"{state.current_name}_列转行"
        operation = "列转行"
    register_dataset(state, name, result, operation)
    print_frame(result.head(state.preview_rows))
    offer_save(state, result, name)


def menu_enum_replace(state):
    state.require_data()
    column = pick_column(state.df, "请选择需要替换枚举值的字段：")
    print("请输入映射规则，格式为 key=value，多组用逗号分隔，例如：男=M,女=F")
    mapping = dp.parse_mapping_text(ask_text("映射规则"))
    result = dp.replace_enumerated_values(state.df, column, mapping)
    state.formatting.mappingRules[column] = mapping
    commit(state, result, f"枚举值替换：{column}")


def menu_number_format(state):
    state.require_data()
    column = pick_column(state.df, "请选择数值字段：", numeric_only=True)
    places = ask_int("请输入小数位数", default=2, min_value=0, max_value=15)
    number_format = dp.NUMBER_FORMATS[choose_from_list("请选择数值格式：", _labels(dp.NUMBER_FORMATS))][0]
    result = dp.format_numeric(state.df, column, places, number_format)
    cfg = state.formatting
    cfg.decimalPlaces = places
    cfg.numberFormat = number_format
    cfg.numericRules[column] = (places, number_format)
    commit(state, result, f"数值格式化：{column}（{number_format}）")


def menu_date_format(state):
    state.require_data()
    column = pick_column(state.df, "请选择日期字段：")
    date_format = dp.DATE_FORMATS[choose_from_list("请选择日期输出格式（ISO 8601）：", _labels(dp.DATE_FORMATS))][0]
    result = dp.standardize_dates(state.df, column, date_format)
    state.formatting.dateFormat = date_format
    state.formatting.dateRules[column] = date_format
    commit(state, result, f"日期标准化：{column}")


def menu_string_processing(state):
    state.require_data()
    column = pick_column(state.df, "请选择需要处理的字段：")
    mode = dp.STRING_MODES[choose_from_list("请选择字符串处理方式：", _labels(dp.STRING_MODES))][0]
    result = dp.process_strings(state.df, column, mode)
    state.formatting.stringProcessingMode = mode
    state.formatting.stringRules[column] = mode
    commit(state, result, f"字符串处理：{column}（{mode}）")


def show_formatting_rules(state):
    cfg = state.formatting
    print(f"最近设置：小数位数 {cfg.decimalPlaces}，数值格式 {cfg.numberFormat}，"
          f"日期格式 {cfg.dateFormat}，字符串处理 {cfg.stringProcessingMode}")
    if not any([cfg.numericRules, cfg.dateRules, cfg.stringRules, cfg.mappingRules]):
        print("当前没有已配置的格式化规则。")
        return
    for column, (places, number_format) in cfg.numericRules.items():
        print(f"  数值字段 {column}：小数位 {places}，格式 {number_format}")
    for column, date_format in cfg.dateRules.items():
        print(f"  日期字段 {column}：格式 {date_format}")
    for column, mode in cfg.stringRules.items():
        print(f"  字符串字段 {column}：处理方式 {mode}")
    for column, mapping in cfg.mappingRules.items():
        print(f"  枚举替换 {column}：{mapping}")


# ---------------------------------------------------------------- 模块3：数据内容清洗

def show_missing_stats(state):
    state.require_data()
    stats = dp.missing_value_statistic(state.df)
    print(f"记录总数：{len(state.df)}")
    print(f"含缺失值的记录数：{stats['missingRecordCount']}")
    print(f"记录缺失比例：{stats['missingRecordProportion']:.2%}")


def menu_missing_handling(state):
    state.require_data()
    df = state.df
    strategy = choose_from_list(
        "请选择缺失值处理方式：",
        ["删除含缺失值的记录（所有字段）", "删除指定字段缺失的记录", "填充数值字段缺失值"],
    )
    if strategy == 0:
        result = dp.delete_missing_records(df)
        operation = "删除含缺失值的记录"
    elif strategy == 1:
        column = pick_column(df, "请选择字段：")
        result = dp.delete_missing_records(df, [column])
        operation = f"删除缺失记录：{column}"
    else:
        column = pick_column(df, "请选择需要填充的数值字段：", numeric_only=True)
        method_index = choose_from_list(
            "请选择填充方式：", ["均值 mean", "中位数 median", "众数 mode", "自定义数值"])
        if method_index == 3:
            method = ask_text("请输入自定义填充数值")
        else:
            method = ["mean", "median", "mode"][method_index]
        result = dp.handle_missing_values_fill(df, column, method)
        operation = f"缺失值填充：{column}（{method}）"
    commit(state, result, operation)


def show_outliers(state):
    state.require_data()
    df = state.df
    column = pick_column(df, "请选择数值字段：", numeric_only=True)
    numeric = coerce_numeric(df[column]).dropna()
    lower, upper = analysis.iqr_bounds(numeric)
    outliers = analysis.detect_outliers_iqr(df, column)
    ratio = len(outliers) / len(df) if len(df) else 0.0
    print(f"IQR 下界：{lower:.4f}    上界：{upper:.4f}")
    print(f"异常值数量：{len(outliers)}（占比 {ratio:.2%}）")
    if not outliers.empty:
        print_frame(outliers.head(state.preview_rows))
        offer_save(state, outliers, f"{column}_异常值")


def menu_outlier_handling(state):
    state.require_data()
    column = pick_column(state.df, "请选择数值字段：", numeric_only=True)
    mode = analysis.OUTLIER_MODES[choose_from_list("请选择异常值处理方式：", _labels(analysis.OUTLIER_MODES))][0]
    result = analysis.handle_outliers(state.df, column, mode)
    commit(state, result, f"异常值处理：{column}（{mode}）")


def menu_zscore(state):
    state.require_data()
    column = pick_column(state.df, "请选择数值字段：", numeric_only=True)
    threshold = ask_float("请输入 Z-score 阈值（如 3）", default=3.0, min_value=0.0)
    result = dp.zscore_normalize(state.df, column, threshold)
    commit(state, result, f"Z-score 标准化：{column}（阈值 {threshold}）")


# ---------------------------------------------------------------- 模块4：统计分析

def show_descriptive(state):
    state.require_data()
    df = state.df
    column = pick_column(df, "请选择需要统计的字段：")
    stats = analysis.get_descriptive_stats(df, column)
    if "mean" in stats:
        table = pd.DataFrame([
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差", stats["std"]),
            ("极差", stats["range"]),
            ("25% 分位数（Q1）", stats["quartiles"]["25%"]),
            ("75% 分位数（Q3）", stats["quartiles"]["75%"]),
        ], columns=["指标", "数值"])
    else:
        print(f"唯一值数量：{stats['unique_count']}    众数：{stats['mode']}")
        keys = list(stats["counts"].keys())
        table = pd.DataFrame({
            "取值": keys,
            "频数": [stats["counts"][k] for k in keys],
            "频率": [round(stats["frequencies"][k], 4) for k in keys],
        })
    print_frame(table, max_rows=200)
    offer_save(state, table, f"{column}_描述统计")


def menu_distribution(state):
    state.require_data()
    column = pick_column(state.df, "请选择数值字段：", numeric_only=True)
    method = analysis.BIN_METHODS[choose_from_list("请选择分箱方式：", _labels(analysis.BIN_METHODS))][0]
    bins = ask_int("请输入分箱数量", default=10, min_value=2, max_value=100)
    table = analysis.frequency_distribution(state.df, column, method, bins)
    print_frame(table, max_rows=200)
    offer_save(state, table, f"{column}_频数分布")


def menu_correlation(state):
    state.require_data()
    df = state.df
    columns = pick_columns(df, "请选择数值字段（至少两个）：", numeric_only=True)
    if len(columns) < 2:
        raise InputError("请至少选择两个数值字段")
    method = analysis.CORRELATION_METHODS[choose_from_list("请选择相关系数方法：", _labels(analysis.CORRELATION_METHODS))][0]
    matrix = analysis.correlation_matrix(df, columns, method)
    print(matrix.round(4).to_string())
    if len(columns) == 2:
        pair = analysis.correlation_pair(df, columns[0], columns[1], method)
        print(f"{columns[0]} 与 {columns[1]} 的 {method} 相关系数：{pair['coefficient']:.4f}")
    offer_save(state, matrix.reset_index(), "相关系数矩阵")


# ---------------------------------------------------------------- 模块5：数据拆分与导出

def menu_split_excel(state):
    state.require_data()
    df = state.df
    field_name = pick_column(df, "请选择拆分字段（分类字段）：", categorical_only=True)
    apply_rules = ask_yes_no("导出前是否应用已配置的格式化规则", default=False)
    parts = export.split_by_field(df, field_name)
    if apply_rules:
        parts = {key: dp.apply_formatting(part, state.formatting) for key, part in parts.items()}
    paths = export.export_split_excel(parts, state.output_dir, state.current_name)
    print(f"已按「{field_name}」拆分为 {len(paths)} 个 Excel 文件：")
    for path in paths:
        print(f"  {path}")
    state.history.record(f"按字段拆分导出Excel：{field_name}", state.output_dir)


def menu_export_csv(state):
    state.require_data()
    df = state.df
    delimiters = [item for item in dp.DELIMITERS if item[0] != "\n"]
    if ask_yes_no("是否按分类字段拆分后批量导出（否则导出整个当前工作表）", default=True):
        field_name = pick_column(df, "请选择拆分字段（分类字段）：", categorical_only=True)
        parts = export.split_by_field(df, field_name)
        operation = f"按字段拆分导出CSV：{field_name}"
    else:
        parts = {state.current_name: df}
        operation = "导出CSV"
    delimiter = delimiters[choose_from_list("请选择 CSV 分隔符：", _labels(delimiters))][0]
    encoding = ask_text("请输入文件编码（直接回车默认 utf-8-sig，可选 utf-8、gbk 等）", allow_empty=True) or "utf-8-sig"
    paths = export.export_split_csv(parts, state.output_dir, state.current_name, delimiter, encoding)
    print(f"已导出 {len(paths)} 个 CSV 文件：")
    for path in paths:
        print(f"  {path}")
    state.history.record(operation, state.output_dir)


def export_current_excel(state):
    state.require_data()
    path = export.save_result_file(state.df, state.output_dir, state.current_name)
    state.history.record(f"导出当前数据：{state.current_name}", path)
    print(f"已导出：{path}")


# ---------------------------------------------------------------- 模块6：操作历史

def show_history(state):
    lines = state.history.format_lines()
    if not lines:
        print("暂无操作记录。")
        return
    print(f"会话编号：{state.history.sessionId}")
    for line in lines:
        print(line)


def save_history(state):
    default_path = os.path.join(state.output_dir, "history.json")
    raw = ask_text(f"请输入保存路径（直接回车默认 {default_path}）", allow_empty=True)
    path = state.history.save(raw or default_path)
    print(f"历史记录已保存：{os.path.abspath(path)}")


def load_history(state):
    path = ask_text("请输入历史记录文件路径（.json）")
    state.history = OperationHistory.load(path)
    print(f"已加载历史记录，共 {len(state.history.entries)} 条。")


def show_result_file(state):
    entries = [entry for entry in state.history.entries if entry.resultPath]
    if not entries:
        raise InputError("没有可查看的历史结果文件")
    index = choose_from_list(
        "历史结果列表：",
        [f"{e.timestamp} {e.operationType} -> {e.resultPath}" for e in entries])
    path = entries[index].resultPath
    if os.path.isfile(path) and path.lower().endswith(".xlsx"):
        sheets = pd.read_excel(path, sheet_name=None)
        for name, sheet in sheets.items():
            print(f"[工作表：{name}]（共 {len(sheet)} 行）")
            print_frame(sheet.head(state.preview_rows))
    elif os.path.isdir(path):
        print(f"结果目录内容：")
        for filename in sorted(os.listdir(path)):
            print(f"  {filename}")
    else:
        raise InputError("结果文件不存在或格式不支持预览")


# ---------------------------------------------------------------- 菜单结构

MODULES = [
    ("数据导入", [
        ("导入 Excel 文件（选择工作表）", do_import),
        ("查看字段元数据", show_metadata),
        ("数据预览", preview_data),
        ("切换当前工作表", switch_sheet),
    ]),
    ("数据格式操作", [
        ("行列转换（行转列 / 列转行）", menu_transform),
        ("枚举值替换", menu_enum_replace),
        ("数值格式化（小数位 / 百分比 / 科学计数法）", menu_number_format),
        ("日期标准化（ISO 8601）", menu_date_format),
        ("字符串处理", menu_string_processing),
        ("查看已配置的格式化规则", show_formatting_rules),
    ]),
    ("数据内容清洗", [
        ("缺失值统计（按记录）", show_missing_stats),
        ("缺失值处理（删除 / 填充）", menu_missing_handling),
        ("异常值检测（IQR）", show_outliers),
        ("异常值处理（标记 / 替换）", menu_outlier_handling),
        ("Z-score 标准化", menu_zscore),
    ]),
    ("统计分析", [
        ("描述性统计", show_descriptive),
        ("数值字段频数分布", menu_distribution),
        ("字段相关系数（Pearson / Spearman）", menu_correlation),
    ]),
    ("数据拆分与导出", [
        ("按分类字段拆分并导出 Excel", menu_split_excel),
        ("批量导出 CSV", menu_export_csv),
        ("导出当前数据为 Excel", export_current_excel),
    ]),
    ("操作历史记录", [
        ("查看操作历史", show_history),
        ("保存历史记录到文件", save_history),
        ("加载历史记录文件", load_history),
        ("查看历史结果文件", show_result_file),
    ]),
]


def run_submenu(title, items, state):
    """运行功能模块子菜单；输入 0 返回主菜单。"""
    while True:
        print_title(title)
        for i, (label, _) in enumerate(items, 1):
            print(f"  {i}. {label}")
        print("  0. 返回主菜单")
        print(NAV_HINT_LINE)
        raw = read_input("请选择操作：")
        if raw == "0":
            return
        if not raw.isdigit() or not 1 <= int(raw) <= len(items):
            print("输入无效，请输入菜单中的编号。")
            continue
        try:
            items[int(raw) - 1][1](state)
        except Exception as exc:  # 控制流信号为 BaseException，不会在此被捕获
            print(f"操作失败：{exc}")


NAV_HINT_LINE = "（提示：m 返回主菜单，g+编号（如 g3）直接切换模块，q 退出程序）"


def run_app():
    state = AppState()
    print_title("命令行数据预处理与分析工具")
    print("欢迎使用。所有输入均会校验，错误输入将给出提示。")
    pending = None
    while True:
        try:
            if pending is None:
                print_title("主菜单")
                for i, (title, _) in enumerate(MODULES, 1):
                    print(f"  {i}. {title}")
                print("  0. 退出程序")
                raw = read_input("请选择功能模块：")
                if raw == "0":
                    break
                if not raw.isdigit() or not 1 <= int(raw) <= len(MODULES):
                    print("输入无效，请输入主菜单中的编号。")
                    continue
                module_index = int(raw) - 1
            else:
                module_index = pending
            pending = None
            title, items = MODULES[module_index]
            run_submenu(title, items, state)
        except BackToMain:
            pending = None
        except JumpRequest as jump:
            if 1 <= jump.target <= len(MODULES):
                pending = jump.target - 1
            else:
                print("无效的功能模块编号。")
                pending = None
        except ExitApp:
            break
        except KeyboardInterrupt:
            break
    print("程序已退出，感谢使用。")
