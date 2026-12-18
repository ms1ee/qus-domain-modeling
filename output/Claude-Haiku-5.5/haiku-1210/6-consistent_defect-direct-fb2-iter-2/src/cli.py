"""Interactive command-line interface."""

import codecs
import math
import os
import re

import pandas as pd

from src import analysis
from src import data_processor as dp
from src import io_utils
from src import splitting
from src import transform
from src.history import HistoryManager


class Navigate(Exception):
    """Raised when the user types a quick-jump command such as /3, /m or /q."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


MODULE_KEYS = ("1", "2", "3", "4", "5", "6")


class AppState:
    def __init__(self):
        self.file_path = None
        self.sheets = {}
        self.current_sheet = None
        self.df = None
        self.preview_rows = 10
        self.format_rules = {}
        self.result = None
        self.history = HistoryManager()


# ------------------------------------------------------------------ input helpers

def ask(prompt, strip=True):
    """Read one line. Lines starting with '/' are quick-jump commands."""
    while True:
        raw = input(prompt)
        stripped = raw.strip()
        if stripped.startswith("/"):
            cmd = stripped[1:].strip().lower()
            if cmd in MODULE_KEYS or cmd in ("m", "q"):
                raise Navigate(cmd)
            print("输入错误：无效的快捷命令。可用 /1~/6 切换模块，/m 返回主菜单，/q 退出。")
            continue
        return stripped if strip else raw


def ask_int(prompt, min_value=None, max_value=None, default=None):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入整数。")
            continue
        if (min_value is not None and value < min_value) or (max_value is not None and value > max_value):
            print(f"输入错误：请输入 {min_value} 到 {max_value} 之间的整数。")
            continue
        return value


def ask_float(prompt, min_value=None, default=None, exclusive=False):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入错误：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入错误：请输入有限的数字。")
            continue
        if min_value is not None:
            if exclusive and value <= min_value:
                print(f"输入错误：数值必须大于 {min_value}。")
                continue
            if not exclusive and value < min_value:
                print(f"输入错误：数值不能小于 {min_value}。")
                continue
        return value


def ask_yes_no(prompt, default=False):
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {suffix}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入错误：请输入 y 或 n。")


def ask_choice(prompt, options):
    """options: list of (value, label). Returns the chosen value."""
    print(prompt)
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}. {label}")
    while True:
        raw = ask("请输入编号: ")
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        print("输入错误：请输入有效的编号。")


def ask_delimiter():
    options = [
        (",", "逗号 ,"),
        (";", "分号 ;"),
        ("\t", "制表符"),
        (" ", "空格"),
        ("|", "竖线 |"),
        ("custom", "自定义分隔符"),
    ]
    value = ask_choice("请选择分隔符:", options)
    if value == "custom":
        while True:
            custom = ask("请输入自定义分隔符: ", strip=False)
            if custom:
                return custom
            print("输入错误：分隔符不能为空。")
    return value


def _is_numeric_col(series):
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def show_columns(df):
    print("字段列表：")
    for i, c in enumerate(df.columns, 1):
        print(f"  {i}. {c}")


def _resolve_column(df, token, numeric=False):
    token = token.strip()
    cols = list(df.columns)
    matched = None
    for c in cols:
        if str(c) == token:
            matched = c
            break
    if matched is None and token.isdigit():
        idx = int(token)
        if 1 <= idx <= len(cols):
            matched = cols[idx - 1]
    if matched is None:
        raise ValueError(f"字段 '{token}' 不存在，请输入字段编号或名称")
    if numeric and not _is_numeric_col(df[matched]):
        raise ValueError(f"字段 '{matched}' 不是数值型字段")
    return matched


def _parse_columns(df, raw, numeric=False, allow_empty=False):
    tokens = [t for t in re.split(r"[,，]", raw) if t.strip()]
    if not tokens:
        if allow_empty:
            return None
        raise ValueError("请至少输入一个字段")
    result = []
    for token in tokens:
        col = _resolve_column(df, token, numeric)
        if col not in result:
            result.append(col)
    return result


def ask_column(df, prompt, numeric=False):
    show_columns(df)
    while True:
        raw = ask(prompt)
        try:
            return _resolve_column(df, raw, numeric)
        except ValueError as exc:
            print(f"输入错误：{exc}")


def ask_columns(df, prompt, numeric=False, allow_empty=False):
    show_columns(df)
    while True:
        raw = ask(prompt)
        try:
            return _parse_columns(df, raw, numeric, allow_empty)
        except ValueError as exc:
            print(f"输入错误：{exc}")


def require_data(state):
    if state.df is None:
        raise ValueError("尚未导入数据，请先执行“数据导入”。")


def show_df(df, title=None, rows=10):
    if title:
        print(f"\n【{title}】")
    print(f"共 {len(df)} 行，显示前 {min(rows, len(df))} 行")
    print(df.head(rows).to_string(index=False))


def commit(state, new_df, operation, summary):
    """Replace the working DataFrame and record the operation in history."""
    state.df = new_df
    if state.current_sheet is not None:
        state.sheets[state.current_sheet] = new_df
    state.history.add(operation, summary, new_df)
    print(f"操作完成：{operation}。当前数据 {len(new_df)} 行 × {new_df.shape[1]} 列。")


def run_menu(title, items, state):
    """Generic submenu loop. items: list of (label, function(state))."""
    while True:
        print(f"\n==== {title} ====")
        for i, (label, _) in enumerate(items, 1):
            print(f"{i}. {label}")
        print("0. 返回主菜单")
        print("快捷命令：/1~/6 切换模块  /m 返回主菜单  /q 退出")
        choice = ask("请选择功能编号: ")
        if choice == "0":
            return
        if choice.isdigit() and 1 <= int(choice) <= len(items):
            try:
                items[int(choice) - 1][1](state)
            except Navigate:
                raise
            except EOFError:
                raise
            except ValueError as exc:
                print(f"错误：{exc}")
            except Exception as exc:  # keep the program alive on unexpected failures
                print(f"操作失败：{exc}")
        else:
            print("输入错误：请输入菜单中列出的功能编号。")


# ------------------------------------------------------------------ 1. data import

def parse_sheet_selection(raw, names):
    raw = raw.strip()
    if raw.lower() == "all":
        return list(names)
    result = []
    for token in re.split(r"[,，]", raw):
        token = token.strip()
        if not token:
            continue
        if token in names:
            name = token
        elif token.isdigit() and 1 <= int(token) <= len(names):
            name = names[int(token) - 1]
        else:
            raise ValueError(f"无效的工作表选择：'{token}'")
        if name not in result:
            result.append(name)
    if not result:
        raise ValueError("未选择任何工作表")
    return result


def import_action(state):
    raw = ask("请输入Excel文件路径(.xlsx/.xls): ")
    path = io_utils.validate_excel_path(raw.strip('"').strip("'"))
    names = io_utils.list_sheets(path)
    if not names:
        raise ValueError("该文件不包含任何工作表")
    print(f"共发现 {len(names)} 个工作表：")
    for i, n in enumerate(names, 1):
        print(f"  {i}. {n}")
    selection = ask("请选择要导入的工作表（编号或名称，多个用逗号分隔，输入 all 批量导入全部）: ")
    selected = parse_sheet_selection(selection, names)
    loaded = {}
    for name in selected:
        loaded[name] = io_utils.load_sheet(path, name)
        print(f"已导入工作表 '{name}'：{len(loaded[name])} 行 × {loaded[name].shape[1]} 列")
    state.file_path = path
    state.sheets = loaded
    state.current_sheet = selected[0]
    state.df = loaded[selected[0]]
    print(f"当前工作表：{selected[0]}")


def show_metadata_action(state):
    require_data(state)
    rows = io_utils.column_metadata(state.df)
    print(f"\n数据共 {len(state.df)} 行，{state.df.shape[1]} 个字段")
    print(pd.DataFrame(rows).to_string(index=False))


def preview_action(state):
    require_data(state)
    state.preview_rows = ask_int(
        f"请输入预览行数(默认 {state.preview_rows}): ", 1, 100000, default=state.preview_rows
    )
    show_df(io_utils.preview(state.df, state.preview_rows), "数据预览", state.preview_rows)


def switch_sheet_action(state):
    if not state.sheets:
        raise ValueError("尚未导入数据")
    names = list(state.sheets)
    print("可用工作表：")
    for i, n in enumerate(names, 1):
        print(f"  {i}. {n}")
    idx = ask_int("请输入工作表编号: ", 1, len(names))
    if state.current_sheet is not None and state.df is not None:
        state.sheets[state.current_sheet] = state.df
    state.current_sheet = names[idx - 1]
    state.df = state.sheets[state.current_sheet]
    print(f"已切换到工作表：{state.current_sheet}")


def menu_import(state):
    run_menu("数据导入", [
        ("导入Excel文件（选择工作表或批量导入）", import_action),
        ("查看数据元数据", show_metadata_action),
        ("数据预览", preview_action),
        ("切换当前工作表", switch_sheet_action),
    ], state)


# ------------------------------------------------------------------ 2. format operations

def _delimiter_from_text(raw):
    return raw


def transform_row_to_column_action(state):
    require_data(state)
    df = state.df
    key = ask_column(df, "请选择聚合键字段（编号或名称）: ")
    value = ask_column(df, "请选择需要聚合的值字段（编号或名称）: ")
    delimiter = ask_delimiter()
    connector = ask("请输入中间连接符（可留空）: ", strip=False)
    prefix = ask("请输入前缀文本（可留空）: ", strip=False)
    suffix = ask("请输入后缀文本（可留空）: ", strip=False)
    result = transform.row_to_column(
        df, key, value, delimiter=delimiter, connector=connector, prefix=prefix, suffix=suffix
    )
    state.result = result
    show_df(result, "行转列结果")
    state.history.add("行转列", {
        "聚合键": key, "值字段": value, "分隔符": repr(delimiter),
        "结果行数": len(result),
    }, result)
    if ask_yes_no("是否将该结果设为当前工作数据？", default=False):
        commit(state, result, "行转列（设为工作数据）", {"结果行数": len(result)})


def transform_column_to_row_action(state):
    require_data(state)
    df = state.df
    columns = ask_columns(df, "请输入要合并的字段（逗号分隔，编号或名称）: ")
    mark = ask_choice("请选择文本标记方式（每个值的包裹符号）:", [
        ("none", "不加标记"),
        ("single", "单引号 '"),
        ("double", '双引号 "'),
    ])
    connector = ask("请输入中间连接符（可留空）: ", strip=False)
    prefix = ask("请输入前缀文本（可留空）: ", strip=False)
    suffix = ask("请输入后缀文本（可留空）: ", strip=False)
    result = transform.column_to_row(
        df, columns, text_mark=mark, connector=connector, prefix=prefix, suffix=suffix
    )
    state.result = result
    show_df(result, "列转行结果（分隔符固定为逗号）")
    state.history.add("列转行", {
        "字段": ",".join(map(str, columns)), "文本标记": mark, "结果行数": len(result),
    }, result)
    if ask_yes_no("是否将该结果设为当前工作数据？", default=False):
        commit(state, result, "列转行（设为工作数据）", {"结果行数": len(result)})


def config_enum_action(state):
    require_data(state)
    col = ask_column(state.df, "请选择需要替换枚举值的字段: ")
    while True:
        text = ask("请输入映射（格式 原值=新值，多组用分号分隔）: ")
        try:
            mapping = dp.parse_mapping_text(text)
            break
        except ValueError as exc:
            print(f"输入错误：{exc}")
    state.format_rules.setdefault("enum", {})[col] = mapping
    print(f"已配置字段 '{col}' 的枚举替换规则：{mapping}")


def config_numeric_action(state):
    require_data(state)
    cols = ask_columns(state.df, "请选择需要格式化的数值字段（逗号分隔）: ", numeric=True)
    mode = ask_choice("请选择数值格式:", [
        ("decimal", "小数位格式化"),
        ("percent", "百分比（如 12.35%）"),
        ("scientific", "科学计数法（如 1.23e+04）"),
    ])
    decimals = ask_int("请输入小数位数(0-10，默认2): ", 0, 10, default=2)
    state.format_rules["numeric"] = {"columns": cols, "mode": mode, "decimals": decimals}
    print("已配置数值格式化规则。")


def config_date_action(state):
    require_data(state)
    cols = ask_columns(state.df, "请选择需要标准化的日期字段（逗号分隔）: ")
    input_format = ask("请输入原始日期格式（如 %d/%m/%Y，留空自动识别）: ") or None
    state.format_rules["date"] = {"columns": cols, "input_format": input_format}
    print("已配置日期标准化规则（输出 ISO 8601 格式 YYYY-MM-DD）。")


def config_string_action(state):
    require_data(state)
    cols = ask_columns(state.df, "请选择需要处理的文本字段（逗号分隔）: ")
    mode = ask_choice("请选择字符串处理模式:", [
        ("upper", "转大写"),
        ("lower", "转小写"),
        ("title", "首字母大写"),
        ("remove_spaces", "去除空格"),
        ("filter_special", "过滤特殊字符"),
    ])
    state.format_rules["string"] = {"columns": cols, "mode": mode}
    print("已配置字符串处理规则。")


def apply_rules_action(state):
    require_data(state)
    if not state.format_rules:
        raise ValueError("尚未配置任何格式规则")
    new_df = dp.apply_format_rules(state.df, state.format_rules)
    commit(state, new_df, "应用格式规则", {"规则项": ",".join(state.format_rules.keys())})


def show_rules_action(state):
    if not state.format_rules:
        print("当前没有已配置的格式规则。")
        return
    for key, value in state.format_rules.items():
        print(f"{key}: {value}")


def menu_format(state):
    run_menu("数据格式操作", [
        ("行转列（聚合）", transform_row_to_column_action),
        ("列转行（逐行合并）", transform_column_to_row_action),
        ("枚举值替换（配置）", config_enum_action),
        ("数值格式化（配置）", config_numeric_action),
        ("日期标准化（配置）", config_date_action),
        ("字符串处理（配置）", config_string_action),
        ("将已配置的格式规则应用到当前数据", apply_rules_action),
        ("查看当前格式规则", show_rules_action),
    ], state)


# ------------------------------------------------------------------ 3. cleaning

def missing_stats_action(state):
    require_data(state)
    s = dp.missing_summary(state.df)
    print("\n记录维度缺失值统计：")
    print(f"  总记录数：{s['total_records']}")
    print(f"  含缺失值的记录数：{s['records_with_missing']}")
    print(f"  完整记录数：{s['complete_records']}")
    print(f"  含缺失值记录占比：{s['missing_record_ratio']:.2%}")


def drop_missing_action(state):
    require_data(state)
    df = state.df
    cols = ask_columns(df, "请输入判断缺失的字段（逗号分隔，留空表示全部字段）: ", allow_empty=True)
    new_df = dp.drop_missing_rows(df, cols)
    removed = len(df) - len(new_df)
    if removed == 0:
        print("没有包含缺失值的记录。")
        return
    commit(state, new_df, "删除缺失值记录", {"删除记录数": removed})


def fill_missing_action(state):
    require_data(state)
    df = state.df
    col = ask_column(df, "请选择需要填充的数值字段: ", numeric=True)
    missing = int(df[col].isna().sum())
    if missing == 0:
        print(f"字段 '{col}' 没有缺失值。")
        return
    print(f"字段 '{col}' 共有 {missing} 个缺失值。")
    method = ask_choice("请选择填充方法:", [
        ("mean", "均值"),
        ("median", "中位数"),
        ("mode", "众数"),
        ("custom", "自定义值"),
    ])
    if method == "custom":
        value = ask_float("请输入自定义填充值: ")
        method = f"custom:{value}"
    new_df = dp.handle_missing_values_fill(df, col, method)
    commit(state, new_df, "填充缺失值", {"字段": col, "方法": method, "填充数": missing})


def iqr_action(state):
    require_data(state)
    df = state.df
    col = ask_column(df, "请选择数值字段进行IQR异常检测: ", numeric=True)
    lower, upper = analysis.iqr_bounds(df[col])
    outliers = analysis.detect_outliers_iqr(df, col)
    print(f"\nIQR 异常值边界：下界 {lower:.4f}，上界 {upper:.4f}")
    print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / len(df):.2%}）" if len(df) else "数据为空")
    if len(outliers):
        show_df(outliers, "异常值记录")
    state.result = outliers
    state.history.add("IQR异常检测", {
        "字段": col, "下界": round(lower, 6), "上界": round(upper, 6), "异常值数": len(outliers),
    }, outliers)


def zscore_action(state):
    require_data(state)
    df = state.df
    col = ask_column(df, "请选择数值字段进行Z-score标准化: ", numeric=True)
    threshold = ask_float("请输入Z-score阈值（大于0，常用3）: ", min_value=0, exclusive=True)
    z = analysis.zscore_normalize(df, col)
    outliers = analysis.detect_outliers_zscore(df, col, threshold)
    print(f"|Z| > {threshold} 的异常记录数：{len(outliers)}")
    out_df = df.copy()
    out_df[f"{col}_zscore"] = z
    if ask_yes_no("是否将标准化结果（新增列）写入当前数据？", default=True):
        commit(state, out_df, "Z-score标准化", {"字段": col, "阈值": threshold, "异常记录数": len(outliers)})
    state.result = outliers


def outlier_handle_action(state):
    require_data(state)
    df = state.df
    col = ask_column(df, "请选择需要处理异常值的数值字段: ", numeric=True)
    action = ask_choice("请选择异常值处理方式:", [
        ("mark", "标记异常值（新增标记列）"),
        ("replace", "替换为IQR边界值"),
    ])
    new_df = dp.handle_outliers(df, col, action)
    commit(state, new_df, "异常值处理", {"字段": col, "方式": action})


def menu_cleaning(state):
    run_menu("数据内容清洗", [
        ("缺失值统计（记录维度）", missing_stats_action),
        ("删除含缺失值的记录", drop_missing_action),
        ("填充缺失值（仅数值字段）", fill_missing_action),
        ("IQR异常值检测", iqr_action),
        ("Z-score标准化与异常检测", zscore_action),
        ("异常值处理（标记/替换）", outlier_handle_action),
    ], state)


# ------------------------------------------------------------------ 4. statistics

def descriptive_action(state):
    require_data(state)
    df = state.df
    col = ask_column(df, "请选择分析字段: ")
    kind = analysis.classify_field(df[col])
    if kind in ("text", "date"):
        raise ValueError("文本/日期字段不进行分类统计，请选择数值型或分类型字段")
    stats = analysis.get_descriptive_stats(df, col)
    print(f"\n字段 '{col}' 描述性统计（{'数值型' if kind == 'numerical' else '分类型'}）")
    if kind == "numerical":
        print(f"  均值：{stats['mean']:.4f}")
        print(f"  中位数：{stats['median']:.4f}")
        print(f"  标准差：{stats['std']:.4f}")
        print(f"  极差：{stats['range']:.4f}")
        print(f"  25%分位数：{stats['quartiles']['25%']:.4f}")
        print(f"  75%分位数：{stats['quartiles']['75%']:.4f}")
        state.history.add("描述性统计", {"字段": col, "类型": "数值型", "均值": round(stats["mean"], 6)})
    else:
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [f"{stats['frequencies'][k]:.2%}" for k in stats["counts"]],
        })
        print(table.to_string(index=False))
        print(f"  众数：{stats['mode']}")
        print(f"  唯一值数：{stats['unique_count']}")
        state.history.add("描述性统计", {
            "字段": col, "类型": "分类型", "众数": str(stats["mode"]), "唯一值数": stats["unique_count"],
        })


def distribution_action(state):
    require_data(state)
    df = state.df
    col = ask_column(df, "请选择数值字段（连续型）: ", numeric=True)
    if analysis.classify_field(df[col]) != "numerical":
        raise ValueError("该字段为分类字段（唯一值不超过10个），请选择连续数值字段")
    bins = ask_int("请输入分箱数量(2-100，默认10): ", 2, 100, default=10)
    method = ask_choice("请选择分箱方式:", [("width", "等宽分箱"), ("frequency", "等频分箱")])
    table = analysis.frequency_distribution(df, col, bins, method)
    show_df(table, f"字段 '{col}' 频数分布", rows=len(table))
    state.result = table
    state.history.add("频数分布", {"字段": col, "分箱数": bins, "方式": method}, table)


def correlation_action(state):
    require_data(state)
    df = state.df
    numeric = analysis.numeric_columns(df)
    if len(numeric) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数")
    method = ask_choice("请选择相关系数方法:", [("pearson", "Pearson"), ("spearman", "Spearman")])
    print("可用数值字段：" + ", ".join(map(str, numeric)))
    cols = ask_columns(df, "请输入参与计算的字段（逗号分隔，留空表示全部数值字段）: ",
                       numeric=True, allow_empty=True)
    corr = analysis.correlation_matrix(df, method=method, columns=cols)
    print(f"\n相关系数矩阵（{method}）")
    print(corr.round(4).to_string())
    state.result = corr
    state.history.add("相关系数", {"方法": method, "字段数": corr.shape[0]}, corr.reset_index())


def menu_statistics(state):
    run_menu("统计分析", [
        ("描述性统计", descriptive_action),
        ("数值字段频数分布", distribution_action),
        ("字段相关系数", correlation_action),
    ], state)


# ------------------------------------------------------------------ 5. split & export

def _print_groups(groups):
    print("\n拆分结果：")
    for key, sub in groups.items():
        print(f"  {key}: {len(sub)} 行")
    if len(groups) > 200:
        print("提示：拆分组数较多，导出可能耗时较长。")


def _print_renamed(names):
    for original, new in names.items():
        if original != new:
            print(f"  工作表名 '{original}' 已调整为合法名称 '{new}'")


def _output_path(raw, default_name, ext):
    path = raw.strip().strip('"') or default_name
    if not path.lower().endswith(ext):
        path += ext
    directory = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(directory):
        raise ValueError(f"输出目录不存在：{directory}")
    if os.path.exists(path) and not ask_yes_no(f"文件 {path} 已存在，是否覆盖？", default=False):
        raise ValueError("已取消导出")
    return path


def _maybe_rules(state):
    if not state.format_rules:
        return None
    if ask_yes_no("是否应用已配置的格式规则？", default=False):
        return state.format_rules
    return None


def split_preview_action(state):
    require_data(state)
    col = ask_column(state.df, "请选择拆分字段（分类字段）: ")
    groups = splitting.split_by_column(state.df, col)
    _print_groups(groups)
    state.history.add("拆分预览", {"拆分字段": col, "组数": len(groups)})


def export_excel_action(state):
    require_data(state)
    col = ask_column(state.df, "请选择拆分字段（分类字段）: ")
    groups = splitting.split_by_column(state.df, col)
    _print_groups(groups)
    path = _output_path(ask("请输入输出Excel路径(默认 split_output.xlsx): "), "split_output", ".xlsx")
    rules = _maybe_rules(state)
    names = splitting.export_split_excel(groups, path, rules=rules)
    _print_renamed(names)
    state.history.add("拆分导出Excel", {
        "拆分字段": col, "工作表数": len(groups), "文件": path, "应用格式规则": rules is not None,
    })
    print(f"已导出到：{path}")


def export_csv_action(state):
    require_data(state)
    col = ask_column(state.df, "请选择拆分字段（分类字段）: ")
    groups = splitting.split_by_column(state.df, col)
    _print_groups(groups)
    out_dir = ask("请输入输出目录: ").strip('"')
    if not out_dir:
        raise ValueError("输出目录不能为空")
    delimiter = ask_delimiter()
    encoding = ask("请输入文件编码(默认 utf-8-sig): ") or "utf-8-sig"
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    rules = _maybe_rules(state)
    files = splitting.export_split_csv(groups, out_dir, delimiter, encoding, rules=rules)
    state.history.add("拆分批量导出CSV", {
        "拆分字段": col, "文件数": len(files), "目录": out_dir, "编码": encoding,
    })
    print(f"已导出 {len(files)} 个CSV文件到：{out_dir}")


def export_current_action(state):
    require_data(state)
    path = _output_path(ask("请输入输出Excel路径(默认 current_data.xlsx): "), "current_data", ".xlsx")
    rules = _maybe_rules(state)
    sheet_name = state.current_sheet or "数据"
    names = splitting.export_split_excel({sheet_name: state.df}, path, rules=rules)
    _print_renamed(names)
    state.history.add("导出当前数据", {"文件": path, "应用格式规则": rules is not None})
    print(f"已导出到：{path}")


def menu_export(state):
    run_menu("数据拆分与导出", [
        ("按分类字段拆分预览", split_preview_action),
        ("拆分导出为Excel（每个取值一个工作表）", export_excel_action),
        ("拆分批量导出为CSV", export_csv_action),
        ("导出当前数据为Excel", export_current_action),
    ], state)


# ------------------------------------------------------------------ 6. history

def history_list_action(state):
    records = state.history.records()
    if not records:
        print("暂无历史记录。")
        return
    rows = []
    for r in records:
        summary = "; ".join(f"{k}={v}" for k, v in r["summary"].items())
        rows.append({
            "编号": r["id"],
            "时间": r["time"],
            "操作": r["operation"],
            "有结果数据": "是" if r["data"] is not None else "否",
            "摘要": summary[:80],
        })
    print(pd.DataFrame(rows).to_string(index=False))


def history_detail_action(state):
    if len(state.history) == 0:
        print("暂无历史记录。")
        return
    rec_id = ask_int("请输入历史记录编号: ")
    record = state.history.get(rec_id)
    print(f"\n编号：{record['id']}  时间：{record['time']}  操作：{record['operation']}")
    for k, v in record["summary"].items():
        print(f"  {k}: {v}")
    data = record["data"]
    if data is not None:
        show_df(data, "结果数据预览")
        if ask_yes_no("是否将该结果数据设为当前工作数据？", default=False):
            state.df = data.copy()
            if state.current_sheet is not None:
                state.sheets[state.current_sheet] = state.df
            print("已设为当前工作数据。")
    else:
        print("该记录没有保存结果数据。")


def history_save_action(state):
    directory = ask("请输入保存目录: ").strip('"')
    if not directory:
        raise ValueError("保存目录不能为空")
    count = state.history.save(directory)
    print(f"已保存 {count} 条历史记录到：{directory}")


def history_load_action(state):
    directory = ask("请输入历史记录目录: ").strip('"')
    if not directory:
        raise ValueError("目录不能为空")
    count = state.history.load(directory)
    print(f"已加载 {count} 条历史记录。")


def menu_history(state):
    run_menu("历史记录", [
        ("查看历史记录列表", history_list_action),
        ("查看历史记录详情（可设为工作数据）", history_detail_action),
        ("保存历史记录到目录", history_save_action),
        ("从目录加载历史记录", history_load_action),
    ], state)


# ------------------------------------------------------------------ main loop

MODULES = {
    "1": ("数据导入", menu_import),
    "2": ("数据格式操作", menu_format),
    "3": ("数据内容清洗", menu_cleaning),
    "4": ("统计分析", menu_statistics),
    "5": ("数据拆分与导出", menu_export),
    "6": ("历史记录", menu_history),
}


def print_main_menu():
    print("\n==== 主菜单 ====")
    for key, (label, _) in MODULES.items():
        print(f"{key}. {label}")
    print("0. 退出程序")
    print("快捷命令：/1~/6 直接切换模块  /m 返回主菜单  /q 退出")


def main():
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具")
    pending = None
    while True:
        try:
            if pending is not None:
                choice, pending = pending, None
            else:
                print_main_menu()
                choice = ask("请选择功能编号: ")
            if choice in ("0", "q"):
                break
            if choice == "m":
                continue
            if choice in MODULES:
                MODULES[choice][1](state)
            else:
                print("输入错误：请输入主菜单中列出的编号。")
        except Navigate as nav:
            if nav.target == "q":
                break
            pending = nav.target
        except (EOFError, KeyboardInterrupt):
            print()
            break
    print("程序已退出。")
