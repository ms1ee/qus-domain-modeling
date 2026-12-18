"""交互式命令行界面。"""
import codecs
import json
import os

import pandas as pd

import analysis as an
import data_processor as dp
import exporter as ex
import io_utils
from state import AppState

MAIN_MENU = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史"),
]
MENU_NAMES = dict(MAIN_MENU)
DELIMITER_LABELS = {"1": "逗号 ,", "2": "分号 ;", "3": "空格", "4": "竖线 |", "5": "换行符"}
DELIMITER_VALUES = {"1": ",", "2": ";", "3": " ", "4": "|", "5": "\n"}


class NavigateSignal(Exception):
    """用于在任意输入位置直接切换功能模块。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


# ---------------------------------------------------------------------------
# 输入工具
# ---------------------------------------------------------------------------

def ask(prompt):
    """读取输入。以 #0 返回主菜单，以 #1~#6 直接切换功能。"""
    while True:
        raw = input(prompt).strip()
        if not raw.startswith("#"):
            return raw
        code = raw[1:].strip()
        if code == "0" or code in MENU_NAMES:
            raise NavigateSignal(code)
        print("快捷切换指令无效：输入 #0 返回主菜单，#1~#6 切换到对应功能。")


def ask_int(prompt, min_value=None, max_value=None, default=None):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：请输入不小于 {min_value} 的整数。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：请输入不大于 {max_value} 的整数。")
            continue
        return value


def ask_float(prompt, positive=False):
    while True:
        raw = ask(prompt)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数值。")
            continue
        if positive and value <= 0:
            print("输入无效：请输入大于 0 的数值。")
            continue
        return value


def ask_choice(prompt, options):
    """options: {选项编号: 说明}。返回选中的编号。"""
    for key, label in options.items():
        print(f"  {key}. {label}")
    while True:
        raw = ask(prompt)
        if raw in options:
            return raw
        print("输入无效：请从上述选项中选择。")


def ask_yes_no(prompt):
    while True:
        raw = ask(prompt).lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_column(df, prompt, numeric=False):
    cols = list(df.columns)
    mapping = {str(c): c for c in cols}
    print("可选字段：")
    for i, c in enumerate(cols, 1):
        print(f"  {i}. {c}")
    while True:
        raw = ask(prompt)
        if raw.isdigit() and 1 <= int(raw) <= len(cols):
            col = cols[int(raw) - 1]
        elif raw in mapping:
            col = mapping[raw]
        else:
            print("输入无效：字段不存在，请输入字段编号或名称。")
            continue
        if numeric and (not pd.api.types.is_numeric_dtype(df[col])
                        or pd.api.types.is_bool_dtype(df[col])):
            print("该字段不是数值型字段，请重新选择。")
            continue
        return col


def require_data(state):
    if state.current_df is None:
        print("尚未导入数据，请先在“数据导入”中导入 Excel 文件。")
        return False
    return True


def show_df(df, rows=20):
    if df is None or len(df) == 0:
        print("（结果为空）")
        return
    print(df.head(rows).to_string(index=False))
    if len(df) > rows:
        print(f"... 共 {len(df)} 行，仅显示前 {rows} 行")


def finish_operation(state, action, result, summary, rule=None):
    """展示操作结果，并让用户选择后续处理方式。"""
    show_df(result)
    state.log(action, summary, result)
    options = {"1": "设为当前数据集"}
    if rule is not None:
        options["2"] = "加入导出格式规则（不修改当前数据）"
    options["0"] = "不保存"
    choice = ask_choice("请选择后续处理: ", options)
    if choice == "1":
        state.current_df = result
        print("已更新当前数据集。")
    elif choice == "2":
        state.format_rules.append(rule)
        print("已加入导出格式规则，导出时将自动应用。")


def print_stats(column, stats):
    print(f"\n【字段：{column}】")
    if "mean" in stats:
        print(f"  均值: {stats['mean']:.4f}")
        print(f"  中位数: {stats['median']:.4f}")
        print(f"  标准差: {stats['std']:.4f}")
        print(f"  极差: {stats['range']:.4f}")
        print(f"  四分位数: 25% = {stats['quartiles']['25%']:.4f}, 75% = {stats['quartiles']['75%']:.4f}")
    elif "counts" in stats:
        print(f"  唯一值数量: {stats['unique_count']}")
        print(f"  众数: {stats['mode']}")
        rows = [{"取值": k, "频数": stats["counts"][k], "频率": f"{stats['frequencies'][k]:.2%}"}
                for k in stats["counts"]]
        if rows:
            print(pd.DataFrame(rows).to_string(index=False))
    else:
        for k, v in stats.items():
            print(f"  {k}: {v}")


# ---------------------------------------------------------------------------
# 1. 数据导入
# ---------------------------------------------------------------------------

def menu_import(state):
    while True:
        print("\n--- 数据导入 ---")
        print("  1. 导入 Excel 文件")
        print("  2. 切换当前工作表")
        print("  3. 查看数据元数据")
        print("  4. 数据预览")
        print("  0. 返回主菜单")
        c = ask("请选择: ")
        if c == "0":
            return
        if c == "1":
            import_file(state)
        elif c == "2":
            switch_sheet(state)
        elif c == "3":
            show_metadata(state)
        elif c == "4":
            preview_data(state)
        else:
            print("无效选择，请重新输入。")


def import_file(state):
    path = ask("请输入 Excel 文件路径: ")
    try:
        io_utils.validate_file_path(path)
        names = io_utils.list_sheet_names(path)
    except ValueError as e:
        print(f"导入失败: {e}")
        return
    except Exception as e:
        print(f"导入失败: 无法读取该文件（{e}）。")
        return
    print(f"该文件共包含 {len(names)} 个工作表:")
    for i, n in enumerate(names, 1):
        print(f"  {i}. {n}")
    mode = ask_choice("请选择导入方式: ", {"1": "选择单个工作表", "2": "批量导入全部工作表"})
    try:
        if mode == "1":
            idx = ask_int("请输入工作表编号: ", 1, len(names))
            selected = [names[idx - 1]]
        else:
            selected = names
        sheets = io_utils.read_sheets(path, selected)
    except Exception as e:
        print(f"导入失败: 读取工作表出错（{e}）。")
        return
    state.load_sheets(path, sheets)
    state.log("数据导入", f"导入 {os.path.basename(path)}，工作表: {', '.join(selected)}")
    print(f"导入成功，当前工作表: {state.current_sheet}，共 {len(state.current_df)} 行。")


def switch_sheet(state):
    if not state.sheets:
        print("尚未导入数据。")
        return
    names = list(state.sheets.keys())
    for i, n in enumerate(names, 1):
        print(f"  {i}. {n}")
    idx = ask_int("请输入要切换的工作表编号: ", 1, len(names))
    state.select_sheet(names[idx - 1])
    print(f"已切换到工作表: {state.current_sheet}")


def show_metadata(state):
    if not require_data(state):
        return
    meta = io_utils.build_metadata(state.current_df)
    print(f"\n数据行数: {len(state.current_df)}，字段数: {len(state.current_df.columns)}")
    print(meta.to_string(index=False))
    state.log("查看元数据", f"工作表 {state.current_sheet}")


def preview_data(state):
    if not require_data(state):
        return
    n = ask_int("请输入预览行数(默认 10): ", 1, default=10)
    print(io_utils.preview(state.current_df, n).to_string(index=False))


# ---------------------------------------------------------------------------
# 2. 数据格式操作
# ---------------------------------------------------------------------------

def menu_format(state):
    while True:
        print("\n--- 数据格式操作 ---")
        print("  1. 行转列（聚合）")
        print("  2. 列转行（逗号拆分）")
        print("  3. 枚举值替换")
        print("  4. 数值格式化")
        print("  5. 日期标准化（ISO 8601）")
        print("  6. 字符串处理")
        print("  7. 查看/清空导出格式规则")
        print("  0. 返回主菜单")
        c = ask("请选择: ")
        if c == "0":
            return
        handlers = {
            "1": op_row_to_column, "2": op_column_to_row, "3": op_enum,
            "4": op_numeric, "5": op_date, "6": op_string, "7": show_rules,
        }
        if c in handlers:
            handlers[c](state)
        else:
            print("无效选择，请重新输入。")


def op_row_to_column(state):
    if not require_data(state):
        return
    df = state.current_df
    key = ask_column(df, "请选择聚合键字段: ")
    value = ask_column(df, "请选择值字段: ")
    print("请选择分隔符:")
    d = ask_choice("请选择: ", DELIMITER_LABELS)
    connector = ask("请输入中间连接符(可留空): ")
    prefix = ask("请输入前缀文本(可留空): ")
    suffix = ask("请输入后缀文本(可留空): ")
    try:
        result = dp.row_to_column(df, key, value, DELIMITER_VALUES[d], connector, prefix, suffix)
    except ValueError as e:
        print(f"操作失败: {e}")
        return
    finish_operation(state, "行转列", result,
                     f"键={key}, 值={value}, 分隔符={DELIMITER_LABELS[d]}")


def op_column_to_row(state):
    if not require_data(state):
        return
    df = state.current_df
    col = ask_column(df, "请选择需要拆分的字段: ")
    quote = ask_choice("请选择文本标记方式: ", {"1": "不标记", "2": "单引号 '", "3": "双引号 \""})
    quote_key = {"1": "none", "2": "single", "3": "double"}[quote]
    prefix = ask("请输入前缀文本(可留空): ")
    suffix = ask("请输入后缀文本(可留空): ")
    try:
        result = dp.column_to_row(df, col, quote_key, prefix, suffix)
    except ValueError as e:
        print(f"操作失败: {e}")
        return
    finish_operation(state, "列转行", result, f"字段={col}, 标记={quote_key}")


def op_enum(state):
    if not require_data(state):
        return
    df = state.current_df
    col = ask_column(df, "请选择需要替换的字段: ")
    text = ask("请输入映射规则(格式: 原值=新值,原值=新值): ")
    try:
        mapping = dp.parse_mapping_text(text)
        result = dp.replace_enum_values(df, col, mapping)
    except ValueError as e:
        print(f"操作失败: {e}")
        return
    rule = {"op": "enum", "column": col, "mapping": mapping}
    finish_operation(state, "枚举值替换", result, f"字段={col}, 映射={mapping}", rule)


def op_numeric(state):
    if not require_data(state):
        return
    df = state.current_df
    col = ask_column(df, "请选择数值字段: ", numeric=True)
    decimals = ask_int("请输入小数位数(默认 2): ", 0, default=2)
    style = ask_choice("请选择格式: ", {"1": "固定小数", "2": "百分比", "3": "科学计数法"})
    style_key = {"1": "fixed", "2": "percent", "3": "scientific"}[style]
    try:
        result = dp.format_numeric(df, col, decimals, style_key)
    except ValueError as e:
        print(f"操作失败: {e}")
        return
    rule = {"op": "numeric", "column": col, "decimals": decimals, "style": style_key}
    finish_operation(state, "数值格式化", result, f"字段={col}, 小数位={decimals}, 格式={style_key}", rule)


def op_date(state):
    if not require_data(state):
        return
    df = state.current_df
    col = ask_column(df, "请选择日期字段: ")
    fmt = ask("请输入原始日期格式(如 %d/%m/%Y，可留空自动识别): ") or None
    try:
        result = dp.standardize_dates(df, col, fmt)
    except ValueError as e:
        print(f"操作失败: {e}")
        return
    rule = {"op": "date", "column": col, "input_format": fmt}
    finish_operation(state, "日期标准化", result, f"字段={col}", rule)


def op_string(state):
    if not require_data(state):
        return
    df = state.current_df
    col = ask_column(df, "请选择文本字段: ")
    mode = ask_choice("请选择处理模式: ", {
        "1": "转大写", "2": "转小写", "3": "首字母大写",
        "4": "去除首尾空格", "5": "去除所有空格", "6": "过滤特殊字符",
    })
    mode_key = {"1": "upper", "2": "lower", "3": "title", "4": "strip",
                "5": "remove_spaces", "6": "filter_special"}[mode]
    try:
        result = dp.process_strings(df, col, mode_key)
    except ValueError as e:
        print(f"操作失败: {e}")
        return
    rule = {"op": "string", "column": col, "mode": mode_key}
    finish_operation(state, "字符串处理", result, f"字段={col}, 模式={mode_key}", rule)


def show_rules(state):
    if not state.format_rules:
        print("当前没有导出格式规则。")
    else:
        for i, r in enumerate(state.format_rules, 1):
            print(f"  {i}. {r}")
    if state.format_rules and ask_yes_no("是否清空所有导出格式规则? (y/n): "):
        state.format_rules = []
        print("已清空。")


# ---------------------------------------------------------------------------
# 3. 数据内容清洗
# ---------------------------------------------------------------------------

def menu_cleaning(state):
    while True:
        print("\n--- 数据内容清洗 ---")
        print("  1. 缺失值统计（按记录）")
        print("  2. 删除缺失记录")
        print("  3. 缺失值填充（数值字段）")
        print("  4. IQR 异常值检测")
        print("  5. IQR 异常值标记")
        print("  6. IQR 异常值替换")
        print("  7. Z-score 标准化与阈值标记")
        print("  0. 返回主菜单")
        c = ask("请选择: ")
        if c == "0":
            return
        handlers = {
            "1": op_missing_stats, "2": op_delete_missing, "3": op_fill_missing,
            "4": op_iqr_detect, "5": op_iqr_mark, "6": op_iqr_replace, "7": op_zscore,
        }
        if c in handlers:
            handlers[c](state)
        else:
            print("无效选择，请重新输入。")


def op_missing_stats(state):
    if not require_data(state):
        return
    result = an.missing_record_stats(state.current_df)
    total_missing = int((state.current_df.isna().any(axis=1)).sum())
    print(f"含缺失值的记录数: {total_missing} / {len(state.current_df)}")
    show_df(result, rows=100)
    state.log("缺失值统计", f"含缺失记录 {total_missing} 条", result)


def op_delete_missing(state):
    if not require_data(state):
        return
    df = state.current_df
    if ask_yes_no("是否仅检查指定字段? (y/n): "):
        cols = []
        while True:
            cols.append(ask_column(df, "请选择字段: "))
            if not ask_yes_no("是否继续添加字段? (y/n): "):
                break
    else:
        cols = None
    try:
        result = dp.delete_missing_records(df, cols)
    except ValueError as e:
        print(f"操作失败: {e}")
        return
    removed = len(df) - len(result)
    finish_operation(state, "删除缺失记录", result, f"删除 {removed} 条记录")


def op_fill_missing(state):
    if not require_data(state):
        return
    df = state.current_df
    col = ask_column(df, "请选择数值字段: ", numeric=True)
    method_choice = ask_choice("请选择填充方式: ", {
        "1": "均值", "2": "中位数", "3": "众数", "4": "自定义值"})
    if method_choice == "4":
        value = ask_float("请输入自定义填充值: ")
        method = f"custom:{value}"
    else:
        method = {"1": "mean", "2": "median", "3": "mode"}[method_choice]
    try:
        result = dp.handle_missing_values_fill(df, col, method)
    except ValueError as e:
        print(f"操作失败: {e}")
        return
    finish_operation(state, "缺失值填充", result, f"字段={col}, 方法={method}")


def op_iqr_detect(state):
    if not require_data(state):
        return
    col = ask_column(state.current_df, "请选择数值字段: ", numeric=True)
    try:
        outliers = an.detect_outliers_iqr(state.current_df, col)
    except ValueError as e:
        print(f"检测失败: {e}")
        return
    print(f"字段 {col} 检测到 {len(outliers)} 个异常值。")
    show_df(outliers)
    state.log("IQR异常值检测", f"字段={col}, 异常数={len(outliers)}", outliers)


def op_iqr_mark(state):
    if not require_data(state):
        return
    col = ask_column(state.current_df, "请选择数值字段: ", numeric=True)
    try:
        result = dp.mark_outliers_iqr(state.current_df, col)
    except ValueError as e:
        print(f"操作失败: {e}")
        return
    finish_operation(state, "IQR异常值标记", result, f"字段={col}")


def op_iqr_replace(state):
    if not require_data(state):
        return
    col = ask_column(state.current_df, "请选择数值字段: ", numeric=True)
    strategy = ask_choice("请选择替换策略: ", {"1": "使用中位数替换", "2": "截断到 IQR 边界"})
    key = "median" if strategy == "1" else "clip"
    try:
        result = dp.replace_outliers_iqr(state.current_df, col, key)
    except ValueError as e:
        print(f"操作失败: {e}")
        return
    finish_operation(state, "IQR异常值替换", result, f"字段={col}, 策略={key}")


def op_zscore(state):
    if not require_data(state):
        return
    df = state.current_df
    col = ask_column(df, "请选择数值字段: ", numeric=True)
    threshold = ask_float("请输入 Z-score 阈值(如 3): ", positive=True)
    try:
        mask = an.zscore_outlier_mask(df, col, threshold)
        result = dp.zscore_transform(df, col, threshold)
    except ValueError as e:
        print(f"操作失败: {e}")
        return
    print(f"按阈值 {threshold} 标记的异常记录数: {int(mask.sum())}")
    finish_operation(state, "Z-score转换", result, f"字段={col}, 阈值={threshold}")


# ---------------------------------------------------------------------------
# 4. 统计分析
# ---------------------------------------------------------------------------

def menu_analysis(state):
    while True:
        print("\n--- 统计分析 ---")
        print("  1. 描述性统计")
        print("  2. 数值字段频数分布")
        print("  3. 字段相关系数")
        print("  0. 返回主菜单")
        c = ask("请选择: ")
        if c == "0":
            return
        if c == "1":
            op_descriptive(state)
        elif c == "2":
            op_frequency(state)
        elif c == "3":
            op_correlation(state)
        else:
            print("无效选择，请重新输入。")


def op_descriptive(state):
    if not require_data(state):
        return
    df = state.current_df
    if ask_yes_no("是否对全部字段进行统计? (y/n): "):
        cols = list(df.columns)
    else:
        cols = [ask_column(df, "请选择字段: ")]
    all_stats = {}
    for col in cols:
        try:
            stats = an.get_descriptive_stats(df, col)
        except ValueError as e:
            print(f"统计失败: {e}")
            continue
        all_stats[str(col)] = stats
        print_stats(col, stats)
    if all_stats:
        state.log("描述性统计", f"字段数={len(all_stats)}", all_stats)


def op_frequency(state):
    if not require_data(state):
        return
    df = state.current_df
    col = ask_column(df, "请选择数值字段: ", numeric=True)
    bins = ask_int("请输入分箱数(默认 10): ", 1, default=10)
    method = ask_choice("请选择分箱方式: ", {"1": "等宽分箱", "2": "等频分箱"})
    key = "width" if method == "1" else "frequency"
    try:
        result = an.frequency_distribution(df, col, bins, key)
    except ValueError as e:
        print(f"分析失败: {e}")
        return
    show_df(result, rows=100)
    state.log("频数分布", f"字段={col}, 分箱={bins}, 方式={key}", result)


def op_correlation(state):
    if not require_data(state):
        return
    df = state.current_df
    method = ask_choice("请选择相关系数方法: ", {"1": "Pearson", "2": "Spearman"})
    key = "pearson" if method == "1" else "spearman"
    cols = None
    if not ask_yes_no("是否使用全部数值字段? (y/n): "):
        cols = []
        while True:
            cols.append(ask_column(df, "请选择数值字段: ", numeric=True))
            if not ask_yes_no("是否继续添加字段? (y/n): "):
                break
    try:
        matrix = an.correlation_matrix(df, cols, key)
    except ValueError as e:
        print(f"分析失败: {e}")
        return
    print(matrix.round(4).to_string())
    state.log("相关系数", f"方法={key}", matrix.round(4).reset_index().rename(columns={"index": "字段"}))


# ---------------------------------------------------------------------------
# 5. 数据拆分与导出
# ---------------------------------------------------------------------------

def menu_export(state):
    while True:
        print("\n--- 数据拆分与导出 ---")
        print("  1. 按分类字段拆分并导出为 Excel 文件")
        print("  2. 按分类字段拆分并批量导出为 CSV 文件")
        print("  0. 返回主菜单")
        c = ask("请选择: ")
        if c == "0":
            return
        if c == "1":
            op_split_excel(state)
        elif c == "2":
            op_split_csv(state)
        else:
            print("无效选择，请重新输入。")


def _prepare_split(state):
    df = state.current_df
    field = ask_column(df, "请选择用于拆分的分类字段: ")
    try:
        groups = ex.split_by_field(df, field)
    except ValueError as e:
        print(f"拆分失败: {e}")
        return None, None
    print(f"共拆分为 {len(groups)} 个分组:")
    for name, sub in groups.items():
        ok, reason = ex.check_sheet_name(name)
        sheet = name if ok else ex.legal_sheet_name(name)
        note = "" if ok else f"（{reason}，工作表名转换为 {sheet}）"
        print(f"  {name}: {len(sub)} 行 {note}")
    return groups, field


def op_split_excel(state):
    if not require_data(state):
        return
    groups, field = _prepare_split(state)
    if groups is None:
        return
    directory = ask("请输入导出目录(默认 output): ") or "output"
    rules = None
    if state.format_rules and ask_yes_no("是否应用已配置的格式规则? (y/n): "):
        rules = state.format_rules
    base = state.current_sheet or "data"
    try:
        paths = ex.export_split_excel(groups, directory, base, rules)
    except Exception as e:
        print(f"导出失败: {e}")
        return
    print("导出完成:")
    for p in paths:
        print(f"  {p}")
    state.log("拆分导出Excel", f"字段={field}, 文件数={len(paths)}", paths)


def op_split_csv(state):
    if not require_data(state):
        return
    groups, field = _prepare_split(state)
    if groups is None:
        return
    delim = ask_choice("请选择分隔符: ", {"1": "逗号 ,", "2": "分号 ;", "3": "制表符 \\t", "4": "竖线 |"})
    delimiter = {"1": ",", "2": ";", "3": "\t", "4": "|"}[delim]
    enc = ask_choice("请选择编码: ", {"1": "utf-8-sig", "2": "utf-8", "3": "gbk"})
    encoding = {"1": "utf-8-sig", "2": "utf-8", "3": "gbk"}[enc]
    directory = ask("请输入导出目录(默认 output): ") or "output"
    rules = None
    if state.format_rules and ask_yes_no("是否应用已配置的格式规则? (y/n): "):
        rules = state.format_rules
    base = state.current_sheet or "data"
    try:
        paths = ex.export_csv_batch(groups, directory, base, delimiter, encoding, rules)
    except Exception as e:
        print(f"导出失败: {e}")
        return
    print("导出完成:")
    for p in paths:
        print(f"  {p}")
    state.log("批量导出CSV", f"字段={field}, 文件数={len(paths)}, 编码={encoding}", paths)


# ---------------------------------------------------------------------------
# 6. 操作历史
# ---------------------------------------------------------------------------

def menu_history(state):
    while True:
        print("\n--- 操作历史 ---")
        print("  1. 查看历史记录列表")
        print("  2. 查看某条记录的结果")
        print("  3. 保存历史记录到文件")
        print("  4. 从文件加载历史记录")
        print("  0. 返回主菜单")
        c = ask("请选择: ")
        if c == "0":
            return
        handlers = {"1": hist_list, "2": hist_view, "3": hist_save, "4": hist_load}
        if c in handlers:
            handlers[c](state)
        else:
            print("无效选择，请重新输入。")


def hist_list(state):
    if not state.history:
        print("暂无历史记录。")
        return
    print(f"{'序号':<6}{'时间':<22}{'操作':<16}摘要")
    for i, e in enumerate(state.history, 1):
        print(f"{i:<6}{e.get('time', ''):<22}{e.get('action', ''):<16}{e.get('summary', '')}")


def hist_view(state):
    if not state.history:
        print("暂无历史记录。")
        return
    idx = ask_int("请输入记录序号: ", 1, len(state.history))
    entry = state.history[idx - 1]
    print(f"时间: {entry.get('time')}\n操作: {entry.get('action')}\n摘要: {entry.get('summary')}")
    result = entry.get("result")
    if result is None:
        print("该记录没有保存结果。")
        return
    if isinstance(result, dict) and result.get("__type__") == "dataframe":
        df = pd.DataFrame(result.get("records", []), columns=result.get("columns", []))
        show_df(df, rows=50)
    else:
        text = json.dumps(result, ensure_ascii=False, indent=2)
        lines = text.splitlines()
        print("\n".join(lines[:200]))
        if len(lines) > 200:
            print(f"... 共 {len(lines)} 行，仅显示前 200 行")


def hist_save(state):
    if not state.history:
        print("暂无历史记录可保存。")
        return
    path = ask("请输入保存路径(默认 history.json): ") or "history.json"
    try:
        state.save_history(path)
    except OSError as e:
        print(f"保存失败: {e}")
        return
    print(f"已保存 {len(state.history)} 条记录到 {path}")


def hist_load(state):
    path = ask("请输入历史文件路径: ")
    if not os.path.isfile(path):
        print("文件不存在，请检查路径。")
        return
    try:
        count = state.load_history(path)
    except (ValueError, OSError) as e:
        print(f"加载失败: {e}")
        return
    print(f"已加载 {count} 条历史记录。")


# ---------------------------------------------------------------------------
# 主循环
# ---------------------------------------------------------------------------

HANDLERS = {
    "1": menu_import,
    "2": menu_format,
    "3": menu_cleaning,
    "4": menu_analysis,
    "5": menu_export,
    "6": menu_history,
}


def print_main_menu():
    print("\n========== 命令行数据预处理与分析工具 ==========")
    for key, name in MAIN_MENU:
        print(f"  {key}. {name}")
    print("  0. 退出")
    print("（在任意输入处输入 #0 返回主菜单，#1~#6 直接切换功能）")


def run():
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具")
    pending = None
    while True:
        try:
            if pending is None:
                print_main_menu()
                choice = ask("请输入功能编号: ")
            else:
                choice = pending
                pending = None
            if choice == "0":
                print("程序已退出。")
                return
            handler = HANDLERS.get(choice)
            if handler is None:
                print("无效的功能编号，请输入 0~6 之间的数字。")
                continue
            handler(state)
        except NavigateSignal as sig:
            pending = None if sig.target == "0" else sig.target
        except (KeyboardInterrupt, EOFError):
            print("\n程序已退出。")
            return
