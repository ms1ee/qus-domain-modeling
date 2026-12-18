"""命令行交互界面：菜单导航、输入校验与功能调度。"""
import codecs
import json
import os
from functools import partial

import pandas as pd
from pandas.api.types import is_numeric_dtype

import data_io
import exporter
from analysis import (
    correlation_matrix,
    detect_outliers_iqr,
    detect_outliers_zscore,
    frequency_distribution,
    get_descriptive_stats,
    handle_outliers,
    zscore_normalize,
)
from data_processor import (
    DATE_FORMATS,
    DELIMITER_NAMES,
    NUMERIC_MODES,
    STRING_MODES,
    column_to_row,
    detect_delimiter,
    format_numeric,
    handle_missing_values_fill,
    load_mapping_file,
    missing_statistics,
    process_strings,
    replace_enum_values,
    row_to_column,
    standardize_dates,
)
from history import HistoryManager, to_jsonable

MOD_IMPORT = "数据导入"
MOD_FORMAT = "数据格式操作"
MOD_CLEAN = "数据内容清洗"
MOD_ANALYSIS = "统计分析"
MOD_EXPORT = "数据拆分与导出"


class NavigateTo(Exception):
    """用于在菜单之间直接跳转的控制信号。"""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


class AppState:
    """应用运行状态。"""

    def __init__(self):
        self.file_path = None
        self.workbook = {}
        self.active_sheet = None
        self.df = None
        self.preview_rows = 10
        self.history = HistoryManager()
        self.export_rules = []
        self.apply_rules_on_export = False

    def require_data(self) -> pd.DataFrame:
        if self.df is None:
            raise ValueError("请先在【数据导入】中导入数据")
        return self.df


# ---------------------------------------------------------------- 输入工具

def menu_input(prompt: str = "请选择功能编号: ") -> str:
    """菜单输入：支持 q(退出)、m(主菜单)、h(历史)、@编号(直接跳转)。"""
    raw = input(prompt).strip()
    low = raw.lower()
    if low == "q":
        raise NavigateTo("quit")
    if low == "m":
        raise NavigateTo("main")
    if low == "h":
        raise NavigateTo("history")
    if raw.startswith("@") and raw[1:].isdigit():
        raise NavigateTo(f"module:{raw[1:]}")
    return raw


def ask_text(prompt: str, allow_empty: bool = False, default=None) -> str:
    while True:
        raw = input(prompt).strip()
        if not raw and default is not None:
            return default
        if raw or allow_empty:
            return raw
        print("输入不能为空，请重新输入。")


def ask_int(prompt: str, default=None, min_value=None, max_value=None) -> int:
    while True:
        raw = input(prompt).strip()
        if not raw and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt: str, default=None) -> float:
    while True:
        raw = input(prompt).strip()
        if not raw and default is not None:
            return default
        try:
            return float(raw)
        except ValueError:
            print("请输入有效的数字。")


def ask_yes_no(prompt: str, default: bool = True) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = input(f"{prompt} {hint}: ").strip().lower()
        if not raw:
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_option(prompt: str, options: list):
    """options: [(值, 说明)]。返回选中的值，可输入编号或值本身。"""
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}. {label}")
    while True:
        raw = input(prompt).strip()
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        for value, _ in options:
            if raw == str(value):
                return value
        print("选项无效，请重新选择。")


def ask_column(df: pd.DataFrame, prompt: str, numeric: bool = False):
    candidates = [c for c in df.columns
                  if not numeric or data_io.classify_column(df[c]) == "数值型"]
    if not candidates:
        raise ValueError("没有符合条件的字段")
    for i, c in enumerate(candidates, 1):
        print(f"  {i}. {c}  [{data_io.classify_column(df[c])}]")
    while True:
        raw = input(prompt).strip()
        if raw.isdigit() and 1 <= int(raw) <= len(candidates):
            return candidates[int(raw) - 1]
        for c in candidates:
            if str(c) == raw:
                return c
        print("字段选择无效，请重新输入。")


def parse_index_list(raw: str, total: int) -> list:
    indices = []
    for part in raw.replace("，", ",").split(","):
        part = part.strip()
        if not part.isdigit():
            raise ValueError(f"无效的编号：{part or '空'}")
        idx = int(part)
        if not 1 <= idx <= total:
            raise ValueError(f"工作表编号超出范围（1-{total}）")
        if idx - 1 not in indices:
            indices.append(idx - 1)
    if not indices:
        raise ValueError("未选择任何工作表")
    return indices


def show_df(df: pd.DataFrame, n: int = 50) -> None:
    print(df.head(n).to_string(index=False))
    if len(df) > n:
        print(f"（仅显示前 {n} 行，共 {len(df)} 行）")


def run_action(state: AppState, func) -> None:
    try:
        func(state)
    except NavigateTo:
        raise
    except (KeyboardInterrupt, EOFError):
        raise
    except (ValueError, KeyError, FileNotFoundError, RuntimeError, TypeError, OSError) as exc:
        print(f"\n操作失败：{exc}")
    except Exception as exc:  # noqa: BLE001
        print(f"\n操作失败（未知错误）：{exc}")


def run_menu(state: AppState, title: str, items: list) -> None:
    while True:
        print(f"\n===== {title} =====")
        for i, (label, _) in enumerate(items, 1):
            print(f"  {i}. {label}")
        print("  0. 返回主菜单")
        choice = menu_input("请选择功能编号: ")
        if choice == "0":
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(items):
            print("输入无效，请输入菜单中的功能编号。")
            continue
        run_action(state, items[int(choice) - 1][1])


def finish_operation(state: AppState, module: str, op_name: str, new_df: pd.DataFrame,
                     rule=None, rule_desc: str = "") -> None:
    """统一的结果处理：预览、替换当前数据、保存为导出规则或仅预览。"""
    print(f"\n【{op_name}】结果预览（{len(new_df)} 行 × {len(new_df.columns)} 列）：")
    show_df(new_df, state.preview_rows)
    options = [("replace", "替换当前数据集")]
    if rule is not None:
        options.append(("rule", "保存为导出规则（导出时应用）"))
    options.append(("preview", "仅预览，不保存"))
    choice = ask_option("请选择结果处理方式（输入编号）: ", options)
    if choice == "replace":
        state.df = new_df.reset_index(drop=True)
        msg = "已替换当前数据集"
    elif choice == "rule":
        state.export_rules.append((rule_desc, rule))
        msg = "已加入导出规则"
    else:
        msg = "仅预览，未保存"
    print(msg)
    state.history.add(module, op_name,
                      f"{msg}；结果 {len(new_df)} 行 × {len(new_df.columns)} 列", new_df)


def build_export_formatter(state: AppState):
    if not state.apply_rules_on_export or not state.export_rules:
        return None
    rules = [func for _, func in state.export_rules]

    def apply(df):
        out = df
        for rule in rules:
            out = rule(out)
        return out
    return apply


# ---------------------------------------------------------------- 数据导入

def action_import(state: AppState) -> None:
    raw = ask_text("请输入 Excel 文件路径（.xlsx/.xls）: ")
    path = raw.strip('"').strip("'")
    sheets = data_io.list_sheet_names(path)
    print(f"共发现 {len(sheets)} 个工作表：")
    for i, name in enumerate(sheets, 1):
        print(f"  {i}. {name}")
    mode = ask_option("请选择导入方式（输入编号）: ",
                      [("single", "导入单个工作表"), ("batch", "批量导入多个工作表")])
    if mode == "single":
        selected = [ask_option("请选择工作表（输入编号或名称）: ", [(n, n) for n in sheets])]
    else:
        raw_idx = ask_text("请输入要导入的工作表编号（逗号分隔，如 1,3；输入 all 表示全部）: ")
        if raw_idx.lower() == "all":
            selected = list(sheets)
        else:
            selected = [sheets[i] for i in parse_index_list(raw_idx, len(sheets))]
    workbook = data_io.load_sheets(path, selected)
    state.file_path = path
    state.workbook = workbook
    state.active_sheet = selected[0]
    state.df = workbook[selected[0]].copy()
    print(f"导入成功，已加载工作表：{', '.join(map(str, selected))}；当前工作表：{state.active_sheet}")
    print(f"当前数据规模：{len(state.df)} 行 × {len(state.df.columns)} 列")
    state.history.add(MOD_IMPORT, "导入Excel",
                      f"文件 {path}；工作表 {', '.join(map(str, selected))}")


def action_metadata(state: AppState) -> None:
    df = state.require_data()
    print(f"数据规模：{len(df)} 行 × {len(df.columns)} 列；当前工作表：{state.active_sheet}")
    print(data_io.get_metadata(df).to_string(index=False))


def action_preview(state: AppState) -> None:
    df = state.require_data()
    n = ask_int(f"请输入预览行数（默认 {state.preview_rows}）: ",
                default=state.preview_rows, min_value=1, max_value=100000)
    show_df(data_io.preview_data(df, n), n)


def action_switch_sheet(state: AppState) -> None:
    if not state.workbook:
        raise ValueError("请先导入数据")
    names = list(state.workbook.keys())
    if len(names) == 1:
        print("当前仅加载了一个工作表。")
        return
    name = ask_option("请选择要切换到的工作表（输入编号或名称）: ", [(n, n) for n in names])
    state.active_sheet = name
    state.df = state.workbook[name].copy()
    print(f"已切换到工作表：{name}")
    state.history.add(MOD_IMPORT, "切换工作表", f"当前工作表 {name}")


def action_reset(state: AppState) -> None:
    state.require_data()
    state.df = state.workbook[state.active_sheet].copy()
    print("已恢复为原始数据。")
    state.history.add(MOD_IMPORT, "恢复原始数据", f"工作表 {state.active_sheet}")


# ---------------------------------------------------------------- 数据格式操作

def action_row_to_column(state: AppState) -> None:
    df = state.require_data()
    key = ask_column(df, "请选择聚合关键字段（编号或名称）: ")
    value = ask_column(df, "请选择值字段（编号或名称）: ")
    connector = input("请输入连接符（直接回车默认为 \", \"）: ")
    if connector == "":
        connector = ", "
    prefix = input("请输入前缀文本（可留空）: ")
    suffix = input("请输入后缀文本（可留空）: ")
    result = row_to_column(df, key, value, connector=connector, prefix=prefix, suffix=suffix)
    finish_operation(state, MOD_FORMAT, "行转列", result)


def action_column_to_row(state: AppState) -> None:
    df = state.require_data()
    col = ask_column(df, "请选择需要拆分的字段（编号或名称）: ")
    detected = detect_delimiter(df[col])
    print(f"自动识别的分隔符：{DELIMITER_NAMES.get(detected, '未识别')}")
    delim_choice = ask_option("请选择分隔符（输入编号）: ", [
        ("auto", "自动识别"),
        (",", "逗号 ,"),
        (";", "分号 ;"),
        ("\t", "制表符"),
        (" ", "空格"),
    ])
    delimiter = None if delim_choice == "auto" else delim_choice
    prefix = input("请输入前缀文本（可留空）: ")
    suffix = input("请输入后缀文本（可留空）: ")
    quote = ask_option("请选择文本标记方式（输入编号）: ", [
        ("none", "无标记"),
        ("single", "单引号 '"),
        ("double", "双引号 \""),
    ])
    result = column_to_row(df, col, delimiter=delimiter, prefix=prefix, suffix=suffix, quote=quote)
    finish_operation(state, MOD_FORMAT, "列转行", result)


def action_enum_replace(state: AppState) -> None:
    df = state.require_data()
    col = ask_column(df, "请选择需要替换的字段（编号或名称）: ")
    path = ask_text("请输入映射表路径（第一行为表头，第1列原值，第2列新值，支持 xlsx/csv）: ")
    mapping = load_mapping_file(path.strip('"').strip("'"))
    print(f"已读取映射关系 {len(mapping)} 条。")
    result = replace_enum_values(df, col, mapping)
    rule = partial(replace_enum_values, column=col, mapping=mapping)
    finish_operation(state, MOD_FORMAT, "枚举值替换", result, rule, f"枚举替换：{col}")


def action_numeric_format(state: AppState) -> None:
    df = state.require_data()
    col = ask_column(df, "请选择数值字段（编号或名称）: ", numeric=True)
    mode = ask_option("请选择格式化方式（输入编号）: ", [
        ("decimal", "保留小数位数"),
        ("percent", "百分比格式"),
        ("scientific", "科学计数法"),
    ])
    decimals = ask_int("请输入小数位数（默认 2）: ", default=2, min_value=0, max_value=12)
    result = format_numeric(df, col, decimals=decimals, mode=mode)
    rule = partial(format_numeric, column=col, decimals=decimals, mode=mode)
    finish_operation(state, MOD_FORMAT, "数值格式化", result, rule, f"数值格式化：{col}（{mode}, {decimals}位）")


def action_date_standardize(state: AppState) -> None:
    df = state.require_data()
    col = ask_column(df, "请选择日期字段（编号或名称）: ")
    fmt_choice = ask_option("请选择日期格式（输入编号）: ", [
        ("iso", "ISO 8601 日期 (YYYY-MM-DD)"),
        ("iso_datetime", "ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)"),
        ("custom", "自定义格式（如 %Y/%m/%d）"),
    ])
    if fmt_choice == "custom":
        fmt = ask_text("请输入自定义日期格式（strftime 格式）: ")
    else:
        fmt = fmt_choice
    result = standardize_dates(df, col, fmt=fmt)
    rule = partial(standardize_dates, column=col, fmt=fmt)
    finish_operation(state, MOD_FORMAT, "日期标准化", result, rule, f"日期标准化：{col}（{fmt}）")


def action_string_process(state: AppState) -> None:
    df = state.require_data()
    col = ask_column(df, "请选择字符串字段（编号或名称）: ")
    labels = {
        "upper": "转换为大写",
        "lower": "转换为小写",
        "title": "首字母大写",
        "trim": "去除首尾及多余空格",
        "remove_spaces": "去除所有空格",
        "remove_special": "过滤特殊字符",
    }
    mode = ask_option("请选择字符串处理方式（输入编号）: ", [(k, labels[k]) for k in STRING_MODES])
    result = process_strings(df, col, mode)
    rule = partial(process_strings, column=col, mode=mode)
    finish_operation(state, MOD_FORMAT, "字符串处理", result, rule, f"字符串处理：{col}（{mode}）")


# ---------------------------------------------------------------- 数据内容清洗

def action_missing_stats(state: AppState) -> None:
    df = state.require_data()
    stats = missing_statistics(df)
    by_field = stats["by_field"].copy()
    by_field["缺失比例"] = by_field["缺失比例"].map(lambda r: f"{r * 100:.2f}%")
    print("\n按字段统计：")
    print(by_field.to_string(index=False))
    rec = stats["by_record"]
    print("\n按记录统计：")
    print(f"  总记录数：{rec['总记录数']}")
    print(f"  含缺失值记录数：{rec['含缺失值记录数']}")
    print(f"  含缺失值记录比例：{rec['含缺失值记录比例'] * 100:.2f}%")
    state.history.add(MOD_CLEAN, "缺失值统计",
                      f"含缺失值记录 {rec['含缺失值记录数']}/{rec['总记录数']}", stats["by_field"])


def action_missing_fill(state: AppState) -> None:
    df = state.require_data()
    col = ask_column(df, "请选择字段（编号或名称）: ")
    print(f"该字段缺失值数量：{int(df[col].isna().sum())}")
    method = ask_option("请选择处理方式（输入编号）: ", [
        ("drop", "删除含缺失值的记录"),
        ("mean", "均值填充（仅数值型）"),
        ("median", "中位数填充（仅数值型）"),
        ("mode", "众数填充"),
        ("value", "自定义值填充"),
    ])
    if method == "value":
        text = ask_text("请输入填充值: ")
        method_arg = f"value:{text}"
    else:
        method_arg = method
    result = handle_missing_values_fill(df, col, method_arg)
    finish_operation(state, MOD_CLEAN, "缺失值处理", result)


def action_iqr_detect(state: AppState) -> None:
    df = state.require_data()
    col = ask_column(df, "请选择数值字段（编号或名称）: ", numeric=True)
    outliers = detect_outliers_iqr(df, col)
    print(f"IQR 方法检测到异常值 {len(outliers)} 条（共 {len(df)} 条）。")
    if len(outliers):
        show_df(outliers, state.preview_rows)
    state.history.add(MOD_CLEAN, "IQR异常值检测", f"字段 {col} 异常值 {len(outliers)} 条", outliers)


def action_zscore(state: AppState) -> None:
    df = state.require_data()
    col = ask_column(df, "请选择数值字段（编号或名称）: ", numeric=True)
    threshold = ask_float("请输入 Z-score 阈值（默认 3.0）: ", default=3.0)
    if threshold <= 0:
        raise ValueError("阈值必须大于 0")
    normalized = zscore_normalize(df, col)
    outliers = detect_outliers_zscore(df, col, threshold)
    print(f"Z-score 标准化已生成新字段 {col}_zscore；|Z| > {threshold} 的异常值 {len(outliers)} 条。")
    finish_operation(state, MOD_CLEAN, "Z-score标准化", normalized)


def action_outlier_handle(state: AppState) -> None:
    df = state.require_data()
    col = ask_column(df, "请选择数值字段（编号或名称）: ", numeric=True)
    detect = ask_option("请选择检测方法（输入编号）: ", [("iqr", "IQR 四分位距"), ("zscore", "Z-score")])
    threshold = 3.0
    if detect == "zscore":
        threshold = ask_float("请输入 Z-score 阈值（默认 3.0）: ", default=3.0)
        if threshold <= 0:
            raise ValueError("阈值必须大于 0")
    action = ask_option("请选择异常值处理方式（输入编号）: ", [
        ("mark", "标记异常值（新增标记列）"),
        ("remove", "删除异常值记录"),
        ("median", "替换为中位数"),
        ("clip", "截断到边界值"),
    ])
    result = handle_outliers(df, col, detect=detect, action=action, threshold=threshold)
    finish_operation(state, MOD_CLEAN, "异常值处理", result)


# ---------------------------------------------------------------- 统计分析

def _print_stats(col, kind: str, stats: dict) -> None:
    print(f"\n--- 字段：{col}（{kind}）---")
    if "mean" in stats:
        print(f"  均值: {stats['mean']:.4f}")
        print(f"  中位数: {stats['median']:.4f}")
        print(f"  标准差: {stats['std']:.4f}")
        print(f"  极差: {stats['range']:.4f}")
        print(f"  25% 分位数: {stats['quartiles']['25%']:.4f}")
        print(f"  75% 分位数: {stats['quartiles']['75%']:.4f}")
    else:
        print(f"  唯一值数量: {stats['unique_count']}")
        print(f"  众数: {stats['mode']}")
        rows = [{"取值": k, "频数": stats["counts"][k],
                 "频率": f"{stats['frequencies'][k] * 100:.2f}%"} for k in stats["counts"]]
        print(pd.DataFrame(rows).head(50).to_string(index=False))
        if len(rows) > 50:
            print("（仅显示前 50 个取值）")


def action_descriptive(state: AppState) -> None:
    df = state.require_data()
    scope = ask_option("请选择分析范围（输入编号）: ", [("all", "全部字段"), ("one", "指定字段")])
    cols = list(df.columns) if scope == "all" else [ask_column(df, "请选择字段（编号或名称）: ")]
    results = {}
    for col in cols:
        kind = data_io.classify_column(df[col])
        tmp = df
        if kind == "数值型" and not is_numeric_dtype(df[col]):
            tmp = df.copy()
            tmp[col] = pd.to_numeric(df[col], errors="coerce")
        try:
            stats = get_descriptive_stats(tmp, col)
        except ValueError as exc:
            print(f"\n字段 {col} 跳过：{exc}")
            continue
        _print_stats(col, kind, stats)
        results[str(col)] = stats
    if results:
        state.history.add(MOD_ANALYSIS, "描述性统计", f"分析字段 {len(results)} 个", results)


def action_frequency(state: AppState) -> None:
    df = state.require_data()
    col = ask_column(df, "请选择数值字段（编号或名称）: ", numeric=True)
    bins = ask_int("请输入分组数（默认 10）: ", default=10, min_value=1, max_value=1000)
    method = ask_option("请选择分组方式（输入编号）: ", [("width", "等宽分箱"), ("frequency", "等频分箱")])
    table = frequency_distribution(df, col, bins=bins, method=method)
    show_df(table, 100)
    state.history.add(MOD_ANALYSIS, "频数分布", f"字段 {col}，{method}，{bins} 组", table)


def action_correlation(state: AppState) -> None:
    df = state.require_data()
    numeric_cols = [c for c in df.columns
                    if data_io.classify_column(df[c]) == "数值型"]
    if len(numeric_cols) < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数")
    method = ask_option("请选择相关系数方法（输入编号）: ",
                        [("pearson", "Pearson 相关系数"), ("spearman", "Spearman 秩相关系数")])
    tmp = df.copy()
    for c in numeric_cols:
        tmp[c] = pd.to_numeric(df[c], errors="coerce")
    matrix = correlation_matrix(tmp, columns=numeric_cols, method=method)
    print(matrix.to_string(float_format=lambda x: f"{x:.4f}"))
    state.history.add(MOD_ANALYSIS, "相关系数分析", f"{method}，{len(numeric_cols)} 个字段",
                      matrix.reset_index().rename(columns={"index": "字段"}))


# ---------------------------------------------------------------- 数据拆分与导出

def action_export_rules(state: AppState) -> None:
    while True:
        print(f"\n导出时应用格式规则：{'是' if state.apply_rules_on_export else '否'}")
        if state.export_rules:
            for i, (desc, _) in enumerate(state.export_rules, 1):
                print(f"  {i}. {desc}")
        else:
            print("  （暂无导出规则；可在【数据格式操作】中选择“保存为导出规则”）")
        choice = ask_option("请选择操作（输入编号）: ", [
            ("toggle", "切换导出时是否应用规则"),
            ("delete", "删除某条规则"),
            ("clear", "清空全部规则"),
            ("back", "返回"),
        ])
        if choice == "toggle":
            state.apply_rules_on_export = not state.apply_rules_on_export
        elif choice == "delete":
            if not state.export_rules:
                print("没有可删除的规则。")
                continue
            idx = ask_int("请输入要删除的规则编号: ", min_value=1, max_value=len(state.export_rules))
            del state.export_rules[idx - 1]
        elif choice == "clear":
            state.export_rules.clear()
        else:
            return


def action_split_excel(state: AppState) -> None:
    df = state.require_data()
    col = ask_column(df, "请选择拆分字段（分类字段）编号或名称: ")
    groups = exporter.split_by_category(df, col)
    names = exporter.make_sheet_names(list(groups.keys()))
    print(f"共拆分为 {len(groups)} 组。工作表命名结果：")
    for key in groups:
        note = "" if exporter.is_legal_sheet_name(key) else "（已修正为合法名称）"
        print(f"  {key} -> {names[key]} {note}")
    mode = ask_option("请选择输出方式（输入编号）: ", [
        ("files", "每个分类输出为独立的 Excel 文件"),
        ("sheets", "输出为一个 Excel 文件，每个分类为一个工作表"),
    ])
    out_dir = ask_text("请输入输出目录（默认 output）: ", default="output")
    base = "split_result"
    if mode == "sheets":
        base = ask_text(f"请输入输出文件名（不含扩展名，默认 {base}）: ", default=base)
    formatter = build_export_formatter(state)
    paths = exporter.export_split_excel(groups, out_dir, mode=mode, formatter=formatter, base_name=base)
    for p in paths:
        print(f"已生成：{os.path.abspath(p)}")
    state.history.add(MOD_EXPORT, "拆分导出Excel",
                      f"字段 {col}，{len(groups)} 组，{mode}，规则{'已应用' if formatter else '未应用'}",
                      {"输出文件": paths})


def action_csv_export(state: AppState) -> None:
    df = state.require_data()
    col = ask_column(df, "请选择拆分字段（分类字段）编号或名称: ")
    groups = exporter.split_by_category(df, col)
    delimiter = ask_option("请选择分隔符（输入编号）: ", [
        (",", "逗号 ,"),
        (";", "分号 ;"),
        ("\t", "制表符"),
        ("|", "竖线 |"),
    ])
    encoding = ask_text("请输入编码（默认 utf-8-sig）: ", default="utf-8-sig")
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    out_dir = ask_text("请输入输出目录（默认 output_csv）: ", default="output_csv")
    formatter = build_export_formatter(state)
    paths = exporter.export_csv_batch(groups, out_dir, delimiter=delimiter,
                                      encoding=encoding, formatter=formatter)
    for p in paths:
        print(f"已生成：{os.path.abspath(p)}")
    state.history.add(MOD_EXPORT, "批量导出CSV", f"{len(paths)} 个文件，编码 {encoding}",
                      {"输出文件": paths})


# ---------------------------------------------------------------- 操作历史

def action_view_history(state: AppState) -> None:
    entries = state.history.entries
    if not entries:
        print("暂无历史记录。")
        return
    for i, e in enumerate(entries, 1):
        print(f"  {i}. [{e['时间']}] {e['模块']} - {e['操作']}：{e['摘要']}（{e['来源']}）")
    idx = ask_int("请输入要查看结果的记录编号（0 为不查看）: ", default=0, min_value=0, max_value=len(entries))
    if idx == 0:
        return
    entry = entries[idx - 1]
    result = entry.get("结果")
    if result is None:
        print("该记录没有保存结果数据。")
    elif isinstance(result, pd.DataFrame):
        show_df(result, 100)
    else:
        print(json.dumps(to_jsonable(result), ensure_ascii=False, indent=2))


def action_save_history(state: AppState) -> None:
    path = ask_text("请输入保存路径（默认 history/history.json）: ", default="history/history.json")
    if not state.history.entries:
        print("暂无历史记录可保存。")
        return
    state.history.save(path)
    print(f"历史记录已保存到：{os.path.abspath(path)}")


def action_load_history(state: AppState) -> None:
    path = ask_text("请输入历史记录文件路径（.json）: ")
    count = state.history.load(path.strip('"').strip("'"))
    print(f"已加载 {count} 条历史记录。")


# ---------------------------------------------------------------- 菜单定义

IMPORT_ITEMS = [
    ("导入Excel文件", action_import),
    ("查看数据元数据", action_metadata),
    ("数据预览", action_preview),
    ("切换工作表", action_switch_sheet),
    ("恢复原始数据", action_reset),
]

FORMAT_ITEMS = [
    ("行转列", action_row_to_column),
    ("列转行（按分隔符拆分）", action_column_to_row),
    ("枚举值替换", action_enum_replace),
    ("数值格式化", action_numeric_format),
    ("日期标准化", action_date_standardize),
    ("字符串处理", action_string_process),
]

CLEAN_ITEMS = [
    ("缺失值统计", action_missing_stats),
    ("缺失值处理", action_missing_fill),
    ("IQR异常值检测", action_iqr_detect),
    ("Z-score标准化", action_zscore),
    ("异常值处理", action_outlier_handle),
]

ANALYSIS_ITEMS = [
    ("描述性统计", action_descriptive),
    ("频数分布分析", action_frequency),
    ("相关系数分析", action_correlation),
]

EXPORT_ITEMS = [
    ("导出规则管理", action_export_rules),
    ("按分类字段拆分并导出Excel", action_split_excel),
    ("按分类字段批量导出CSV", action_csv_export),
]

MODULE_MENUS = {
    1: (MOD_IMPORT, IMPORT_ITEMS),
    2: (MOD_FORMAT, FORMAT_ITEMS),
    3: (MOD_CLEAN, CLEAN_ITEMS),
    4: (MOD_ANALYSIS, ANALYSIS_ITEMS),
    5: (MOD_EXPORT, EXPORT_ITEMS),
}


def open_module(state: AppState, key: int) -> None:
    name, items = MODULE_MENUS[key]
    run_menu(state, name, items)


def history_menu(state: AppState) -> None:
    items = [
        ("查看历史记录", action_view_history),
        ("保存历史记录到文件", action_save_history),
        ("加载历史记录文件", action_load_history),
    ]
    run_menu(state, "操作历史", items)


def main_menu(state: AppState) -> None:
    while True:
        print("\n===== 主菜单 =====")
        for key, (name, _) in MODULE_MENUS.items():
            print(f"  {key}. {name}")
        print("  h. 操作历史")
        print("  q. 退出程序")
        choice = menu_input()
        if choice.isdigit() and int(choice) in MODULE_MENUS:
            open_module(state, int(choice))
        else:
            print("输入无效，请输入主菜单中的编号（1-5）、h 或 q。")


def open_target(state: AppState, target: str) -> None:
    if target == "history":
        history_menu(state)
    elif target.startswith("module:"):
        key = int(target.split(":", 1)[1])
        if key in MODULE_MENUS:
            open_module(state, key)
        else:
            print("无效的功能编号。")


def run_app() -> None:
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具")
    print("提示：输入 q 退出，m 返回主菜单，h 查看操作历史，@编号 可直接跳转功能模块（如 @3）。")
    pending = None
    while True:
        try:
            if pending is None:
                main_menu(state)
            else:
                target, pending = pending, None
                open_target(state, target)
        except NavigateTo as nav:
            if nav.target == "quit":
                print("感谢使用，再见！")
                return
            pending = None if nav.target == "main" else nav.target
        except (KeyboardInterrupt, EOFError):
            print("\n程序已退出。")
            return
