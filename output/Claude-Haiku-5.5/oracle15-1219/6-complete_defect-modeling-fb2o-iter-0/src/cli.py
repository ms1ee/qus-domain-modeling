"""Interactive command-line interface of the data preprocessing and analysis tool."""
import os

import pandas as pd

from . import analysis, data_io, data_processor as dp, export, transform
from .session import Session
from .ui import (JumpTo, ReturnToMain, ask, ask_choice, ask_int, ask_path,
                 ask_text, ask_yes_no, pick_indices, print_title)

MAIN_MENU = [
    (1, "数据导入"),
    (2, "数据格式操作"),
    (3, "数据内容清洗"),
    (4, "统计分析"),
    (5, "数据拆分与导出"),
    (6, "操作历史记录"),
]

DATE_FORMAT_CHOICES = [
    ("%Y-%m-%d", "2024-01-31"),
    ("%Y/%m/%d", "2024/01/31"),
    ("%Y年%m月%d日", "2024年01月31日"),
    ("%Y%m%d", "20240131"),
]

STRING_MODE_CHOICES = [
    ("upper", "转大写"),
    ("lower", "转小写"),
    ("title", "首字母大写"),
    ("trim", "去除首尾空格"),
    ("nospace", "去除所有空格"),
    ("nospecial", "过滤特殊字符"),
]

DELIMITERS = {
    "1": (",", "逗号 ,"),
    "2": (";", "分号 ;"),
    "3": ("|", "竖线 |"),
    "4": ("\n", "换行"),
    "5": (" ", "空格"),
    "6": (None, "自定义"),
}


# ---------------------------------------------------------------- helpers

def _active(session):
    df = session.active_df()
    if df is None:
        print("提示：请先在“数据导入”中导入数据集。")
    return df


def _pick_field(df, prompt, numeric_only=False):
    columns = [c for c in df.columns if not numeric_only or analysis.is_numeric_column(df, c)]
    if not columns:
        print("没有符合条件的字段。")
        return None
    print("可选字段：")
    for i, col in enumerate(columns, 1):
        print(f"  {i}. {col}")
    idx = ask_int(prompt, 1, len(columns))
    return columns[idx - 1]


def _pick_fields(df, prompt):
    columns = list(df.columns)
    print("可选字段：")
    for i, col in enumerate(columns, 1):
        print(f"  {i}. {col}")
    indices = pick_indices(prompt, len(columns))
    return [columns[i] for i in indices]


def _choose_index(prompt, labels):
    options = {str(i): label for i, label in enumerate(labels, 1)}
    return int(ask_choice(prompt, options)) - 1


def _ask_delimiter():
    key = ask_choice("请选择分隔符：", {k: v[1] for k, v in DELIMITERS.items()})
    value = DELIMITERS[key][0]
    if value is None:
        value = ask_text("请输入自定义分隔符：")
    return value


def _store_result(session, df, operation):
    print("\n处理结果预览（前10行）：")
    print(df.head(10).to_string())
    session.record(operation, df.to_string(max_rows=50, max_cols=20))
    if session.active_name is not None and ask_yes_no("是否用处理结果替换当前数据集？", default=True):
        session.replace_active(df)
        print(f"当前数据集“{session.active_name}”已更新。")
    else:
        name = ask_text("请输入新数据集名称：")
        new_name = session.add_dataset(name, df, activate=True)
        print(f"已保存为新数据集“{new_name}”并设为当前数据集。")


def _run_menu(title, options):
    """Generic submenu loop. options: list of (label, handler)."""
    while True:
        print_title(title)
        for i, (label, _) in enumerate(options, 1):
            print(f"  {i}. {label}")
        print("  0. 返回主菜单")
        print("  提示：输入 m 返回主菜单，输入 jN 直接跳转到第N个功能区")
        raw = ask("请选择操作编号：")
        if raw == "0":
            return
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            try:
                options[int(raw) - 1][1]()
            except (ReturnToMain, JumpTo, EOFError, KeyboardInterrupt):
                raise
            except Exception as exc:  # validation and processing errors shown in Chinese
                print(f"操作失败：{exc}")
            continue
        print("输入错误：请输入菜单中列出的编号。")


# ---------------------------------------------------------------- 1. data import

def import_section(session):
    _run_menu("数据导入", [
        ("选择Excel文件并解析工作簿", lambda: _open_workbook(session)),
        ("导入工作表（单个 / 多个 / 全部）", lambda: _import_worksheets(session)),
        ("查看当前数据集元数据", lambda: _show_metadata(session)),
        ("数据预览", lambda: _preview(session)),
        ("切换当前数据集", lambda: _switch_dataset(session)),
    ])


def _open_workbook(session):
    path = ask_path("请输入Excel文件路径（.xlsx/.xls）：")
    info = data_io.read_workbook_info(path)
    session.workbook_info = info
    print(f"文件名：{info['file_name']}")
    print(f"格式：{info['format']}")
    print(f"工作表数量：{info['worksheet_count']}")
    for i, name in enumerate(info["sheet_names"], 1):
        print(f"  {i}. {name}")


def _import_worksheets(session):
    info = session.workbook_info
    if info is None:
        print("请先选择Excel文件（选项1）。")
        return
    names = info["sheet_names"]
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    indices = pick_indices("请输入要导入的工作表编号（多个用逗号分隔，输入 all 导入全部）：", len(names))
    selected = [names[i] for i in indices]
    data = data_io.load_worksheets(info["file_path"], selected)
    for i, (name, df) in enumerate(data.items()):
        final_name = session.add_dataset(name, df, activate=(i == 0))
        suffix = f"（保存为 {final_name}）" if final_name != name else ""
        print(f"已导入“{name}”：{df.shape[0]} 行 × {df.shape[1]} 列{suffix}")
    print(f"当前数据集：{session.active_name}")


def _show_metadata(session):
    df = _active(session)
    if df is None:
        return
    print(f"当前数据集：{session.active_name}，{df.shape[0]} 行 × {df.shape[1]} 列")
    print(data_io.build_metadata(df).to_string(index=False))


def _preview(session):
    df = _active(session)
    if df is None:
        return
    rows = ask_int("请输入预览行数（1-1000，直接回车默认10）：", 1, 1000, default=10)
    print(data_io.preview(df, rows).to_string())


def _switch_dataset(session):
    names = list(session.datasets)
    if not names:
        print("暂无数据集。")
        return
    for i, name in enumerate(names, 1):
        mark = " (当前)" if name == session.active_name else ""
        print(f"  {i}. {name}{mark}")
    idx = ask_int("请选择数据集编号：", 1, len(names))
    session.active_name = names[idx - 1]
    print(f"已切换到数据集“{session.active_name}”。")


# ---------------------------------------------------------------- 2. format operations

def format_section(session):
    _run_menu("数据格式操作", [
        ("行列转换（行转列 / 列转行）", lambda: _transform(session)),
        ("枚举值替换（映射表）", lambda: _enum_replace(session)),
        ("数值格式化（小数位 / 百分比 / 科学计数法）", lambda: _numeric_format(session)),
        ("日期标准化", lambda: _date_format(session)),
        ("字符串处理（大小写 / 去空格 / 去特殊字符）", lambda: _string_process(session)),
    ])


def _transform(session):
    df = _active(session)
    if df is None:
        return
    mode = ask_choice("请选择转换模式：", {
        "1": "行转列（按关键字段聚合值字段）",
        "2": "列转行（逐行合并为文本）",
    })
    delimiter = _ask_delimiter()
    connector = ask_text("请输入连接符（可直接回车留空）：", allow_empty=True)
    prefix = ask_text("请输入前缀文本（可直接回车留空）：", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可直接回车留空）：", allow_empty=True)
    if mode == "1":
        key = _pick_field(df, "请选择聚合关键字段编号：")
        value = _pick_field(df, "请选择值字段编号：")
        if key is None or value is None:
            return
        cfg = transform.TransformationConfig(
            mode=transform.MODE_ROW_TO_COLUMN, delimiter=delimiter,
            connector=connector, prefix=prefix, suffix=suffix)
        result = transform.rows_to_columns(df, key, value, cfg)
        operation = "行转列"
    else:
        marking_key = ask_choice("请选择文本标记方式：", {"1": "单引号 '", "2": "双引号 \"", "3": "不加标记"})
        marking = {"1": "single", "2": "double", "3": "none"}[marking_key]
        fields = _pick_fields(df, "请选择参与转换的字段编号（多个用逗号分隔，输入 all 为全部）：")
        cfg = transform.TransformationConfig(
            mode=transform.MODE_COLUMN_TO_ROW, delimiter=delimiter,
            connector=connector, prefix=prefix, suffix=suffix,
            text_marking_mode=marking)
        result = transform.columns_to_rows(df, fields, cfg)
        operation = "列转行"
    _store_result(session, result, operation)


def _enum_replace(session):
    df = _active(session)
    if df is None:
        return
    field = _pick_field(df, "请选择需要替换枚举值的字段编号：")
    if field is None:
        return
    path = ask_path("请输入映射表文件路径（.xlsx/.xls/.csv，第1列原值，第2列新值）：")
    mapping = dp.load_mapping_table(path)
    print(f"已加载映射条目：{len(mapping)} 条")
    result = dp.replace_enumerated_values(df, field, mapping)
    _store_result(session, result, f"枚举值替换（{field}）")


def _numeric_format(session):
    df = _active(session)
    if df is None:
        return
    field = _pick_field(df, "请选择数值字段编号：", numeric_only=True)
    if field is None:
        return
    places = ask_int("请输入小数位数（0-10，默认2）：", 0, 10, default=2)
    style = ask_choice("请选择显示格式：", {"1": "普通数值", "2": "百分比", "3": "科学计数法"})
    result = dp.format_numeric(df, field, places,
                               percentage=(style == "2"), scientific=(style == "3"))
    _store_result(session, result, f"数值格式化（{field}）")


def _date_format(session):
    df = _active(session)
    if df is None:
        return
    field = _pick_field(df, "请选择日期字段编号：")
    if field is None:
        return
    idx = _choose_index("请选择目标日期格式：", [f"{ex}  ({fmt})" for fmt, ex in DATE_FORMAT_CHOICES])
    result = dp.standardize_dates(df, field, DATE_FORMAT_CHOICES[idx][0])
    _store_result(session, result, f"日期标准化（{field}）")


def _string_process(session):
    df = _active(session)
    if df is None:
        return
    field = _pick_field(df, "请选择字段编号：")
    if field is None:
        return
    idx = _choose_index("请选择字符串处理模式：", [label for _, label in STRING_MODE_CHOICES])
    mode = STRING_MODE_CHOICES[idx][0]
    result = dp.process_strings(df, field, mode)
    _store_result(session, result, f"字符串处理（{field}, {mode}）")


# ---------------------------------------------------------------- 3. cleaning

def cleaning_section(session):
    _run_menu("数据内容清洗", [
        ("缺失值统计（字段维度 / 记录维度）", lambda: _missing_stats(session)),
        ("缺失值处理（删除 / 填充）", lambda: _missing_handle(session)),
        ("IQR异常值检测", lambda: _iqr_detect(session)),
        ("异常值处理（标记 / 替换）", lambda: _outlier_handle(session)),
        ("Z-score标准化", lambda: _zscore(session)),
    ])


def _missing_stats(session):
    df = _active(session)
    if df is None:
        return
    by_field = dp.missing_statistics_by_field(df)
    by_record = dp.missing_statistics_by_record(df)
    text = ("【字段维度】\n" + by_field.to_string(index=False) +
            f"\n【记录维度】存在缺失值的记录：{len(by_record)} 条（共 {len(df)} 条）")
    print(text)
    if not by_record.empty:
        print(by_record.head(50).to_string(index=False))
    session.record("缺失值统计", text)


def _missing_handle(session):
    df = _active(session)
    if df is None:
        return
    choice = ask_choice("请选择处理方式：", {"1": "删除含缺失值的记录", "2": "填充指定字段的缺失值"})
    if choice == "1":
        result = dp.drop_missing_rows(df)
        print(f"删除前 {len(df)} 行，删除后 {len(result)} 行。")
        _store_result(session, result, "删除缺失记录")
        return
    field = _pick_field(df, "请选择需要填充的字段编号：")
    if field is None:
        return
    methods = {"1": "mean", "2": "median", "3": "mode", "4": "zero", "5": "ffill", "6": "bfill"}
    method_choice = ask_choice("请选择填充方式：", {
        "1": "均值(mean)", "2": "中位数(median)", "3": "众数(mode)",
        "4": "0填充(zero)", "5": "前向填充(ffill)", "6": "后向填充(bfill)",
        "7": "指定常量",
    })
    if method_choice == "7":
        method = dp.CONSTANT_PREFIX + ask_text("请输入填充常量：", allow_empty=True)
    else:
        method = methods[method_choice]
    result = dp.handle_missing_values_fill(df, field, method)
    _store_result(session, result, f"缺失值填充（{field}, {method}）")


def _iqr_detect(session):
    df = _active(session)
    if df is None:
        return
    field = _pick_field(df, "请选择数值字段编号：", numeric_only=True)
    if field is None:
        return
    q1, q3, lower, upper = analysis.iqr_bounds(pd.to_numeric(df[field], errors="coerce"))
    outliers = analysis.detect_outliers_iqr(df, field)
    ratio = len(outliers) / len(df) * 100 if len(df) else 0.0
    text = (f"Q1={q1:.4f}  Q3={q3:.4f}  下界={lower:.4f}  上界={upper:.4f}\n"
            f"异常值数量：{len(outliers)}（占比 {ratio:.2f}%）")
    print(text)
    if not outliers.empty:
        print(outliers.head(50).to_string())
    session.record(f"IQR异常值检测（{field}）", text)


def _outlier_handle(session):
    df = _active(session)
    if df is None:
        return
    field = _pick_field(df, "请选择数值字段编号：", numeric_only=True)
    if field is None:
        return
    choice = ask_choice("请选择异常值处理方式：", {
        "1": "标记（新增是否异常列）",
        "2": "替换为IQR上下界（截断）",
        "3": "替换为缺失值",
    })
    handling = {"1": "mark", "2": "clip", "3": "nan"}[choice]
    result, count = analysis.handle_outliers(df, field, handling)
    print(f"识别异常值 {count} 个。")
    _store_result(session, result, f"异常值处理（{field}, {handling}）")


def _zscore(session):
    df = _active(session)
    if df is None:
        return
    field = _pick_field(df, "请选择数值字段编号：", numeric_only=True)
    if field is None:
        return
    result, params = analysis.zscore_normalize(df, field)
    print(f"均值={params['mean']:.4f}  标准差={params['standardDeviation']:.4f}  "
          f"新增字段：{field}_zscore")
    _store_result(session, result, f"Z-score标准化（{field}）")


# ---------------------------------------------------------------- 4. statistics

def analysis_section(session):
    _run_menu("统计分析", [
        ("描述性统计", lambda: _descriptive(session)),
        ("数据分布分析（频数分布表）", lambda: _frequency(session)),
        ("相关系数（Pearson / Spearman）", lambda: _correlation(session)),
    ])


def _descriptive(session):
    df = _active(session)
    if df is None:
        return
    field = _pick_field(df, "请选择字段编号：")
    if field is None:
        return
    stats = analysis.get_descriptive_stats(df, field)
    print_title(f"描述性统计：{field}")
    if "quartiles" in stats:
        lines = [
            f"均值：{stats['mean']:.4f}",
            f"中位数：{stats['median']:.4f}",
            f"标准差：{stats['std']:.4f}",
            f"极差：{stats['range']:.4f}",
            f"25%分位数(Q1)：{stats['quartiles']['25%']:.4f}",
            f"75%分位数(Q3)：{stats['quartiles']['75%']:.4f}",
        ]
        text = "\n".join(lines)
    else:
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [f"{stats['frequencies'][k]:.2%}" for k in stats["counts"]],
        })
        text = (table.to_string(index=False) +
                f"\n众数：{stats['mode']}  唯一值数量：{stats['unique_count']}")
    print(text)
    session.record(f"描述性统计（{field}）", text)


def _frequency(session):
    df = _active(session)
    if df is None:
        return
    field = _pick_field(df, "请选择数值字段编号：", numeric_only=True)
    if field is None:
        return
    method = ask_choice("请选择分箱方式：", {"1": "等宽分箱", "2": "等频分箱"})
    bins = ask_int("请输入分箱数量（2-100，默认10）：", 2, 100, default=10)
    table = analysis.frequency_distribution(
        df, field, "equal_width" if method == "1" else "equal_frequency", bins)
    text = table.to_string(index=False)
    print(text)
    session.record(f"频数分布（{field}）", text)


def _correlation(session):
    df = _active(session)
    if df is None:
        return
    numeric = [c for c in df.columns if analysis.is_numeric_column(df, c)]
    if len(numeric) < 2:
        print("至少需要两个数值字段才能计算相关系数。")
        return
    a = _pick_field(df, "请选择第一个字段编号：", numeric_only=True)
    b = _pick_field(df, "请选择第二个字段编号：", numeric_only=True)
    if a is None or b is None:
        return
    method = ask_choice("请选择相关系数方法：", {"1": "Pearson", "2": "Spearman"})
    coef = analysis.correlation(df, a, b, "pearson" if method == "1" else "spearman")
    text = f"{a} 与 {b} 的{'Pearson' if method == '1' else 'Spearman'}相关系数：{coef:.4f}"
    print(text)
    session.record("相关系数计算", text)


# ---------------------------------------------------------------- 5. split & export

def export_section(session):
    _run_menu("数据拆分与导出", [
        ("按字段值拆分并导出为独立Excel文件", lambda: _split_export(session)),
        ("导出当前数据集为Excel文件", lambda: _export_current(session)),
    ])


def _ask_formatting_rule():
    places = ask_int("请输入数值小数位数（0-10，-1表示不处理，默认-1）：", -1, 10, default=-1)
    decimal = None if places == -1 else places
    percentage = False
    scientific = False
    if decimal is not None:
        style = ask_choice("数值显示格式：", {"1": "普通", "2": "百分比", "3": "科学计数法"})
        percentage = style == "2"
        scientific = style == "3"
    date_format = None
    if ask_yes_no("是否标准化日期字段格式？", default=False):
        idx = _choose_index("请选择日期格式：", [f"{ex}  ({fmt})" for fmt, ex in DATE_FORMAT_CHOICES])
        date_format = DATE_FORMAT_CHOICES[idx][0]
    string_mode = None
    if ask_yes_no("是否处理字符串（大小写/空格/特殊字符）？", default=False):
        idx = _choose_index("请选择字符串处理模式：", [label for _, label in STRING_MODE_CHOICES])
        string_mode = STRING_MODE_CHOICES[idx][0]
    return dp.FormattingRule(
        decimal_places=decimal,
        percentage_format=percentage,
        scientific_notation=scientific,
        date_format=date_format,
        string_processing_mode=string_mode,
    )


def _split_export(session):
    df = _active(session)
    if df is None:
        return
    field = _pick_field(df, "请选择拆分字段编号：")
    if field is None:
        return
    if df[field].nunique() > 500 and not ask_yes_no(
            "拆分值超过500个，将生成大量文件，是否继续？", default=False):
        return
    rule = _ask_formatting_rule() if ask_yes_no("导出时是否应用格式化规则？", default=False) else None
    out_dir = ask_text("请输入输出目录（直接回车默认 split_output）：", allow_empty=True) or "split_output"
    results = export.export_split(df, field, out_dir, rule)
    print(f"已导出 {len(results)} 个文件到 {os.path.abspath(out_dir)}")
    lines = []
    for r in results:
        line = f"{r['fileName']}  工作表：{r['sheetName']}  行数：{r['rowCount']}"
        print("  " + line)
        lines.append(line)
    session.record(f"数据拆分导出（{field}）", "\n".join(lines))


def _export_current(session):
    df = _active(session)
    if df is None:
        return
    if ask_yes_no("导出前是否应用格式化规则？", default=False):
        df = dp.apply_formatting_rule(df, _ask_formatting_rule())
    path = ask_text("请输入输出文件路径（如 result.xlsx）：")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    sheet = export.legal_sheet_name(session.active_name)
    data_io.write_excel(path, {sheet: df})
    print(f"已导出到 {os.path.abspath(path)}")
    session.record("导出当前数据集", f"导出到 {path}，{len(df)} 行")


# ---------------------------------------------------------------- 6. history

def history_section(session):
    _run_menu("操作历史记录", [
        ("查看操作历史", lambda: _view_history(session)),
        ("保存历史记录到JSON文件", lambda: _save_history(session)),
        ("加载历史记录文件", lambda: _load_history(session)),
        ("将某条历史结果保存为文本文件", lambda: _save_entry(session)),
    ])


def _view_history(session):
    if not session.history:
        print("暂无操作历史。")
        return
    for i, entry in enumerate(session.history):
        print(f"\n[{i}] {entry.timestamp.strftime('%Y-%m-%d %H:%M:%S')}  {entry.operation_type}")
        print(entry.result_data)


def _save_history(session):
    if not session.history:
        print("暂无操作历史可保存。")
        return
    path = ask_text("请输入保存路径（直接回车默认 history.json）：", allow_empty=True) or "history.json"
    count = session.save_history(path)
    print(f"已保存 {count} 条历史记录到 {os.path.abspath(path)}")


def _load_history(session):
    path = ask_path("请输入历史记录文件路径：")
    count = session.load_history(path)
    print(f"已加载 {count} 条历史记录。")


def _save_entry(session):
    if not session.history:
        print("暂无操作历史。")
        return
    idx = ask_int("请输入历史编号：", 0, len(session.history) - 1)
    entry = session.history[idx]
    path = ask_text(f"请输入输出文本文件路径（直接回车默认 history_{idx}.txt）：",
                    allow_empty=True) or f"history_{idx}.txt"
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(f"{entry.timestamp.strftime('%Y-%m-%d %H:%M:%S')}  {entry.operation_type}\n")
        handle.write(entry.result_data + "\n")
    print(f"已保存到 {os.path.abspath(path)}")


# ---------------------------------------------------------------- main loop

def run() -> None:
    session = Session()
    sections = {
        1: import_section,
        2: format_section,
        3: cleaning_section,
        4: analysis_section,
        5: export_section,
        6: history_section,
    }
    print("欢迎使用命令行数据预处理与分析工具")
    pending = None
    while True:
        try:
            if pending is None:
                print_title("主菜单")
                for num, label in MAIN_MENU:
                    print(f"  {num}. {label}")
                print("  0. 退出程序")
                print("  提示：在任意功能中输入 m 返回主菜单，输入 jN 直接跳转到第N个功能")
                raw = ask("请输入功能编号：")
                if raw == "0":
                    break
                if not raw.isdigit() or int(raw) not in sections:
                    print("输入错误：请输入主菜单中列出的编号。")
                    continue
                pending = int(raw)
            sections[pending](session)
            pending = None
        except ReturnToMain:
            pending = None
        except JumpTo as jump:
            if jump.target in sections:
                pending = jump.target
            else:
                print("输入错误：跳转编号不存在。")
                pending = None
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            return
    print("感谢使用，再见！")
