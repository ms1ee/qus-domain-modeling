"""命令行交互界面：菜单系统、功能调度与状态管理。"""
import codecs
import os

import pandas as pd

from analysis import (correlation_coefficient, correlation_matrix, detect_outliers_iqr,
                      compute_iqr_bounds, frequency_distribution, get_descriptive_stats,
                      is_numerical_for_stats)
from data_loader import (TYPE_LABELS, build_field_metadata, infer_data_type, is_numeric_field,
                         list_sheet_names, read_sheets)
from data_processor import (FormattingRule, apply_date_standardization, apply_formatting_rule,
                            apply_number_format, apply_string_processing, apply_value_mapping,
                            apply_zscore_conversion, column_to_row, drop_missing_records,
                            export_split_csv, export_split_excel, fill_missing_with_value,
                            handle_missing_values_fill, handle_outliers, missing_statistics,
                            row_to_column, split_by_field)
from state import (HISTORY_FILE_NAME, OUTPUT_DIR, OperationHistory, load_saved_result,
                   save_dataframe)
from validators import (JumpTo, NavigationSignal, ReturnToMain, ValidationError, ask, ask_choice,
                        ask_float, ask_int, ask_yes_no, parse_column_list, parse_index_list,
                        parse_mapping_text, resolve_column)

DELIMITER_OPTIONS = {"1": (",", "逗号"), "2": (";", "分号"), "3": ("|", "竖线"),
                     "4": (" ", "空格"), "5": ("\n", "换行")}
QUALIFIER_OPTIONS = {"1": ("'", "单引号 'value'"), "2": ('"', "双引号 \"value\""),
                     "3": ("", "不加标记")}
NUMBER_FORMAT_OPTIONS = {"1": ("decimal", "小数格式（四舍五入到指定小数位）"),
                         "2": ("percent", "百分比格式"), "3": ("scientific", "科学计数法")}
DATE_FORMAT_OPTIONS = {"1": ("iso_date", "ISO 8601 日期 (YYYY-MM-DD)"),
                       "2": ("iso_datetime", "ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)")}
STRING_OPTIONS = {"1": ("upper", "转大写"), "2": ("lower", "转小写"),
                  "3": ("title", "首字母大写"), "4": ("trim", "去除首尾空格"),
                  "5": ("remove_spaces", "去除所有空格"), "6": ("filter_special", "过滤特殊字符")}
OUTLIER_OPTIONS = {"1": ("mark", "仅标记异常值（新增标记列）"),
                   "2": ("clip", "替换为 IQR 边界值"), "3": ("null", "替换为空值")}
FILL_OPTIONS = {"1": ("mean", "均值"), "2": ("median", "中位数"), "3": ("mode", "众数"),
                "4": ("custom", "自定义值")}
FREQ_OPTIONS = {"1": ("equal_width", "等宽分箱"), "2": ("equal_frequency", "等频分箱")}
CORR_OPTIONS = {"1": ("pearson", "Pearson"), "2": ("spearman", "Spearman")}
SPLIT_CSV_DELIMITERS = {"1": (",", "逗号"), "2": (";", "分号"), "3": ("|", "竖线"),
                        "4": ("\t", "制表符")}
ENCODING_OPTIONS = {"1": ("utf-8-sig", "UTF-8（带 BOM，Excel 友好）"), "2": ("utf-8", "UTF-8"),
                    "3": ("gbk", "GBK"), "4": ("custom", "自定义编码")}


class AppState:
    """应用状态：导入数据、工作数据、格式化规则与操作历史。"""

    def __init__(self):
        self.file_path = None
        self.sheets = {}
        self.working = {}
        self.active = None
        self.preview_rows = 10
        self.rule = FormattingRule()
        self.output_dir = OUTPUT_DIR
        self.history = OperationHistory(os.path.join(OUTPUT_DIR, HISTORY_FILE_NAME))

    def require_df(self) -> pd.DataFrame:
        if self.active is None or self.active not in self.working:
            raise ValueError("请先在“数据导入”中导入数据。")
        return self.working[self.active]

    def set_df(self, df: pd.DataFrame) -> None:
        self.working[self.active] = df


def record_operation(state: AppState, label: str, path: str = "", code: str = "") -> None:
    state.history.add(label, path, code)


# ---------------------------------------------------------------- 菜单框架

def print_menu(title, items):
    print("\n" + "=" * 50)
    print(f" {title}")
    print("=" * 50)
    for key, label, _ in items:
        print(f"  {key}. {label}")
    print("  0. 返回上级菜单    /m 返回主菜单    /编号 直接跳转到主功能")


def run_action(func, state):
    try:
        func(state)
    except NavigationSignal:
        raise
    except (EOFError, KeyboardInterrupt):
        raise
    except Exception as exc:
        print(f"操作失败：{exc}")


def run_submenu(title, items, state):
    while True:
        print_menu(title, items)
        choice = ask("请选择功能编号：")
        if choice == "0":
            return
        matched = [item for item in items if item[0] == choice]
        if not matched:
            print("无效的选项，请重新输入。")
            continue
        run_action(matched[0][2], state)


def choose_option(prompt, options):
    print(prompt)
    for key, (_, label) in options.items():
        print(f"  {key}. {label}")
    key = ask_choice("请输入编号：", list(options))
    return options[key][0]


def show_columns(df):
    print("可选字段：")
    for i, col in enumerate(df.columns, 1):
        tag = "（数值）" if is_numeric_field(df[col]) else ""
        print(f"  {i}. {col}{tag}")


def ask_column(df, prompt, numeric_only=False):
    show_columns(df)
    while True:
        try:
            return resolve_column(df, ask(prompt), numeric_only)
        except ValidationError as exc:
            print(exc)


def ask_column_list(df, prompt, numeric_only=False):
    show_columns(df)
    while True:
        try:
            return parse_column_list(df, ask(prompt), numeric_only)
        except ValidationError as exc:
            print(exc)


def offer_save(state, df, operation_label):
    if not ask_yes_no("是否将结果保存到文件？", default=False):
        record_operation(state, operation_label)
        return
    fmt = choose_option("请选择保存格式：", {"1": ("xlsx", "Excel (.xlsx)"), "2": ("csv", "CSV (.csv)")})
    path = save_dataframe(df, state.output_dir, operation_label, fmt)
    record_operation(state, operation_label, path)
    print(f"结果已保存：{path}")


def _fmt_num(value):
    if value is None or pd.isna(value):
        return "N/A"
    return f"{value:.4f}"


# ---------------------------------------------------------------- 一级菜单：数据导入

def menu_import(state):
    run_submenu("数据导入", [
        ("1", "导入 Excel 文件（单个 / 多个 / 全部工作表）", import_workbook),
        ("2", "切换当前工作表", switch_sheet),
        ("3", "查看数据元信息", show_metadata),
        ("4", "数据预览", preview_data),
        ("5", "设置默认预览行数", set_preview_rows),
    ], state)


def import_workbook(state):
    path = ask("请输入 Excel 文件路径（.xlsx / .xls）：").strip('"')
    names = list_sheet_names(path)
    print(f"工作簿共 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    mode = ask_choice("导入方式：1-单个工作表  2-多个工作表  3-全部工作表：", ["1", "2", "3"])
    if mode == "1":
        idx = ask_int("请输入工作表编号：", 1, len(names))
        selected = [names[idx - 1]]
    elif mode == "2":
        while True:
            try:
                selected = [names[i] for i in parse_index_list(ask("请输入工作表编号（逗号分隔，如 1,3）："), len(names))]
                break
            except ValidationError as exc:
                print(exc)
    else:
        selected = list(names)
    data = read_sheets(path, selected)
    state.file_path = path
    state.sheets = data
    state.working = {k: v.copy() for k, v in data.items()}
    state.active = selected[0]
    print(f"导入成功，已导入 {len(selected)} 个工作表，当前工作表：{state.active}")
    show_metadata(state)
    record_operation(state, "数据导入", path, "1")


def switch_sheet(state):
    if not state.sheets:
        raise ValueError("尚未导入任何工作表。")
    names = list(state.sheets)
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}" + ("  <- 当前" if name == state.active else ""))
    idx = ask_int("请输入要切换的工作表编号：", 1, len(names))
    state.active = names[idx - 1]
    print(f"当前工作表已切换为：{state.active}")


def show_metadata(state):
    df = state.require_df()
    print(f"当前工作表：{state.active}（已导入 {len(state.sheets)} 个工作表，"
          f"{len(df)} 条记录，{len(df.columns)} 个字段）")
    print(f"{'序号':<6}{'字段名':<24}{'数据类型':<10}{'是否分类':<10}{'缺失比例':>10}")
    for i, row in enumerate(build_field_metadata(df), 1):
        print(f"{i:<6}{str(row['name']):<24}{TYPE_LABELS[row['dataType']]:<10}"
              f"{('是' if row['isCategorical'] else '否'):<10}{row['missingRatio'] * 100:>9.2f}%")


def preview_data(state):
    df = state.require_df()
    n = ask_int(f"请输入预览行数（回车默认 {state.preview_rows}）：", 1, 1000,
                default=state.preview_rows)
    print(df.head(n).to_string())


def set_preview_rows(state):
    state.preview_rows = ask_int("请输入默认预览行数（1-1000）：", 1, 1000)
    print(f"默认预览行数已设置为 {state.preview_rows}。")


# ---------------------------------------------------------------- 一级菜单：数据格式操作

def menu_format(state):
    run_submenu("数据格式操作", [
        ("1", "行列转换（行转列 / 列转行）", row_column_menu),
        ("2", "数据格式化", data_format_menu),
    ], state)


def row_column_menu(state):
    df = state.require_df()
    print("转换方向：1-行转列（按聚合字段分组合并值）  2-列转行（逐行合并多列，逗号分隔）")
    direction = ask_choice("请选择转换方向：", ["1", "2"])
    if direction == "1":
        key = ask_column(df, "请输入聚合字段（名称或编号）：")
        value = ask_column(df, "请输入需要合并的值字段（名称或编号）：")
        delimiter = choose_option("请选择分隔符：", DELIMITER_OPTIONS)
        connector = ask("请输入中间连接符（可留空）：")
        prefix = ask("请输入前缀文本（可留空）：")
        suffix = ask("请输入后缀文本（可留空）：")
        result = row_to_column(df, key, value, delimiter, connector, prefix, suffix)
        label = "行转列"
    else:
        columns = ask_column_list(df, "请输入需要逐行合并的字段（逗号分隔）：")
        qualifier = choose_option("请选择文本标记方式：", QUALIFIER_OPTIONS)
        connector = ask("请输入中间连接符（可留空，分隔符固定为逗号）：")
        prefix = ask("请输入前缀文本（可留空）：")
        suffix = ask("请输入后缀文本（可留空）：")
        result = column_to_row(df, columns, qualifier, connector, prefix, suffix)
        label = "列转行"
    print("转换结果预览：")
    print(result.head(state.preview_rows).to_string())
    offer_save(state, result, label)


def data_format_menu(state):
    run_submenu("数据格式化（作用于当前工作数据）", [
        ("1", "枚举值替换（原值=新值）", format_value_mapping),
        ("2", "数值格式化（小数位 / 百分比 / 科学计数法）", format_numbers),
        ("3", "日期标准化（ISO 8601）", format_dates),
        ("4", "字符串处理（大小写 / 空格 / 特殊字符）", format_strings),
        ("5", "查看当前格式化规则", show_rule),
        ("6", "将格式化规则应用到当前数据", apply_rule_to_working),
    ], state)


def format_value_mapping(state):
    df = state.require_df()
    col = ask_column(df, "请输入需要替换的字段（名称或编号）：")
    print("请输入映射关系，格式为 原值=新值，多组用逗号分隔，例如：男=M,女=F")
    while True:
        try:
            mapping = parse_mapping_text(ask("映射关系："))
            break
        except ValidationError as exc:
            print(exc)
    state.set_df(apply_value_mapping(df, col, mapping))
    state.rule.value_mappings[col] = {**state.rule.value_mappings.get(col, {}), **mapping}
    record_operation(state, "枚举值替换", "", "2")
    print(f"已完成枚举值替换，共应用 {len(mapping)} 组映射。")


def format_numbers(state):
    df = state.require_df()
    col = ask_column(df, "请输入需要格式化的数值字段（名称或编号）：", numeric_only=True)
    places = ask_int("请输入小数位数（0-10）：", 0, 10)
    fmt = choose_option("请选择数值格式：", NUMBER_FORMAT_OPTIONS)
    state.set_df(apply_number_format(df, col, places, fmt))
    state.rule.number_settings[col] = (places, fmt)
    record_operation(state, "数值格式化", "", "2")
    print(f"字段 {col} 已完成数值格式化。")


def format_dates(state):
    df = state.require_df()
    col = ask_column(df, "请输入需要标准化的日期字段（名称或编号）：")
    if infer_data_type(df[col]) != "date":
        raise ValueError(f"字段 {col} 不是日期类型，无法进行日期标准化。")
    fmt = choose_option("请选择 ISO 8601 输出格式：", DATE_FORMAT_OPTIONS)
    state.set_df(apply_date_standardization(df, col, fmt))
    state.rule.date_settings[col] = fmt
    record_operation(state, "日期标准化", "", "2")
    print(f"字段 {col} 已标准化为 ISO 8601 格式。")


def format_strings(state):
    df = state.require_df()
    col = ask_column(df, "请输入需要处理的字段（名称或编号）：")
    mode = choose_option("请选择字符串处理方式：", STRING_OPTIONS)
    state.set_df(apply_string_processing(df, col, mode))
    state.rule.string_settings[col] = mode
    record_operation(state, "字符串处理", "", "2")
    print(f"字段 {col} 字符串处理完成。")


def show_rule(state):
    rule = state.rule
    if rule.is_empty():
        print("当前尚未配置格式化规则。")
        return
    for col, mapping in rule.value_mappings.items():
        print(f"枚举替换 [{col}]: {mapping}")
    for col, (places, fmt) in rule.number_settings.items():
        print(f"数值格式 [{col}]: 小数位={places}, 格式={fmt}")
    for col, fmt in rule.date_settings.items():
        print(f"日期格式 [{col}]: {fmt}")
    for col, mode in rule.string_settings.items():
        print(f"字符串处理 [{col}]: {mode}")


def apply_rule_to_working(state):
    if state.rule.is_empty():
        raise ValueError("当前尚未配置任何格式化规则。")
    state.set_df(apply_formatting_rule(state.require_df(), state.rule))
    record_operation(state, "应用格式化规则", "", "2")
    print("格式化规则已应用到当前工作数据。")


# ---------------------------------------------------------------- 一级菜单：数据内容清洗

def menu_cleaning(state):
    run_submenu("数据内容清洗", [
        ("1", "缺失值统计（按记录维度）", show_missing_statistics),
        ("2", "缺失值处理（删除 / 填充）", handle_missing),
        ("3", "IQR 异常值检测与处理", handle_iqr_outliers),
        ("4", "Z-score 标准化转换与异常标记", handle_zscore),
    ], state)


def show_missing_statistics(state):
    stats = missing_statistics(state.require_df())
    print(f"总记录数：{stats['totalRecords']}")
    print(f"含缺失值记录数：{stats['missingRecordCount']}")
    print(f"缺失记录占比：{stats['missingRatio'] * 100:.2f}%")


def handle_missing(state):
    df = state.require_df()
    strategy = choose_option("请选择缺失值处理方式：", {
        "1": ("delete", "删除含缺失值的记录"),
        "2": ("fill", "填充数值字段的缺失值"),
    })
    if strategy == "delete":
        text = ask("请输入参与判断的字段（逗号分隔，回车表示全部字段）：")
        columns = parse_column_list(df, text) if text else None
        new_df = drop_missing_records(df, columns)
        removed = len(df) - len(new_df)
        state.set_df(new_df)
        record_operation(state, "删除缺失值记录", "", "3")
        print(f"已删除 {removed} 条记录，剩余 {len(new_df)} 条。")
        return
    text = ask("请输入要填充的数值字段（名称/编号，输入 * 表示全部含缺失值的数值字段）：")
    if text == "*":
        targets = [c for c in df.columns if is_numeric_field(df[c]) and df[c].isna().any()]
    else:
        targets = [resolve_column(df, text, numeric_only=True)]
    if not targets:
        print("没有需要填充的数值字段。")
        return
    method = choose_option("请选择填充方式：", FILL_OPTIONS)
    custom_value = ask_float("请输入自定义填充值（数值）：") if method == "custom" else None
    new_df = df
    for col in targets:
        if method == "custom":
            new_df = fill_missing_with_value(new_df, col, custom_value)
        else:
            new_df = handle_missing_values_fill(new_df, col, method)
    state.set_df(new_df)
    record_operation(state, "缺失值填充", "", "3")
    print(f"已完成 {len(targets)} 个数值字段的缺失值填充。")


def handle_iqr_outliers(state):
    df = state.require_df()
    col = ask_column(df, "请输入需要检测的数值字段（名称或编号）：", numeric_only=True)
    q1, q3, lower, upper = compute_iqr_bounds(df, col)
    outliers = detect_outliers_iqr(df, col)
    print(f"Q1={q1:.4f}  Q3={q3:.4f}  下界={lower:.4f}  上界={upper:.4f}")
    print(f"检测到异常值 {len(outliers)} 条。")
    if len(outliers):
        print(outliers.head(state.preview_rows).to_string())
    mode = choose_option("请选择异常值处理方式：", OUTLIER_OPTIONS)
    new_df, count = handle_outliers(df, col, mode)
    state.set_df(new_df)
    record_operation(state, "IQR异常值处理", "", "3")
    print(f"已处理 {count} 个异常值（方式：{mode}）。")


def handle_zscore(state):
    df = state.require_df()
    col = ask_column(df, "请输入需要转换的数值字段（名称或编号）：", numeric_only=True)
    threshold = ask_float("请输入 Z-score 阈值（大于 0，常用 2 或 3）：", min_value=0,
                          exclusive_min=True)
    new_df, count = apply_zscore_conversion(df, col, threshold)
    state.set_df(new_df)
    record_operation(state, "Z-score转换", "", "3")
    print(f"已新增 {col}_zscore 列，超过阈值 {threshold} 的异常记录 {count} 条（标记列 {col}_Z异常）。")


# ---------------------------------------------------------------- 一级菜单：统计分析

def menu_analysis(state):
    run_submenu("统计分析", [
        ("1", "描述性统计", descriptive_menu),
        ("2", "数值字段频数分布", frequency_menu),
        ("3", "字段相关系数", correlation_menu),
    ], state)


def describe_rows(df, column):
    stats = get_descriptive_stats(df, column)
    rows = []
    if "mean" in stats:
        rows = [("类型", "数值字段"), ("均值", _fmt_num(stats["mean"])),
                ("中位数", _fmt_num(stats["median"])), ("标准差", _fmt_num(stats["std"])),
                ("极差", _fmt_num(stats["range"])),
                ("Q1 (25%)", _fmt_num(stats["quartiles"]["25%"])),
                ("Q3 (75%)", _fmt_num(stats["quartiles"]["75%"]))]
    else:
        rows = [("类型", "分类字段"), ("唯一值数量", stats["unique_count"]), ("众数", stats["mode"])]
        for value, count in stats["counts"].items():
            rate = stats["frequencies"][value]
            rows.append((f"取值[{value}]", f"频数 {count}，频率 {rate:.2%}"))
    return [{"字段": column, "指标": k, "值": v} for k, v in rows]


def descriptive_menu(state):
    df = state.require_df()
    text = ask("请输入需要统计的字段（名称或编号，输入 * 表示全部字段）：")
    if text == "*":
        cols = list(df.columns)
    else:
        cols = [resolve_column(df, text)]
    summary = []
    for col in cols:
        rows = describe_rows(df, col)
        summary.extend(rows)
        for row in rows:
            print(f"[{row['字段']}] {row['指标']}: {row['值']}")
    offer_save(state, pd.DataFrame(summary, columns=["字段", "指标", "值"]), "描述性统计")


def frequency_menu(state):
    df = state.require_df()
    col = ask_column(df, "请输入数值字段（名称或编号）：", numeric_only=True)
    method = choose_option("请选择分箱方式：", FREQ_OPTIONS)
    bins = ask_int("请输入分箱数（2-100）：", 2, 100)
    table = frequency_distribution(df, col, method, bins)
    print(table.to_string(index=False))
    offer_save(state, table, "频数分布")


def correlation_menu(state):
    df = state.require_df()
    numeric_cols = [c for c in df.columns if is_numeric_field(df[c])]
    if len(numeric_cols) < 2:
        raise ValueError("数据中数值字段不足两个，无法计算相关系数。")
    cols = ask_column_list(df, "请输入两个或以上数值字段（逗号分隔）：", numeric_only=True)
    if len(cols) < 2:
        raise ValueError("至少需要选择两个数值字段。")
    method = choose_option("请选择相关系数方法：", CORR_OPTIONS)
    if len(cols) == 2:
        coef = correlation_coefficient(df, cols[0], cols[1], method)
        print(f"{cols[0]} 与 {cols[1]} 的 {method} 相关系数：{coef:.4f}")
    matrix = correlation_matrix(df, cols, method)
    print(matrix.round(4).to_string())
    offer_save(state, matrix.reset_index().rename(columns={"index": "字段"}), "相关系数")


# ---------------------------------------------------------------- 一级菜单：数据拆分与导出

def menu_export(state):
    run_submenu("数据拆分与导出", [
        ("1", "按字段拆分并导出为独立 Excel 文件（工作表名为字段值）", split_export_excel),
        ("2", "按字段拆分并批量导出 CSV", split_export_csv_menu),
    ], state)


def _choose_split(state):
    df = state.require_df()
    col = ask_column(df, "请输入拆分字段（名称或编号）：")
    groups = split_by_field(df, col)
    print(f"按字段 {col} 拆分，共 {len(groups)} 组：")
    for key, sub in groups.items():
        print(f"  {key}: {len(sub)} 条")
    return groups


def _ask_rule_use(state):
    if state.rule.is_empty():
        return None
    if ask_yes_no("是否应用已配置的格式化规则？", default=True):
        return state.rule
    return None


def split_export_excel(state):
    groups = _choose_split(state)
    rule = _ask_rule_use(state)
    base = ask("请输入输出文件名前缀（回车使用当前工作表名）：") or str(state.active)
    dest = ask(f"请输入输出目录（回车默认 {state.output_dir}）：") or state.output_dir
    paths = export_split_excel(groups, dest, base, rule)
    for path in paths:
        record_operation(state, "拆分导出Excel", path, "5")
    print(f"已导出 {len(paths)} 个 Excel 文件：")
    for path in paths:
        print(f"  {path}")


def _ask_encoding():
    text = ask_choice("请选择 CSV 编码：", list(ENCODING_OPTIONS))
    if ENCODING_OPTIONS[text][0] != "custom":
        return ENCODING_OPTIONS[text][0]
    while True:
        encoding = ask("请输入编码名称：")
        try:
            codecs.lookup(encoding)
            return encoding
        except LookupError:
            print("输入无效，不支持的编码。")


def split_export_csv_menu(state):
    groups = _choose_split(state)
    rule = _ask_rule_use(state)
    delimiter = choose_option("请选择 CSV 分隔符：", SPLIT_CSV_DELIMITERS)
    print("请选择编码：")
    for key, (value, label) in ENCODING_OPTIONS.items():
        print(f"  {key}. {label}")
    encoding = _ask_encoding()
    base = ask("请输入输出文件名前缀（回车使用当前工作表名）：") or str(state.active)
    dest = ask(f"请输入输出目录（回车默认 {state.output_dir}）：") or state.output_dir
    paths = export_split_csv(groups, dest, base, delimiter, encoding, rule)
    for path in paths:
        record_operation(state, "批量导出CSV", path, "5")
    print(f"已导出 {len(paths)} 个 CSV 文件：")
    for path in paths:
        print(f"  {path}")


# ---------------------------------------------------------------- 一级菜单：操作历史

def menu_history(state):
    run_submenu("操作历史", [
        ("1", "查看操作历史", show_history),
        ("2", "加载历史保存结果并预览", load_history_result),
        ("3", "保存当前工作数据", save_current_data),
    ], state)


def show_history(state):
    records = state.history.list_records()
    if not records:
        print("暂无操作历史记录。")
        return
    print(f"{'序号':<6}{'时间':<22}{'操作类型':<20}{'保存结果文件'}")
    for i, rec in enumerate(records, 1):
        print(f"{i:<6}{rec.get('timestamp', ''):<22}{rec.get('operationType', ''):<20}"
              f"{rec.get('savedResultPath', '') or '-'}")


def load_history_result(state):
    records = state.history.list_records()
    if not records:
        raise ValueError("暂无操作历史记录。")
    show_history(state)
    idx = ask_int("请输入要加载的记录序号：", 1, len(records))
    path = records[idx - 1].get("savedResultPath", "")
    if not path:
        raise ValueError("该记录没有保存的结果文件。")
    df = load_saved_result(path)
    print(f"已加载结果：{path}（{len(df)} 条记录）")
    print(df.head(state.preview_rows).to_string())


def save_current_data(state):
    df = state.require_df()
    offer_save(state, df, f"当前数据_{state.active}")


# ---------------------------------------------------------------- 主菜单与主循环

MAIN_ITEMS = [
    ("1", "数据导入", menu_import),
    ("2", "数据格式操作", menu_format),
    ("3", "数据内容清洗", menu_cleaning),
    ("4", "统计分析", menu_analysis),
    ("5", "数据拆分与导出", menu_export),
    ("6", "操作历史", menu_history),
]


def print_main_menu():
    print("\n" + "=" * 50)
    print(" 命令行数据预处理与分析工具 - 主菜单")
    print("=" * 50)
    for key, label, _ in MAIN_ITEMS:
        print(f"  {key}. {label}")
    print("  0. 退出程序")
    print("  提示：在任意菜单输入 /m 返回主菜单，输入 /编号 直接跳转到对应功能")


def run():
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具！")
    pending = None
    while True:
        try:
            if pending is None:
                print_main_menu()
                code = ask("请选择功能编号：")
                if code == "0":
                    print("感谢使用，再见！")
                    return
            else:
                code = pending
                pending = None
            entry = [item for item in MAIN_ITEMS if item[0] == code]
            if not entry:
                print("无效的选项，请重新输入。")
                continue
            run_action(entry[0][2], state)
        except JumpTo as jump:
            pending = jump.target
        except ReturnToMain:
            pending = None
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            return
