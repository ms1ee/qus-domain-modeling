"""交互式命令行菜单与各功能流程。"""
import os
import re

from pandas.api import types as ptypes

from src import analysis
from src import data_processor as dp
from src import splitter
from src import transformer
from src.excel_io import (SUPPORTED_EXTENSIONS, DataImportError, detect_field_type,
                          get_metadata, list_sheet_names, preview_data, read_sheets,
                          save_table)
from src.history import OperationHistory, export_record, summarize_dataframe
from src.validators import (NavigateSignal, ask_choice, ask_columns, ask_file_path,
                            ask_float, ask_int, ask_text, ask_yes_no)

MAIN_MENU = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史"),
    ("0", "退出程序"),
]
DATE_CHOICES = [("ISO", "ISO 8601 标准（YYYY-MM-DD）"), ("custom", "自定义格式（如 %d/%m/%Y）")]
NUMBER_FORMAT_CHOICES = [("fixed", "固定小数位"), ("percent", "百分比"), ("scientific", "科学计数法")]
STRING_CHOICES = [("upper", "转大写"), ("lower", "转小写"), ("title", "首字母大写"),
                  ("trim", "合并并去除首尾空格"), ("remove_spaces", "去除全部空格"),
                  ("filter_special", "过滤特殊字符")]
DELIMITER_CHOICES = [("auto", "自动识别"), (",", "逗号"), (";", "分号"),
                     ("space", "空格"), ("tab", "制表符")]
DELIMITER_MAP = {"space": " ", "tab": "\t", ",": ",", ";": ";"}
TEXT_MARK_CHOICES = [("none", "不加文本标记"), ("single", "单引号 'xxx'"),
                     ("double", '双引号 "xxx"'), ("csv", "按CSV规则（仅含分隔符/引号/换行时加双引号）")]
OUTLIER_ACTIONS = [("none", "仅检测，不处理"), ("mark", "标记异常值（新增标记列）"),
                   ("cap", "截断至边界值"), ("median", "替换为中位数"),
                   ("remove", "删除异常记录")]
ENCODING_CHOICES = [("utf-8-sig", "UTF-8（带BOM，Excel兼容）"), ("utf-8", "UTF-8"), ("gbk", "GBK")]
CSV_SEP_CHOICES = [(",", "逗号"), (";", "分号"), ("tab", "制表符")]


class AppState:
    """应用运行状态：导入的数据、当前工作表、格式化规则与操作历史。"""

    def __init__(self):
        self.workbook_path = None
        self.sheet_names = []
        self.datasets = {}
        self.active_sheet = None
        self.history = OperationHistory(max_entries=100)
        self.rule = dp.FormattingRule()
        self.preview_rows = 10

    def current_df(self):
        if self.active_sheet is None:
            return None
        return self.datasets.get(self.active_sheet)

    def set_current(self, df):
        self.datasets[self.active_sheet] = df


def _current_df(state):
    df = state.current_df()
    if df is None:
        raise ValueError("尚未导入数据，请先在【数据导入】中导入Excel文件")
    return df


def _print_df(df, max_rows=20):
    if df.empty:
        print("（结果为空）")
    print(df.head(max_rows).to_string())
    if len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")


def _unique_dataset_name(state, base):
    name = base
    idx = 1
    while name in state.datasets:
        name = f"{base}_{idx}"
        idx += 1
    return name


def _commit(state, new_df, operation):
    """展示处理结果，并选择替换当前工作表或另存为新数据集。"""
    print("处理结果预览：")
    _print_df(new_df, 10)
    if ask_yes_no("是否用处理结果替换当前工作表数据？（否则另存为新数据集）", default=True):
        target = state.active_sheet
        state.set_current(new_df)
    else:
        target = _unique_dataset_name(state, f"{state.active_sheet}_{operation}")
        state.datasets[target] = new_df
    state.history.add(operation, f"工作表：{target}\n" + summarize_dataframe(new_df))
    print(f"操作完成：{operation}，结果保存在工作表【{target}】中。")


def _ask_numeric_column(df):
    return ask_columns(df, "请选择数值型字段（单个）", numeric_only=True)[0]


def _ask_date_format():
    choice = ask_choice(DATE_CHOICES, title="日期格式")
    if choice == "ISO":
        return "ISO"
    return ask_text("请输入自定义日期格式（如 %Y年%m月%d日）")


# ---------------------------------------------------------------- 子菜单框架

def run_submenu(title, items, state):
    """运行子菜单循环。items 为 (键, 标签, 处理函数) 列表。"""
    handlers = {key: func for key, _, func in items}
    options = [(key, label) for key, label, _ in items] + [("0", "返回主菜单")]
    while True:
        key = ask_choice(options, title=title, prompt="请选择功能编号")
        if key == "0":
            return
        try:
            handlers[key](state)
        except NavigateSignal:
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")


# ---------------------------------------------------------------- 1 数据导入

def _action_import(state):
    path = ask_file_path("请输入Excel文件路径（.xlsx/.xls）", exts=SUPPORTED_EXTENSIONS)
    names = list_sheet_names(path)
    print(f"工作簿共包含 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    raw = ask_text("请输入要导入的工作表序号（多个用逗号分隔），输入 all 批量导入全部")
    if raw.lower() == "all":
        selected = list(names)
    else:
        selected = []
        for token in re.split(r"[,，]", raw):
            token = token.strip()
            if not token.isdigit() or not (1 <= int(token) <= len(names)):
                raise ValueError(f"无效的工作表序号：{token}")
            name = names[int(token) - 1]
            if name not in selected:
                selected.append(name)
    datasets = read_sheets(path, selected)
    state.workbook_path = path
    state.sheet_names = names
    state.datasets = datasets
    state.active_sheet = selected[0]
    state.history.add("数据导入", f"文件：{path}\n工作表：{', '.join(selected)}")
    print(f"导入成功，共导入 {len(selected)} 个工作表，当前工作表：{state.active_sheet}")


def _action_switch_sheet(state):
    if not state.datasets:
        raise ValueError("尚未导入数据")
    names = list(state.datasets)
    options = [(str(i), name) for i, name in enumerate(names, 1)]
    key = ask_choice(options, title="选择当前工作表")
    state.active_sheet = names[int(key) - 1]
    print(f"当前工作表已切换为：{state.active_sheet}")


def _action_metadata(state):
    df = _current_df(state)
    print(f"工作表：{state.active_sheet}  行数：{len(df)}  列数：{df.shape[1]}")
    print(get_metadata(df).to_string(index=False))


def _action_preview(state):
    df = _current_df(state)
    n = ask_int("请输入预览行数", default=state.preview_rows, min_value=1, max_value=1000)
    state.preview_rows = n
    print(preview_data(df, n).to_string())


def section_import(state):
    run_submenu("数据导入", [
        ("1", "导入Excel文件（选择工作表或批量导入）", _action_import),
        ("2", "切换当前工作表", _action_switch_sheet),
        ("3", "查看数据元数据（字段名/类型/缺失率）", _action_metadata),
        ("4", "数据预览", _action_preview),
    ], state)


# ---------------------------------------------------------------- 2 数据格式操作

def _action_row_to_column(state):
    df = _current_df(state)
    key = ask_columns(df, "请选择聚合关键字字段（单个）")[0]
    value = ask_columns(df, "请选择值字段（单个）")[0]
    mode = ask_choice([("join", "合并为单元格（用连接符拼接）"),
                       ("spread", "展开为多列（按出现顺序）")], title="行转列模式")
    connector = ask_text("请输入中间连接符（直接回车使用默认值 ', '）", allow_empty=True)
    if connector == "":
        connector = ", "
    prefix = ask_text("请输入前缀文本（无则直接回车）", allow_empty=True)
    suffix = ask_text("请输入后缀文本（无则直接回车）", allow_empty=True)
    new_df = transformer.row_to_column(df, key, value, mode=mode, connector=connector,
                                       prefix=prefix, suffix=suffix)
    _commit(state, new_df, "行转列")


def _action_column_to_row(state):
    df = _current_df(state)
    column = ask_columns(df, "请选择需要拆分的字段（单个）")[0]
    key = ask_choice(DELIMITER_CHOICES, title="选择分隔符")
    delimiter = None if key == "auto" else DELIMITER_MAP[key]
    prefix = ask_text("请输入前缀文本（无则直接回车）", allow_empty=True)
    suffix = ask_text("请输入后缀文本（无则直接回车）", allow_empty=True)
    mark = ask_choice(TEXT_MARK_CHOICES, title="选择文本标记模式")
    new_df, used = transformer.column_to_row(df, column, delimiter, prefix, suffix, mark)
    print(f"使用的分隔符：{transformer.DELIMITER_NAMES[used]}")
    _commit(state, new_df, "列转行")


def _action_mapping(state):
    df = _current_df(state)
    column = ask_columns(df, "请选择需要替换枚举值的字段（单个）")[0]
    path = ask_file_path("请输入映射表路径（首行为表头，第1列原值，第2列新值）",
                         exts=(".xlsx", ".xls", ".csv"))
    mapping = dp.load_mapping_file(path)
    new_df, unmapped = dp.apply_mapping(df, column, mapping)
    print(f"已加载映射 {len(mapping)} 条，未匹配的记录数：{unmapped}")
    _commit(state, new_df, "枚举值替换")


def _action_numeric_format(state):
    df = _current_df(state)
    cols = ask_columns(df, "请选择需要格式化的数值字段（多个用逗号分隔）",
                       numeric_only=True, multiple=True)
    decimals = ask_int("小数位数", default=2, min_value=0, max_value=10)
    number_format = ask_choice(NUMBER_FORMAT_CHOICES, title="数值格式")
    new_df = dp.format_numeric(df, cols, decimals, number_format)
    _commit(state, new_df, "数值格式化")


def _action_date_format(state):
    df = _current_df(state)
    col = ask_columns(df, "请选择日期字段（单个）")[0]
    fmt = _ask_date_format()
    new_df = dp.standardize_dates(df, col, fmt)
    _commit(state, new_df, "日期标准化")


def _action_string_process(state):
    df = _current_df(state)
    col = ask_columns(df, "请选择需要处理的字符串字段（单个）")[0]
    mode = ask_choice(STRING_CHOICES, title="字符串处理模式")
    new_df = dp.process_strings(df, col, mode)
    _commit(state, new_df, "字符串处理")


def _action_set_rule(state):
    rule = state.rule
    decimals = ask_int("默认小数位数", default=rule.decimal_places, min_value=0, max_value=10)
    number_format = ask_choice(NUMBER_FORMAT_CHOICES, title="数值格式")
    date_format = _ask_date_format()
    string_mode = ask_choice([("none", "不处理")] + STRING_CHOICES, title="字符串处理模式")
    mapping_path = None
    mapping = None
    mapping_columns = []
    if ask_yes_no("是否配置枚举值映射表？", default=False):
        mapping_path = ask_file_path("请输入映射表路径（xlsx/xls/csv）",
                                     exts=(".xlsx", ".xls", ".csv"))
        mapping = dp.load_mapping_file(mapping_path)
        df = state.current_df()
        if df is not None:
            text_cols = [c for c in df.columns if detect_field_type(df[c]) == "分类型"]
            if text_cols:
                mapping_columns = ask_columns(df, "请选择应用映射的字段（多个用逗号分隔）",
                                              multiple=True, candidates=text_cols)
    state.rule = dp.FormattingRule(
        decimal_places=decimals,
        number_format=number_format,
        date_format=date_format,
        string_processing_mode=string_mode,
        mapping_path=mapping_path,
        mapping=mapping,
        mapping_columns=mapping_columns,
    )
    summary = (f"小数位={decimals}; 数值格式={number_format}; 日期格式={date_format}; "
               f"字符串处理={string_mode}; 映射表={mapping_path}")
    state.history.add("设置格式化规则", summary)
    print("格式化规则已更新，导出时可选择应用。")


def section_format(state):
    run_submenu("数据格式操作", [
        ("1", "行转列（聚合关键字 + 值字段）", _action_row_to_column),
        ("2", "列转行（逐行拆分，自动识别分隔符）", _action_column_to_row),
        ("3", "枚举值替换（映射表）", _action_mapping),
        ("4", "数值格式化（小数位/百分比/科学计数法）", _action_numeric_format),
        ("5", "日期标准化（ISO 8601/自定义格式）", _action_date_format),
        ("6", "字符串处理（大小写/空格/特殊字符）", _action_string_process),
        ("7", "设置统一格式化规则（用于导出）", _action_set_rule),
    ], state)


# ---------------------------------------------------------------- 3 数据内容清洗

def _action_missing_stats(state):
    df = _current_df(state)
    field_df, rec = dp.missing_statistics(df)
    print("【按字段统计】")
    print(field_df.to_string(index=False))
    print("【按记录统计】")
    print(f"总记录数：{rec['总记录数']}  含缺失记录数：{rec['含缺失记录数']}  "
          f"完整记录数：{rec['完整记录数']}  含缺失记录比例：{rec['含缺失记录比例']:.2%}")
    state.history.add("缺失值统计", field_df.to_string(index=False) +
                      f"\n含缺失记录比例：{rec['含缺失记录比例']:.2%}")


def _action_delete_missing(state):
    df = _current_df(state)
    cols = None
    if ask_yes_no("是否仅依据部分字段判断缺失？", default=False):
        cols = ask_columns(df, "请选择判断缺失的字段（多个用逗号分隔）", multiple=True)
    new_df = dp.delete_missing_rows(df, cols)
    print(f"删除含缺失值的记录：{len(df) - len(new_df)} 条")
    _commit(state, new_df, "删除缺失记录")


def _action_fill_missing(state):
    df = _current_df(state)
    col = ask_columns(df, "请选择需要填充的字段（单个）")[0]
    print(f"该字段缺失数量：{int(df[col].isna().sum())}")
    key = ask_choice([("mean", "均值（仅数值型）"), ("median", "中位数（仅数值型）"),
                      ("mode", "众数"), ("ffill", "前向填充"), ("bfill", "后向填充"),
                      ("zero", "填充0（仅数值型）"), ("constant", "指定常数")],
                     title="选择填充方法")
    if key == "constant":
        value = ask_text("请输入填充常数")
        method = f"constant:{value}"
    else:
        method = key
    new_df = dp.handle_missing_values_fill(df, col, method)
    _commit(state, new_df, "缺失值填充")


def _action_iqr(state):
    df = _current_df(state)
    col = _ask_numeric_column(df)
    outliers = analysis.detect_outliers_iqr(df, col)
    print(f"IQR（1.5倍）检测到异常记录：{len(outliers)} 条")
    if not outliers.empty:
        _print_df(outliers, 10)
    action = ask_choice(OUTLIER_ACTIONS, title="选择异常值处理方式")
    if action == "none":
        state.history.add("IQR异常检测", f"字段 {col} 异常记录数：{len(outliers)}")
        return
    new_df, count = analysis.handle_outliers(df, col, "iqr", 1.5, action)
    print(f"已处理异常值：{count} 条")
    _commit(state, new_df, "IQR异常值处理")


def _action_zscore_outlier(state):
    df = _current_df(state)
    col = _ask_numeric_column(df)
    threshold = ask_float("请输入Z-score阈值", default=3.0, min_value=0.1)
    mask = analysis.zscore_outlier_mask(df, col, threshold)
    print(f"|Z| > {threshold} 的异常记录：{int(mask.sum())} 条")
    action = ask_choice(OUTLIER_ACTIONS, title="选择异常值处理方式")
    if action == "none":
        state.history.add("Z-score异常检测", f"字段 {col} 阈值 {threshold} 异常数：{int(mask.sum())}")
        return
    new_df, count = analysis.handle_outliers(df, col, "zscore", threshold, action)
    print(f"已处理异常值：{count} 条")
    _commit(state, new_df, "Z-score异常值处理")


def _action_zscore_normalize(state):
    df = _current_df(state)
    col = _ask_numeric_column(df)
    new_df = analysis.zscore_normalize(df, col)
    print(f"已生成标准化列：{col}_zscore")
    _commit(state, new_df, "Z-score标准化")


def section_clean(state):
    run_submenu("数据内容清洗", [
        ("1", "缺失值统计（按字段与记录）", _action_missing_stats),
        ("2", "删除缺失记录", _action_delete_missing),
        ("3", "填充缺失值", _action_fill_missing),
        ("4", "IQR异常值检测与处理", _action_iqr),
        ("5", "Z-score异常值检测与处理", _action_zscore_outlier),
        ("6", "Z-score标准化转换", _action_zscore_normalize),
    ], state)


# ---------------------------------------------------------------- 4 统计分析

def _action_descriptive(state):
    df = _current_df(state)
    col = ask_columns(df, "请选择字段（单个）")[0]
    stats = analysis.get_descriptive_stats(df, col)
    if "mean" in stats:
        q = stats["quartiles"]
        text = (f"字段 {col} 描述性统计（数值型）\n"
                f"均值: {stats['mean']:.4f}\n"
                f"中位数: {stats['median']:.4f}\n"
                f"标准差（样本）: {stats['std']:.4f}\n"
                f"极差: {stats['range']:.4f}\n"
                f"25%分位数: {q['25%']:.4f}\n"
                f"75%分位数: {q['75%']:.4f}")
    else:
        rows = [{"取值": k, "频数": v, "频率": f"{stats['frequencies'][k]:.2%}"}
                for k, v in stats["counts"].items()]
        import pandas as pd
        table = pd.DataFrame(rows, columns=["取值", "频数", "频率"])
        text = (f"字段 {col} 描述性统计（分类型）\n{table.to_string(index=False)}\n"
                f"众数: {', '.join(stats['mode'])}\n"
                f"唯一值数量: {stats['unique_count']}")
    print(text)
    state.history.add("描述性统计", text)


def _action_frequency(state):
    df = _current_df(state)
    col = _ask_numeric_column(df)
    method = ask_choice([("width", "等宽分箱"), ("frequency", "等频分箱")], title="分箱方法")
    bins = ask_int("分箱数量", default=10, min_value=1, max_value=100)
    table = analysis.frequency_distribution(df, col, method, bins)
    print(table.to_string(index=False))
    state.history.add("频数分布", f"字段 {col} 方法 {method} 分箱 {bins}\n" +
                      table.to_string(index=False))


def _action_correlation(state):
    df = _current_df(state)
    cols = ask_columns(df, "请选择两个及以上数值字段（逗号分隔）",
                       numeric_only=True, multiple=True)
    if len(cols) < 2:
        raise ValueError("至少选择两个数值字段")
    method = ask_choice([("pearson", "Pearson 相关系数"), ("spearman", "Spearman 秩相关系数")],
                        title="相关系数方法")
    if len(cols) == 2:
        result = analysis.correlation_between(df, cols[0], cols[1], method)
        text = f"{cols[0]} 与 {cols[1]} 的 {result.method} 相关系数：{result.coefficient:.4f}"
    else:
        matrix = analysis.correlation_matrix(df, cols, method).round(4)
        text = matrix.to_string()
    print(text)
    state.history.add("相关系数分析", text)


def section_stats(state):
    run_submenu("统计分析", [
        ("1", "描述性统计（数值型/分类型）", _action_descriptive),
        ("2", "数值字段频数分布（等宽/等频分箱）", _action_frequency),
        ("3", "字段相关系数（Pearson/Spearman）", _action_correlation),
    ], state)


# ---------------------------------------------------------------- 5 数据拆分与导出

def _choose_split_field(df):
    candidates = [c for c in df.columns if detect_field_type(df[c]) == "分类型"]
    if not candidates:
        raise ValueError("没有适合作为拆分依据的分类型字段")
    field = ask_columns(df, "请选择拆分字段（单个，分类型）", candidates=candidates)[0]
    splitter.check_split_field(df, field)
    return field


def _build_groups(state):
    df = _current_df(state)
    field = _choose_split_field(df)
    groups = splitter.split_by_field(df, field)
    print(f"按字段【{field}】拆分为 {len(groups)} 组：")
    for label, sub in groups.items():
        print(f"  {label}: {len(sub)} 行")
    return groups


def _ask_formatter(state):
    if ask_yes_no("导出前是否应用已设置的格式化规则？", default=False):
        return lambda d: dp.apply_formatting_rule(d, state.rule)
    return None


def _default_output_dir(name):
    return os.path.join(os.getcwd(), name)


def _action_export_excel(state):
    groups = _build_groups(state)
    formatter = _ask_formatter(state)
    out_dir = ask_text("请输入输出目录", default=_default_output_dir("output_excel"))
    results = splitter.export_split_excel(groups, out_dir, formatter)
    lines = [f"{r['filePath']}（工作表：{r['worksheet']}，{r['rows']} 行）" for r in results]
    print("已导出文件：")
    for line in lines:
        print("  " + line)
    state.history.add("拆分导出Excel", "\n".join(lines))


def _action_export_csv(state):
    groups = _build_groups(state)
    encoding = ask_choice(ENCODING_CHOICES, title="选择编码")
    key = ask_choice(CSV_SEP_CHOICES, title="选择CSV分隔符")
    sep = "\t" if key == "tab" else key
    formatter = _ask_formatter(state)
    out_dir = ask_text("请输入输出目录", default=_default_output_dir("output_csv"))
    results = splitter.export_split_csv(groups, out_dir, encoding, sep, formatter)
    lines = [f"{r['filePath']}（{r['rows']} 行）" for r in results]
    print("已导出文件：")
    for line in lines:
        print("  " + line)
    state.history.add("批量导出CSV", "\n".join(lines))


def _action_save_current(state):
    df = _current_df(state)
    path = ask_text("请输入保存路径（.csv 或 .xlsx）",
                    default=_default_output_dir("current_data.xlsx"))
    save_table(df, path)
    print(f"当前工作表已保存到：{path}")
    state.history.add("保存当前数据", f"路径：{path}")


def section_export(state):
    run_submenu("数据拆分与导出", [
        ("1", "按字段拆分并导出为多个Excel文件", _action_export_excel),
        ("2", "按字段拆分并批量导出CSV", _action_export_csv),
        ("3", "保存当前工作表数据（CSV/XLSX）", _action_save_current),
    ], state)


# ---------------------------------------------------------------- 6 操作历史

def _action_view_history(state):
    lines = state.history.format_lines()
    if not lines:
        print("暂无历史记录。")
        return
    print("操作历史记录：")
    for line in lines:
        print("  " + line)


def _action_save_history(state):
    path = ask_text("请输入历史记录保存路径（JSON）",
                    default=_default_output_dir("history.json"))
    state.history.save(path)
    print(f"历史记录已保存到：{path}")


def _action_load_history(state):
    path = ask_file_path("请输入历史记录文件路径（JSON）", exts=(".json",))
    count = state.history.load(path)
    print(f"已加载历史记录 {count} 条。")


def _action_export_history_record(state):
    if len(state.history) == 0:
        raise ValueError("暂无历史记录可导出")
    idx = ask_int("请输入要导出的记录编号", min_value=1, max_value=len(state.history))
    record = state.history.get(idx)
    path = ask_text("请输入导出文件路径（.txt）",
                    default=_default_output_dir(f"history_record_{idx}.txt"))
    export_record(record, path)
    print(f"历史结果已导出到：{path}")


def section_history(state):
    run_submenu("操作历史", [
        ("1", "查看历史记录", _action_view_history),
        ("2", "保存历史记录到JSON文件", _action_save_history),
        ("3", "从JSON文件加载历史记录", _action_load_history),
        ("4", "导出某条历史结果到文本文件", _action_export_history_record),
    ], state)


# ---------------------------------------------------------------- 主循环

SECTION_MAP = {
    "1": section_import,
    "2": section_format,
    "3": section_clean,
    "4": section_stats,
    "5": section_export,
    "6": section_history,
}


def run_app():
    """启动交互式命令行程序主循环。"""
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具")
    target = None
    while True:
        try:
            if target is None:
                choice = ask_choice(MAIN_MENU, title="主菜单", prompt="请选择功能编号")
                if choice == "0":
                    break
                target = choice
            SECTION_MAP[target](state)
            target = None
        except NavigateSignal as signal:
            if signal.kind == "quit":
                break
            if signal.kind == "section":
                target = signal.target
            elif signal.kind == "history":
                target = "6"
            else:
                target = None
        except KeyboardInterrupt:
            print("\n程序已中断。")
            break
    print("感谢使用，再见！")
