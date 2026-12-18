"""Interactive command-line interface with Chinese prompts."""

import os
from datetime import datetime

import pandas as pd

from src import analysis, data_io, data_processor, exporter
from src.history import OperationHistory

OUTPUT_DIR = "output"
PREVIEW_DEFAULT = 5
MAX_PREVIEW = 1000
DELIMITER_MAP = {"comma": ",", "semicolon": ";", "tab": "\t"}


class Navigate(Exception):
    """Raised by input commands: 'm' -> main menu, '/n' -> jump to main menu item n."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class AppState:
    def __init__(self):
        self.source_path = None
        self.sheet_names = []
        self.loaded = {}          # sheet name -> DataFrame as imported
        self.active_sheet = None
        self.base_df = None       # snapshot used by 'restore'
        self.df = None            # current working DataFrame
        self.preview_rows = PREVIEW_DEFAULT
        self.format_rules = []    # formatting rules applied at export time
        self.split_parts = None   # result of the last split
        self.history = OperationHistory()


# ---------------------------------------------------------------- input helpers

def ask(prompt):
    text = input(prompt).strip()
    if text.lower() == "m":
        raise Navigate("main")
    if len(text) >= 2 and text[0] == "/" and text[1:].isdigit():
        raise Navigate(int(text[1:]))
    return text


def ask_int(prompt, minimum, maximum, default=None):
    while True:
        text = ask(prompt)
        if text == "" and default is not None:
            return default
        try:
            value = int(text)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if minimum <= value <= maximum:
            return value
        print(f"输入超出范围，请输入 {minimum} 到 {maximum} 之间的整数。")


def ask_float(prompt, minimum, maximum, default=None):
    while True:
        text = ask(prompt)
        if text == "" and default is not None:
            return default
        try:
            value = float(text)
        except ValueError:
            print("输入无效，请输入数字。")
            continue
        if minimum <= value <= maximum:
            return value
        print(f"输入超出范围，请输入 {minimum} 到 {maximum} 之间的数字。")


def ask_yes_no(prompt, default=False):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        text = ask(f"{prompt} {hint}：").lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y 或 n。")


def ask_text(prompt, default="", required=False):
    while True:
        text = ask(prompt)
        if text == "":
            if default:
                return default
            if required:
                print("该项不能为空，请重新输入。")
                continue
            return ""
        return text


def ask_option(prompt, options, default=None):
    """options: list of (key, label). Accepts list number or key name."""
    for index, (_, label) in enumerate(options, 1):
        print(f"  {index}. {label}")
    while True:
        text = ask(prompt)
        if text == "" and default is not None:
            return default
        if text.isdigit() and 1 <= int(text) <= len(options):
            return options[int(text) - 1][0]
        for key, _ in options:
            if text.lower() == str(key).lower():
                return key
        print("输入无效，请输入列表中的编号。")


def ask_path(prompt):
    while True:
        text = ask(prompt).strip().strip('"').strip("'")
        if not text:
            print("路径不能为空，请重新输入。")
            continue
        if not os.path.isfile(text):
            print("文件不存在，请检查路径后重新输入。")
            continue
        return text


def ask_date_format():
    while True:
        text = ask_text("请输入日期格式（如 %Y/%m/%d，直接回车使用 %Y-%m-%d）：",
                        default="%Y-%m-%d")
        try:
            datetime(2024, 1, 2, 3, 4, 5).strftime(text)
            return text
        except ValueError:
            print("日期格式无效，请重新输入。")


def _print_columns(state):
    print("可选字段：")
    for index, column in enumerate(state.df.columns, 1):
        kind = data_io.infer_field_type(state.df[column])
        print(f"  {index}. {column}（{data_io.TYPE_LABELS[kind]}）")


def _match_column(state, token):
    if token.isdigit():
        index = int(token)
        if 1 <= index <= len(state.df.columns):
            return state.df.columns[index - 1]
        return None
    for column in state.df.columns:
        if str(column) == token:
            return column
    return None


def ask_columns(state, prompt, kinds=None, minimum=1, maximum=None):
    _print_columns(state)
    while True:
        text = ask(prompt)
        tokens = [t.strip() for t in text.replace("，", ",").split(",") if t.strip()]
        chosen = []
        error = None
        for token in tokens:
            column = _match_column(state, token)
            if column is None:
                error = f"字段 '{token}' 不存在，请输入编号或字段名。"
                break
            if kinds and data_io.infer_field_type(state.df[column]) not in kinds:
                error = f"字段 '{column}' 的类型不适用于此操作，请重新选择。"
                break
            if column not in chosen:
                chosen.append(column)
        if error is None and len(chosen) < minimum:
            error = f"请至少选择 {minimum} 个字段。"
        if error is None and maximum is not None and len(chosen) > maximum:
            error = f"最多只能选择 {maximum} 个字段。"
        if error is None:
            return chosen
        print(error)


def ask_column(state, prompt, kinds=None):
    return ask_columns(state, prompt, kinds=kinds, minimum=1, maximum=1)[0]


# ---------------------------------------------------------------- state helpers

def _need_data(state):
    if state.df is None:
        raise ValueError("尚未导入数据，请先在『数据导入』中导入文件。")


def _need_loaded(state):
    if not state.loaded:
        raise ValueError("尚未导入工作表，请先执行『导入 Excel 文件』。")


def _set_df(state, df):
    state.df = df
    state.split_parts = None


def _set_active_sheet(state, name):
    state.active_sheet = name
    state.base_df = state.loaded[name].copy()
    _set_df(state, state.base_df.copy())


def _print_df(df, rows):
    print(df.head(rows).to_string(index=False))


def run_action(state, label, action):
    """Run an operation, print Chinese error messages, and record history."""
    try:
        result = action()
        state.history.add(label, result or "", "success")
    except Navigate:
        raise
    except (ValueError, RuntimeError, KeyError, TypeError) as exc:
        print(f"操作失败：{exc}")
        state.history.add(label, "", "failed")
    except Exception as exc:  # unexpected errors must not kill the session
        print(f"操作出现未预期的错误：{exc}")
        state.history.add(label, "", "failed")


def submenu(state, title, options, handler):
    while True:
        print(f"\n===== {title} =====")
        for index, (label, _) in enumerate(options, 1):
            print(f"  {index}. {label}")
        print("  0. 返回主菜单")
        print("提示：输入 m 返回主菜单，输入 /编号 直接切换到其他功能（如 /3）")
        text = ask("请选择操作编号：")
        if text == "0":
            return
        if not (text.isdigit() and 1 <= int(text) <= len(options)):
            print("输入无效，请输入菜单中的编号。")
            continue
        label, key = options[int(text) - 1]
        run_action(state, f"{title}-{label}", lambda: handler(state, key))


# ---------------------------------------------------------------- 2.1 import

def _ask_sheet_selection(sheets):
    while True:
        text = ask("请输入要导入的工作表编号或名称（多个用逗号分隔，all 表示全部）：")
        if text.lower() == "all":
            return list(sheets)
        chosen = []
        valid = True
        for token in [t.strip() for t in text.split(",") if t.strip()]:
            if token in sheets:
                name = token
            elif token.isdigit() and 1 <= int(token) <= len(sheets):
                name = sheets[int(token) - 1]
            else:
                valid = False
                break
            if name not in chosen:
                chosen.append(name)
        if valid and chosen:
            return chosen
        print("工作表输入无效，请重新输入。")


def _load_workbook(state):
    while True:
        path = ask_path("请输入 Excel 文件路径（.xlsx/.xls）：")
        try:
            data_io.check_excel_path(path)
            break
        except ValueError as exc:
            print(exc)
    sheets = data_io.list_worksheets(path)
    print(f"该文件共 {len(sheets)} 个工作表：")
    for index, name in enumerate(sheets, 1):
        print(f"  {index}. {name}")
    selected = _ask_sheet_selection(sheets)
    state.loaded = data_io.read_worksheets(path, selected)
    state.source_path = path
    state.sheet_names = sheets
    _set_active_sheet(state, selected[0])
    print(f"已导入 {len(selected)} 个工作表，当前工作表：{selected[0]}")
    print(data_io.metadata_table(state.df).to_string(index=False))
    print(f"预览（前 {state.preview_rows} 行）：")
    _print_df(state.df, state.preview_rows)
    return path


def import_action(state, key):
    if key == "load":
        return _load_workbook(state)
    if key == "meta":
        _need_data(state)
        print(data_io.metadata_table(state.df).to_string(index=False))
        print(f"记录数：{len(state.df)}  字段数：{state.df.shape[1]}")
        return None
    if key == "preview":
        _need_data(state)
        rows = ask_int(f"请输入预览行数（1-{MAX_PREVIEW}，默认 {state.preview_rows}）：",
                       1, MAX_PREVIEW, state.preview_rows)
        _print_df(state.df, rows)
        return None
    if key == "rows":
        state.preview_rows = ask_int(f"请输入默认预览行数（1-{MAX_PREVIEW}）：",
                                     1, MAX_PREVIEW, state.preview_rows)
        print(f"已设置默认预览行数为 {state.preview_rows}。")
        return None
    if key == "switch":
        _need_loaded(state)
        name = ask_option("请选择要切换的工作表：",
                          [(sheet, sheet) for sheet in state.loaded])
        _set_active_sheet(state, name)
        print(f"当前工作表已切换为：{name}")
        _print_df(state.df, state.preview_rows)
        return None
    raise ValueError("未知操作。")


# ---------------------------------------------------------------- 2.2 format

def _show_rule_preview(state, rule):
    sample = data_processor.apply_formatting_rule(state.df.head(state.preview_rows), [rule])
    print("格式化预览（已加入导出规则，导出时生效）：")
    print(sample[[rule["column"]]].to_string(index=False))


def format_action(state, key):
    _need_data(state)
    df = state.df

    if key == "row2col":
        key_col = ask_column(state, "请选择聚合键字段（编号或名称）：")
        value_col = ask_column(state, "请选择值字段（编号或名称）：")
        if key_col == value_col:
            raise ValueError("聚合键字段与值字段不能相同。")
        connector = ask_text("请输入中间连接符（直接回车默认为 ', '）：", default=", ")
        prefix = ask_text("请输入前缀文本（可直接回车留空）：")
        suffix = ask_text("请输入后缀文本（可直接回车留空）：")
        result = data_processor.row_to_column(df, key_col, value_col, connector, prefix, suffix)
        _set_df(state, result)
        print(f"行转列完成，结果共 {len(result)} 行：")
        _print_df(result, state.preview_rows)
        return None

    if key == "col2row":
        column = ask_column(state, "请选择需要拆分的字段（编号或名称）：")
        delimiter = ask_option(
            "请选择分隔符：",
            [("auto", "自动识别"), ("comma", "逗号 ,"), ("semicolon", "分号 ;"),
             ("space", "空格"), ("tab", "制表符")],
            default="auto")
        prefix = ask_text("请输入前缀文本（可直接回车留空）：")
        suffix = ask_text("请输入后缀文本（可直接回车留空）：")
        qualifier = ask_option(
            "请选择文本标记方式：",
            [("none", "不添加标记"), ("singleQuote", "单引号 '"),
             ("doubleQuote", "双引号 \""), ("custom", "自定义标记")],
            default="none")
        custom = ""
        if qualifier == "custom":
            custom = ask_text("请输入自定义标记符号：", required=True)
        result = data_processor.column_to_row(df, column, delimiter, prefix, suffix,
                                              qualifier, custom)
        _set_df(state, result)
        print(f"列转行完成，结果共 {len(result)} 行：")
        _print_df(result, state.preview_rows)
        return None

    if key == "mapping":
        column = ask_column(state, "请选择需要替换枚举值的字段（编号或名称）：")
        path = ask_path("请输入映射表路径（.csv/.xlsx/.xls，第一列原值，第二列目标值）：")
        mapping = data_processor.load_mapping_table(path)
        _set_df(state, data_processor.replace_enum_values(df, column, mapping))
        print(f"已加载映射规则 {len(mapping)} 条，并完成枚举值替换。")
        _print_df(state.df, state.preview_rows)
        return path

    if key == "number":
        column = ask_column(state, "请选择数值字段（编号或名称）：", kinds=("numerical",))
        decimals = ask_int("请输入小数位数（0-10，默认 2）：", 0, 10, 2)
        number_format = ask_option(
            "请选择数值格式：",
            [("decimal", "小数"), ("percentage", "百分比"), ("scientific", "科学计数法")],
            default="decimal")
        rule = {"op": "number", "column": column,
                "decimal_places": decimals, "number_format": number_format}
        state.format_rules.append(rule)
        print("已添加数值格式化规则。")
        _show_rule_preview(state, rule)
        return None

    if key == "date":
        column = ask_column(state, "请选择日期字段（编号或名称）：")
        choice = ask_option("请选择日期格式：",
                            [("iso", "ISO 8601（YYYY-MM-DD）"), ("custom", "自定义格式")],
                            default="iso")
        date_format = data_processor.ISO_DATE_FORMAT
        if choice == "custom":
            date_format = ask_date_format()
        rule = {"op": "date", "column": column, "date_format": date_format}
        state.format_rules.append(rule)
        print("已添加日期标准化规则。")
        _show_rule_preview(state, rule)
        return None

    if key == "string":
        column = ask_column(state, "请选择字符串字段（编号或名称）：")
        mode = ask_option(
            "请选择字符串处理模式：",
            [("upperCase", "转大写"), ("lowerCase", "转小写"), ("titleCase", "首字母大写"),
             ("trimSpaces", "去除多余空格"), ("filterSpecialChars", "过滤特殊字符")])
        rule = {"op": "string", "column": column, "mode": mode}
        state.format_rules.append(rule)
        print("已添加字符串处理规则。")
        _show_rule_preview(state, rule)
        return None

    if key == "view_rules":
        if not state.format_rules:
            print("当前没有已配置的格式化规则。")
        for index, rule in enumerate(state.format_rules, 1):
            print(f"  {index}. {rule}")
        return None

    if key == "clear_rules":
        state.format_rules = []
        print("已清空所有格式化规则。")
        return None

    if key == "restore":
        if state.base_df is None:
            raise ValueError("没有可恢复的原始数据。")
        _set_df(state, state.base_df.copy())
        print("已恢复为原始数据。")
        return None

    raise ValueError("未知操作。")


# ---------------------------------------------------------------- 2.3 cleaning

def clean_action(state, key):
    _need_data(state)
    df = state.df

    if key == "stats":
        by_field, by_record = data_processor.missing_value_statistics(df)
        print("按字段统计：")
        print(by_field.to_string(index=False))
        print("按记录统计：")
        for label, value in by_record.items():
            print(f"  {label}：{value}")
        return None

    if key == "fill":
        column = ask_column(state, "请选择需要处理缺失值的字段（编号或名称）：")
        method = ask_option(
            "请选择处理方式：",
            [("delete", "删除含缺失值的记录"), ("mean", "均值（数值型）"),
             ("median", "中位数（数值型）"), ("mode", "众数"),
             ("ffill", "前向填充"), ("bfill", "后向填充"),
             ("zero", "填充为 0（数值型）"), ("custom", "自定义填充值")])
        if method == "custom":
            method = ask_text("请输入填充值：", required=True)
        result = data_processor.handle_missing_values_fill(df, column, method)
        _set_df(state, result)
        print(f"缺失值处理完成，当前记录数：{len(result)}")
        _print_df(result, state.preview_rows)
        return None

    if key == "iqr":
        column = ask_column(state, "请选择数值字段（编号或名称）：", kinds=("numerical",))
        lower, upper = analysis.iqr_bounds(df, column)
        outliers = analysis.detect_outliers_iqr(df, column)
        print(f"IQR 下界：{lower:.4f}  上界：{upper:.4f}")
        ratio = len(outliers) / len(df) if len(df) else 0.0
        print(f"异常值数量：{len(outliers)}（占比 {ratio:.2%}）")
        if len(outliers):
            _print_df(outliers, state.preview_rows)
        return None

    if key == "zscore":
        column = ask_column(state, "请选择数值字段（编号或名称）：", kinds=("numerical",))
        threshold = ask_float("请输入 Z-score 阈值（0.1-10，默认 3）：", 0.1, 10, 3.0)
        outliers = analysis.detect_outliers_zscore(df, column, threshold)
        ratio = len(outliers) / len(df) if len(df) else 0.0
        print(f"|Z| > {threshold} 的异常值数量：{len(outliers)}（占比 {ratio:.2%}）")
        if len(outliers):
            _print_df(outliers, state.preview_rows)
        return None

    if key == "handle":
        column = ask_column(state, "请选择数值字段（编号或名称）：", kinds=("numerical",))
        method = ask_option("请选择检测方法：",
                            [("IQR", "IQR 四分位距"), ("ZScore", "Z-score")])
        if method == "IQR":
            threshold = ask_float("请输入 IQR 系数 k（0.5-5，默认 1.5）：", 0.5, 5, 1.5)
        else:
            threshold = ask_float("请输入 Z-score 阈值（0.1-10，默认 3）：", 0.1, 10, 3.0)
        handling = ask_option("请选择异常值处理方式：",
                              [("mark", "标记（新增标记列）"), ("replace", "替换为边界值")])
        result = data_processor.handle_outliers(df, column, method, handling, threshold)
        _set_df(state, result)
        print("异常值处理完成。")
        _print_df(result, state.preview_rows)
        return None

    if key == "normalize":
        column = ask_column(state, "请选择数值字段（编号或名称）：", kinds=("numerical",))
        result = data_processor.add_zscore_column(df, column)
        _set_df(state, result)
        print(f"已新增 Z-score 标准化字段：{column}_zscore")
        _print_df(result, state.preview_rows)
        return None

    raise ValueError("未知操作。")


# ---------------------------------------------------------------- 2.4 statistics

def _ask_save_table(state, table, name):
    if not ask_yes_no("是否将结果保存为文件？", default=False):
        return None
    fmt = ask_option("请选择保存格式：", [("xlsx", "Excel"), ("csv", "CSV")], default="xlsx")
    default_path = exporter.default_output_path(name, fmt, OUTPUT_DIR)
    path = ask_text(f"请输入保存路径（直接回车默认 {default_path}）：", default=default_path)
    return exporter.save_single(table, path, fmt)


def stats_action(state, key):
    _need_data(state)
    df = state.df

    if key == "desc":
        column = ask_column(state, "请选择需要统计的字段（编号或名称）：")
        stats = analysis.get_descriptive_stats(df, column)
        if "quartiles" in stats:
            print(f"均值：{stats['mean']:.4f}")
            print(f"中位数：{stats['median']:.4f}")
            print(f"标准差（样本）：{stats['std']:.4f}")
            print(f"极差：{stats['range']:.4f}")
            print(f"25% 分位数（Q1）：{stats['quartiles']['25%']:.4f}")
            print(f"75% 分位数（Q3）：{stats['quartiles']['75%']:.4f}")
        else:
            print(f"唯一值数量：{stats['unique_count']}")
            print(f"众数：{stats['mode']}")
            table = pd.DataFrame({
                "取值": list(stats["counts"].keys()),
                "频数": list(stats["counts"].values()),
                "频率": [stats["frequencies"][k] for k in stats["counts"]],
            })
            print(table.to_string(index=False))
        return None

    if key == "dist":
        column = ask_column(state, "请选择数值字段（编号或名称）：", kinds=("numerical",))
        method = ask_option("请选择分箱方式：",
                            [("equalWidth", "等宽分箱"), ("equalFrequency", "等频分箱")])
        bins = ask_int("请输入分箱数（2-100，默认 10）：", 2, 100, 10)
        table = analysis.frequency_distribution(df, column, method, bins)
        print(table.to_string(index=False))
        return _ask_save_table(state, table, f"频数分布_{column}")

    if key == "catfreq":
        column = ask_column(state, "请选择分类型字段（编号或名称）：")
        table = analysis.category_frequency_table(df, column)
        print(table.to_string(index=False))
        return None

    if key == "corr":
        columns = ask_columns(state, "请选择至少两个数值字段（逗号分隔，编号或名称）：",
                              kinds=("numerical",), minimum=2)
        method = ask_option("请选择相关系数方法：",
                            [("Pearson", "Pearson"), ("Spearman", "Spearman")],
                            default="Pearson")
        matrix = analysis.correlation_matrix(df, columns, method)
        print(f"{method} 相关系数矩阵：")
        print(matrix.round(4).to_string())
        return _ask_save_table(state, matrix.reset_index().rename(columns={"index": "字段"}),
                               f"相关系数_{method}")

    raise ValueError("未知操作。")


# ---------------------------------------------------------------- 2.5 split & export

def export_action(state, key):
    _need_data(state)
    df = state.df

    if key == "split":
        column = ask_column(state, "请选择拆分依据字段（分类型字段，编号或名称）：")
        parts = exporter.split_by_field(df, column)
        state.split_parts = parts
        print(f"共拆分为 {len(parts)} 个工作表：")
        for name, part in parts.items():
            print(f"  {name}：{len(part)} 行")
        return None

    if key == "clear":
        state.split_parts = None
        print("已清除拆分结果，将导出完整数据。")
        return None

    if key in ("excel", "csv"):
        tables = state.split_parts or {"数据": df}
        rules = None
        if state.format_rules and ask_yes_no("是否应用已配置的格式化规则？", default=True):
            rules = list(state.format_rules)

        if key == "excel":
            default_path = exporter.default_output_path("导出数据", "xlsx", OUTPUT_DIR)
            path = ask_text(f"请输入导出文件路径（直接回车默认 {default_path}）：",
                            default=default_path)
            paths = exporter.export_tables(tables, path, "xlsx", format_rules=rules)
            print(f"已导出 Excel 文件：{paths[0]}")
            return paths[0]

        encoding = ask_option(
            "请选择 CSV 编码：",
            [("utf-8-sig", "UTF-8（带 BOM，推荐 Excel 打开）"), ("utf-8", "UTF-8"), ("gbk", "GBK")],
            default="utf-8-sig")
        delimiter_key = ask_option("请选择 CSV 分隔符：",
                                   [("comma", "逗号"), ("semicolon", "分号"), ("tab", "制表符")],
                                   default="comma")
        default_dir = os.path.join(OUTPUT_DIR, "csv_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
        directory = ask_text(f"请输入导出目录（直接回车默认 {default_dir}）：", default=default_dir)
        paths = exporter.export_tables(tables, directory, "csv", format_rules=rules,
                                       csv_delimiter=DELIMITER_MAP[delimiter_key],
                                       csv_encoding=encoding)
        print(f"已批量导出 {len(paths)} 个 CSV 文件到：{directory}")
        return directory

    raise ValueError("未知操作。")


# ---------------------------------------------------------------- history & results

def history_action(state, key):
    if key == "view":
        entries = state.history.entries()
        if not entries:
            print("暂无操作记录。")
            return None
        table = pd.DataFrame([{
            "序号": index,
            "操作类型": entry.operation_type,
            "时间": entry.timestamp,
            "结果路径": entry.result_path,
            "状态": "成功" if entry.status == "success" else "失败",
        } for index, entry in enumerate(entries, 1)])
        print(table.to_string(index=False))
        return None

    if key == "save_history":
        default_path = os.path.join(OUTPUT_DIR, "history.json")
        path = ask_text(f"请输入历史文件保存路径（直接回车默认 {default_path}）：",
                        default=default_path)
        state.history.save(path)
        print(f"历史记录已保存至：{path}")
        return path

    if key == "load_history":
        path = ask_path("请输入历史文件路径（JSON）：")
        state.history = OperationHistory.load(path)
        print(f"已加载 {len(state.history)} 条历史记录。")
        return None

    if key == "save_result":
        _need_data(state)
        fmt = ask_option("请选择保存格式：", [("xlsx", "Excel"), ("csv", "CSV")], default="xlsx")
        default_path = exporter.default_output_path("当前结果", fmt, OUTPUT_DIR)
        path = ask_text(f"请输入保存路径（直接回车默认 {default_path}）：", default=default_path)
        saved = exporter.save_single(state.df, path, fmt)
        print(f"结果已保存至：{saved}")
        return saved

    if key == "load_result":
        path = ask_path("请输入结果文件路径（.csv/.xlsx/.xls）：")
        df = data_io.load_table(path)
        state.base_df = df.copy()
        _set_df(state, df.copy())
        print(f"已加载结果文件，共 {len(df)} 行：")
        _print_df(df, state.preview_rows)
        return path

    raise ValueError("未知操作。")


# ---------------------------------------------------------------- menus

def menu_import(state):
    submenu(state, "数据导入", [
        ("导入 Excel 文件（选择工作表）", "load"),
        ("查看当前数据元数据", "meta"),
        ("数据预览", "preview"),
        ("设置默认预览行数", "rows"),
        ("切换当前工作表", "switch"),
    ], import_action)


def menu_format(state):
    submenu(state, "数据格式操作", [
        ("行转列（聚合）", "row2col"),
        ("列转行（分隔拆分，支持文本标记）", "col2row"),
        ("枚举值替换（映射表）", "mapping"),
        ("数值格式化（导出时应用）", "number"),
        ("日期标准化（导出时应用）", "date"),
        ("字符串处理（导出时应用）", "string"),
        ("查看已配置的格式化规则", "view_rules"),
        ("清空格式化规则", "clear_rules"),
        ("恢复原始数据", "restore"),
    ], format_action)


def menu_clean(state):
    submenu(state, "数据内容清洗", [
        ("缺失值统计", "stats"),
        ("缺失值处理", "fill"),
        ("IQR 异常值检测", "iqr"),
        ("Z-score 异常值检测", "zscore"),
        ("异常值标记 / 替换", "handle"),
        ("Z-score 标准化（新增字段）", "normalize"),
    ], clean_action)


def menu_stats(state):
    submenu(state, "统计分析", [
        ("描述性统计", "desc"),
        ("频数分布（分箱）", "dist"),
        ("分类字段频数统计", "catfreq"),
        ("相关系数（Pearson / Spearman）", "corr"),
    ], stats_action)


def menu_export(state):
    submenu(state, "数据拆分与导出", [
        ("按分类字段拆分数据", "split"),
        ("清除拆分结果", "clear"),
        ("导出为 Excel（多工作表）", "excel"),
        ("批量导出为 CSV", "csv"),
    ], export_action)


def menu_history(state):
    submenu(state, "操作历史与结果管理", [
        ("查看操作历史", "view"),
        ("保存操作历史", "save_history"),
        ("加载操作历史", "load_history"),
        ("保存当前结果", "save_result"),
        ("加载结果文件为当前数据", "load_result"),
    ], history_action)


MAIN_MENU = [
    ("数据导入", menu_import),
    ("数据格式操作", menu_format),
    ("数据内容清洗", menu_clean),
    ("统计分析", menu_stats),
    ("数据拆分与导出", menu_export),
    ("操作历史", menu_history),
]


def _print_main_menu():
    print("\n==================== 主菜单 ====================")
    for index, (label, _) in enumerate(MAIN_MENU, 1):
        print(f"  {index}. {label}")
    print("  0. 退出程序")
    print("提示：在任意功能中输入 m 返回主菜单，输入 /编号 直接切换功能")


def main():
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具")
    pending = None
    try:
        while True:
            try:
                if pending is None:
                    _print_main_menu()
                    choice = ask("请输入功能编号：")
                    if choice == "0":
                        break
                    if not (choice.isdigit() and 1 <= int(choice) <= len(MAIN_MENU)):
                        print("输入无效，请输入主菜单中的编号。")
                        continue
                    pending = int(choice)
                selected = pending
                pending = None
                MAIN_MENU[selected - 1][1](state)
            except Navigate as nav:
                if isinstance(nav.target, int) and 1 <= nav.target <= len(MAIN_MENU):
                    pending = nav.target
                else:
                    pending = None
                    if nav.target != "main":
                        print("无效的功能编号。")
    except (EOFError, KeyboardInterrupt):
        print("\n检测到退出信号。")
    print("感谢使用，再见。")
