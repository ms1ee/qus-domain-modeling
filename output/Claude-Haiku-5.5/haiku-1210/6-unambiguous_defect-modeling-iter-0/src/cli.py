"""Interactive command-line interface and menu system."""
import pandas as pd

from src import analysis, data_processor as dp, exporter, excel_io, metadata
from src.history import OperationHistory
from src.utils import (CancelAction, MENU_KEYS, MenuSwitch, ask_float, ask_int, ask_option,
                       ask_path, ask_text, ask_yes_no)

MAIN_MENU = [
    ("数据导入", "import"),
    ("数据格式操作", "format"),
    ("数据内容清洗", "clean"),
    ("统计分析", "stats"),
    ("数据拆分与导出", "export"),
    ("操作历史", "history"),
]


class AppState:
    def __init__(self):
        self.excel = None
        self.datasets = {}
        self.current = None
        self.history = OperationHistory()

    @property
    def df(self):
        if self.current is None:
            return None
        return self.datasets.get(self.current)

    def set_df(self, df):
        self.datasets[self.current] = df


# ---------------------------------------------------------------- helpers

def run_action(action, state, *args):
    try:
        action(state, *args)
    except (MenuSwitch, EOFError, KeyboardInterrupt):
        raise
    except CancelAction:
        print("已取消当前操作。")
    except Exception as exc:  # report errors in Chinese and keep the program running
        print(f"操作失败：{exc}")


def run_menu(title, actions, state):
    labels = [label for label, _ in actions]
    while True:
        try:
            idx = ask_option(title, labels)
        except CancelAction:
            return
        run_action(actions[idx][1], state)


def _require(state) -> bool:
    if state.df is None:
        print("尚未导入数据，请先执行【数据导入】。")
        return False
    return True


def _ask_column(df, message="请选择字段"):
    idx = ask_option(message, [str(c) for c in df.columns])
    return df.columns[idx]


def _print_dict(data, indent=0):
    pad = " " * indent
    for key, value in data.items():
        if isinstance(value, dict):
            print(f"{pad}{key}:")
            _print_dict(value, indent + 2)
        else:
            print(f"{pad}{key}: {value}")


def _preview_and_apply(state, new_df, name):
    print("转换结果预览（前10行）：")
    print(new_df.head(10).to_string())
    print(f"结果记录数：{len(new_df)}，字段数：{new_df.shape[1]}")
    if ask_yes_no("是否将结果应用到当前数据集？", default=True):
        state.set_df(new_df)
        state.history.add(name, new_df)
        print("已应用到当前数据集。")
    else:
        print("已取消应用。")


def _ask_format_rule():
    decimals = ask_int("请输入小数位数（默认2）", default=2, min_value=0, max_value=15)
    nf_idx = ask_option("数值格式", ["普通小数", "百分比", "科学计数法"], allow_back=False)
    numeric = ["decimal", "percent", "scientific"][nf_idx]
    date_pattern = "ISO" if ask_yes_no("是否将日期标准化为 ISO 8601 格式？", default=True) else None
    s_idx = ask_option("字符串处理模式", ["不处理", "转大写", "转小写", "去除首尾空格", "过滤特殊字符"],
                       allow_back=False)
    string_mode = [None, "upper", "lower", "strip", "filter_special"][s_idx]
    return dp.FormattingRule(decimal_places=decimals, numeric_format=numeric,
                             date_pattern=date_pattern, string_mode=string_mode)


# ---------------------------------------------------------------- data import

def import_excel(state):
    path = ask_path("请输入Excel文件路径（.xlsx/.xls）：")
    info = excel_io.open_excel(path)
    print(f"文件：{info.file_path}  格式：{info.extension}  工作表数量：{info.worksheet_count}")
    for ws in info.worksheets:
        print(f"  {ws.index + 1}. {ws.name}")
    mode = ask_option("导入方式", ["选择单个工作表", "批量导入全部工作表"])
    if mode == 0:
        idx = ask_option("请选择工作表", info.sheet_names)
        names = [info.sheet_names[idx]]
    else:
        names = list(info.sheet_names)
    datasets = excel_io.read_worksheets(path, names)
    state.excel = info
    state.datasets = datasets
    state.current = names[0]
    state.history.add("数据导入", f"文件：{path}；工作表：{', '.join(names)}")
    print(f"导入完成，共 {len(names)} 个工作表，当前工作表：{state.current}")
    for name, df in datasets.items():
        print(f"  {name}: {len(df)} 行 × {df.shape[1]} 列")


def show_metadata(state):
    if not _require(state):
        return
    df = state.df
    print(f"当前工作表：{state.current}  记录数：{len(df)}  字段数：{df.shape[1]}")
    meta = metadata.get_metadata(df)
    print(meta.to_string(index=False))
    state.history.add("数据元信息", meta)


def preview_data(state):
    if not _require(state):
        return
    n = ask_int("请输入预览行数（默认5）", default=5, min_value=1, max_value=1000)
    print(metadata.preview(state.df, n).to_string())


def switch_sheet(state):
    if not state.datasets:
        print("尚未导入数据，请先执行【数据导入】。")
        return
    names = list(state.datasets)
    idx = ask_option("请选择当前工作表", names)
    state.current = names[idx]
    print(f"当前工作表已切换为：{state.current}")


# ---------------------------------------------------------------- format operations

def row_to_column_action(state):
    if not _require(state):
        return
    df = state.df
    key = _ask_column(df, "请选择聚合键字段（分组依据）")
    value = _ask_column(df, "请选择值字段")
    if value == key:
        print("值字段不能与聚合键字段相同。")
        return
    _preview_and_apply(state, dp.row_to_column(df, key, value), "行转列")


def column_to_row_action(state):
    if not _require(state):
        return
    df = state.df
    column = _ask_column(df)
    d_idx = ask_option("请选择分隔符", ["自动识别", "逗号 ,", "分号 ;", "空格", "制表符 Tab"])
    delimiter = [None, ",", ";", " ", "\t"][d_idx]
    m_idx = ask_option("转换模式", ["逐项拆分为多行", "合并为单个字符串（使用连接符）"])
    mode = ["explode", "join"][m_idx]
    prefix = ask_text("请输入前缀文本（直接回车留空）", allow_empty=True)
    suffix = ask_text("请输入后缀文本（直接回车留空）", allow_empty=True)
    connector = ask_text("请输入中间连接符（直接回车默认为 \", \"）", default=", ")
    t_idx = ask_option("文本标记方式", ["不加标记", "双引号 \"\"", "单引号 ''", "方括号 []"])
    text_mark = ["none", "double", "single", "bracket"][t_idx]
    new_df = dp.column_to_row(df, column, delimiter, prefix, suffix, mode, connector, text_mark)
    _preview_and_apply(state, new_df, "列转行")


def enum_replace_action(state):
    if not _require(state):
        return
    df = state.df
    column = _ask_column(df)
    path = ask_path("请输入映射表文件路径（第一列为原值，第二列为新值）：")
    mapping = dp.load_mapping_table(path)
    print(f"已加载映射 {len(mapping)} 条。")
    _preview_and_apply(state, dp.replace_enumerated(df, column, mapping), "枚举值替换")


def numeric_format_action(state):
    if not _require(state):
        return
    df = state.df
    column = _ask_column(df)
    f_idx = ask_option("数值格式", ["普通小数（四舍五入）", "百分比", "科学计数法"])
    fmt = ["decimal", "percent", "scientific"][f_idx]
    decimals = ask_int("请输入小数位数（默认2）", default=2, min_value=0, max_value=15)
    _preview_and_apply(state, dp.format_numeric(df, column, decimals, fmt), "数值格式化")


def date_standardize_action(state):
    if not _require(state):
        return
    df = state.df
    column = _ask_column(df)
    p_idx = ask_option("日期格式", ["ISO 8601 (YYYY-MM-DD)", "自定义格式"])
    if p_idx == 0:
        pattern = "ISO"
    else:
        pattern = ask_text("请输入 strftime 格式（如 %Y/%m/%d）")
    _preview_and_apply(state, dp.standardize_dates(df, column, pattern), "日期标准化")


def string_process_action(state):
    if not _require(state):
        return
    df = state.df
    column = _ask_column(df)
    s_idx = ask_option("字符串处理模式", ["转大写", "转小写", "首字母大写", "去除首尾空格",
                                         "去除所有空格", "过滤特殊字符"])
    mode = ["upper", "lower", "title", "strip", "remove_spaces", "filter_special"][s_idx]
    _preview_and_apply(state, dp.process_strings(df, column, mode), "字符串处理")


# ---------------------------------------------------------------- cleaning

def missing_stats_action(state):
    if not _require(state):
        return
    stats = dp.missing_statistics(state.df)
    print(stats["field_stats"].to_string(index=False))
    print(f"记录总数：{stats['total_records']}，含缺失值记录数：{stats['record_missing_count']}，"
          f"记录缺失率：{stats['record_missing_rate']:.2%}")
    state.history.add("缺失值统计", stats["field_stats"])


def missing_fill_action(state):
    if not _require(state):
        return
    df = state.df
    column = _ask_column(df)
    idx = ask_option("缺失值处理方式", ["删除缺失记录", "均值填充", "中位数填充", "众数填充",
                                       "前向填充", "后向填充", "常量填充"])
    method = ["drop", "mean", "median", "mode", "ffill", "bfill", "constant"][idx]
    if method == "constant":
        method = "constant:" + ask_text("请输入填充常量：")
    new_df = dp.handle_missing_values_fill(df, column, method)
    print(f"处理前缺失 {int(df[column].isna().sum())} 个，处理后缺失 {int(new_df[column].isna().sum())} 个。")
    _preview_and_apply(state, new_df, "缺失值处理")


def iqr_outlier_action(state):
    if not _require(state):
        return
    df = state.df
    column = _ask_column(df, "请选择数值型字段")
    low, high = analysis.iqr_bounds(df, column)
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"IQR 边界：[{low:.4f}, {high:.4f}]，异常值数量：{len(outliers)}")
    if len(outliers):
        print(outliers.head(20).to_string())
    state.history.add("IQR异常值检测", outliers)


def zscore_action(state):
    if not _require(state):
        return
    df = state.df
    column = _ask_column(df, "请选择数值型字段")
    threshold = ask_float("请输入 Z-score 阈值（默认3.0）", default=3.0, min_value=0.0)
    new_df, mask = analysis.zscore_normalize(df, column, threshold)
    print(f"Z-score 异常值数量：{int(mask.sum())}")
    _preview_and_apply(state, new_df, "Z-score标准化")


def outlier_handle_action(state):
    if not _require(state):
        return
    df = state.df
    column = _ask_column(df, "请选择数值型字段")
    m_idx = ask_option("异常值检测方法", ["IQR", "Z-score"])
    method = ["iqr", "zscore"][m_idx]
    z_threshold = 3.0
    if method == "zscore":
        z_threshold = ask_float("请输入 Z-score 阈值（默认3.0）", default=3.0, min_value=0.0)
    h_idx = ask_option("异常值处理方式", ["标记异常值（新增 *_is_outlier 列）", "删除异常记录",
                                         "中位数替换", "边界截断"])
    handling = ["mark", "remove", "replace_median", "clip"][h_idx]
    new_df = analysis.handle_outliers(df, column, handling, method, z_threshold)
    _preview_and_apply(state, new_df, "异常值处理")


# ---------------------------------------------------------------- statistics

def descriptive_stats_action(state):
    if not _require(state):
        return
    column = _ask_column(state.df)
    stats = analysis.get_descriptive_stats(state.df, column)
    print(f"字段：{column}")
    _print_dict(stats)
    state.history.add(f"描述统计[{column}]", str(stats))


def frequency_distribution_action(state):
    if not _require(state):
        return
    df = state.df
    column = _ask_column(df, "请选择数值型字段")
    bins = ask_int("请输入分箱数量（默认10）", default=10, min_value=1, max_value=1000)
    m_idx = ask_option("分箱方式", ["等宽分箱", "等频分箱"])
    method = ["width", "frequency"][m_idx]
    table = analysis.frequency_distribution(df, column, bins, method)
    print(table.to_string(index=False))
    state.history.add(f"频数分布[{column}]", table)


def correlation_action(state):
    if not _require(state):
        return
    df = state.df
    numeric_cols = [c for c in df.columns if metadata.is_numeric_column(df[c])]
    if len(numeric_cols) < 2:
        print("数值型字段不足两个，无法计算相关系数。")
        return
    print("可用数值型字段：" + ", ".join(numeric_cols))
    while True:
        raw = ask_text("请输入要分析的字段名（逗号分隔，至少两个）")
        cols = [c.strip() for c in raw.split(",") if c.strip()]
        invalid = [c for c in cols if c not in numeric_cols]
        if invalid:
            print(f"输入无效：以下字段不是数值型或不存在：{', '.join(invalid)}")
            continue
        if len(set(cols)) < 2:
            print("输入无效：请至少输入两个不同的字段。")
            continue
        break
    m_idx = ask_option("相关系数方法", ["Pearson", "Spearman"])
    method = ["pearson", "spearman"][m_idx]
    corr = analysis.correlation_matrix(df, cols, method)
    print(corr.round(4).to_string())
    state.history.add(f"相关系数[{method}]", corr)


# ---------------------------------------------------------------- splitting & export

def _ask_export_options(state):
    field = _ask_column(state.df, "请选择拆分字段（分类字段）")
    groups = exporter.split_by_field(state.df, field)
    names = list(groups)
    print(f"按字段 '{field}' 共拆分为 {len(groups)} 组：{', '.join(names[:30])}"
          + (" ..." if len(names) > 30 else ""))
    out_dir = ask_text("请输入输出目录（默认 output）", default="output")
    base = ask_text(f"请输入文件名前缀（默认 {state.current}）", default=str(state.current))
    rule = _ask_format_rule() if ask_yes_no("导出时是否应用格式化规则？", default=False) else None
    formatter = None if rule is None else (lambda d, r=rule: dp.apply_formatting_rule(d, r))
    return groups, out_dir, base, formatter


def export_excel_action(state):
    if not _require(state):
        return
    groups, out_dir, base, formatter = _ask_export_options(state)
    paths = exporter.export_split_excel(groups, out_dir, base, formatter)
    print("已导出以下 Excel 文件：")
    for p in paths:
        print(f"  {p}")
    state.history.add("拆分导出Excel", "\n".join(paths))


def export_csv_action(state):
    if not _require(state):
        return
    groups, out_dir, base, formatter = _ask_export_options(state)
    e_idx = ask_option("CSV 编码", ["utf-8-sig（推荐，Excel 可直接打开）", "utf-8", "gbk"])
    encoding = ["utf-8-sig", "utf-8", "gbk"][e_idx]
    s_idx = ask_option("CSV 分隔符", ["逗号 ,", "分号 ;", "制表符 Tab"])
    sep = [",", ";", "\t"][s_idx]
    paths = exporter.export_split_csv(groups, out_dir, base, encoding, sep, formatter)
    print("已导出以下 CSV 文件：")
    for p in paths:
        print(f"  {p}")
    state.history.add("拆分导出CSV", "\n".join(paths))


# ---------------------------------------------------------------- history

def history_view(state):
    records = state.history.records
    if not records:
        print("暂无历史记录。")
        return
    for i, rec in enumerate(records, 1):
        print(f"{i}. [{rec.timestamp}] {rec.name}")
    idx = ask_int("请输入编号查看详情（0 返回）", default=0, min_value=0, max_value=len(records))
    if idx:
        print(records[idx - 1].result_payload)


def history_save(state):
    path = ask_text("请输入保存路径（默认 history.json）", default="history.json")
    state.history.save(path)
    print(f"已保存 {len(state.history)} 条历史记录到：{path}")


def history_load(state):
    path = ask_path("请输入历史文件路径：")
    count = state.history.load(path)
    print(f"已加载 {count} 条历史记录。")


# ---------------------------------------------------------------- menus

def menu_import(state):
    run_menu("==== 数据导入 ====", [
        ("导入Excel文件", import_excel),
        ("查看数据元信息", show_metadata),
        ("数据预览", preview_data),
        ("切换当前工作表", switch_sheet),
    ], state)


def menu_format(state):
    run_menu("==== 数据格式操作 ====", [
        ("行转列", row_to_column_action),
        ("列转行", column_to_row_action),
        ("枚举值替换", enum_replace_action),
        ("数值格式化", numeric_format_action),
        ("日期标准化", date_standardize_action),
        ("字符串处理", string_process_action),
    ], state)


def menu_clean(state):
    run_menu("==== 数据内容清洗 ====", [
        ("缺失值统计", missing_stats_action),
        ("缺失值处理", missing_fill_action),
        ("IQR 异常值检测", iqr_outlier_action),
        ("Z-score 标准化", zscore_action),
        ("异常值处理（标记/删除/替换/截断）", outlier_handle_action),
    ], state)


def menu_stats(state):
    run_menu("==== 统计分析 ====", [
        ("描述统计", descriptive_stats_action),
        ("频数分布", frequency_distribution_action),
        ("相关系数", correlation_action),
    ], state)


def menu_export(state):
    run_menu("==== 数据拆分与导出 ====", [
        ("按字段拆分并导出 Excel", export_excel_action),
        ("批量导出 CSV", export_csv_action),
    ], state)


def menu_history(state):
    run_menu("==== 操作历史 ====", [
        ("查看历史记录", history_view),
        ("保存历史记录", history_save),
        ("加载历史记录", history_load),
    ], state)


HANDLERS = {
    "import": menu_import,
    "format": menu_format,
    "clean": menu_clean,
    "stats": menu_stats,
    "export": menu_export,
    "history": menu_history,
}


def main_menu_loop(state):
    target = None
    while True:
        if target is None:
            labels = [label for label, _ in MAIN_MENU] + ["退出程序"]
            idx = ask_option("==== 数据预处理与分析工具 · 主菜单 ====", labels, allow_back=False)
            if idx == len(MAIN_MENU):
                print("再见！")
                return
            target = MAIN_MENU[idx][1]
        try:
            HANDLERS[target](state)
            target = None
        except MenuSwitch as switch:
            # 'm' returns to main menu; '@n' jumps directly to another menu
            target = None if switch.target == "main" else switch.target
        except CancelAction:
            target = None


def main():
    print("欢迎使用命令行数据预处理与分析工具。")
    print("提示：任意输入处输入 m 可返回主菜单，输入 @1~@6 可直接切换到对应功能菜单。")
    state = AppState()
    try:
        main_menu_loop(state)
    except (KeyboardInterrupt, EOFError):
        print("\n已退出程序。")
