"""Interactive command-line menus."""
import datetime as dt
import os
import pprint

import pandas as pd

from src import analysis
from src import data_io
from src import data_processor as dp
from src import exporter
from src import transform
from src.state import AppState, payload_to_dataframe
from src.utils import (
    COMMAND_HELP,
    NavigateSignal,
    ask,
    ask_dir,
    ask_file_path,
    ask_index,
    ask_int,
    ask_multi_choice,
    ask_raw,
    ask_yes_no,
    print_table,
    print_title,
)

FILL_OPTIONS = [
    ("均值(数值字段)", "mean"),
    ("中位数(数值字段)", "median"),
    ("众数", "mode"),
    ("前向填充", "ffill"),
    ("后向填充", "bfill"),
    ("零值(数值字段)", "zero"),
    ("未知标记(分类字段)", "unknown"),
]
NUMBER_OPTIONS = [
    ("小数格式", "decimal"),
    ("百分比", "percent"),
    ("科学计数法", "scientific"),
]
STRING_OPTIONS = [
    ("转大写", "upper"),
    ("转小写", "lower"),
    ("首字母大写", "title"),
    ("删除所有空白字符", "strip_spaces"),
    ("去除首尾空白并合并中间空白", "trim"),
    ("过滤特殊字符", "filter_special"),
]
DATE_OPTIONS = [
    ("%Y-%m-%d  (如 2024-01-31)", "%Y-%m-%d"),
    ("%Y/%m/%d  (如 2024/01/31)", "%Y/%m/%d"),
    ("%Y年%m月%d日  (如 2024年01月31日)", "%Y年%m月%d日"),
    ("%Y%m%d  (如 20240131)", "%Y%m%d"),
    ("自定义格式", None),
]
OUTLIER_OPTIONS = [
    ("仅标记异常值(新增标记列)", "mark"),
    ("截断到IQR边界", "bound"),
    ("替换为中位数", "median"),
    ("替换为缺失值", "nan"),
    ("删除异常值所在记录", "remove"),
]
CORRELATION_OPTIONS = [
    ("Pearson(皮尔逊)", "pearson"),
    ("Spearman(斯皮尔曼)", "spearman"),
]
FREQUENCY_OPTIONS = [
    ("等宽分箱", "width"),
    ("等频分箱", "frequency"),
]
MAIN_ITEMS = [
    ("数据导入", "1"),
    ("数据格式操作", "2"),
    ("数据内容清洗", "3"),
    ("统计分析", "4"),
    ("数据拆分与导出", "5"),
    ("历史记录", "h"),
    ("退出程序", "q"),
]


# ---------------------------------------------------------------- helpers

def _safe(func, *args):
    """Run an action and print Chinese error messages for invalid operations."""
    try:
        return func(*args)
    except (ValueError, KeyError, TypeError, OSError, ImportError) as exc:
        print(f"操作失败：{exc}")
        return None


def _status_line(state):
    if not state.has_data():
        return "当前数据：未加载"
    df = state.working_df
    return f"当前数据：{state.working_name}（{len(df)} 行 × {len(df.columns)} 列）"


def _require_data(state):
    if not state.has_data():
        print("尚未加载数据，请先在【数据导入】中导入并选择工作表。")
        return False
    return True


def _pick(prompt, options):
    index = ask_index(prompt, [label for label, _ in options])
    return options[index][1]


def _pick_column(prompt, columns):
    columns = list(columns)
    if not columns:
        raise ValueError("没有可选字段")
    index = ask_index(prompt, [str(c) for c in columns])
    return columns[index]


def _numeric_columns(df):
    return [c for c in df.columns if analysis.is_numeric_column(df[c])]


def _text_columns(df):
    return [c for c in df.columns if df[c].dtype == object]


def _set_and_report(state, new_df, operation, summary):
    state.set_working(new_df)
    state.add_history(operation, summary, new_df)
    print("操作完成，当前数据已更新。")
    print_table(new_df, state.preview_rows)


# ---------------------------------------------------------------- 1. data import

def import_menu(state):
    while True:
        print_title("数据导入与元信息")
        print(_status_line(state))
        index = ask_index("请选择操作", [
            "导入Excel文件",
            "选择/批量导入工作表",
            "查看数据元信息",
            "数据预览",
            "返回主菜单",
        ])
        if index == 0:
            _safe(_import_file, state)
        elif index == 1:
            _safe(_select_sheets, state)
        elif index == 2:
            _safe(_show_metadata, state)
        elif index == 3:
            _safe(_preview, state)
        else:
            return


def _import_file(state):
    path = ask_file_path("请输入Excel文件路径(.xlsx/.xls): ",
                         extensions=(".xlsx", ".xls"))
    names = data_io.list_sheet_names(path)
    state.file_path = path
    state.sheet_names = names
    state.datasets = {}
    print(f"文件包含 {len(names)} 个工作表：{', '.join(names)}")
    _select_sheets(state)


def _select_sheets(state):
    if not state.file_path:
        print("请先导入Excel文件。")
        return
    names = state.sheet_names
    print(f"工作表数量：{len(names)}")
    selected = ask_multi_choice("请选择要导入的工作表", names, allow_all=True)
    loaded = data_io.read_sheets(state.file_path, selected)
    state.datasets.update(loaded)
    if len(selected) == 1:
        state.set_working(loaded[selected[0]], selected[0])
    else:
        mode = ask_index("多个工作表的处理方式", [
            "合并为一个数据集(新增'来源工作表'列)",
            "选择其中一个作为当前数据集",
        ])
        if mode == 0:
            merged = pd.concat(
                [loaded[n].assign(来源工作表=n) for n in selected],
                ignore_index=True)
            state.set_working(merged, "合并数据集")
        else:
            index = ask_index("请选择当前工作表", selected)
            name = selected[index]
            state.set_working(loaded[name], name)
    state.format_rules = []
    print(f"导入完成，当前数据集：{state.working_name}")
    state.add_history("数据导入", f"导入工作表：{', '.join(selected)}")


def _show_metadata(state):
    if not _require_data(state):
        return
    meta = data_io.build_metadata(state.working_df)
    print(f"数据集：{state.working_name}")
    print_table(meta, len(meta))


def _preview(state):
    if not _require_data(state):
        return
    state.preview_rows = ask_int(
        f"请输入预览行数(1-1000，默认 {state.preview_rows}): ",
        1, 1000, default=state.preview_rows)
    print_table(data_io.preview(state.working_df, state.preview_rows), state.preview_rows)


# ---------------------------------------------------------------- 2. format operations

def format_menu(state):
    while True:
        print_title("数据格式操作")
        print(_status_line(state))
        index = ask_index("请选择操作", [
            "行列转换",
            "枚举值替换",
            "数值格式化",
            "日期标准化",
            "字符串处理",
            "查看已配置的格式规则",
            "返回主菜单",
        ])
        if index == 6:
            return
        if index == 5:
            _show_rules(state)
            continue
        if not _require_data(state):
            continue
        handlers = [_transform_menu, _enum_replace, _number_format,
                    _date_format, _string_format]
        _safe(handlers[index], state)


def _show_rules(state):
    if not state.format_rules:
        print("尚未配置格式规则。")
        return
    for i, rule in enumerate(state.format_rules, 1):
        print(f"  {i}. {rule}")


def _choose_delimiter():
    index = ask_index("请选择分隔符", [label for label, _ in transform.DELIMITER_CHOICES])
    return transform.DELIMITER_CHOICES[index][1]


def _choose_quote():
    index = ask_index("请选择文本标记方式", [label for label, _ in transform.QUOTE_CHOICES])
    return transform.QUOTE_CHOICES[index][1]


def _transform_menu(state):
    df = state.working_df
    index = ask_index("请选择转换方式", [
        "行转列(按关键字段聚合)",
        "列转行(逐行合并)",
        "返回",
    ])
    if index == 2:
        return
    delimiter = _choose_delimiter()
    connector = ask_raw("请输入中间连接符(可留空): ")
    prefix = ask_raw("请输入前缀文本(可留空): ")
    suffix = ask_raw("请输入后缀文本(可留空): ")
    if index == 0:
        key = _pick_column("请选择关键字段(聚合键)", list(df.columns))
        value = _pick_column("请选择数值字段(被聚合的值)",
                             [c for c in df.columns if c != key])
        result = transform.row_to_column(df, key, value, delimiter,
                                         connector, prefix, suffix)
        operation = "行转列"
        summary = f"键={key}，值={value}，分隔符={delimiter!r}，共 {len(result)} 组"
    else:
        columns = ask_multi_choice("请选择要合并的字段", list(df.columns))
        quote = _choose_quote()
        include_labels = ask_yes_no("每个值前是否加上字段名?", default=True)
        result = transform.column_to_row(df, columns, delimiter, connector,
                                         prefix, suffix, quote, include_labels)
        operation = "列转行"
        summary = f"字段={columns}，共 {len(result)} 行"
    print("转换结果预览：")
    print_table(result, state.preview_rows)
    state.add_history(operation, summary, result)
    if ask_yes_no("是否将转换结果设为当前数据集?", default=False):
        state.set_working(result, f"{operation}结果")
        print("当前数据集已更新。")


def _enum_replace(state):
    df = state.working_df
    path = ask_file_path(
        "请输入映射文件路径(.xlsx/.xls/.csv，第1列原值，第2列新值): ",
        extensions=dp.MAPPING_EXTENSIONS)
    mapping = dp.load_mapping_file(path)
    if not mapping:
        print("映射表为空，未执行替换。")
        return
    print(f"已读取 {len(mapping)} 条映射规则。")
    column = _pick_column("请选择要替换的字段", list(df.columns))
    new_df = dp.replace_enum(df, column, mapping)
    changed = int((df[column].astype(str) != new_df[column].astype(str)).sum())
    state.format_rules.append({"op": "enum", "column": column, "mapping": mapping})
    _set_and_report(state, new_df, "枚举值替换",
                    f"字段={column}，替换 {changed} 处")


def _number_format(state):
    df = state.working_df
    columns = _numeric_columns(df)
    if not columns:
        print("当前数据没有数值字段。")
        return
    column = _pick_column("请选择数值字段", columns)
    mode = _pick("请选择数值格式", NUMBER_OPTIONS)
    decimals = ask_int("请输入小数位数(0-10，默认 2): ", 0, 10, default=2)
    rule = {"op": "number", "column": column, "decimals": decimals, "mode": mode}
    new_df = dp.apply_format_rules(df, [rule])
    state.format_rules.append(rule)
    _set_and_report(state, new_df, "数值格式化",
                    f"字段={column}，方式={mode}，小数位={decimals}")


def _date_format(state):
    df = state.working_df
    column = _pick_column("请选择日期字段", list(df.columns))
    fmt = _pick("请选择日期格式", DATE_OPTIONS)
    if fmt is None:
        while True:
            fmt = ask("请输入自定义日期格式(如 %Y.%m.%d): ")
            try:
                dt.datetime(2024, 1, 31).strftime(fmt)
                break
            except ValueError:
                print("日期格式无效，请重新输入。")
    new_df, failed = dp.standardize_dates(df, column, fmt)
    state.format_rules.append({"op": "date", "column": column, "date_format": fmt})
    print(f"无法解析的日期数量：{failed}")
    _set_and_report(state, new_df, "日期标准化", f"字段={column}，格式={fmt}")


def _string_format(state):
    df = state.working_df
    columns = _text_columns(df)
    if not columns:
        print("当前数据没有文本字段。")
        return
    column = _pick_column("请选择文本字段", columns)
    mode = _pick("请选择字符串处理方式", STRING_OPTIONS)
    rule = {"op": "string", "column": column, "mode": mode}
    new_df = dp.apply_format_rules(df, [rule])
    state.format_rules.append(rule)
    _set_and_report(state, new_df, "字符串处理", f"字段={column}，方式={mode}")


# ---------------------------------------------------------------- 3. data cleaning

def cleaning_menu(state):
    while True:
        print_title("数据内容清洗")
        print(_status_line(state))
        index = ask_index("请选择操作", [
            "缺失值统计",
            "删除缺失值",
            "填充缺失值",
            "IQR异常值检测",
            "Z-score标准化",
            "异常值标记/替换",
            "返回主菜单",
        ])
        if index == 6:
            return
        if not _require_data(state):
            continue
        handlers = [_missing_stats, _delete_missing, _fill_missing,
                    _detect_iqr, _zscore, _handle_outliers]
        _safe(handlers[index], state)


def _missing_stats(state):
    result = dp.missing_statistics(state.working_df)
    print("按字段统计：")
    print_table(result["fields"], len(result["fields"]))
    print("按记录统计：")
    for key, value in result["records"].items():
        print(f"  {key}: {value}")
    state.add_history("缺失值统计", f"含缺失记录 {result['records']['含缺失值记录数']} 条",
                      result["fields"])


def _delete_missing(state):
    df = state.working_df
    index = ask_index("请选择删除方式", [
        "删除含任一缺失值的记录(全部字段)",
        "删除全部字段均为缺失的记录",
        "指定字段：删除这些字段中含缺失值的记录",
    ])
    if index == 0:
        new_df = dp.delete_missing(df, "any")
        summary = "删除含任一缺失值的记录"
    elif index == 1:
        new_df = dp.delete_missing(df, "all")
        summary = "删除全部缺失的记录"
    else:
        columns = ask_multi_choice("请选择字段", list(df.columns))
        new_df = dp.delete_missing(df, "any", columns)
        summary = f"按字段 {columns} 删除缺失记录"
    removed = len(df) - len(new_df)
    if not ask_yes_no(f"将删除 {removed} 条记录，是否确认?", default=False):
        print("已取消操作。")
        return
    _set_and_report(state, new_df, "删除缺失值", f"{summary}，删除 {removed} 条")


def _fill_missing(state):
    df = state.working_df
    columns = [c for c in df.columns if df[c].isna().any()]
    if not columns:
        print("当前数据不存在缺失值。")
        return
    column = _pick_column("请选择要填充的字段", columns)
    method = _pick("请选择填充方式", FILL_OPTIONS)
    new_df = dp.handle_missing_values_fill(df, column, method)
    filled = int(df[column].isna().sum() - new_df[column].isna().sum())
    _set_and_report(state, new_df, "填充缺失值",
                    f"字段={column}，方式={method}，填充 {filled} 个")


def _detect_iqr(state):
    df = state.working_df
    columns = _numeric_columns(df)
    if not columns:
        print("当前数据没有数值字段。")
        return
    column = _pick_column("请选择数值字段", columns)
    lower, upper, q1, q3, iqr = analysis.iqr_bounds(df[column])
    outliers = analysis.detect_outliers_iqr(df, column)
    ratio = len(outliers) / len(df) * 100 if len(df) else 0.0
    print(f"Q1={q1:.4f}  Q3={q3:.4f}  IQR={iqr:.4f}")
    print(f"下界={lower:.4f}  上界={upper:.4f}")
    print(f"异常值数量：{len(outliers)}（占比 {ratio:.2f}%）")
    print_table(outliers, state.preview_rows)
    state.add_history("IQR异常值检测", f"字段={column}，异常值 {len(outliers)} 条",
                      outliers)


def _zscore(state):
    df = state.working_df
    columns = _numeric_columns(df)
    if not columns:
        print("当前数据没有数值字段。")
        return
    column = _pick_column("请选择数值字段", columns)
    new_df = dp.zscore_normalize(df, column)
    _set_and_report(state, new_df, "Z-score标准化", f"字段={column}，新增列 {column}_zscore")


def _handle_outliers(state):
    df = state.working_df
    columns = _numeric_columns(df)
    if not columns:
        print("当前数据没有数值字段。")
        return
    column = _pick_column("请选择数值字段", columns)
    method = _pick("请选择异常值处理方式", OUTLIER_OPTIONS)
    if method == "mark":
        new_df = dp.mark_outliers(df, column)
    else:
        new_df = dp.replace_outliers(df, column, method)
    _set_and_report(state, new_df, "异常值处理", f"字段={column}，方式={method}")


# ---------------------------------------------------------------- 4. statistics

def stats_menu(state):
    while True:
        print_title("统计分析")
        print(_status_line(state))
        index = ask_index("请选择分析内容", [
            "描述性统计",
            "数据频数分布",
            "字段相关系数",
            "返回主菜单",
        ])
        if index == 3:
            return
        if not _require_data(state):
            continue
        handlers = [_describe, _frequency, _correlation]
        _safe(handlers[index], state)


def _describe(state):
    df = state.working_df
    column = _pick_column("请选择要统计的字段", list(df.columns))
    stats = analysis.get_descriptive_stats(df, column)
    print(f"字段：{column}")
    if "mean" in stats:
        rows = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差", stats["std"]),
            ("极差", stats["range"]),
            ("25%分位数", stats["quartiles"]["25%"]),
            ("75%分位数", stats["quartiles"]["75%"]),
        ]
        for name, value in rows:
            print(f"  {name}: {value:.6g}" if pd.notna(value) else f"  {name}: 无")
    else:
        counts = stats["counts"]
        freq = stats["frequencies"]
        table = pd.DataFrame({
            "取值": [str(k) for k in counts],
            "频数": list(counts.values()),
            "频率(%)": [round(freq[k] * 100, 2) for k in counts],
        })
        print_table(table, 50)
        print(f"  众数: {stats['mode']}")
        print(f"  唯一值数量: {stats['unique_count']}")
    state.add_history("描述性统计", f"字段={column}", stats)


def _frequency(state):
    df = state.working_df
    columns = _numeric_columns(df)
    if not columns:
        print("当前数据没有数值字段。")
        return
    column = _pick_column("请选择数值字段", columns)
    method = _pick("请选择分箱方式", FREQUENCY_OPTIONS)
    bins = ask_int("请输入分箱数量(2-100，默认 10): ", 2, 100, default=10)
    table = analysis.frequency_distribution(df, column, bins, method)
    print_table(table, len(table))
    state.add_history("频数分布", f"字段={column}，方式={method}，分箱={bins}", table)


def _correlation(state):
    df = state.working_df
    columns = _numeric_columns(df)
    if len(columns) < 2:
        print("相关分析至少需要两个数值字段。")
        return
    selected = ask_multi_choice("请选择参与分析的数值字段", columns,
                                min_count=2)
    method = _pick("请选择相关系数方法", CORRELATION_OPTIONS)
    matrix = analysis.correlation_matrix(df, selected, method)
    print_table(matrix.round(4), len(matrix))
    state.add_history("相关系数", f"字段={selected}，方法={method}", matrix)


# ---------------------------------------------------------------- 5. split & export

def export_menu(state):
    while True:
        print_title("数据拆分与导出")
        print(_status_line(state))
        index = ask_index("请选择操作", [
            "按字段取值拆分并导出",
            "导出当前数据为Excel/CSV",
            "返回主菜单",
        ])
        if index == 2:
            return
        if not _require_data(state):
            continue
        if index == 0:
            _safe(_export_split, state)
        else:
            _safe(_export_current, state)


def _export_split(state):
    df = state.working_df
    column = _pick_column("请选择拆分字段", list(df.columns))
    apply_rules = ask_yes_no("导出前是否应用已配置的格式规则?", default=False)
    out_dir = ask_dir("请输入输出目录", state.output_dir)
    base = ask_raw("请输入文件名前缀(默认 拆分结果，可留空): ").strip() or "拆分结果"
    formatter = None
    if apply_rules:
        rules = list(state.format_rules)
        formatter = lambda sub: dp.apply_format_rules(sub, rules, skip_errors=True)  # noqa: E731
    paths = exporter.export_split(df, column, out_dir, base, formatter)
    print(f"已导出 {len(paths)} 个文件：")
    for path in paths:
        print(f"  {path}")
    state.add_history("数据拆分导出", f"字段={column}，共 {len(paths)} 个文件",
                      {"files": paths})


def _export_current(state):
    default = os.path.join(state.output_dir, "当前数据.xlsx")
    raw = ask_raw(f"请输入保存路径(默认 {default}): ").strip().strip('"') or default
    path = os.path.abspath(raw)
    if os.path.splitext(path)[1].lower() not in (".xlsx", ".csv"):
        path += ".xlsx"
    exporter.export_dataframe(state.working_df, path)
    print(f"已保存：{path}")
    state.add_history("导出当前数据", f"保存到 {path}", None)


# ---------------------------------------------------------------- history

def history_menu(state):
    while True:
        print_title("历史记录")
        print(f"历史记录数量：{len(state.history)}")
        index = ask_index("请选择操作", [
            "查看历史记录列表",
            "查看某条结果详情",
            "将某条结果设为当前数据集",
            "将某条结果另存为Excel",
            "保存历史记录到JSON文件",
            "从JSON文件加载历史记录",
            "返回主菜单",
        ])
        if index == 6:
            return
        if index == 0:
            _safe(_list_history, state)
        elif index == 4:
            _safe(_save_history_file, state)
        elif index == 5:
            _safe(_load_history_file, state)
        else:
            if not state.history:
                print("暂无历史记录。")
                continue
            entry = _select_entry(state)
            if index == 1:
                _safe(_show_entry, entry)
            elif index == 2:
                _safe(_entry_to_working, state, entry)
            else:
                _safe(_entry_to_excel, entry)


def _list_history(state):
    if not state.history:
        print("暂无历史记录。")
        return
    table = pd.DataFrame([{
        "序号": e["id"],
        "时间": e["time"],
        "操作": e["operation"],
        "摘要": e["summary"],
        "结果类型": e["result_type"],
    } for e in state.history])
    print_table(table, len(table))


def _select_entry(state):
    number = ask_int(f"请输入历史序号(1-{len(state.history)}): ",
                     1, len(state.history))
    return state.history[number - 1]


def _show_entry(entry):
    kind = entry["result_type"]
    print(f"序号 {entry['id']}  {entry['time']}  {entry['operation']}")
    print(f"摘要：{entry['summary']}")
    if kind == "dataframe":
        print_table(payload_to_dataframe(entry), 50)
    elif kind == "dict":
        pprint.pprint(entry["result"], width=100, sort_dicts=False)
    elif kind == "text":
        print(entry["result"])
    else:
        print("该记录没有保存结果数据。")


def _entry_to_working(state, entry):
    if entry["result_type"] != "dataframe":
        raise ValueError("只有表格类结果可以设为当前数据集")
    df = payload_to_dataframe(entry)
    state.set_working(df, f"历史#{entry['id']} {entry['operation']}")
    print(f"当前数据集已更新为：历史#{entry['id']}")


def _entry_to_excel(entry):
    if entry["result_type"] != "dataframe":
        raise ValueError("该结果不是表格，无法另存为Excel")
    df = payload_to_dataframe(entry)
    default = os.path.join(os.getcwd(), "output", f"历史结果_{entry['id']}.xlsx")
    raw = ask_raw(f"请输入保存路径(默认 {default}): ").strip().strip('"') or default
    path = os.path.abspath(raw)
    if os.path.splitext(path)[1].lower() not in (".xlsx", ".csv"):
        path += ".xlsx"
    exporter.export_dataframe(df, path)
    print(f"已保存：{path}")


def _save_history_file(state):
    default = os.path.join(state.output_dir, "history.json")
    raw = ask_raw(f"请输入保存路径(默认 {default}): ").strip().strip('"') or default
    path = os.path.abspath(raw)
    state.save_history(path)
    print(f"历史记录已保存：{path}")


def _load_history_file(state):
    path = ask_file_path("请输入历史记录JSON文件路径: ", extensions=(".json",))
    count = state.load_history(path)
    print(f"已加载 {count} 条历史记录，当前共 {len(state.history)} 条。")


# ---------------------------------------------------------------- main menu

HANDLERS = {
    "1": import_menu,
    "2": format_menu,
    "3": cleaning_menu,
    "4": stats_menu,
    "5": export_menu,
    "h": history_menu,
}


def _show_main_menu(state):
    print_title("数据预处理与分析工具 - 主菜单")
    print(_status_line(state))
    for i, (label, _) in enumerate(MAIN_ITEMS, 1):
        print(f"  {i}. {label}")
    print(COMMAND_HELP)
    while True:
        raw = ask("请选择功能编号: ")
        if raw.isdigit() and 1 <= int(raw) <= len(MAIN_ITEMS):
            return MAIN_ITEMS[int(raw) - 1][1]
        print(f"输入无效，请输入 1 至 {len(MAIN_ITEMS)} 之间的编号。")


def run():
    """Start the interactive program."""
    state = AppState()
    print("=" * 60)
    print(" 欢迎使用命令行数据预处理与分析工具")
    print("=" * 60)
    pending = None
    while True:
        try:
            if pending is None:
                pending = _show_main_menu(state)
            key = pending
            pending = None
            if key == "q":
                print("已退出程序，再见！")
                return
            if key == "main":
                continue
            handler = HANDLERS.get(key)
            if handler is None:
                print("无效的功能编号。")
                continue
            handler(state)
        except NavigateSignal as signal:
            pending = signal.target
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            return
