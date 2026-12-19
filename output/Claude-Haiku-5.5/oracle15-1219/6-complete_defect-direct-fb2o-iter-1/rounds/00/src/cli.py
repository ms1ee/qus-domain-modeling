"""命令行交互界面：菜单系统、输入校验与功能流程编排。"""
import datetime as dt
import os
import re

import pandas as pd

import analysis
import data_processor as dp
import export
import formatting as fmt
import io_utils
import transform
from state import Session


class Navigate(Exception):
    """在任意菜单中直接跳转：/m 返回主菜单，/1~/6 切换到对应功能。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


MAIN_ITEMS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史"),
]

NUMERIC_KEYS = {"1": "decimal", "2": "percent", "3": "scientific"}
STRING_KEYS = {
    "1": "upper",
    "2": "lower",
    "3": "title",
    "4": "trim",
    "5": "nospace",
    "6": "filter_special",
}
FILL_KEYS = {"1": "mean", "2": "median", "3": "mode", "4": "ffill", "5": "bfill", "6": "zero"}
OUTLIER_KEYS = {"1": "mark", "2": "clip", "3": "null"}


# ---------------- 输入辅助 ----------------
def ask(prompt):
    raw = input(prompt).strip()
    if raw.lower() == "/m":
        raise Navigate("main")
    if re.fullmatch(r"/[1-6]", raw):
        raise Navigate(raw[1:])
    return raw


def show_menu(title, items):
    print(f"\n===== {title} =====")
    for key, label in items:
        print(f"  {key}. {label}")
    print("  （输入 /m 返回主菜单，输入 /1~/6 直接切换到对应功能）")


def choose(title, items, prompt="请输入选项编号: "):
    keys = [key for key, _ in items]
    show_menu(title, items)
    while True:
        raw = ask(prompt)
        if raw in keys:
            return raw
        print(f"输入无效，请输入 {', '.join(keys)} 中的编号。")


def ask_int(prompt, min_value, max_value=None, default=None):
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = ask(f"{prompt}{hint}: ")
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if value < min_value or (max_value is not None and value > max_value):
            upper = max_value if max_value is not None else "无上限"
            print(f"输入无效，取值范围为 {min_value} ~ {upper}。")
            continue
        return value


def ask_yes_no(prompt):
    while True:
        raw = ask(prompt).lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y（是）或 n（否）。")


def ask_text(prompt, allow_empty=True, default=None):
    while True:
        raw = ask(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_path(prompt):
    while True:
        raw = ask(prompt).strip('"').strip("'")
        if raw:
            return raw
        print("路径不能为空，请重新输入。")


def ask_custom_date_format():
    while True:
        raw = ask("请输入日期格式（strftime 格式，如 %d/%m/%Y）: ")
        if not raw:
            print("格式不能为空。")
            continue
        try:
            dt.datetime(2024, 1, 2, 3, 4, 5).strftime(raw)
        except ValueError:
            print("日期格式无效，请重新输入。")
            continue
        return raw


# ---------------- 字段选择 ----------------
def show_columns(df):
    print("可选字段：")
    for i, col in enumerate(df.columns, 1):
        print(f"  {i}. {col} [{io_utils.infer_column_type(df[col])}]")


def resolve_column(df, raw):
    columns = list(df.columns)
    if raw.isdigit():
        index = int(raw) - 1
        return columns[index] if 0 <= index < len(columns) else None
    for col in columns:
        if str(col) == raw:
            return col
    return None


def ask_column(df, prompt, numeric=False, allow_empty=False):
    show_columns(df)
    while True:
        raw = ask(f"{prompt}: ")
        if raw == "" and allow_empty:
            return None
        col = resolve_column(df, raw)
        if col is None:
            print("字段不存在，请输入字段序号或字段名。")
            continue
        if numeric and not analysis.is_numeric_column(df, col):
            print("该操作要求数值型字段，请重新选择。")
            continue
        return col


def ask_columns(df, prompt, numeric=False):
    show_columns(df)
    while True:
        raw = ask(f"{prompt}（多个字段用逗号分隔）: ")
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        if not parts:
            print("请至少选择一个字段。")
            continue
        selected = []
        valid = True
        for part in parts:
            col = resolve_column(df, part)
            if col is None:
                print(f"字段不存在：{part}")
                valid = False
                break
            if numeric and not analysis.is_numeric_column(df, col):
                print(f"字段 {part} 不是数值型字段，请重新选择。")
                valid = False
                break
            if col not in selected:
                selected.append(col)
        if valid:
            return selected


# ---------------- 显示辅助 ----------------
def require_data(session):
    if not session.has_data():
        print("当前没有可用数据，请先在【数据导入】中导入 Excel 文件。")
        return False
    return True


def show_df(df, max_rows=20):
    if df is None:
        print("（无数据）")
        return
    if isinstance(df, pd.DataFrame):
        if df.empty:
            print("（空表）")
            return
        print(df.head(max_rows).to_string(index=False))
        if len(df) > max_rows:
            print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")
    elif isinstance(df, dict):
        for key, value in df.items():
            print(f"{key}: {value}")
    else:
        print(df)


def print_metadata(session):
    df = session.active_df()
    print(f"\n当前工作表：{session.active_name}（{df.shape[0]} 行 × {df.shape[1]} 列）")
    meta = io_utils.build_metadata(df)
    meta["缺失比例"] = meta["缺失比例"].map(lambda v: f"{v:.2%}")
    print(meta.to_string(index=False))


def _fmt_num(value):
    return "无" if value is None else f"{value:.4f}"


def print_stats(column, stats):
    print(f"\n字段「{column}」描述性统计：")
    if "mean" in stats:
        print(f"  均值: {_fmt_num(stats['mean'])}")
        print(f"  中位数: {_fmt_num(stats['median'])}")
        print(f"  标准差: {_fmt_num(stats['std'])}")
        print(f"  极差: {_fmt_num(stats['range'])}")
        print(f"  25%分位数: {_fmt_num(stats['quartiles']['25%'])}")
        print(f"  75%分位数: {_fmt_num(stats['quartiles']['75%'])}")
    else:
        print(f"  唯一值数量: {stats['unique_count']}")
        print(f"  众数: {stats['mode']}")
        print("  取值 / 频数 / 频率")
        for key, count in stats["counts"].items():
            print(f"  {key} / {count} / {stats['frequencies'][key]:.2%}")


def commit_result(session, operation, description, result, rule=None):
    """预览结果，询问是否写回当前工作表，并记录历史。"""
    print("\n处理结果预览（前10行）：")
    show_df(result, 10)
    written = ask_yes_no("是否将结果写回当前工作表？(y/n): ")
    if written:
        session.set_active_df(result)
        print("已写回当前工作表。")
    session.add_history(operation, description + ("（已写回）" if written else "（未写回）"), result)
    if not written and rule is not None:
        if ask_yes_no("是否将此操作加入导出格式化规则？(y/n): "):
            session.format_rules.append(rule)
            print("已加入导出格式化规则集。")


def choose_delimiter():
    items = [(key, label) for key, (_, label) in transform.DELIMITERS.items()]
    items.append(("0", "自定义分隔符"))
    key = choose("选择分隔符", items)
    if key == "0":
        return ask_text("请输入自定义分隔符: ", allow_empty=False)
    return transform.DELIMITERS[key][0]


def choose_quote():
    key = choose("文本标记方式", [("1", "单引号 '"), ("2", "双引号 \""), ("3", "不加标记")])
    return transform.QUOTE_MODE_KEYS[key]


# ---------------- 数据导入 ----------------
def parse_sheet_selection(raw, names):
    raw = raw.strip()
    if raw.lower() == "all":
        return list(names)
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if not parts:
        return None
    selected = []
    for part in parts:
        if part.isdigit():
            index = int(part) - 1
            if not 0 <= index < len(names):
                return None
            name = names[index]
        elif part in names:
            name = part
        else:
            return None
        if name not in selected:
            selected.append(name)
    return selected


def import_file(session):
    path = ask_path("请输入 Excel 文件路径（.xlsx/.xls）: ")
    try:
        names = io_utils.get_sheet_names(path)
    except Exception as exc:
        print(f"导入失败：{exc}")
        return
    print(f"共检测到 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    while True:
        raw = ask("请选择工作表（编号或名称，多个用逗号分隔，输入 all 批量导入全部）: ")
        selected = parse_sheet_selection(raw, names)
        if selected:
            break
        print("工作表选择无效，请重新输入。")
    try:
        datasets = io_utils.read_sheets(path, selected)
    except Exception as exc:
        print(f"读取工作表失败：{exc}")
        return
    session.load_datasets(path, datasets)
    print(f"导入成功，已加载 {len(datasets)} 个工作表，当前工作表：{session.active_name}")
    session.add_history("数据导入", f"{os.path.basename(path)}：{', '.join(selected)}")
    print_metadata(session)


def op_preview(session):
    if not require_data(session):
        return
    n = ask_int("请输入预览行数（1~1000）", 1, 1000, default=10)
    df = session.active_df()
    print(f"\n数据预览（前 {n} 行）：")
    show_df(io_utils.preview(df, n), n)


def op_switch_sheet(session):
    if not require_data(session):
        return
    names = list(session.datasets.keys())
    items = [(str(i), name) for i, name in enumerate(names, 1)] + [("0", "取消")]
    key = choose("切换当前工作表", items)
    if key == "0":
        return
    session.switch_active(names[int(key) - 1])
    print(f"已切换到工作表：{session.active_name}")


def menu_import(session):
    while True:
        key = choose("数据导入", [
            ("1", "选择Excel文件并导入（支持单个或批量导入工作表）"),
            ("2", "查看当前数据元信息"),
            ("3", "数据预览"),
            ("4", "切换当前工作表"),
            ("0", "返回主菜单"),
        ])
        if key == "0":
            return
        if key == "1":
            import_file(session)
        elif key == "2":
            if require_data(session):
                print_metadata(session)
        elif key == "3":
            op_preview(session)
        elif key == "4":
            op_switch_sheet(session)


# ---------------- 数据格式操作 ----------------
def op_row_to_column(session):
    if not require_data(session):
        return
    df = session.active_df()
    key_col = ask_column(df, "请选择聚合键字段（序号或名称）")
    value_col = ask_column(df, "请选择值字段")
    label_col = ask_column(df, "请选择标签字段（可直接回车跳过）", allow_empty=True)
    delimiter = choose_delimiter()
    connector = ask_text("请输入标签与值之间的连接符（可直接回车为空）: ") if label_col else ""
    prefix = ask_text("请输入每项的前缀文本（可直接回车为空）: ")
    suffix = ask_text("请输入每项的后缀文本（可直接回车为空）: ")
    quote = choose_quote()
    result = transform.row_to_column(df, key_col, value_col, label_col, delimiter,
                                     connector, prefix, suffix, quote)
    desc = f"键={key_col}, 值={value_col}, 标签={label_col}, 分隔符={delimiter!r}, 标记={quote}"
    commit_result(session, "行转列", desc, result)


def op_column_to_row(session):
    if not require_data(session):
        return
    df = session.active_df()
    cols = ask_columns(df, "请选择需要逐行拼接的字段")
    delimiter = choose_delimiter()
    with_label = ask_yes_no("是否在每个值前添加字段名标签？(y/n): ")
    connector = ask_text("请输入字段名与值之间的连接符（可直接回车为空）: ") if with_label else ""
    prefix = ask_text("请输入每项的前缀文本（可直接回车为空）: ")
    suffix = ask_text("请输入每项的后缀文本（可直接回车为空）: ")
    quote = choose_quote()
    result = transform.column_to_row(df, cols, delimiter, connector, prefix, suffix,
                                     quote, with_label)
    desc = f"字段={cols}, 分隔符={delimiter!r}, 标记={quote}"
    commit_result(session, "列转行", desc, result)


def op_enum_replace(session):
    if not require_data(session):
        return
    df = session.active_df()
    cols = ask_columns(df, "请选择需要替换枚举值的字段")
    path = ask_path("请输入映射表路径（第一列为原值，第二列为新值，支持 csv/xlsx/xls）: ")
    try:
        mapping = fmt.load_mapping_file(path)
    except Exception as exc:
        print(f"映射表读取失败：{exc}")
        return
    result = fmt.replace_enum_values(df, cols, mapping)
    rule = {"type": "enum", "columns": cols, "mapping": mapping}
    commit_result(session, "枚举值替换", f"字段={cols}, 映射条目={len(mapping)}", result, rule)


def op_numeric_format(session):
    if not require_data(session):
        return
    df = session.active_df()
    cols = ask_columns(df, "请选择需要格式化的数值字段", numeric=True)
    key = choose("数值格式化方式", [("1", "保留指定小数位数"), ("2", "百分比"), ("3", "科学计数法")])
    mode = NUMERIC_KEYS[key]
    decimals = ask_int("请输入小数位数（0~10）", 0, 10, default=2)
    result = fmt.format_numeric(df, cols, mode, decimals)
    rule = {"type": "numeric", "columns": cols, "mode": mode, "decimals": decimals}
    commit_result(session, "数值格式化", f"字段={cols}, 方式={mode}, 小数位={decimals}", result, rule)


def op_date_format(session):
    if not require_data(session):
        return
    df = session.active_df()
    cols = ask_columns(df, "请选择日期字段")
    key = choose("日期输出格式", [
        ("1", "YYYY-MM-DD"),
        ("2", "YYYY/MM/DD"),
        ("3", "YYYY年MM月DD日"),
        ("4", "YYYYMMDD"),
        ("5", "自定义格式"),
    ])
    date_fmt = ask_custom_date_format() if key == "5" else fmt.DATE_FORMATS[key]
    result = fmt.standardize_dates(df, cols, date_fmt)
    rule = {"type": "date", "columns": cols, "fmt": date_fmt}
    commit_result(session, "日期标准化", f"字段={cols}, 格式={date_fmt}", result, rule)


def op_string_process(session):
    if not require_data(session):
        return
    df = session.active_df()
    cols = ask_columns(df, "请选择需要处理的字符串字段")
    key = choose("字符串处理方式", [
        ("1", "转大写"),
        ("2", "转小写"),
        ("3", "首字母大写"),
        ("4", "去除首尾空格"),
        ("5", "去除所有空白字符"),
        ("6", "过滤特殊字符（保留文字、数字与空格）"),
    ])
    mode = STRING_KEYS[key]
    result = fmt.process_strings(df, cols, mode)
    rule = {"type": "string", "columns": cols, "mode": mode}
    commit_result(session, "字符串处理", f"字段={cols}, 方式={mode}", result, rule)


def menu_format(session):
    handlers = {
        "1": op_row_to_column,
        "2": op_column_to_row,
        "3": op_enum_replace,
        "4": op_numeric_format,
        "5": op_date_format,
        "6": op_string_process,
    }
    while True:
        key = choose("数据格式操作", [
            ("1", "行转列（按键聚合并拼接）"),
            ("2", "列转行（逐行拼接）"),
            ("3", "枚举值替换"),
            ("4", "数值格式化"),
            ("5", "日期标准化"),
            ("6", "字符串处理"),
            ("0", "返回主菜单"),
        ])
        if key == "0":
            return
        handlers[key](session)


# ---------------- 数据内容清洗 ----------------
def op_missing_stats(session):
    if not require_data(session):
        return
    field_df, record = dp.missing_summary(session.active_df())
    field_df["缺失比例"] = field_df["缺失比例"].map(lambda v: f"{v:.2%}")
    print("\n字段级缺失统计：")
    print(field_df.to_string(index=False))
    print("\n记录级缺失统计：")
    for key, value in record.items():
        if key == "记录缺失比例":
            print(f"  {key}: {value:.2%}")
        else:
            print(f"  {key}: {value}")
    session.add_history("缺失值统计", f"含缺失记录={record['含缺失值记录数']}")


def op_missing_delete(session):
    if not require_data(session):
        return
    df = session.active_df()
    key = choose("删除规则", [
        ("1", "任一字段缺失即删除该行"),
        ("2", "所有字段均缺失时才删除该行"),
    ])
    how = "any" if key == "1" else "all"
    cols = None
    if ask_yes_no("是否仅针对指定字段判断？(y/n): "):
        cols = ask_columns(df, "请选择判断缺失的字段")
    result = dp.delete_missing(df, cols, how)
    desc = f"模式={how}, 字段={cols if cols else '全部'}, 删除行数={len(df) - len(result)}"
    commit_result(session, "缺失值删除", desc, result)


def op_missing_fill(session):
    if not require_data(session):
        return
    df = session.active_df()
    col = ask_column(df, "请选择需要填充缺失值的字段")
    key = choose("填充方法", [
        ("1", "均值（数值型）"),
        ("2", "中位数（数值型）"),
        ("3", "众数"),
        ("4", "前向填充"),
        ("5", "后向填充"),
        ("6", "零值填充（数值型）"),
    ])
    method = FILL_KEYS[key]
    try:
        result = dp.handle_missing_values_fill(df, col, method)
    except (ValueError, KeyError) as exc:
        print(f"填充失败：{exc}")
        return
    commit_result(session, "缺失值填充", f"字段={col}, 方法={method}", result)


def op_iqr_detect(session):
    if not require_data(session):
        return
    df = session.active_df()
    col = ask_column(df, "请选择数值型字段进行 IQR 异常值检测", numeric=True)
    try:
        lower, upper = analysis.iqr_bounds(df[col])
        outliers = analysis.detect_outliers_iqr(df, col)
    except (ValueError, KeyError) as exc:
        print(f"检测失败：{exc}")
        return
    print(f"\n字段「{col}」IQR 边界：下界 = {_fmt_num(lower)}，上界 = {_fmt_num(upper)}")
    print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / len(df):.2%}）" if len(df) else "无数据")
    if len(outliers):
        print("异常值记录（前20行）：")
        show_df(outliers, 20)
    session.add_history("异常值检测(IQR)", f"字段={col}, 异常数={len(outliers)}", outliers)


def op_outlier_handle(session):
    if not require_data(session):
        return
    df = session.active_df()
    col = ask_column(df, "请选择需要处理异常值的数值型字段", numeric=True)
    key = choose("异常值处理方式", [
        ("1", "标记异常值（新增标记列）"),
        ("2", "截断替换为 IQR 边界值"),
        ("3", "替换为缺失值"),
    ])
    action = OUTLIER_KEYS[key]
    try:
        result = dp.handle_outliers(df, col, action)
    except (ValueError, KeyError) as exc:
        print(f"处理失败：{exc}")
        return
    commit_result(session, "异常值处理", f"字段={col}, 方式={action}", result)


def op_zscore(session):
    if not require_data(session):
        return
    df = session.active_df()
    col = ask_column(df, "请选择需要 Z-score 标准化的数值型字段", numeric=True)
    try:
        result = dp.zscore_normalize(df, col)
    except ValueError as exc:
        print(f"标准化失败：{exc}")
        return
    commit_result(session, "Z-score标准化", f"字段={col}（新增 {col}_zscore 列）", result)


def menu_clean(session):
    handlers = {
        "1": op_missing_stats,
        "2": op_missing_delete,
        "3": op_missing_fill,
        "4": op_iqr_detect,
        "5": op_outlier_handle,
        "6": op_zscore,
    }
    while True:
        key = choose("数据内容清洗", [
            ("1", "缺失值统计（字段与记录维度）"),
            ("2", "缺失值删除"),
            ("3", "缺失值填充"),
            ("4", "异常值检测（IQR）"),
            ("5", "异常值处理（标记或替换）"),
            ("6", "Z-score 标准化"),
            ("0", "返回主菜单"),
        ])
        if key == "0":
            return
        handlers[key](session)


# ---------------- 统计分析 ----------------
def op_descriptive(session):
    if not require_data(session):
        return
    df = session.active_df()
    col = ask_column(df, "请选择需要统计的字段")
    try:
        stats = analysis.get_descriptive_stats(df, col)
    except (ValueError, KeyError) as exc:
        print(f"统计失败：{exc}")
        return
    print_stats(col, stats)
    session.add_history("描述性统计", f"字段={col}", stats)


def op_frequency(session):
    if not require_data(session):
        return
    df = session.active_df()
    col = ask_column(df, "请选择数值型字段", numeric=True)
    key = choose("分箱方式", [("1", "等宽分箱"), ("2", "等频分箱")])
    method = "equal_width" if key == "1" else "equal_freq"
    bins = ask_int("请输入分箱数（2~100）", 2, 100, default=10)
    try:
        table = analysis.frequency_distribution(df, col, bins, method)
    except ValueError as exc:
        print(f"分箱失败：{exc}")
        return
    print(f"\n字段「{col}」频数分布（{method}，{bins} 箱）：")
    show_df(table, 100)
    session.add_history("频数分布", f"字段={col}, 方式={method}, 箱数={bins}", table)


def op_correlation(session):
    if not require_data(session):
        return
    df = session.active_df()
    cols = ask_columns(df, "请选择至少两个数值型字段", numeric=True)
    if len(cols) < 2:
        print("计算相关系数至少需要两个数值型字段。")
        return
    key = choose("相关系数方法", [("1", "Pearson"), ("2", "Spearman")])
    method = "pearson" if key == "1" else "spearman"
    try:
        corr = analysis.correlation_matrix(df, cols, method)
    except ValueError as exc:
        print(f"计算失败：{exc}")
        return
    print(f"\n{method} 相关系数矩阵：")
    print(corr.round(4).to_string())
    session.add_history("相关系数", f"字段={cols}, 方法={method}", corr)


def menu_stats(session):
    handlers = {
        "1": op_descriptive,
        "2": op_frequency,
        "3": op_correlation,
    }
    while True:
        key = choose("统计分析", [
            ("1", "描述性统计"),
            ("2", "数据分布分析（频数分布表）"),
            ("3", "字段相关系数"),
            ("0", "返回主菜单"),
        ])
        if key == "0":
            return
        handlers[key](session)


# ---------------- 数据拆分与导出 ----------------
def op_preview_split(session):
    if not require_data(session):
        return
    df = session.active_df()
    col = ask_column(df, "请选择用于拆分的分类字段")
    groups, renamed = export.split_by_column(df, col)
    print(f"\n按「{col}」拆分，共 {len(groups)} 个分组：")
    for name, part in groups.items():
        print(f"  工作表「{name}」：{len(part)} 行")
    if renamed:
        print("以下取值因不符合工作表命名规则已被修正：")
        for raw, name in renamed:
            print(f"  {raw!r} -> {name!r}")


def op_export_split(session):
    if not require_data(session):
        return
    df = session.active_df()
    col = ask_column(df, "请选择用于拆分的分类字段")
    groups, renamed = export.split_by_column(df, col)
    print(f"按「{col}」拆分，共 {len(groups)} 个分组。")
    if renamed:
        print("以下取值因不符合工作表命名规则已被修正：")
        for raw, name in renamed:
            print(f"  {raw!r} -> {name!r}")
    key = choose("导出方式", [
        ("1", "每个取值输出一个独立 Excel 文件"),
        ("2", "所有取值输出为一个 Excel 文件的多个工作表"),
    ])
    mode = "separate" if key == "1" else "single"
    output_dir = ask_text("请输入输出目录（直接回车为 output）: ", default="output")
    base_name = "split_result"
    if mode == "single":
        base_name = ask_text("请输入输出文件名（直接回车为 split_result）: ", default="split_result")
    rules = None
    if session.format_rules:
        if ask_yes_no("是否应用已配置的格式化规则？(y/n): "):
            rules = list(session.format_rules)
    else:
        print("当前没有已配置的格式化规则，将直接导出原始数据。")
    try:
        paths = export.export_split(groups, output_dir, mode, base_name, rules)
    except (OSError, ValueError) as exc:
        print(f"导出失败：{exc}")
        return
    print("导出完成，生成文件：")
    for path in paths:
        print(f"  {os.path.abspath(path)}")
    session.add_history("数据拆分导出", f"字段={col}, 模式={mode}, 文件数={len(paths)}")


def manage_rules(session):
    while True:
        rules = session.format_rules
        print("\n当前导出格式化规则：")
        if not rules:
            print("  （无）")
        for i, rule in enumerate(rules, 1):
            print(f"  {i}. {fmt.describe_rule(rule)}")
        key = choose("格式化规则管理", [
            ("1", "删除指定规则"),
            ("2", "清空全部规则"),
            ("0", "返回"),
        ])
        if key == "0":
            return
        if key == "2":
            rules.clear()
            print("已清空全部规则。")
        elif key == "1":
            if not rules:
                print("当前没有可删除的规则。")
                continue
            index = ask_int("请输入要删除的规则序号", 1, len(rules))
            removed = rules.pop(index - 1)
            print(f"已删除规则：{fmt.describe_rule(removed)}")


def menu_export(session):
    handlers = {
        "1": op_preview_split,
        "2": op_export_split,
        "3": manage_rules,
    }
    while True:
        key = choose("数据拆分与导出", [
            ("1", "按字段拆分预览"),
            ("2", "拆分并导出 Excel"),
            ("3", "管理导出格式化规则"),
            ("0", "返回主菜单"),
        ])
        if key == "0":
            return
        handlers[key](session)


# ---------------- 操作历史 ----------------
def menu_history(session):
    while True:
        key = choose("操作历史", [
            ("1", "查看历史记录列表"),
            ("2", "查看某条历史结果"),
            ("3", "保存历史结果到文件"),
            ("4", "从文件加载历史记录"),
            ("5", "清空历史记录"),
            ("0", "返回主菜单"),
        ])
        if key == "0":
            return
        if key == "1":
            if not session.history:
                print("暂无历史记录。")
                continue
            for record in session.history:
                print(f"  {record['序号']}. [{record['时间']}] {record['操作']} - {record['说明']}")
        elif key == "2":
            if not session.history:
                print("暂无历史记录。")
                continue
            index = ask_int("请输入历史记录序号", 1, len(session.history))
            try:
                record = session.get_record(index)
            except KeyError as exc:
                print(exc)
                continue
            print(f"[{record['时间']}] {record['操作']} - {record['说明']}")
            if record["结果"] is None:
                print("该记录无结果数据。")
            else:
                show_df(record["结果"], 30)
        elif key == "3":
            if not session.history:
                print("暂无历史记录可保存。")
                continue
            path = ask_text("请输入保存路径（直接回车为 history.pkl）: ", default="history.pkl")
            try:
                count = session.save_history(path)
                print(f"已保存 {count} 条历史记录到 {os.path.abspath(path)}")
            except OSError as exc:
                print(f"保存失败：{exc}")
        elif key == "4":
            path = ask_path("请输入历史记录文件路径: ")
            try:
                count = session.load_history(path)
                print(f"已加载 {count} 条历史记录。")
            except Exception as exc:
                print(f"加载失败：{exc}")
        elif key == "5":
            if ask_yes_no("确认清空全部历史记录？(y/n): "):
                session.history.clear()
                print("历史记录已清空。")


MENU_HANDLERS = {
    "1": menu_import,
    "2": menu_format,
    "3": menu_clean,
    "4": menu_stats,
    "5": menu_export,
    "6": menu_history,
}


def run():
    session = Session()
    print("欢迎使用命令行数据预处理与分析工具")
    current = "main"
    while True:
        try:
            if current == "main":
                choice = choose("主菜单", MAIN_ITEMS + [("0", "退出程序")])
                if choice == "0":
                    break
                current = choice
            else:
                MENU_HANDLERS[current](session)
                current = "main"
        except Navigate as nav:
            current = nav.target
        except (KeyboardInterrupt, EOFError):
            print("\n程序已退出。")
            break
    print("再见！")
</parser_error>
