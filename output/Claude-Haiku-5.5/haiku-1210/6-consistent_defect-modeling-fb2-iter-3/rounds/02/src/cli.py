"""Interactive command-line interface (menus, validation, and workflows)."""
import os
from datetime import datetime

import pandas as pd

import analysis
import data_processor as dp
import io_handler as io_utils
from session import FormattingRule, HistoryEntry, Session

SPLIT_MAX_VALUES = 50
DELIMITER_OPTIONS = [(",", "逗号 ,"), (";", "分号 ;"), ("\t", "制表符 Tab"),
                     ("|", "竖线 |"), (" ", "空格")]
CSV_ENCODINGS = ["utf-8", "utf-8-sig", "gbk"]
MARKING_OPTIONS = ["none", "single", "double"]
NUMBER_MODE_OPTIONS = ["decimal", "percent", "scientific"]
NUMBER_MODE_LABELS = ["小数位", "百分比", "科学计数法"]
STRING_MODE_OPTIONS = ["upper", "lower", "trim", "remove_spaces", "filter_special"]
STRING_MODE_LABELS = ["转大写", "转小写", "去除首尾空格", "去除所有空格", "过滤特殊字符"]
TYPE_NAMES = {"numerical": "数值", "text": "文本", "date": "日期"}


class JumpRequest(Exception):
    """Raised when the user types >N to switch directly to a main menu entry."""

    def __init__(self, index):
        super().__init__(index)
        self.index = index


# ============================================================ input helpers
def ask(prompt, validator=None, default=None):
    """Prompt until a valid input is given. Supports '>N' direct switching."""
    suffix = f"（默认: {default}）" if default not in (None, "") else ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip()
        if raw.startswith(">") and raw[1:].isdigit():
            raise JumpRequest(int(raw[1:]))
        if raw == "":
            if default is None:
                print("输入不能为空，请重新输入。")
                continue
            raw = default
        if validator is None:
            return raw
        try:
            return validator(raw)
        except ValueError as exc:
            print(f"输入错误：{exc}")


def _int_range(low, high):
    def check(raw):
        try:
            value = int(raw)
        except ValueError:
            raise ValueError("请输入有效的整数")
        if not low <= value <= high:
            raise ValueError(f"请输入 {low} 到 {high} 之间的整数")
        return value
    return check


def _positive_float(raw):
    try:
        value = float(raw)
    except ValueError:
        raise ValueError("请输入有效的数字")
    if value <= 0:
        raise ValueError("阈值必须大于0")
    return value


def _numeric_text(raw):
    try:
        float(raw)
    except ValueError:
        raise ValueError("请输入有效的数值")
    return raw


def _yes_no(raw):
    value = raw.lower()
    if value in ("y", "yes", "是"):
        return True
    if value in ("n", "no", "否"):
        return False
    raise ValueError("请输入 y 或 n（是/否）")


def _existing_file(raw):
    path = os.path.abspath(os.path.expanduser(raw.strip('"')))
    if not os.path.isfile(path):
        raise ValueError("文件不存在，请检查路径")
    io_utils.check_file_format(path)
    return path


def _existing_json(raw):
    path = os.path.abspath(os.path.expanduser(raw.strip('"')))
    if not os.path.isfile(path):
        raise ValueError("文件不存在，请检查路径")
    if not path.lower().endswith(".json"):
        raise ValueError("请选择 .json 格式的历史记录文件")
    return path


def _json_path(raw):
    path = os.path.abspath(os.path.expanduser(raw.strip('"')))
    if not path.lower().endswith(".json"):
        raise ValueError("文件名必须以 .json 结尾")
    return path


def _xlsx_path(raw):
    path = os.path.abspath(os.path.expanduser(raw.strip('"')))
    if not path.lower().endswith(".xlsx"):
        raise ValueError("文件名必须以 .xlsx 结尾")
    return path


def _dir_path(raw):
    path = os.path.abspath(os.path.expanduser(raw.strip('"')))
    if os.path.exists(path) and not os.path.isdir(path):
        raise ValueError("该路径已存在且不是目录")
    return path


def _resolve_column(df, raw):
    lookup = {str(col): col for col in df.columns}
    if raw in lookup:
        return lookup[raw]
    if raw.isdigit() and 1 <= int(raw) <= len(df.columns):
        return df.columns[int(raw) - 1]
    raise ValueError(f"字段 '{raw}' 不存在，请输入字段名称或编号")


def _print_columns(df):
    print("可选字段：")
    for index, col in enumerate(df.columns, 1):
        print(f"  {index}. {col}")


def _choose_column(df, prompt, numeric=False, max_distinct=None):
    _print_columns(df)

    def check(raw):
        name = _resolve_column(df, raw)
        series = df[name]
        if numeric and not analysis.is_numeric_column(series):
            raise ValueError(f"字段 '{name}' 不是数值字段，请重新选择")
        if max_distinct and series.nunique(dropna=True) > max_distinct:
            raise ValueError(f"字段 '{name}' 唯一值超过 {max_distinct} 个，不适合作为拆分字段")
        return name

    return ask(prompt, check)


def _choose_columns(df, prompt, numeric=False):
    _print_columns(df)

    def check(raw):
        names = []
        for part in raw.split(","):
            part = part.strip()
            if not part:
                continue
            name = _resolve_column(df, part)
            if numeric and not analysis.is_numeric_column(df[name]):
                raise ValueError(f"字段 '{name}' 不是数值字段")
            if name not in names:
                names.append(name)
        if not names:
            raise ValueError("请至少选择一个字段")
        return names

    return ask(prompt, check)


def _choose_delimiter():
    for index, (_, label) in enumerate(DELIMITER_OPTIONS, 1):
        print(f"  {index}. {label}")
    index = ask("请选择分隔符编号", _int_range(1, len(DELIMITER_OPTIONS)))
    return DELIMITER_OPTIONS[index - 1][0]


def _active_df(session):
    df = session.active_df()
    if df is None:
        print("尚未导入数据，请先在【数据导入】中读取工作表。")
    return df


def _safe_call(func, *args, **kwargs):
    try:
        return func(*args, **kwargs)
    except (KeyError, ValueError, TypeError) as exc:
        print(f"操作失败：{exc}")
        return None


def _unique_name(base, used):
    name, index = base, 1
    while name.lower() in used:
        name = f"{base}_{index}"
        index += 1
    used.add(name.lower())
    return name


def run_menu(title, options, session):
    """Generic submenu loop. options: list of (label, handler(session))."""
    while True:
        print(f"\n===== {title} =====")
        for index, (label, _) in enumerate(options, 1):
            print(f"  {index}. {label}")
        print("  0. 返回主菜单")
        choice = ask("请输入功能编号", _int_range(0, len(options)))
        if choice == 0:
            return
        options[choice - 1][1](session)


def _apply_result(session, new_df, operation, description):
    print("处理结果预览（前10行）：")
    print(new_df.head(10).to_string())
    print(f"结果共 {len(new_df)} 行，{len(new_df.columns)} 列")
    if ask("是否用处理结果替换当前工作表数据？(y/n)", _yes_no):
        session.set_active_df(new_df)
        session.record(operation, "数据变换", description)
        print("已更新当前工作表数据。")
    else:
        print("已取消，原数据保持不变。")


def _offer_rule(session, rule):
    if ask("是否将该操作加入导出时的格式化规则？(y/n)", _yes_no):
        session.rules.append(rule)
        print("已加入格式化规则。")


def _offer_save(session, operation, text):
    entry = session.record(operation, "分析结果", text)
    if ask("是否将该结果保存为文本文件？(y/n)", _yes_no):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(session.output_dir,
                            f"{io_utils.safe_filename(operation)}_{stamp}.txt")
        try:
            io_utils.write_text(path, text)
            entry.savedPath = path
            print(f"已保存：{path}")
        except ValueError as exc:
            print(f"保存失败：{exc}")


# ============================================================ data import
def menu_import(session):
    run_menu("数据导入", [
        ("选择Excel文件并读取工作表", _import_file),
        ("切换活动工作表", _switch_sheet),
        ("查看字段元数据", _show_metadata),
        ("数据预览", _preview),
    ], session)


def _select_sheets(names):
    print("可用工作表：")
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    mode = ask("导入方式：1-单个  2-多个  3-批量全部", _int_range(1, 3))
    if mode == 3:
        return list(names)
    prompt = "请输入工作表编号或名称" if mode == 1 else "请输入多个工作表编号或名称（逗号分隔）"

    def check(raw):
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        if not parts:
            raise ValueError("请输入至少一个工作表")
        if mode == 1 and len(parts) != 1:
            raise ValueError("单个导入模式下只能选择一个工作表")
        result = []
        for part in parts:
            if part in names:
                name = part
            elif part.isdigit() and 1 <= int(part) <= len(names):
                name = names[int(part) - 1]
            else:
                raise ValueError(f"工作表 '{part}' 不存在")
            if name not in result:
                result.append(name)
        return result

    return ask(prompt, check)


def _import_file(session):
    path = ask("请输入Excel文件路径（.xlsx/.xls）", _existing_file)
    try:
        names = io_utils.list_sheet_names(path)
    except ValueError as exc:
        print(f"读取失败：{exc}")
        return
    print(f"文件包含 {len(names)} 个工作表。")
    selected = _select_sheets(names)
    try:
        frames = io_utils.load_sheets(path, selected)
    except ValueError as exc:
        print(f"读取失败：{exc}")
        return
    session.file_path = path
    session.file_format = io_utils.check_file_format(path)
    session.sheet_names = names
    session.frames = {name: frames[name] for name in selected}
    session.active_sheet = selected[0]
    print(f"已读取 {len(selected)} 个工作表，当前活动工作表：{selected[0]}")
    session.record("数据导入", "文件信息",
                   f"文件: {path}\n工作表数量: {len(names)}\n已导入: {', '.join(selected)}")


def _switch_sheet(session):
    if not session.frames:
        print("尚未导入数据。")
        return
    names = list(session.frames.keys())
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    index = ask("请选择活动工作表编号", _int_range(1, len(names)))
    session.active_sheet = names[index - 1]
    print(f"当前活动工作表：{session.active_sheet}")


def _show_metadata(session):
    df = _active_df(session)
    if df is None:
        return
    rows = analysis.field_metadata(df)
    for row in rows:
        row["dataType"] = TYPE_NAMES.get(row["dataType"], row["dataType"])
        row["isCategorical"] = "是" if row["isCategorical"] else "否"
    table = pd.DataFrame(rows).rename(columns={
        "name": "字段名", "dataType": "数据类型", "missingRatio": "缺失比例",
        "distinctValueCount": "唯一值数", "isCategorical": "是否分类字段",
    })
    print(f"工作表 {session.active_sheet}：记录数 {len(df)}，字段数 {len(df.columns)}")
    print(table.to_string(index=False))


def _preview(session):
    df = _active_df(session)
    if df is None:
        return
    rows = ask("请输入预览行数（1-100000）", _int_range(1, 100000), default="10")
    print(df.head(rows).to_string())


# ============================================================ format operations
def menu_format(session):
    run_menu("数据格式操作", [
        ("行转列（按键聚合）", _row_to_column),
        ("列转行（逐行拼接）", _column_to_row),
        ("枚举值替换", _enum_replace),
        ("数值格式化", _format_number),
        ("日期标准化（ISO 8601）", _standardize_date),
        ("字符串处理", _process_string),
        ("查看/清空已配置的格式化规则", _manage_rules),
    ], session)


def _row_to_column(session):
    df = _active_df(session)
    if df is None:
        return
    key = _choose_column(df, "请选择聚合键字段（编号或名称）")
    value = _choose_column(df, "请选择值字段（编号或名称）")
    if key == value:
        print("聚合键字段与值字段不能相同。")
        return
    delimiter = _choose_delimiter()
    connector = ask("请输入连接符（可留空）", default="")
    prefix = ask("请输入前缀文本（可留空）", default="")
    suffix = ask("请输入后缀文本（可留空）", default="")
    new_df = _safe_call(dp.row_to_column, df, key, value, delimiter, connector, prefix, suffix)
    if new_df is None:
        return
    _apply_result(session, new_df, "行转列",
                  f"聚合键={key}; 值字段={value}; 分隔符={delimiter!r}")


def _column_to_row(session):
    df = _active_df(session)
    if df is None:
        return
    columns = _choose_columns(df, "请选择要拼接的字段（编号或名称，多个用逗号分隔）")
    connector = ask("请输入连接符（可留空，插入在逗号之后）", default="")
    prefix = ask("请输入前缀文本（可留空）", default="")
    suffix = ask("请输入后缀文本（可留空）", default="")
    print("文本标记：1-无  2-单引号  3-双引号")
    marking = MARKING_OPTIONS[ask("请选择文本标记方式", _int_range(1, 3)) - 1]
    new_df = _safe_call(dp.column_to_row, df, columns, connector, prefix, suffix, marking)
    if new_df is None:
        return
    _apply_result(session, new_df, "列转行",
                  f"字段={columns}; 文本标记={marking}")


def _enum_replace(session):
    df = _active_df(session)
    if df is None:
        return
    col = _choose_column(df, "请选择需要替换的字段")
    print("请输入映射关系，例如：男=M;女=F（分隔符可用 ; 或 ,）")
    mapping = ask("请输入映射关系", dp.parse_mapping)
    new_df = _safe_call(dp.enum_replace, df, col, mapping)
    if new_df is None:
        return
    _apply_result(session, new_df, "枚举值替换", f"字段={col}; 映射={mapping}")
    _offer_rule(session, FormattingRule(ruleType="enum", column=col, mapping=mapping))


def _format_number(session):
    df = _active_df(session)
    if df is None:
        return
    col = _choose_column(df, "请选择数值字段", numeric=True)
    print("格式类型：1-小数位  2-百分比  3-科学计数法")
    mode = NUMBER_MODE_OPTIONS[ask("请选择格式类型", _int_range(1, 3)) - 1]
    places = ask("请输入小数位数（0-10）", _int_range(0, 10), default="2")
    new_df = _safe_call(dp.format_numeric, df, col, mode, places)
    if new_df is None:
        return
    _apply_result(session, new_df, "数值格式化", f"字段={col}; 格式={mode}; 小数位={places}")
    _offer_rule(session, FormattingRule(ruleType="number", column=col,
                                        decimalPlaces=places, numberFormat=mode))


def _standardize_date(session):
    df = _active_df(session)
    if df is None:
        return
    col = _choose_column(df, "请选择日期字段")
    new_df = _safe_call(dp.standardize_dates, df, col)
    if new_df is None:
        return
    _apply_result(session, new_df, "日期标准化", f"字段={col}; 格式=ISO 8601")
    _offer_rule(session, FormattingRule(ruleType="date", column=col, dateFormat="ISO8601"))


def _process_string(session):
    df = _active_df(session)
    if df is None:
        return
    col = _choose_column(df, "请选择文本字段")
    for index, label in enumerate(STRING_MODE_LABELS, 1):
        print(f"  {index}. {label}")
    mode = STRING_MODE_OPTIONS[ask("请选择字符串处理方式", _int_range(1, 5)) - 1]
    new_df = _safe_call(dp.process_strings, df, col, mode)
    if new_df is None:
        return
    _apply_result(session, new_df, "字符串处理", f"字段={col}; 方式={mode}")
    _offer_rule(session, FormattingRule(ruleType="string", column=col,
                                        stringProcessingMode=mode))


def _manage_rules(session):
    if not session.rules:
        print("当前没有已配置的格式化规则。")
        return
    for index, rule in enumerate(session.rules, 1):
        print(f"  {index}. 类型={rule.ruleType} 字段={rule.column} "
              f"数值格式={rule.numberFormat} 小数位={rule.decimalPlaces} "
              f"字符串处理={rule.stringProcessingMode} 映射={rule.mapping}")
    if ask("是否清空全部格式化规则？(y/n)", _yes_no):
        session.rules.clear()
        print("已清空格式化规则。")


# ============================================================ data cleaning
def menu_cleaning(session):
    run_menu("数据内容清洗", [
        ("缺失值统计（记录维度）", _missing_stats),
        ("删除缺失记录", _drop_missing),
        ("缺失值填充（仅数值字段）", _fill_missing),
        ("IQR异常值检测与处理", _iqr_outliers),
        ("Z-score标准化与异常值处理", _zscore_process),
    ], session)


def _missing_stats(session):
    df = _active_df(session)
    if df is None:
        return
    stats = analysis.missing_record_stats(df)
    lines = [
        f"总记录数：{stats['total_records']}",
        f"完整记录数：{stats['complete_records']}",
        f"含缺失值的记录数：{stats['missing_records']}",
        f"含缺失值记录占比：{stats['missing_record_ratio']:.2%}",
        "按缺失字段数分布：",
    ]
    for count_missing, count in stats["missing_count_distribution"].items():
        lines.append(f"  缺失 {count_missing} 个字段的记录：{count} 条")
    text = "\n".join(lines)
    print(text)
    _offer_save(session, "缺失值统计", text)


def _drop_missing(session):
    df = _active_df(session)
    if df is None:
        return
    print("删除范围：1-任意字段缺失即删除整条记录  2-仅考虑指定字段")
    scope = ask("请选择删除范围", _int_range(1, 2))
    columns = _choose_columns(df, "请选择参与判断的字段") if scope == 2 else None
    new_df = dp.drop_missing_rows(df, columns)
    removed = len(df) - len(new_df)
    print(f"将删除 {removed} 条含缺失值的记录。")
    _apply_result(session, new_df, "删除缺失记录", f"删除 {removed} 条记录")


def _fill_missing(session):
    df = _active_df(session)
    if df is None:
        return
    col = _choose_column(df, "请选择数值字段", numeric=True)
    print(f"字段 '{col}' 缺失值数量：{int(df[col].isna().sum())}")
    print("填充方式：1-均值  2-中位数  3-众数  4-自定义值")
    option = ask("请选择填充方式", _int_range(1, 4))
    if option == 4:
        method = ask("请输入自定义数值", _numeric_text)
    else:
        method = ["mean", "median", "mode"][option - 1]
    new_df = _safe_call(dp.handle_missing_values_fill, df, col, method)
    if new_df is None:
        return
    _apply_result(session, new_df, "缺失值填充", f"字段={col}; 方式={method}")


def _iqr_outliers(session):
    df = _active_df(session)
    if df is None:
        return
    col = _choose_column(df, "请选择数值字段", numeric=True)
    lower, upper = analysis.iqr_bounds(df[col])
    outliers = analysis.detect_outliers_iqr(df, col)
    print(f"IQR 下界：{lower:.4f}，上界：{upper:.4f}，异常值数量：{len(outliers)}")
    if outliers.empty:
        print("未检测到异常值。")
        return
    print("异常值样本（前10条）：")
    print(outliers.head(10).to_string())
    print("处理方式：1-仅标记  2-替换为边界值  3-不处理")
    option = ask("请选择处理方式", _int_range(1, 3))
    if option == 3:
        return
    mode = "mark" if option == 1 else "replace"
    new_df = _safe_call(dp.handle_outliers, df, col, "iqr", mode)
    if new_df is None:
        return
    _apply_result(session, new_df, "IQR异常值处理", f"字段={col}; 方式={mode}")


def _zscore_process(session):
    df = _active_df(session)
    if df is None:
        return
    col = _choose_column(df, "请选择数值字段", numeric=True)
    print("操作：1-生成Z-score标准化列  2-按阈值检测并标记  3-按阈值检测并替换")
    option = ask("请选择操作", _int_range(1, 3))
    if option == 1:
        new_df = _safe_call(dp.zscore_normalize, df, col)
        if new_df is None:
            return
        _apply_result(session, new_df, "Z-score标准化", f"字段={col}")
        return
    threshold = ask("请输入Z-score阈值（正数，常用2~3）", _positive_float, default="3")
    count = int(analysis.zscore_outlier_mask(df, col, threshold).sum())
    print(f"阈值 {threshold} 下检测到异常值 {count} 条。")
    mode = "mark" if option == 2 else "replace"
    new_df = _safe_call(dp.handle_outliers, df, col, "zscore", mode, threshold)
    if new_df is None:
        return
    _apply_result(session, new_df, "Z-score异常值处理",
                  f"字段={col}; 阈值={threshold}; 方式={mode}")


# ============================================================ statistical analysis
def menu_analysis(session):
    run_menu("统计分析", [
        ("描述性统计", _descriptive),
        ("频数分布（等宽/等频分箱）", _distribution),
        ("相关系数分析", _correlation),
    ], session)


def _format_stats(column, stats):
    lines = [f"字段：{column}"]
    if "mean" in stats:
        quartiles = stats["quartiles"]
        lines += [
            f"均值：{stats['mean']:.4f}",
            f"中位数：{stats['median']:.4f}",
            f"标准差：{stats['std']:.4f}",
            f"极差：{stats['range']:.4f}",
            f"25%分位数（Q1）：{quartiles['25%']:.4f}",
            f"75%分位数（Q3）：{quartiles['75%']:.4f}",
        ]
    else:
        lines.append(f"唯一值个数：{stats['unique_count']}")
        lines.append(f"众数：{stats['mode']}")
        lines.append("取值明细（值：频数，频率）：")
        for value, count in stats["counts"].items():
            lines.append(f"  {value}：{count} 次，频率 {stats['frequencies'][value]:.2%}")
    return "\n".join(lines)


def _descriptive(session):
    df = _active_df(session)
    if df is None:
        return
    col = _choose_column(df, "请选择需要统计的字段")
    stats = _safe_call(analysis.get_descriptive_stats, df, col)
    if stats is None:
        return
    text = _format_stats(col, stats)
    print(text)
    _offer_save(session, "描述性统计", text)


def _distribution(session):
    df = _active_df(session)
    if df is None:
        return
    col = _choose_column(df, "请选择数值字段", numeric=True)
    print("分箱方式：1-等宽  2-等频")
    option = ask("请选择分箱方式", _int_range(1, 2))
    bins = ask("请输入分箱数（2-100）", _int_range(2, 100), default="10")
    method = "width" if option == 1 else "frequency"
    table = _safe_call(analysis.frequency_distribution, df, col, method, bins)
    if table is None:
        return
    label = "等宽" if option == 1 else "等频"
    text = f"字段：{col}（{label}分箱，{bins}箱）\n" + table.to_string(index=False)
    print(text)
    _offer_save(session, "频数分布", text)


def _correlation(session):
    df = _active_df(session)
    if df is None:
        return
    numeric_cols = [c for c in df.columns if analysis.is_numeric_column(df[c])]
    if len(numeric_cols) < 2:
        print("数值字段不足2个，无法计算相关系数。")
        return
    columns = _choose_columns(df, "请选择参与分析的数值字段（至少2个，逗号分隔）", numeric=True)
    if len(columns) < 2:
        print("请至少选择2个数值字段。")
        return
    print("相关系数方法：1-Pearson  2-Spearman")
    option = ask("请选择方法", _int_range(1, 2))
    method = "pearson" if option == 1 else "spearman"
    matrix = _safe_call(analysis.correlation_matrix, df, columns, method)
    if matrix is None:
        return
    text = f"{method} 相关系数矩阵：\n" + matrix.round(4).to_string()
    print(text)
    _offer_save(session, "相关系数分析", text)


# ============================================================ split & export
def menu_export(session):
    run_menu("数据拆分与导出", [
        ("按分类字段拆分并导出为Excel文件", _split_export_excel),
        ("批量导出为CSV文件", _export_csv),
        ("导出所有已选工作表为一个Excel文件", _export_workbook),
    ], session)


def _split_export_excel(session):
    df = _active_df(session)
    if df is None:
        return
    col = _choose_column(df, f"请选择拆分字段（唯一值不超过 {SPLIT_MAX_VALUES} 个）",
                         max_distinct=SPLIT_MAX_VALUES)
    use_rules = ask("导出前是否应用已配置的格式化规则？(y/n)", _yes_no)
    data = dp.apply_formatting_rules(df, session.rules) if use_rules else df
    groups = analysis.split_by_field(data, col)
    out_dir = ask("请输入输出目录", _dir_path, default=session.output_dir)
    io_utils.ensure_dir(out_dir)
    written, used = [], set()
    for label, sub in groups.items():
        name = _unique_name(io_utils.safe_filename(label), used)
        path = os.path.join(out_dir, f"{name}.xlsx")
        try:
            io_utils.export_excel({label: sub}, path)
        except ValueError as exc:
            print(f"导出 '{label}' 失败：{exc}")
            continue
        written.append(path)
    if written:
        print(f"已按字段 '{col}' 拆分导出 {len(written)} 个Excel文件到：{out_dir}")
        session.record("数据拆分导出", "导出文件", "\n".join(written))
    else:
        print("没有成功导出任何文件。")


def _export_csv(session):
    df = _active_df(session)
    if df is None:
        return
    print("导出范围：1-当前活动工作表  2-所有已选工作表")
    scope = ask("请选择导出范围", _int_range(1, 2))
    frames = {session.active_sheet: df} if scope == 1 else dict(session.frames)
    delimiter = _choose_delimiter()
    print("编码：1-utf-8  2-utf-8-sig（带BOM）  3-gbk")
    encoding = CSV_ENCODINGS[ask("请选择编码", _int_range(1, 3)) - 1]
    out_dir = ask("请输入输出目录", _dir_path, default=session.output_dir)
    use_rules = ask("导出前是否应用已配置的格式化规则？(y/n)", _yes_no)
    io_utils.ensure_dir(out_dir)
    written, used = [], set()
    for sheet, data in frames.items():
        if use_rules:
            data = dp.apply_formatting_rules(data, session.rules)
        name = _unique_name(io_utils.safe_filename(sheet), used)
        path = os.path.join(out_dir, f"{name}.csv")
        try:
            io_utils.export_csv(data, path, delimiter, encoding)
        except ValueError as exc:
            print(f"导出 '{sheet}' 失败：{exc}")
            continue
        written.append(path)
    if written:
        print(f"已导出 {len(written)} 个CSV文件到：{out_dir}")
        session.record("批量导出CSV", "导出文件", "\n".join(written))


def _export_workbook(session):
    if not session.frames:
        print("尚未导入数据。")
        return
    path = ask("请输入输出Excel文件路径（.xlsx）", _xlsx_path,
               default=os.path.join(session.output_dir, "exported.xlsx"))
    use_rules = ask("导出前是否应用已配置的格式化规则？(y/n)", _yes_no)
    frames = {name: (dp.apply_formatting_rules(d, session.rules) if use_rules else d)
              for name, d in session.frames.items()}
    try:
        mapping = io_utils.export_excel(frames, path)
    except ValueError as exc:
        print(f"导出失败：{exc}")
        return
    detail = "\n".join(f"{orig} -> {sheet}" for orig, sheet in mapping.items())
    print(f"已导出到：{path}\n工作表映射：\n{detail}")
    session.record("导出Excel", "导出文件", f"{path}\n{detail}")


# ============================================================ history
def menu_history(session):
    run_menu("历史记录", [
        ("查看操作历史", _view_history),
        ("查看某条记录的详细结果", _view_detail),
        ("保存历史记录到JSON文件", _save_history),
        ("加载历史记录JSON文件", _load_history),
    ], session)


def _all_entries(session):
    return session.history + session.loaded_history


def _view_history(session):
    entries = _all_entries(session)
    if not entries:
        print("暂无历史记录。")
        return
    for index, entry in enumerate(entries, 1):
        print(f"{index}. [{entry.timestamp}] {entry.operationType} | "
              f"结果类型：{entry.resultType or '无'} | "
              f"保存路径：{entry.savedPath or '未保存'}")


def _view_detail(session):
    entries = _all_entries(session)
    if not entries:
        print("暂无历史记录。")
        return
    index = ask("请输入记录编号", _int_range(1, len(entries)))
    entry = entries[index - 1]
    print(f"--- {entry.operationType}（{entry.timestamp}）---")
    print(entry.content or "（该记录无结果内容）")


def _save_history(session):
    default = os.path.join(session.output_dir, f"history_{session.session_id}.json")
    path = ask("请输入保存路径（.json）", _json_path, default=default)
    try:
        io_utils.write_json(path, [entry.to_dict() for entry in _all_entries(session)])
        print(f"历史记录已保存到：{path}")
    except ValueError as exc:
        print(f"保存失败：{exc}")


def _load_history(session):
    path = ask("请输入历史记录JSON文件路径", _existing_json)
    try:
        data = io_utils.read_json(path)
    except ValueError as exc:
        print(f"加载失败：{exc}")
        return
    session.loaded_history = [HistoryEntry.from_dict(item) for item in data
                              if isinstance(item, dict)]
    print(f"已加载 {len(session.loaded_history)} 条历史记录。")


# ============================================================ main menu
MAIN_MENU = [
    ("数据导入", menu_import),
    ("数据格式操作", menu_format),
    ("数据内容清洗", menu_cleaning),
    ("统计分析", menu_analysis),
    ("数据拆分与导出", menu_export),
    ("历史记录", menu_history),
]


def _print_main_menu():
    print("\n==================== 主菜单 ====================")
    for index, (label, _) in enumerate(MAIN_MENU, 1):
        print(f"  {index}. {label}")
    print("  0. 退出程序")


def run():
    """Run the interactive program."""
    session = Session()
    print("欢迎使用命令行数据预处理与分析工具")
    print("提示：在任意输入处输入 >N 可直接切换到主菜单第N项（>0 退出）。")
    choice = None
    while True:
        try:
            if choice is None:
                _print_main_menu()
                choice = ask("请选择功能编号", _int_range(0, len(MAIN_MENU)))
            if choice == 0:
                break
            MAIN_MENU[choice - 1][1](session)
            choice = None
        except JumpRequest as jump:
            if 0 <= jump.index <= len(MAIN_MENU):
                choice = jump.index
            else:
                print(f"输入错误：不存在编号为 {jump.index} 的功能。")
                choice = None
        except (KeyboardInterrupt, EOFError):
            print("\n已退出程序。")
            return
    print("感谢使用，再见！")
