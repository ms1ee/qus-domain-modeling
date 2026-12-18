"""Interactive command-line interface with menus and input validation."""

import os

import pandas as pd

import analysis
import data_io
import data_processor
import exporter
from state import History

MAX_SHOW_ROWS = 200

MAIN_MENU_ITEMS = [
    ("1", "数据导入与元数据"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "历史记录"),
]

DELIMITER_OPTIONS = [("逗号 ,", ","), ("分号 ;", ";"), ("竖线 |", "|"),
                     ("空格", " "), ("换行", "\n")]
CSV_DELIMITER_OPTIONS = [("逗号 ,", ","), ("分号 ;", ";"), ("竖线 |", "|"),
                         ("制表符", "\t")]
ENCODING_OPTIONS = ["utf-8-sig", "gbk", "utf-8"]
STRING_MODE_LABELS = [
    ("转大写", "upper"), ("转小写", "lower"), ("首字母大写", "title"),
    ("去除首尾空格", "trim"), ("去除所有空格", "remove_spaces"),
    ("过滤特殊字符", "filter_special"),
]
NUMBER_MODE_LABELS = [("固定小数位", "fixed"), ("百分比", "percent"),
                      ("科学计数法", "scientific")]


class Back(Exception):
    """Raised by typing 'm' to return to the main menu."""


class Jump(Exception):
    """Raised by typing '@<n>' to switch directly to another top-level function."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class Session:
    """Holds the state of the current working session."""

    def __init__(self):
        self.source_path = None
        self.datasets = {}
        self.current = None
        self.results = {}
        self.format_rules = []
        self.preview_rows = 10
        self.history = History()

    def has_data(self):
        return self.current is not None and self.current in self.datasets

    def active(self):
        return self.datasets[self.current]

    def set_active(self, df):
        self.datasets[self.current] = df


# ---------------------------------------------------------------------------
# Input helpers
# ---------------------------------------------------------------------------

def ask(prompt):
    """Read a stripped line. Handles 'm' (back to main) and '@n' (direct switch)."""
    while True:
        raw = input(prompt).strip()
        if raw.lower() == "m":
            raise Back()
        if raw.startswith("@"):
            target = raw[1:].strip()
            if target in MENUS:
                raise Jump(target)
            print("无效的功能编号，可输入 @1 至 @6 直接切换功能。")
            continue
        return raw


def text_input(prompt):
    """Read free text (for optional connectors/prefixes/suffixes)."""
    return input(prompt)


def ask_int(prompt, minimum=None, maximum=None, default=None):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"请输入不小于 {minimum} 的整数。")
            continue
        if maximum is not None and value > maximum:
            print(f"请输入不大于 {maximum} 的整数。")
            continue
        return value


def ask_float(prompt, default=None, positive=False):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入无效，请输入数值。")
            continue
        if positive and value <= 0:
            print("请输入大于 0 的数值。")
            continue
        return value


def ask_yes_no(prompt):
    while True:
        raw = ask(prompt).lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y(是) 或 n(否)。")


def ask_choice(prompt, options):
    """Show numbered options and return the 0-based index of the choice."""
    for index, option in enumerate(options, 1):
        print(f"  {index}. {option}")
    while True:
        raw = ask(prompt)
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print(f"请输入 1 到 {len(options)} 之间的编号。")


def _resolve_column(df, token):
    if token.isdigit() and 1 <= int(token) <= len(df.columns):
        return df.columns[int(token) - 1]
    for column in df.columns:
        if str(column) == token:
            return column
    return None


def print_columns(df, numeric=False):
    print("可选字段:")
    for index, column in enumerate(df.columns, 1):
        if numeric and not analysis.is_numeric_column(df[column]):
            continue
        field_type = data_io.classify_column(df[column])
        print(f"  {index}. {column} ({field_type})")


def ask_column(df, prompt, numeric=False):
    print_columns(df, numeric)
    while True:
        raw = ask(prompt)
        column = _resolve_column(df, raw)
        if column is None:
            print("字段编号或名称无效，请重新输入。")
            continue
        if numeric and not analysis.is_numeric_column(df[column]):
            print("该字段不是数值字段，请重新选择。")
            continue
        return column


def ask_columns(df, prompt):
    print_columns(df)
    while True:
        raw = ask(prompt).replace("，", ",")
        tokens = [t.strip() for t in raw.split(",") if t.strip()]
        chosen = []
        valid = bool(tokens)
        for token in tokens:
            column = _resolve_column(df, token)
            if column is None:
                valid = False
                break
            if column not in chosen:
                chosen.append(column)
        if valid and chosen:
            return chosen
        print("字段选择无效，请输入有效的字段编号或名称（多个用逗号分隔）。")


def ask_output_path(prompt, extension):
    while True:
        raw = ask(prompt).strip('"').strip("'")
        if not raw:
            print("路径不能为空，请重新输入。")
            continue
        if not raw.lower().endswith(extension):
            raw += extension
        directory = os.path.dirname(os.path.abspath(raw))
        if not os.path.isdir(directory):
            print("输出目录不存在，请重新输入。")
            continue
        if os.path.exists(raw) and not ask_yes_no("文件已存在，是否覆盖? (y/n): "):
            continue
        return raw


def ask_directory(prompt):
    while True:
        raw = ask(prompt).strip('"').strip("'")
        if raw and os.path.isdir(raw):
            return raw
        print("目录不存在，请重新输入。")


def ask_mapping():
    while True:
        raw = text_input("请输入映射关系(格式: 原值=新值，多组用逗号分隔): ")
        raw = raw.replace("，", ",")
        mapping = {}
        valid = True
        for part in raw.split(","):
            part = part.strip()
            if not part:
                continue
            if "=" not in part:
                valid = False
                break
            key, value = part.split("=", 1)
            key = key.strip()
            if not key:
                valid = False
                break
            mapping[key] = value.strip()
        if valid and mapping:
            return mapping
        print("映射格式错误，请使用 原值=新值 形式，且至少包含一组映射。")


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

def print_title(text):
    line = "=" * 56
    print(f"\n{line}\n{text}\n{line}")


def print_dict(data, indent=0):
    pad = "  " * indent
    for key, value in data.items():
        if isinstance(value, dict):
            print(f"{pad}{key}:")
            print_dict(value, indent + 1)
        else:
            print(f"{pad}{key}: {value}")


def show_result(obj):
    if isinstance(obj, pd.DataFrame):
        if len(obj) > MAX_SHOW_ROWS:
            print(obj.head(MAX_SHOW_ROWS).to_string())
            print(f"... 共 {len(obj)} 行，仅显示前 {MAX_SHOW_ROWS} 行")
        else:
            print(obj.to_string())
    elif isinstance(obj, dict):
        print_dict(obj)
    elif obj is None:
        print("（该记录没有结果数据）")
    else:
        print(obj)


def require_data(session):
    if not session.has_data():
        print("尚未导入数据，请先执行【数据导入与元数据】。")
        return False
    return True


def describe_rule(rule):
    kind, column, params = rule
    if kind == data_processor.RULE_ENUM:
        return f"枚举替换 [{column}]: {params['mapping']}"
    if kind == data_processor.RULE_NUMBER:
        return f"数值格式化 [{column}]: 小数位={params['decimals']}, 模式={params['mode']}"
    if kind == data_processor.RULE_DATE:
        return f"日期标准化 [{column}]: ISO 8601 {'(含时间)' if params['include_time'] else '(仅日期)'}"
    return f"字符串处理 [{column}]: {params['mode']}"


# ---------------------------------------------------------------------------
# Menu 1: data import and metadata
# ---------------------------------------------------------------------------

def menu_import(session):
    while True:
        print_title("数据导入与元数据")
        print("  1. 导入Excel文件\n  2. 查看字段元数据\n  3. 数据预览\n"
              "  4. 切换当前工作表\n  0. 返回主菜单")
        choice = ask("请选择操作编号: ")
        if choice == "0":
            return
        if choice == "1":
            action_import(session)
        elif choice == "2":
            if require_data(session):
                print(data_io.build_metadata(session.active()).to_string(index=False))
        elif choice == "3":
            if require_data(session):
                n = ask_int("请输入预览行数(1-1000，回车默认 %d): " % session.preview_rows,
                            1, 1000, default=session.preview_rows)
                session.preview_rows = n
                print(data_io.preview_data(session.active(), n).to_string())
        elif choice == "4":
            if not require_data(session):
                continue
            names = list(session.datasets)
            if len(names) <= 1:
                print("当前只有一个工作表。")
                continue
            index = ask_choice("请选择工作表: ", names)
            session.current = names[index]
            print(f"已切换到工作表: {session.current}")
        else:
            print("无效的选择，请重新输入。")


def action_import(session):
    raw_path = ask("请输入Excel文件路径: ").strip('"').strip("'")
    data_io.validate_excel_path(raw_path)
    names = data_io.list_sheet_names(raw_path)
    print(f"共发现 {len(names)} 个工作表:")
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    print("输入编号选择单个工作表；多个编号用逗号分隔；输入 all 批量导入全部。")
    while True:
        raw = ask("请选择工作表: ")
        if raw.lower() == "all":
            selected = list(names)
            break
        try:
            indexes = [int(x) for x in raw.replace("，", ",").split(",") if x.strip()]
        except ValueError:
            print("请输入有效的工作表编号。")
            continue
        if not indexes or any(i < 1 or i > len(names) for i in indexes):
            print(f"工作表编号必须在 1 到 {len(names)} 之间。")
            continue
        selected = [names[i - 1] for i in dict.fromkeys(indexes)]
        break
    datasets = data_io.load_sheets(raw_path, selected)
    session.source_path = raw_path
    session.datasets = datasets
    session.current = selected[0]
    session.results = {}
    session.history.add("数据导入", f"{os.path.basename(raw_path)}: {', '.join(selected)}")
    print("导入完成:")
    for name in selected:
        shape = datasets[name].shape
        print(f"  {name}: {shape[0]} 行 x {shape[1]} 列")


# ---------------------------------------------------------------------------
# Menu 2: data format operations
# ---------------------------------------------------------------------------

def menu_format(session):
    while True:
        print_title("数据格式操作")
        print("  1. 行转列（聚合）\n  2. 列转行（逐行合并）\n  3. 枚举值替换\n"
              "  4. 数值格式化\n  5. 日期标准化\n  6. 字符串处理\n"
              "  7. 查看格式规则\n  8. 清空格式规则\n  9. 预览应用格式规则后的数据\n"
              "  0. 返回主菜单")
        choice = ask("请选择操作编号: ")
        if choice == "0":
            return
        if choice in ("1", "2", "3", "4", "5", "6", "9"):
            if not require_data(session):
                continue
        if choice == "1":
            action_row_to_column(session)
        elif choice == "2":
            action_column_to_row(session)
        elif choice == "3":
            df = session.active()
            column = ask_column(df, "请选择需替换的字段: ")
            mapping = ask_mapping()
            _add_rule(session, (data_processor.RULE_ENUM, column, {"mapping": mapping}))
        elif choice == "4":
            df = session.active()
            column = ask_column(df, "请选择需格式化的数值字段: ", numeric=True)
            decimals = ask_int("请输入小数位数(0-10，回车默认2): ", 0, 10, default=2)
            idx = ask_choice("请选择数值格式模式: ", [label for label, _ in NUMBER_MODE_LABELS])
            mode = NUMBER_MODE_LABELS[idx][1]
            _add_rule(session, (data_processor.RULE_NUMBER, column,
                                {"decimals": decimals, "mode": mode}))
        elif choice == "5":
            df = session.active()
            column = ask_column(df, "请选择需标准化的日期字段: ")
            include_time = ask_yes_no("是否包含时间部分(ISO 8601 完整格式)? (y/n): ")
            _add_rule(session, (data_processor.RULE_DATE, column,
                                {"include_time": include_time}))
        elif choice == "6":
            df = session.active()
            column = ask_column(df, "请选择需处理的文本字段: ")
            idx = ask_choice("请选择字符串处理模式: ", [label for label, _ in STRING_MODE_LABELS])
            mode = STRING_MODE_LABELS[idx][1]
            _add_rule(session, (data_processor.RULE_STRING, column, {"mode": mode}))
        elif choice == "7":
            if not session.format_rules:
                print("当前没有格式规则。")
            for index, rule in enumerate(session.format_rules, 1):
                print(f"  {index}. {describe_rule(rule)}")
        elif choice == "8":
            session.format_rules = []
            print("格式规则已清空。")
        elif choice == "9":
            if not session.format_rules:
                print("当前没有格式规则。")
                continue
            n = ask_int("请输入预览行数(回车默认 %d): " % session.preview_rows,
                        1, 1000, default=session.preview_rows)
            out = data_processor.apply_format_rules(session.active(), session.format_rules)
            print(out.head(n).to_string())
        else:
            print("无效的选择，请重新输入。")


def _add_rule(session, rule):
    session.format_rules.append(rule)
    session.history.add("添加格式规则", describe_rule(rule))
    print(f"已添加规则: {describe_rule(rule)}")


def action_row_to_column(session):
    df = session.active()
    key = ask_column(df, "请选择聚合键字段: ")
    value = ask_column(df, "请选择值字段: ")
    idx = ask_choice("请选择分隔符: ", [label for label, _ in DELIMITER_OPTIONS])
    delimiter_label, delimiter = DELIMITER_OPTIONS[idx]
    connector = text_input("请输入中间连接符(可留空): ")
    prefix = text_input("请输入前缀文本(可留空): ")
    suffix = text_input("请输入后缀文本(可留空): ")
    result = data_processor.aggregate_rows_to_columns(
        df, key, value, delimiter, connector, prefix, suffix)
    label = f"行转列[{key}-{value}]"
    session.results[label] = result
    session.history.add("行转列", f"聚合键={key}, 值字段={value}, 分隔符={delimiter_label}", result)
    print("转换完成，结果预览:")
    print(result.head(session.preview_rows).to_string(index=False))


def action_column_to_row(session):
    df = session.active()
    columns = ask_columns(df, "请选择要合并的字段(按顺序，逗号分隔): ")
    idx = ask_choice("请选择文本标记方式: ", ["不加标记", "单引号 '", "双引号 \""])
    quote_mode = ["none", "single", "double"][idx]
    connector = text_input("请输入中间连接符(可留空): ")
    prefix = text_input("请输入前缀文本(可留空): ")
    suffix = text_input("请输入后缀文本(可留空): ")
    result = data_processor.columns_to_rows(df, columns, quote_mode, connector, prefix, suffix)
    names = "、".join(str(c) for c in columns)
    label = f"列转行[{names}]"
    session.results[label] = result
    session.history.add("列转行", f"字段={names}, 标记={quote_mode}", result)
    print("转换完成，结果预览:")
    print(result.head(session.preview_rows).to_string(index=False))


# ---------------------------------------------------------------------------
# Menu 3: data content cleaning
# ---------------------------------------------------------------------------

def menu_clean(session):
    while True:
        print_title("数据内容清洗")
        print("  1. 缺失值统计（记录维度）\n  2. 删除含缺失值的记录\n"
              "  3. 缺失值填充（数值字段）\n  4. IQR异常值检测与处理\n"
              "  5. Z-score标准化与异常标记\n  0. 返回主菜单")
        choice = ask("请选择操作编号: ")
        if choice == "0":
            return
        if choice in ("1", "2", "3", "4", "5") and not require_data(session):
            continue
        if choice == "1":
            summary = data_processor.missing_summary(session.active())
            print_dict(summary)
            session.history.add("缺失值统计", "记录维度统计", summary)
        elif choice == "2":
            df = session.active()
            if not ask_yes_no("确定删除所有含缺失值的记录? (y/n): "):
                continue
            new_df = data_processor.delete_missing_rows(df)
            session.set_active(new_df)
            removed = len(df) - len(new_df)
            session.history.add("删除缺失记录", f"删除 {removed} 条记录")
            print(f"已删除 {removed} 条记录，剩余 {len(new_df)} 条。")
        elif choice == "3":
            _action_fill_missing(session)
        elif choice == "4":
            _action_iqr(session)
        elif choice == "5":
            df = session.active()
            column = ask_column(df, "请选择数值字段: ", numeric=True)
            threshold = ask_float("请输入Z-score阈值(回车默认3): ", default=3.0, positive=True)
            new_df = analysis.zscore_normalize(df, column, threshold)
            session.set_active(new_df)
            session.history.add("Z-score处理", f"字段={column}, 阈值={threshold}")
            print(f"已生成 Z-score 列及异常标记列（|z| > {threshold}）。")
        else:
            print("无效的选择，请重新输入。")


def _action_fill_missing(session):
    df = session.active()
    column = ask_column(df, "请选择需要填充的数值字段: ", numeric=True)
    idx = ask_choice("请选择填充方式: ", ["均值", "中位数", "众数", "自定义值"])
    if idx == 0:
        method = "mean"
    elif idx == 1:
        method = "median"
    elif idx == 2:
        method = "mode"
    else:
        value = ask_float("请输入自定义填充值: ")
        method = f"custom:{value}"
    before = int(df[column].isna().sum())
    new_df = data_processor.handle_missing_values_fill(df, column, method)
    session.set_active(new_df)
    session.history.add("缺失值填充", f"字段={column}, 方式={method}")
    print(f"已填充 {before} 个缺失值。")


def _action_iqr(session):
    df = session.active()
    column = ask_column(df, "请选择数值字段: ", numeric=True)
    outliers = analysis.detect_outliers_iqr(df, column)
    lower, upper = analysis.iqr_bounds(df[column])
    print(f"IQR 下界: {lower}, 上界: {upper}")
    print(f"异常记录数: {len(outliers)}")
    if len(outliers):
        print(outliers.head(session.preview_rows).to_string())
    idx = ask_choice("请选择异常值处理方式: ",
                     ["标记异常（新增标记列）", "替换为边界值", "删除异常记录", "不处理"])
    if idx == 3:
        return
    action = data_processor.OUTLIER_ACTIONS[idx]
    new_df = data_processor.handle_outliers(df, column, action)
    session.set_active(new_df)
    session.history.add("IQR异常值处理", f"字段={column}, 方式={action}, 异常数={len(outliers)}")
    print("异常值处理完成。")


# ---------------------------------------------------------------------------
# Menu 4: statistical analysis
# ---------------------------------------------------------------------------

def menu_stats(session):
    while True:
        print_title("统计分析")
        print("  1. 描述性统计\n  2. 数值字段频数分布\n  3. 相关系数矩阵\n  0. 返回主菜单")
        choice = ask("请选择操作编号: ")
        if choice == "0":
            return
        if choice in ("1", "2", "3") and not require_data(session):
            continue
        if choice == "1":
            df = session.active()
            column = ask_column(df, "请选择字段: ")
            stats = analysis.get_descriptive_stats(df, column)
            print_dict(stats)
            session.history.add("描述性统计", f"字段={column}", stats)
        elif choice == "2":
            df = session.active()
            column = ask_column(df, "请选择数值字段: ", numeric=True)
            bins = ask_int("请输入分箱数(1-100，回车默认10): ", 1, 100, default=10)
            idx = ask_choice("请选择分箱方式: ", ["等宽分箱", "等频分箱"])
            method = ["width", "frequency"][idx]
            table = analysis.frequency_distribution(df, column, bins, method)
            print(table.to_string(index=False))
            label = f"频数分布[{column}]"
            session.results[label] = table
            session.history.add("频数分布", f"字段={column}, 分箱数={bins}, 方式={method}", table)
        elif choice == "3":
            df = session.active()
            idx = ask_choice("请选择相关系数方法: ", ["Pearson", "Spearman"])
            method = ["pearson", "spearman"][idx]
            corr = analysis.correlation_matrix(df, method)
            print(corr.round(4).to_string())
            label = f"相关系数[{method}]"
            session.results[label] = corr
            session.history.add("相关系数", f"方法={method}", corr)
        else:
            print("无效的选择，请重新输入。")


# ---------------------------------------------------------------------------
# Menu 5: splitting and export
# ---------------------------------------------------------------------------

def choose_dataset(session):
    labels = [f"当前工作表[{session.current}]"] + [f"结果[{k}]" for k in session.results]
    idx = ask_choice("请选择导出数据源: ", labels)
    if idx == 0:
        return session.active(), session.current
    key = list(session.results)[idx - 1]
    return session.results[key], key


def prepare_export_df(session, df):
    if session.format_rules and ask_yes_no("是否应用已配置的格式规则? (y/n): "):
        return data_processor.apply_format_rules(df, session.format_rules)
    return df


def menu_export(session):
    while True:
        print_title("数据拆分与导出")
        print("  1. 按字段拆分并导出为Excel（多工作表）\n  2. 导出为CSV\n"
              "  3. 按字段拆分并批量导出CSV\n  0. 返回主菜单")
        choice = ask("请选择操作编号: ")
        if choice == "0":
            return
        if choice in ("1", "2", "3"):
            if not session.has_data() and not session.results:
                print("没有可导出的数据，请先导入数据或生成结果。")
                continue
        if choice == "1":
            _action_split_excel(session)
        elif choice == "2":
            _action_export_csv(session)
        elif choice == "3":
            _action_split_csv(session)
        else:
            print("无效的选择，请重新输入。")


def _action_split_excel(session):
    df, label = choose_dataset(session)
    df = prepare_export_df(session, df)
    field = ask_column(df, "请选择拆分字段: ")
    parts = exporter.split_by_field(df, field)
    path = ask_output_path("请输入输出Excel文件路径(.xlsx): ", ".xlsx")
    mapping = exporter.export_split_excel(parts, path)
    print(f"已导出 {len(mapping)} 个工作表到 {path}:")
    for sheet, original in mapping.items():
        print(f"  工作表 '{sheet}' <- 字段值 '{original}'")
    session.history.add("拆分导出Excel", f"数据源={label}, 拆分字段={field}, 文件={path}")


def _action_export_csv(session):
    df, label = choose_dataset(session)
    df = prepare_export_df(session, df)
    idx = ask_choice("请选择分隔符: ", [name for name, _ in CSV_DELIMITER_OPTIONS])
    delimiter = CSV_DELIMITER_OPTIONS[idx][1]
    idx = ask_choice("请选择编码: ", ENCODING_OPTIONS)
    encoding = ENCODING_OPTIONS[idx]
    path = ask_output_path("请输入输出CSV文件路径(.csv): ", ".csv")
    exporter.export_csv(df, path, delimiter, encoding)
    print(f"已导出到 {path}")
    session.history.add("导出CSV", f"数据源={label}, 文件={path}")


def _action_split_csv(session):
    df, label = choose_dataset(session)
    df = prepare_export_df(session, df)
    field = ask_column(df, "请选择拆分字段: ")
    parts = exporter.split_by_field(df, field)
    directory = ask_directory("请输入输出目录: ")
    idx = ask_choice("请选择分隔符: ", [name for name, _ in CSV_DELIMITER_OPTIONS])
    delimiter = CSV_DELIMITER_OPTIONS[idx][1]
    idx = ask_choice("请选择编码: ", ENCODING_OPTIONS)
    encoding = ENCODING_OPTIONS[idx]
    paths = exporter.export_split_csv(parts, directory, delimiter, encoding)
    print(f"已批量导出 {len(paths)} 个CSV文件:")
    for path in paths:
        print(f"  {path}")
    session.history.add("批量拆分导出CSV", f"数据源={label}, 拆分字段={field}, 文件数={len(paths)}")


# ---------------------------------------------------------------------------
# Menu 6: history
# ---------------------------------------------------------------------------

def menu_history(session):
    while True:
        print_title("历史记录")
        print("  1. 查看历史记录\n  2. 查看某条记录的结果\n  3. 保存历史记录到文件\n"
              "  4. 从文件加载历史记录\n  0. 返回主菜单")
        choice = ask("请选择操作编号: ")
        if choice == "0":
            return
        if choice == "1":
            lines = session.history.describe_lines()
            if not lines:
                print("暂无历史记录。")
            for line in lines:
                print(line)
        elif choice == "2":
            if len(session.history) == 0:
                print("暂无历史记录。")
                continue
            index = ask_int(f"请输入记录编号(1-{len(session.history)}): ",
                            1, len(session.history))
            record = session.history.records[index - 1]
            print(f"[{record['time']}] {record['operation']} - {record['summary']}")
            show_result(record["result"])
        elif choice == "3":
            path = ask_output_path("请输入保存路径(.pkl): ", ".pkl")
            session.history.save(path)
            print(f"历史记录已保存到 {path}")
        elif choice == "4":
            raw = ask("请输入历史文件路径(.pkl): ").strip('"').strip("'")
            count = session.history.load(raw)
            print(f"已加载 {count} 条历史记录。")
        else:
            print("无效的选择，请重新输入。")


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

MENUS = {
    "1": menu_import,
    "2": menu_format,
    "3": menu_clean,
    "4": menu_stats,
    "5": menu_export,
    "6": menu_history,
}


def main():
    session = Session()
    pending = None
    print("欢迎使用命令行数据预处理与分析工具。")
    print("提示: 任意子菜单输入 m 返回主菜单，输入 @编号 可直接切换功能（如 @4）。")
    while True:
        try:
            if pending is None:
                print_title("主菜单")
                for key, label in MAIN_MENU_ITEMS:
                    print(f"  {key}. {label}")
                print("  0. 退出")
                choice = input("请选择功能编号: ").strip()
                if choice == "0":
                    print("感谢使用，再见！")
                    break
                if choice not in MENUS:
                    print("无效的选择，请输入主菜单中的编号。")
                    continue
            else:
                choice = pending
                pending = None
            MENUS[choice](session)
        except Jump as jump:
            pending = jump.target
        except Back:
            pending = None
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            break
        except Exception as exc:
            print(f"操作失败: {exc}")
            pending = None
