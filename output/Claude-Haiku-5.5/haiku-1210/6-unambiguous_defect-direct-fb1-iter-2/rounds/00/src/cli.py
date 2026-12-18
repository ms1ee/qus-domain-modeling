"""命令行交互界面：菜单导航、输入校验（中文提示）与各功能流程。"""

import os
from datetime import datetime

import pandas as pd

from analysis import (
    CORRELATION_METHODS,
    HANDLE_METHODS,
    correlation_matrix,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
    handle_outliers,
    iqr_bounds,
    zscore_standardize,
)
from data_importer import (
    TYPE_LABELS,
    build_metadata,
    infer_field_type,
    list_sheet_names,
    preview_data,
    read_sheets,
    validate_excel_path,
)
from data_processor import (
    DATE_FORMAT_PRESETS,
    DATE_FORMAT_VALUES,
    DELIMITER_OPTIONS,
    FILL_METHODS,
    NUMERIC_FORMAT_MODES,
    QUOTE_MODES,
    RULE_TYPES,
    STRING_MODES,
    apply_format_rules,
    column_to_row,
    delete_missing,
    detect_delimiter,
    handle_missing_values_fill,
    load_mapping_table,
    missing_statistics,
    row_to_column_join,
    row_to_column_wide,
)
from exporter import export_csv_batch, export_split_excel, split_by_column
from session import Session

CONNECTOR_ALIASES = {"空格": " ", "逗号": ",", "分号": ";", "制表符": "\t", "换行": "\n"}


class BackToMain(Exception):
    """用户在输入中输入 m 时抛出，用于返回主菜单。"""


# ---------------------------------------------------------------------------
# 基础输入与输出工具
# ---------------------------------------------------------------------------

def print_title(text):
    print("\n" + "=" * 60)
    print(f" {text}")
    print("=" * 60)


def ask_text(prompt, default=None, required=True):
    suffix = f"（默认：{default}）" if default not in (None, "") else ""
    while True:
        text = input(f"{prompt}{suffix}：").strip()
        if text.lower() == "m":
            raise BackToMain()
        if text == "":
            if default is not None:
                return str(default)
            if required:
                print("输入不能为空，请重新输入。")
                continue
            return ""
        return text


def ask_int(prompt, default=None, minimum=None, maximum=None):
    while True:
        raw = ask_text(prompt, default=None if default is None else str(default))
        try:
            value = int(raw)
        except ValueError:
            print("请输入有效的整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入值不能小于 {minimum}，请重新输入。")
            continue
        if maximum is not None and value > maximum:
            print(f"输入值不能大于 {maximum}，请重新输入。")
            continue
        return value


def ask_float(prompt, default=None, minimum=None):
    while True:
        raw = ask_text(prompt, default=None if default is None else str(default))
        try:
            value = float(raw)
        except ValueError:
            print("请输入有效的数字。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入值不能小于 {minimum}，请重新输入。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    hint = "Y/n" if default else "y/N"
    while True:
        raw = ask_text(f"{prompt} ({hint})", default="", required=False).lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_option(prompt, options, default=None):
    """显示编号选项，返回所选选项的代码（options 为 {代码: 标签} 字典）。"""
    items = list(options.items())
    print(prompt)
    for index, (_, label) in enumerate(items, 1):
        print(f"  {index}. {label}")
    default_text = None
    if default is not None and default in options:
        default_text = str(list(options).index(default) + 1)
    while True:
        raw = ask_text("请输入选项编号", default=default_text)
        if raw.isdigit() and 1 <= int(raw) <= len(items):
            return items[int(raw) - 1][0]
        if raw in options:
            return raw
        print("输入无效，请输入列表中的选项编号。")


def resolve_column(df, raw):
    """将用户输入（序号或字段名）解析为字段名，失败返回 None。"""
    columns = list(df.columns)
    text = str(raw).strip()
    if text.isdigit() and 1 <= int(text) <= len(columns):
        return columns[int(text) - 1]
    matches = [c for c in columns if str(c) == text]
    return matches[0] if matches else None


def ask_column(df, prompt, numeric=False, default=None):
    columns = list(df.columns)
    print("可选字段：")
    for index, column in enumerate(columns, 1):
        label = TYPE_LABELS[infer_field_type(df[column])]
        print(f"  {index}. {column} [{label}]")
    while True:
        raw = ask_text(prompt, default=default)
        column = resolve_column(df, raw)
        if column is None:
            print("字段不存在，请输入字段序号或字段名。")
            continue
        if numeric and infer_field_type(df[column]) != "numerical":
            print("该字段不是数值型字段，请重新选择。")
            continue
        return column


def ask_columns(df, prompt, numeric=False):
    while True:
        raw = ask_text(prompt)
        tokens = [t.strip() for t in raw.replace("，", ",").split(",") if t.strip()]
        selected = []
        error = None
        for token in tokens:
            column = resolve_column(df, token)
            if column is None:
                error = f"字段不存在：{token}"
                break
            if numeric and infer_field_type(df[column]) != "numerical":
                error = f"字段不是数值型：{column}"
                break
            if column not in selected:
                selected.append(column)
        if error:
            print(error + "，请重新输入。")
            continue
        if not selected:
            print("请至少选择一个字段。")
            continue
        return selected


def numeric_view(df, column):
    """返回一个副本，将指定字段转换为数值类型（用于对象型数值字段）。"""
    view = df.copy()
    view[column] = pd.to_numeric(view[column], errors="coerce")
    return view


def require_data(session):
    return session.current_df


def show_metadata(df):
    print_title("数据元数据")
    print(f"记录数：{len(df)}    字段数：{df.shape[1]}")
    print(build_metadata(df).to_string(index=False))


def show_frame(df, rows=10):
    print(f"（共 {len(df)} 行，以下显示前 {min(rows, len(df))} 行）")
    print(preview_data(df, rows).to_string(index=False))


def finish_operation(session, operation, result, detail):
    """统一的结果收尾流程：预览、可选替换当前数据集、记录历史并保存结果。"""
    print_title(f"{operation} 结果预览")
    show_frame(result)
    if ask_yes_no("是否用该结果替换当前数据集？", default=False):
        session.replace_current(result)
        print("已更新当前数据集。")
    entry = session.add_history(operation, detail, result)
    print(f"已记录历史编号 {entry['编号']}，结果文件：{entry['结果文件']}")


def run_submenu(session, title, actions):
    """运行子菜单。返回 None（返回主菜单）或目标主菜单编号（直接切换功能）。"""
    while True:
        print_title(title)
        for index, (label, _) in enumerate(actions, 1):
            print(f"  {index}. {label}")
        print("  0. 返回主菜单")
        print("  提示：输入 m 返回主菜单；输入 @编号 可直接切换到其他功能（如 @3）")
        raw = input("请选择操作：").strip()
        if raw in ("0", "m", "M"):
            return None
        if raw.startswith("@"):
            target = raw[1:].strip()
            if target in MAIN_MENU:
                return target
            print("无效的功能编号，请重新输入。")
            continue
        if not raw.isdigit() or not 1 <= int(raw) <= len(actions):
            print("无效的选项，请输入菜单中的编号。")
            continue
        _, action = actions[int(raw) - 1]
        try:
            action(session)
        except BackToMain:
            return None
        except (KeyboardInterrupt, EOFError):
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")


# ---------------------------------------------------------------------------
# 1. 数据导入
# ---------------------------------------------------------------------------

def parse_sheet_selection(text, names):
    text = text.strip().lower()
    if text == "all":
        return list(names)
    chosen = []
    for token in text.replace("，", ",").replace(",", " ").split():
        if not token.isdigit():
            raise ValueError(f"无效的工作表序号：{token}")
        index = int(token)
        if not 1 <= index <= len(names):
            raise ValueError(f"工作表序号超出范围：{token}")
        if names[index - 1] not in chosen:
            chosen.append(names[index - 1])
    if not chosen:
        raise ValueError("未选择任何工作表。")
    return chosen


def action_import_file(session):
    path = ask_text("请输入Excel文件路径（.xlsx/.xls）")
    full_path = validate_excel_path(path)
    names = list_sheet_names(full_path)
    if not names:
        raise ValueError("该文件中没有工作表。")
    print_title("工作表列表（共 {} 个）".format(len(names)))
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    text = ask_text("请输入要导入的工作表序号（多个用逗号分隔，输入 all 导入全部）", default="1")
    selected = parse_sheet_selection(text, names)
    frames = read_sheets(full_path, selected)
    session.load_datasets(full_path, frames, selected[0])
    print(f"成功导入 {len(frames)} 个工作表：{', '.join(selected)}")
    print(f"当前工作表：{session.current_name}")
    show_metadata(session.current_df)


def action_metadata(session):
    show_metadata(require_data(session))


def action_preview(session):
    df = require_data(session)
    rows = ask_int("请输入预览行数", default=5, minimum=1, maximum=1000)
    show_frame(df, rows)


def action_list_datasets(session):
    if not session.datasets:
        print("当前没有已导入的数据集。")
        return
    print_title("已导入的数据集")
    for name in session.datasets:
        marker = " (当前)" if name == session.current_name else ""
        print(f"  - {name}{marker}  [{len(session.datasets[name])} 行 x {session.datasets[name].shape[1]} 列]")


def action_switch_sheet(session):
    require_data(session)
    names = list(session.datasets)
    print_title("切换当前工作表")
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    index = ask_int("请输入要切换的工作表序号", minimum=1, maximum=len(names))
    session.set_current(names[index - 1])
    print(f"已切换到：{session.current_name}")


def import_menu(session):
    return run_submenu(session, "数据导入", [
        ("导入Excel文件（单个或多个工作表）", action_import_file),
        ("查看当前数据集元数据", action_metadata),
        ("数据预览", action_preview),
        ("切换当前工作表", action_switch_sheet),
        ("查看已导入的数据集", action_list_datasets),
    ])


# ---------------------------------------------------------------------------
# 2. 数据格式操作
# ---------------------------------------------------------------------------

def action_row_to_column(session):
    df = require_data(session)
    key = ask_column(df, "请选择聚合关键字段（键）")
    value = ask_column(df, "请选择需要转换的值字段")
    if key == value:
        raise ValueError("键字段与值字段不能相同。")
    mode = ask_option("请选择转换方式", {
        "join": "连接合并（同一键的值合并为一个单元格）",
        "wide": "透视展开（同一键的值展开为多列）",
    }, default="join")
    if mode == "join":
        raw_connector = ask_text("请输入中间连接符（如 , ; 空格，可输入 逗号/分号/空格/制表符，回车为无）",
                                 default="", required=False)
        connector = CONNECTOR_ALIASES.get(raw_connector, raw_connector)
        prefix = ask_text("请输入前缀文本（可留空）", default="", required=False)
        suffix = ask_text("请输入后缀文本（可留空）", default="", required=False)
        result = row_to_column_join(df, key, value, connector, prefix, suffix)
    else:
        result = row_to_column_wide(df, key, value)
    finish_operation(session, "行转列", result, f"键={key}，值={value}，方式={mode}")


def action_column_to_row(session):
    df = require_data(session)
    column = ask_column(df, "请选择需要按行拆分的字段")
    detected = detect_delimiter(df[column])
    auto_label = (f"自动识别（检测结果：{DELIMITER_OPTIONS[detected]}）"
                  if detected else "自动识别（未检测到分隔符，默认逗号）")
    options = {"auto": auto_label}
    options.update(DELIMITER_OPTIONS)
    choice = ask_option("请选择分隔符", options, default="auto")
    delimiter = None if choice == "auto" else choice
    raw_connector = ask_text("请输入中间连接符（插入在前缀与内容之间，回车为无）",
                             default="", required=False)
    connector = CONNECTOR_ALIASES.get(raw_connector, raw_connector)
    prefix = ask_text("请输入前缀文本（可留空）", default="", required=False)
    suffix = ask_text("请输入后缀文本（可留空）", default="", required=False)
    quote_mode = ask_option("请选择文本标记（引号）模式", QUOTE_MODES, default="none")
    result = column_to_row(df, column, delimiter, prefix, suffix, connector, quote_mode)
    delimiter_label = DELIMITER_OPTIONS.get(delimiter, "自动") if delimiter else "自动"
    finish_operation(session, "列转行", result,
                     f"字段={column}，分隔符={delimiter_label}，引号模式={QUOTE_MODES[quote_mode]}")


def collect_rule(kind, df):
    """交互式收集格式规则参数，返回规则字典。"""
    if kind == "enum":
        column = ask_column(df, "请选择需要替换的字段")
        path = ask_text("请输入映射文件路径（csv/xlsx，第一列原值，第二列新值）")
        mapping = load_mapping_table(path.strip().strip('"'))
        keep = ask_yes_no("未匹配到映射的值是否保留原值？", default=True)
        print(f"已加载映射关系 {len(mapping)} 条。")
        return {"type": "enum", "column": column, "mapping": mapping, "keep_unmatched": keep}
    if kind == "numeric":
        column = ask_column(df, "请选择需要格式化的数值字段", numeric=True)
        mode = ask_option("请选择数值格式", NUMERIC_FORMAT_MODES, default="fixed")
        decimals = ask_int("请输入小数位数", default=2, minimum=0, maximum=10)
        return {"type": "numeric", "column": column, "mode": mode, "decimals": decimals}
    if kind == "date":
        column = ask_column(df, "请选择需要标准化的日期字段")
        options = dict(DATE_FORMAT_PRESETS)
        options["custom"] = "自定义格式"
        choice = ask_option("请选择日期输出格式", options, default="iso_date")
        if choice == "custom":
            fmt = ask_text("请输入自定义格式（如 %Y/%m/%d %H:%M）")
            try:
                datetime(2000, 1, 1).strftime(fmt)
            except ValueError as exc:
                raise ValueError("无效的日期格式。") from exc
        else:
            fmt = DATE_FORMAT_VALUES[choice]
        return {"type": "date", "column": column, "fmt": fmt}
    if kind == "string":
        column = ask_column(df, "请选择需要处理的字符串字段")
        mode = ask_option("请选择字符串处理方式", STRING_MODES, default="trim")
        return {"type": "string", "column": column, "mode": mode}
    raise ValueError(f"未知的规则类型：{kind}")


def describe_rule(rule):
    kind = rule["type"]
    text = f"{RULE_TYPES[kind]}：字段={rule['column']}"
    if kind == "enum":
        text += f"，映射{len(rule['mapping'])}条，未匹配{'保留' if rule['keep_unmatched'] else '置空'}"
    elif kind == "numeric":
        text += f"，{NUMERIC_FORMAT_MODES[rule['mode']]}，小数位={rule['decimals']}"
    elif kind == "date":
        text += f"，格式={rule['fmt']}"
    elif kind == "string":
        text += f"，{STRING_MODES[rule['mode']]}"
    return text


def action_format_rule(session, kind):
    df = require_data(session)
    rule = collect_rule(kind, df)
    result = apply_format_rules(df, [rule])
    finish_operation(session, RULE_TYPES[kind], result, describe_rule(rule))
    if ask_yes_no("是否将该规则保存为导出格式规则（拆分导出时可应用）？", default=False):
        session.format_rules.append(rule)
        print("已添加到导出格式规则。")


def action_manage_rules(session):
    if not session.format_rules:
        print("当前没有导出格式规则。")
        return
    print_title("导出格式规则")
    for index, rule in enumerate(session.format_rules, 1):
        print(f"  {index}. {describe_rule(rule)}")
    choice = ask_option("请选择操作", {"delete": "删除指定规则", "clear": "清空全部规则", "back": "返回"},
                        default="back")
    if choice == "delete":
        index = ask_int("请输入要删除的规则编号", minimum=1, maximum=len(session.format_rules))
        removed = session.format_rules.pop(index - 1)
        print(f"已删除规则：{describe_rule(removed)}")
    elif choice == "clear":
        session.format_rules.clear()
        print("已清空全部导出格式规则。")


def format_menu(session):
    return run_submenu(session, "数据格式操作", [
        ("行转列（键聚合/透视展开）", action_row_to_column),
        ("列转行（按分隔符逐行拆分）", action_column_to_row),
        ("枚举值替换（映射表）", lambda s: action_format_rule(s, "enum")),
        ("数值格式化（小数位/百分比/科学计数法）", lambda s: action_format_rule(s, "numeric")),
        ("日期标准化（ISO 8601/自定义格式）", lambda s: action_format_rule(s, "date")),
        ("字符串处理（大小写/空格/特殊字符）", lambda s: action_format_rule(s, "string")),
        ("管理导出格式规则", action_manage_rules),
    ])


# ---------------------------------------------------------------------------
# 3. 数据内容清洗
# ---------------------------------------------------------------------------

def action_missing_stats(session):
    df = require_data(session)
    stats = missing_statistics(df)
    field_table = stats["field"].copy()
    field_table["缺失比例"] = field_table["缺失比例"].map(lambda r: f"{r:.2%}")
    print_title("字段维度缺失统计")
    print(field_table.to_string(index=False))
    print_title("记录维度缺失统计")
    record = stats["record"]
    for key, value in record.items():
        if key == "含缺失值记录比例":
            print(f"  {key}：{value:.2%}")
        else:
            print(f"  {key}：{value}")
    session.add_history("缺失值统计", f"记录数={record['总记录数']}，含缺失记录={record['含缺失值记录数']}")


def action_delete_missing(session):
    df = require_data(session)
    if ask_yes_no("是否仅针对单个字段删除缺失值？", default=False):
        column = ask_column(df, "请选择字段")
    else:
        column = None
    how = ask_option("请选择删除方式", {
        "any": "任一字段缺失即删除该记录",
        "all": "全部字段缺失才删除该记录",
    }, default="any")
    result = delete_missing(df, column, how)
    scope = f"字段={column}" if column else "全部字段"
    finish_operation(session, "删除缺失值", result, f"范围={scope}，方式={how}，删除{len(df) - len(result)}行")


def action_fill_missing(session):
    df = require_data(session)
    column = ask_column(df, "请选择需要填充缺失值的字段")
    method = ask_option("请选择填充方式", FILL_METHODS, default="mean")
    result = handle_missing_values_fill(df, column, method)
    finish_operation(session, "缺失值填充", result, f"字段={column}，方式={FILL_METHODS[method]}")


def action_iqr_detect(session):
    df = require_data(session)
    column = ask_column(df, "请选择数值字段", numeric=True)
    view = numeric_view(df, column)
    lower, upper, q1, q3 = iqr_bounds(view[column])
    outliers = detect_outliers_iqr(view, column)
    print_title("IQR 异常值检测")
    print(f"  Q1={q1:.4f}  Q3={q3:.4f}  下界={lower:.4f}  上界={upper:.4f}")
    print(f"  异常值数量：{len(outliers)}")
    detail = f"字段={column}，异常值数量={len(outliers)}，范围=[{lower:.4f}, {upper:.4f}]"
    if outliers.empty:
        print("未检测到异常值。")
        session.add_history("IQR异常值检测", detail)
        return
    finish_operation(session, "IQR异常值检测", outliers, detail)


def action_zscore(session):
    df = require_data(session)
    column = ask_column(df, "请选择数值字段", numeric=True)
    threshold = ask_float("请输入Z-score异常阈值（通常为 3）", default=3.0, minimum=0.0)
    if threshold <= 0:
        raise ValueError("阈值必须大于 0。")
    result = zscore_standardize(numeric_view(df, column), column, threshold)
    finish_operation(session, "Z-score标准化", result, f"字段={column}，阈值={threshold}")


def action_handle_outliers(session):
    df = require_data(session)
    column = ask_column(df, "请选择数值字段", numeric=True)
    method = ask_option("请选择异常值处理方式", {
        "mark": "标记离群值（新增标记列）",
        "remove": "删除异常值所在记录",
        "clip": "截断至IQR上下界",
        "median": "替换为中位数",
    }, default="mark")
    if method not in HANDLE_METHODS:
        raise ValueError("不支持的处理方式。")
    result = handle_outliers(numeric_view(df, column), column, method)
    finish_operation(session, "异常值处理", result, f"字段={column}，方式={method}")


def cleaning_menu(session):
    return run_submenu(session, "数据内容清洗", [
        ("缺失值统计", action_missing_stats),
        ("删除缺失值", action_delete_missing),
        ("缺失值填充", action_fill_missing),
        ("IQR 异常值检测", action_iqr_detect),
        ("Z-score 标准化与异常标记", action_zscore),
        ("异常值处理（标记/删除/截断/替换）", action_handle_outliers),
    ])


# ---------------------------------------------------------------------------
# 4. 统计分析
# ---------------------------------------------------------------------------

def action_descriptive(session):
    df = require_data(session)
    column = ask_column(df, "请选择需要统计的字段")
    is_numeric = infer_field_type(df[column]) == "numerical"
    view = numeric_view(df, column) if is_numeric else df
    stats = get_descriptive_stats(view, column)
    print_title(f"描述性统计：{column}")
    if "mean" in stats:
        print(f"  均值：{stats['mean']:.4f}")
        print(f"  中位数：{stats['median']:.4f}")
        print(f"  标准差（样本）：{stats['std']:.4f}")
        print(f"  极差：{stats['range']:.4f}")
        print(f"  四分位数：25% = {stats['quartiles']['25%']:.4f}，75% = {stats['quartiles']['75%']:.4f}")
        detail = f"数值字段={column}，均值={stats['mean']:.4f}，标准差={stats['std']:.4f}"
    else:
        table = pd.DataFrame({
            "取值": [str(k) for k in stats["counts"]],
            "频数": list(stats["counts"].values()),
            "频率": [f"{stats['frequencies'][k]:.2%}" for k in stats["counts"]],
        })
        print(table.to_string(index=False))
        print(f"  众数：{', '.join(str(m) for m in stats['mode'])}")
        print(f"  唯一值数量：{stats['unique_count']}")
        detail = f"分类字段={column}，唯一值={stats['unique_count']}"
    session.add_history("描述性统计", detail)


def action_distribution(session):
    df = require_data(session)
    column = ask_column(df, "请选择数值字段", numeric=True)
    bins = ask_int("请输入区间数量", default=10, minimum=1, maximum=1000)
    method = ask_option("请选择分箱方式", {"width": "等宽分箱", "frequency": "等频分箱"}, default="width")
    table = frequency_distribution(numeric_view(df, column), column, bins, method)
    finish_operation(session, "频数分布", table, f"字段={column}，区间数={bins}，方式={method}")


def action_correlation(session):
    df = require_data(session)
    columns = ask_columns(df, "请输入参与计算的数值字段（用逗号分隔，至少两个）", numeric=True)
    method = ask_option("请选择相关系数方法", {"pearson": "Pearson（线性相关）",
                                             "spearman": "Spearman（秩相关）"}, default="pearson")
    if method not in CORRELATION_METHODS:
        raise ValueError("不支持的相关系数方法。")
    view = df.copy()
    for column in columns:
        view[column] = pd.to_numeric(view[column], errors="coerce")
    matrix = correlation_matrix(view, columns, method)
    print_title(f"相关系数矩阵（{method}）")
    print(matrix.round(4).to_string())
    result = matrix.reset_index().rename(columns={"index": "字段"})
    finish_operation(session, "相关系数", result, f"字段={','.join(map(str, columns))}，方法={method}")


def analysis_menu(session):
    return run_submenu(session, "统计分析", [
        ("描述性统计（数值/分类字段）", action_descriptive),
        ("数值字段频数分布（等宽/等频分箱）", action_distribution),
        ("字段间相关系数（Pearson/Spearman）", action_correlation),
    ])


# ---------------------------------------------------------------------------
# 5. 数据拆分与导出
# ---------------------------------------------------------------------------

def choose_groups(session, df):
    column = ask_column(df, "请选择用于拆分的分类字段")
    groups = split_by_column(df, column)
    print_title(f"拆分结果概览（字段：{column}，共 {len(groups)} 组）")
    for key, frame in groups.items():
        print(f"  {key}：{len(frame)} 行")
    if session.format_rules and ask_yes_no("是否应用已配置的导出格式规则？", default=True):
        groups = {key: apply_format_rules(frame, session.format_rules) for key, frame in groups.items()}
        print("已应用导出格式规则。")
    return column, groups


def action_export_excel(session):
    df = require_data(session)
    column, groups = choose_groups(session, df)
    default_path = os.path.join(session.output_dir, "拆分结果.xlsx")
    path = ask_text("请输入输出Excel文件路径", default=default_path)
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    mapping = export_split_excel(groups, path)
    print_title("导出完成")
    for sheet, original in mapping.items():
        print(f"  工作表 [{sheet}] <- 取值 {original}")
    print(f"文件位置：{os.path.abspath(path)}")
    session.add_history("拆分导出Excel", f"字段={column}，分组数={len(groups)}，文件={path}")


def action_export_csv(session):
    df = require_data(session)
    column, groups = choose_groups(session, df)
    directory = ask_text("请输入CSV输出目录", default=os.path.join(session.output_dir, "csv"))
    sep = ask_option("请选择CSV分隔符", {",": "逗号", ";": "分号", "\t": "制表符"}, default=",")
    paths = export_csv_batch(groups, directory, sep=sep, encoding="utf-8-sig")
    print_title("批量导出完成")
    for path in paths:
        print(f"  {path}")
    session.add_history("批量导出CSV", f"字段={column}，文件数={len(paths)}，目录={directory}")


def split_menu(session):
    return run_submenu(session, "数据拆分与导出", [
        ("按分类字段拆分并导出为Excel（多工作表）", action_export_excel),
        ("按分类字段拆分并批量导出为CSV", action_export_csv),
        ("管理导出格式规则", action_manage_rules),
    ])


# ---------------------------------------------------------------------------
# 6. 历史记录与状态管理
# ---------------------------------------------------------------------------

def choose_history(session):
    if not session.history:
        raise ValueError("暂无历史记录。")
    index = ask_int("请输入历史编号", minimum=1, maximum=len(session.history))
    return session.history[index - 1]


def action_history_list(session):
    if not session.history:
        print("暂无历史记录。")
        return
    table = pd.DataFrame(session.history)[["编号", "时间", "操作", "详情"]]
    print_title("操作历史记录")
    print(table.to_string(index=False))


def action_history_view(session):
    entry = choose_history(session)
    print_title(f"历史记录 {entry['编号']}：{entry['操作']}")
    print(f"时间：{entry['时间']}")
    print(f"详情：{entry['详情']}")
    if entry.get("结果文件"):
        print(f"结果文件：{entry['结果文件']}")
        rows = ask_int("请输入预览行数", default=10, minimum=1, maximum=1000)
        show_frame(session.load_result(entry), rows)


def action_history_load(session):
    entry = choose_history(session)
    df = session.load_result(entry)
    name = f"历史结果{entry['编号']}"
    session.add_dataset(name, df)
    print(f"已将历史结果载入为当前数据集：{name}（{len(df)} 行）")


def action_save_current(session):
    require_data(session)
    default_path = os.path.join(session.output_dir, "当前数据集.csv")
    path = ask_text("请输入保存路径（CSV）", default=default_path)
    saved = session.save_current(path)
    print(f"当前数据集已保存：{saved}")


def action_save_history(session):
    default_path = os.path.join(session.output_dir, "history.json")
    path = ask_text("请输入历史记录保存路径（JSON）", default=default_path)
    saved = session.save_history(path)
    print(f"历史记录已保存：{saved}")


def action_load_history(session):
    path = ask_text("请输入历史记录文件路径（JSON）")
    count = session.load_history(path.strip().strip('"'))
    print(f"已加载 {count} 条历史记录。")


def history_menu(session):
    return run_submenu(session, "历史记录与状态管理", [
        ("查看历史记录列表", action_history_list),
        ("查看某条记录及其结果预览", action_history_view),
        ("将历史结果载入为当前数据集", action_history_load),
        ("保存当前数据集为CSV", action_save_current),
        ("保存历史记录（JSON）", action_save_history),
        ("加载历史记录（JSON）", action_load_history),
    ])


# ---------------------------------------------------------------------------
# 主菜单
# ---------------------------------------------------------------------------

MAIN_MENU = {
    "1": ("数据导入", import_menu),
    "2": ("数据格式操作", format_menu),
    "3": ("数据内容清洗", cleaning_menu),
    "4": ("统计分析", analysis_menu),
    "5": ("数据拆分与导出", split_menu),
    "6": ("历史记录与状态管理", history_menu),
}


def print_main_menu():
    print_title("命令行数据预处理与分析工具")
    for code, (label, _) in MAIN_MENU.items():
        print(f"  {code}. {label}")
    print("  0. 退出程序")


def main():
    session = Session()
    print(f"结果输出目录：{session.output_dir}")
    pending = None
    try:
        while True:
            if pending is None:
                print_main_menu()
                choice = input("请选择功能编号：").strip()
                if choice == "0":
                    print("感谢使用，再见！")
                    break
                if choice not in MAIN_MENU:
                    print("无效的选项，请输入主菜单中的编号。")
                    continue
            else:
                choice = pending
                pending = None
            _, handler = MAIN_MENU[choice]
            try:
                pending = handler(session)
            except BackToMain:
                pending = None
            except Exception as exc:
                print(f"操作失败：{exc}")
                pending = None
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
