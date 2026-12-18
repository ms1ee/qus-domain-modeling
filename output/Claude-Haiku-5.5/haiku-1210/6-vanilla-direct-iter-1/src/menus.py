"""Interactive menus. Every menu function receives the shared Session object."""

import os

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

import analysis
import data_formatter as formatter
import data_loader as loader
import data_processor as processor
import data_transform as transform
import exporter
from cli_utils import (
    BackSignal,
    JumpSignal,
    ask,
    ask_choice,
    ask_float,
    ask_int,
    ask_nonempty,
    ask_yes_no,
)

MAX_PRINT_ROWS = 50
ENCODING_OPTIONS = [
    ("utf-8-sig", "UTF-8（带BOM，Excel兼容）"),
    ("utf-8", "UTF-8"),
    ("gbk", "GBK"),
]
TEXT_ALIASES = {"[空]": "", "[空格]": " ", "[制表符]": "\t"}


# ---------------------------------------------------------------- generic helpers

def run_action(action, session):
    """Run one menu action and convert user-facing errors into Chinese messages."""
    try:
        action(session)
    except BackSignal:
        print("已取消当前操作。")
    except JumpSignal:
        raise
    except EOFError:
        raise
    except Exception as exc:  # noqa: BLE001 - show any failure without crashing the tool
        print(f"操作失败：{exc}")


def run_menu(title, items, session):
    """items: list of (label, function). Loops until the user returns with 0."""
    while True:
        print(f"\n===== {title} =====")
        for index, (label, _) in enumerate(items, 1):
            print(f"{index}. {label}")
        print("0. 返回主菜单")
        choice = ask("请选择功能编号：")
        if choice == "0":
            return
        if choice.isdigit() and 1 <= int(choice) <= len(items):
            run_action(items[int(choice) - 1][1], session)
        else:
            print("无效的功能编号，请输入菜单中的数字。")


def print_df(df, limit=MAX_PRINT_ROWS):
    if len(df) > limit:
        print(df.head(limit).to_string(index=False))
        print(f"... 仅显示前 {limit} 行，共 {len(df)} 行")
    else:
        print(df.to_string(index=False))


def _clean_path(raw):
    return raw.strip().strip('"').strip("'")


def _ask_text(prompt, default=""):
    raw = ask(prompt)
    if raw == "":
        return default
    return TEXT_ALIASES.get(raw, raw)


def _is_numeric_column(series):
    return is_numeric_dtype(series) and not is_bool_dtype(series)


def _candidate_columns(df, numeric=False, exclude=None):
    excluded = set(exclude or [])
    columns = [c for c in df.columns if c not in excluded]
    if numeric:
        columns = [c for c in columns if _is_numeric_column(df[c])]
    return columns


def _resolve_column(raw, columns):
    by_name = {str(c): c for c in columns}
    if raw in by_name:
        return by_name[raw]
    if raw.isdigit() and 1 <= int(raw) <= len(columns):
        return columns[int(raw) - 1]
    return None


def _print_columns(columns):
    print("可选字段：")
    for index, column in enumerate(columns, 1):
        print(f"  {index}. {column}")


def select_column(df, prompt, numeric=False, exclude=None):
    columns = _candidate_columns(df, numeric, exclude)
    if not columns:
        raise ValueError("没有符合条件的字段可供选择。")
    _print_columns(columns)
    while True:
        raw = ask_nonempty(f"{prompt}（输入编号或字段名）：")
        result = _resolve_column(raw, columns)
        if result is not None:
            return result
        print("字段选择无效，请输入列表中的编号或字段名。")


def select_columns(df, prompt, numeric=False, exclude=None, min_count=1):
    columns = _candidate_columns(df, numeric, exclude)
    if not columns:
        raise ValueError("没有符合条件的字段可供选择。")
    _print_columns(columns)
    while True:
        raw = ask_nonempty(f"{prompt}（多个字段用逗号分隔）：")
        tokens = [t.strip() for t in raw.replace("，", ",").split(",") if t.strip()]
        resolved = []
        valid = True
        for token in tokens:
            column = _resolve_column(token, columns)
            if column is None:
                print(f"字段选择无效：{token}")
                valid = False
                break
            if column not in resolved:
                resolved.append(column)
        if valid and len(resolved) >= min_count:
            return resolved
        if valid:
            print(f"至少需要选择 {min_count} 个字段。")


def _commit(session, new_df, operation, detail):
    session.commit(new_df, operation, detail)
    print(f"操作完成：{operation}。当前数据 {len(new_df)} 行 × {new_df.shape[1]} 列。")


def _offer_rule(session, rule):
    if ask_yes_no("是否将该规则加入导出格式规则（导出时可自动应用）？", default=False):
        session.format_rules.append(rule)
        print(f"已加入导出格式规则：{formatter.describe_rule(rule)}")


def _record(session, operation, detail, result=None):
    session.history.add(operation, detail, result=result)


# ---------------------------------------------------------------- 1. data import

def import_menu(session):
    run_menu("数据导入与元数据", [
        ("导入Excel文件（选择工作表 / 批量导入）", _import_file),
        ("查看数据元数据", _show_metadata),
        ("数据预览", _show_preview),
        ("切换当前工作表", _switch_sheet),
        ("设置预览行数", _set_preview_rows),
    ], session)


def parse_sheet_selection(raw, names):
    """Parse '1,3', sheet names, or 'all' into a list of sheet names."""
    if raw.strip().lower() == "all":
        return list(names)
    selected = []
    for token in raw.replace("，", ",").split(","):
        token = token.strip()
        if not token:
            continue
        if token in names:
            name = token
        elif token.isdigit():
            index = int(token)
            if not 1 <= index <= len(names):
                raise ValueError(f"工作表编号超出范围：{token}")
            name = names[index - 1]
        else:
            raise ValueError(f"工作表不存在：{token}")
        if name not in selected:
            selected.append(name)
    if not selected:
        raise ValueError("未选择任何工作表。")
    return selected


def _import_file(session):
    path = _clean_path(ask_nonempty("请输入Excel文件路径（.xlsx/.xls）："))
    names = loader.list_sheet_names(path)
    print(f"共发现 {len(names)} 个工作表：")
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    while True:
        raw = ask_nonempty("请输入要导入的工作表编号或名称（多个用逗号分隔，all 表示批量导入全部）：")
        try:
            selected = parse_sheet_selection(raw, names)
            break
        except ValueError as exc:
            print(exc)
    sheets = loader.load_sheets(path, selected)
    session.file_path = path
    session.sheets = sheets
    session.active_sheet = selected[0]
    session.df = sheets[selected[0]].copy()
    session.history.add("数据导入", f"文件={path}; 工作表={', '.join(selected)}")
    print(f"导入成功，当前工作表：{selected[0]}，记录数 {len(session.df)}，字段数 {session.df.shape[1]}。")
    if len(selected) > 1:
        print("已批量导入多个工作表，可使用【切换当前工作表】选择其他工作表。")


def _show_metadata(session):
    df = session.require_data()
    print(f"工作表：{session.active_sheet}，记录数：{len(df)}，字段数：{df.shape[1]}")
    print(loader.get_metadata(df).to_string(index=False))


def _show_preview(session):
    df = session.require_data()
    rows = session.preview_rows
    print(f"数据预览（前 {min(rows, len(df))} 行，共 {len(df)} 行）：")
    print(df.head(rows).to_string(index=False))


def _switch_sheet(session):
    if not session.sheets:
        raise ValueError("尚未导入任何工作表。")
    names = list(session.sheets.keys())
    name = ask_choice("请选择要切换的工作表", [(n, n) for n in names])
    if session.has_data() and not ask_yes_no("切换工作表将丢弃当前工作数据的修改，是否继续？", default=False):
        print("已取消切换。")
        return
    session.active_sheet = name
    session.df = session.sheets[name].copy()
    session.history.add("切换工作表", f"工作表={name}")
    print(f"当前工作表已切换为：{name}")


def _set_preview_rows(session):
    session.preview_rows = ask_int(
        f"请输入预览行数（1-1000，当前 {session.preview_rows}）：",
        default=session.preview_rows, min_value=1, max_value=1000)
    print(f"预览行数已设置为 {session.preview_rows}。")


# ---------------------------------------------------------------- 2. format operations

def format_menu(session):
    run_menu("数据格式操作", [
        ("枚举值替换（映射表）", _replace_enum),
        ("数值格式化（小数位 / 百分比 / 科学计数法）", _numeric_format),
        ("日期标准化", _date_format),
        ("字符串处理", _string_format),
        ("行转列（按键聚合，值合并）", _row_to_column),
        ("列转行（逐行拆分，可加标记与连接符）", _column_to_row),
        ("管理导出格式规则", _manage_rules),
    ], session)


def _replace_enum(session):
    df = session.require_data()
    column = select_column(df, "请选择需要替换的字段")
    source = ask_choice("请选择映射来源", [
        ("file", "从映射文件读取（CSV/Excel，第一行为表头，第一列原值、第二列新值）"),
        ("manual", "手动输入映射对"),
    ])
    if source == "file":
        mapping = formatter.load_mapping_file(_clean_path(ask_nonempty("请输入映射文件路径：")))
    else:
        print("请逐行输入映射对，格式为 原值=新值，直接回车结束输入。")
        mapping = {}
        while True:
            raw = ask("映射对：")
            if raw == "":
                break
            if "=" not in raw:
                print("格式错误，请使用 原值=新值 的格式。")
                continue
            old, new = raw.split("=", 1)
            if old.strip() == "":
                print("原值不能为空。")
                continue
            mapping[old.strip()] = new.strip()
        if not mapping:
            raise ValueError("映射表为空。")
    new_df = formatter.replace_enum_values(df, column, mapping)
    _commit(session, new_df, "枚举值替换", f"字段={column}, 映射条数={len(mapping)}")
    _offer_rule(session, {"type": "mapping", "column": column, "mapping": mapping})


def _numeric_format(session):
    df = session.require_data()
    column = select_column(df, "请选择数值字段", numeric=True)
    mode = ask_choice("请选择格式化方式", list(formatter.NUMERIC_MODE_LABELS.items()))
    decimals = ask_int("请输入小数位数（0-10，默认 2）：", default=2, min_value=0, max_value=10)
    new_df = formatter.format_numeric(df, column, mode, decimals)
    _commit(session, new_df, "数值格式化", f"字段={column}, 方式={mode}, 小数位={decimals}")
    _offer_rule(session, {"type": "numeric", "column": column, "mode": mode, "decimals": decimals})


def _date_format(session):
    df = session.require_data()
    column = select_column(df, "请选择日期字段")
    choice = ask_choice("请选择日期格式", [
        ("iso_date", "ISO 8601 日期（YYYY-MM-DD）"),
        ("iso_datetime", "ISO 8601 日期时间（YYYY-MM-DDTHH:MM:SS）"),
        ("custom", "自定义格式（如 %Y年%m月%d日）"),
    ])
    if choice == "custom":
        fmt = ask_nonempty("请输入自定义日期格式（strftime 格式，如 %Y/%m/%d）：")
    else:
        fmt = formatter.DATE_FORMATS[choice]
    new_df = formatter.standardize_dates(df, column, fmt)
    _commit(session, new_df, "日期标准化", f"字段={column}, 格式={fmt}")
    _offer_rule(session, {"type": "date", "column": column, "format": fmt})


def _string_format(session):
    df = session.require_data()
    column = select_column(df, "请选择字符串字段")
    mode = ask_choice("请选择字符串处理方式", list(formatter.STRING_MODE_LABELS.items()))
    new_df = formatter.process_strings(df, column, mode)
    _commit(session, new_df, "字符串处理", f"字段={column}, 方式={mode}")
    _offer_rule(session, {"type": "string", "column": column, "mode": mode})


def _row_to_column(session):
    df = session.require_data()
    keys = select_columns(df, "请选择聚合键字段")
    value_column = select_column(df, "请选择值字段", exclude=keys)
    connector = _ask_text("请输入中间连接符（回车默认逗号，[空] 表示无，[空格] 表示空格）：", ",")
    prefix = _ask_text("请输入前缀文本（回车表示无）：", "")
    suffix = _ask_text("请输入后缀文本（回车表示无）：", "")
    new_df = transform.row_to_column(df, keys, value_column, connector, prefix, suffix)
    _commit(session, new_df, "行转列",
            f"聚合键={keys}, 值字段={value_column}, 连接符={connector!r}, 前缀={prefix!r}, 后缀={suffix!r}")
    print("提示：转换结果已替换当前工作数据，可通过【切换当前工作表】恢复原始数据。")


def _column_to_row(session):
    df = session.require_data()
    column = select_column(df, "请选择需要拆分的文本字段")
    sample = df[column].dropna().astype(str).head(200).tolist()
    detected = transform.detect_delimiter(sample)
    print(f"自动识别的分隔符：{transform.delimiter_label(detected)}")
    print("分隔符选项：1. 逗号  2. 分号  3. 空格  4. 制表符")
    raw = ask("请选择分隔符编号（直接回车使用自动识别结果）：")
    if raw == "":
        delimiter = detected
    elif raw.isdigit() and 1 <= int(raw) <= len(transform.DELIMITER_OPTIONS):
        delimiter = transform.DELIMITER_OPTIONS[int(raw) - 1][0]
    else:
        raise ValueError("分隔符选择无效，请输入 1-4 之间的编号。")
    quote = ask_choice("请选择文本标记方式", transform.QUOTE_OPTIONS)
    prefix = _ask_text("请输入前缀文本（回车表示无）：", "")
    suffix = _ask_text("请输入后缀文本（回车表示无）：", "")
    connector_raw = ask("请输入组合连接符（回车表示不生成组合列，[空] 表示无连接符）：")
    connector = None if connector_raw == "" else TEXT_ALIASES.get(connector_raw, connector_raw)
    new_df = transform.column_to_row(df, column, delimiter, prefix, suffix, quote, connector)
    _commit(session, new_df, "列转行",
            f"字段={column}, 分隔符={transform.delimiter_label(delimiter)}, 标记={quote}, "
            f"前缀={prefix!r}, 后缀={suffix!r}")
    print("提示：转换结果已替换当前工作数据，可通过【切换当前工作表】恢复原始数据。")


def _manage_rules(session):
    if not session.format_rules:
        print("当前没有导出格式规则。")
        return
    for index, rule in enumerate(session.format_rules, 1):
        print(f"{index}. {formatter.describe_rule(rule)}")
    raw = ask("输入要删除的规则编号，输入 all 清空，直接回车返回：")
    if raw == "":
        return
    if raw.lower() == "all":
        session.format_rules.clear()
        print("已清空全部导出格式规则。")
        return
    if raw.isdigit() and 1 <= int(raw) <= len(session.format_rules):
        removed = session.format_rules.pop(int(raw) - 1)
        print(f"已删除规则：{formatter.describe_rule(removed)}")
        return
    raise ValueError("规则编号无效。")


# ---------------------------------------------------------------- 3. data cleaning

def clean_menu(session):
    run_menu("数据内容清洗", [
        ("缺失值统计（按字段 / 按记录）", _missing_stats),
        ("缺失值处理（删除 / 填充）", _missing_handle),
        ("IQR 异常值检测", _iqr_detect),
        ("异常值处理（标记 / 替换 / 删除）", _outlier_handle),
        ("Z-score 标准化（需设置阈值）", _zscore_action),
    ], session)


def _missing_stats(session):
    df = session.require_data()
    field_stats, record_stats = processor.get_missing_statistics(df)
    print("按字段统计：")
    print(field_stats.to_string(index=False))
    print("按记录统计：")
    for key, value in record_stats.items():
        print(f"  {key}：{value}")
    _record(session, "缺失值统计", f"含缺失值记录比例={record_stats['含缺失值记录比例(%)']}%",
            result=field_stats)


def _missing_handle(session):
    df = session.require_data()
    action = ask_choice("请选择缺失值处理方式", [("drop", "删除含缺失值的记录"), ("fill", "填充缺失值")])
    if action == "drop":
        columns = None
        if ask_yes_no("是否仅针对指定字段判断缺失？", default=False):
            columns = select_columns(df, "请选择参与判断的字段")
        new_df = processor.drop_missing_rows(df, columns)
        removed = len(df) - len(new_df)
        scope = "全部字段" if columns is None else f"字段={columns}"
        _commit(session, new_df, "缺失值删除", f"范围={scope}, 删除记录数={removed}")
        return
    column = select_column(df, "请选择需要填充的字段")
    choice = ask_choice("请选择填充方式", [
        ("mean", "均值（仅数值字段）"),
        ("median", "中位数（仅数值字段）"),
        ("mode", "众数"),
        ("custom", "自定义值"),
    ])
    if choice == "custom":
        value = ask_nonempty("请输入自定义填充值：")
        method = f"custom:{value}"
        label = f"自定义值({value})"
    else:
        method = choice
        label = choice
    new_df = processor.handle_missing_values_fill(df, column, method)
    _commit(session, new_df, "缺失值填充", f"字段={column}, 方式={label}")


def _iqr_detect(session):
    df = session.require_data()
    column = select_column(df, "请选择数值字段", numeric=True)
    analysis.check_numeric_column(df, column)
    q1, q3, iqr, lower, upper = analysis.get_iqr_bounds(df[column])
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"字段 {column}：Q1={q1:.4f}，Q3={q3:.4f}，IQR={iqr:.4f}")
    print(f"正常范围：[{lower:.4f}, {upper:.4f}]")
    print(f"异常值数量：{len(outliers)}")
    if not outliers.empty:
        print_df(outliers)
    _record(session, "IQR异常值检测", f"字段={column}, 异常值数量={len(outliers)}", result=outliers)


def _outlier_handle(session):
    df = session.require_data()
    column = select_column(df, "请选择数值字段", numeric=True)
    method = ask_choice("请选择异常值检测方法", [("iqr", "IQR（四分位距）"), ("zscore", "Z-score")])
    threshold = 3.0
    if method == "zscore":
        threshold = ask_float("请输入Z-score阈值（默认 3.0）：", default=3.0, min_value=0.0001)
    action = ask_choice("请选择异常值处理方式", [
        ("mark", "标记（新增异常标记列）"),
        ("replace", "替换为非异常值的中位数"),
        ("delete", "删除异常记录"),
    ])
    new_df, count = processor.handle_outliers(df, column, method, action, threshold)
    _commit(session, new_df, "异常值处理",
            f"字段={column}, 方法={method}, 处理方式={action}, 异常值数量={count}")


def _zscore_action(session):
    df = session.require_data()
    column = select_column(df, "请选择数值字段", numeric=True)
    threshold = ask_float("请输入Z-score阈值（超过阈值的记录标记为异常，默认 3.0）：",
                          default=3.0, min_value=0.0001)
    new_column = ask(f"请输入标准化结果列名（回车默认 {column}_zscore）：") or f"{column}_zscore"
    new_df = processor.zscore_transform(df, column, new_column, threshold)
    _commit(session, new_df, "Z-score标准化",
            f"字段={column}, 结果列={new_column}, 阈值={threshold}")


# ---------------------------------------------------------------- 4. statistics

def stats_menu(session):
    run_menu("统计分析", [
        ("描述性统计", _descriptive_stats),
        ("数据分布分析（频数分布表）", _frequency_distribution),
        ("相关系数分析", _correlation),
    ], session)


def _format_stats_text(column, stats):
    lines = [f"字段 {column} 的描述性统计："]
    if "mean" in stats:
        lines.append(f"均值：{stats['mean']:.4f}")
        lines.append(f"中位数：{stats['median']:.4f}")
        lines.append(f"标准差：{stats['std']:.4f}")
        lines.append(f"极差：{stats['range']:.4f}")
        lines.append(f"25%分位数：{stats['quartiles']['25%']:.4f}")
        lines.append(f"75%分位数：{stats['quartiles']['75%']:.4f}")
    else:
        lines.append(f"唯一值个数：{stats['unique_count']}")
        lines.append(f"众数：{stats['mode']}")
        lines.append("取值\t频数\t频率")
        for value, count in stats["counts"].items():
            frequency = stats["frequencies"][value]
            lines.append(f"{value}\t{count}\t{frequency * 100:.2f}%")
    return "\n".join(lines)


def _descriptive_stats(session):
    df = session.require_data()
    column = select_column(df, "请选择需要统计的字段")
    stats = analysis.get_descriptive_stats(df, column)
    text = _format_stats_text(column, stats)
    print(text)
    _record(session, "描述性统计", f"字段={column}", result=text)


def _frequency_distribution(session):
    df = session.require_data()
    column = select_column(df, "请选择数值字段", numeric=True)
    method = ask_choice("请选择分箱方式", [("width", "等宽分箱"), ("frequency", "等频分箱")])
    bins = ask_int("请输入分箱数（2-100，默认 10）：", default=10, min_value=2, max_value=100)
    table = analysis.frequency_distribution(df, column, bins, method)
    print_df(table)
    _record(session, "频数分布", f"字段={column}, 方式={method}, 分箱数={bins}", result=table)


def _correlation(session):
    df = session.require_data()
    columns = select_columns(df, "请选择数值字段（至少两个）", numeric=True, min_count=2)
    method = ask_choice("请选择相关系数方法", [("pearson", "Pearson"), ("spearman", "Spearman")])
    corr = analysis.correlation_matrix(df, columns, method)
    print(corr.to_string())
    result = corr.rename_axis("字段").reset_index()
    _record(session, "相关系数", f"方法={method}, 字段={columns}", result=result)


# ---------------------------------------------------------------- 5. split & export

def export_menu(session):
    run_menu("数据拆分与导出", [
        ("按字段拆分为多工作表 Excel（单文件）", _export_split_excel),
        ("按字段拆分为独立 Excel 文件", _export_split_files),
        ("导出当前数据为 Excel", _export_excel),
        ("导出当前数据为 CSV", _export_csv),
        ("按字段批量导出 CSV", _export_split_csv),
    ], session)


def _export_base_name(session):
    return exporter.sanitize_file_name(session.active_sheet or "数据")


def _ask_output_name(default):
    raw = ask(f"请输入输出文件名（不含扩展名，回车默认 {default}）：")
    return exporter.sanitize_file_name(raw or default)


def _pick_rules(session):
    if not session.format_rules:
        return None
    if ask_yes_no(f"是否应用已配置的 {len(session.format_rules)} 条导出格式规则？", default=True):
        return list(session.format_rules)
    return None


def _ask_csv_options():
    delimiter = ask_choice("请选择CSV分隔符", transform.DELIMITER_OPTIONS)
    encoding = ask_choice("请选择文件编码", ENCODING_OPTIONS)
    return delimiter, encoding


def _export_split_excel(session):
    df = session.require_data()
    column = select_column(df, "请选择拆分字段")
    rules = _pick_rules(session)
    base = _export_base_name(session)
    name = _ask_output_name(f"{base}_拆分")
    path = os.path.join(session.output_dir, name + ".xlsx")
    count = exporter.export_split_excel(df, column, path, rules)
    print(f"已导出 {count} 个工作表：{path}")
    _record(session, "拆分导出Excel", f"字段={column}, 工作表数={count}, 文件={path}")


def _export_split_files(session):
    df = session.require_data()
    column = select_column(df, "请选择拆分字段")
    rules = _pick_rules(session)
    base = _export_base_name(session)
    directory = os.path.join(session.output_dir, f"{base}_拆分文件")
    paths = exporter.export_split_excel_files(df, column, directory, rules, base_name=base)
    print(f"已导出 {len(paths)} 个Excel文件到：{directory}")
    _record(session, "拆分导出独立Excel", f"字段={column}, 文件数={len(paths)}, 目录={directory}")


def _export_excel(session):
    df = session.require_data()
    rules = _pick_rules(session)
    name = _ask_output_name(_export_base_name(session))
    path = exporter.export_excel(df, os.path.join(session.output_dir, name + ".xlsx"), rules)
    print(f"已导出Excel文件：{path}")
    _record(session, "导出Excel", f"文件={path}")


def _export_csv(session):
    df = session.require_data()
    delimiter, encoding = _ask_csv_options()
    rules = _pick_rules(session)
    name = _ask_output_name(_export_base_name(session))
    path = exporter.export_csv(df, os.path.join(session.output_dir, name + ".csv"),
                               delimiter, encoding, rules)
    print(f"已导出CSV文件：{path}")
    _record(session, "导出CSV", f"文件={path}, 分隔符={delimiter!r}, 编码={encoding}")


def _export_split_csv(session):
    df = session.require_data()
    column = select_column(df, "请选择拆分字段")
    delimiter, encoding = _ask_csv_options()
    rules = _pick_rules(session)
    base = _export_base_name(session)
    directory = os.path.join(session.output_dir, f"{base}_CSV")
    paths = exporter.export_split_csv(df, column, directory, delimiter, encoding, rules, base_name=base)
    print(f"已导出 {len(paths)} 个CSV文件到：{directory}")
    _record(session, "拆分导出CSV", f"字段={column}, 文件数={len(paths)}, 目录={directory}")


# ---------------------------------------------------------------- 6. history

def history_menu(session):
    run_menu("操作历史", [
        ("查看历史记录列表", _history_list),
        ("查看历史记录详情与结果", _history_view),
        ("保存某条历史记录的结果到文件", _history_save_result),
        ("保存历史记录到 JSON 文件", _history_save_file),
        ("加载历史记录 JSON 文件", _history_load_file),
        ("将历史结果（数据表）载入为当前数据", _history_restore),
    ], session)


def _history_list(session):
    entries = session.history.entries
    if not entries:
        print("暂无历史记录。")
        return
    print(f"{'编号':<6}{'时间':<22}{'操作':<16}详情")
    for index, entry in enumerate(entries, 1):
        detail = str(entry["detail"])
        if len(detail) > 60:
            detail = detail[:57] + "..."
        print(f"{index:<6}{entry['time']:<22}{entry['operation']:<16}{detail}")


def _pick_history_entry(session):
    if not session.history.entries:
        raise ValueError("暂无历史记录。")
    index = ask_int(f"请输入历史记录编号（1-{len(session.history.entries)}）：",
                    min_value=1, max_value=len(session.history.entries))
    return session.history.get_entry(index)


def _history_view(session):
    entry = _pick_history_entry(session)
    print(f"编号：{entry['id']}  时间：{entry['time']}  操作：{entry['operation']}")
    print(f"详情：{entry['detail']}")
    try:
        result = session.history.get_result(entry)
    except ValueError as exc:
        print(str(exc))
        return
    if isinstance(result, pd.DataFrame):
        print_df(result.head(session.preview_rows))
    else:
        print(result)


def _history_save_result(session):
    entry = _pick_history_entry(session)
    path = session.history.save_result(entry, session.output_dir)
    print(f"结果已保存到：{path}")


def _history_save_file(session):
    raw = ask("请输入保存路径（回车默认 output/history.json）：")
    path = _clean_path(raw) if raw else os.path.join(session.output_dir, "history.json")
    session.history.save_history(path)
    print(f"历史记录已保存到：{path}")


def _history_load_file(session):
    path = _clean_path(ask_nonempty("请输入历史记录 JSON 文件路径："))
    count = session.history.load_history(path)
    print(f"已加载 {count} 条历史记录（替换原有历史记录）。")


def _history_restore(session):
    entry = _pick_history_entry(session)
    result = session.history.get_result(entry)
    if not isinstance(result, pd.DataFrame):
        raise ValueError("该历史记录的结果不是数据表，无法载入为当前数据。")
    session.commit(result.copy(), "载入历史数据", f"来自历史记录 #{entry['id']}")
    print(f"已将历史结果载入为当前数据：{len(result)} 行 × {result.shape[1]} 列。")
