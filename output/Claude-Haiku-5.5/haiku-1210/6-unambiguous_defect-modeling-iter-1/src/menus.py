"""各功能模块的交互式菜单与操作处理。"""

import os

import pandas as pd

import analysis
import data_processor
import export
import formatting
import importer
import transform
from app_state import OperationHistory
from cli_utils import (
    MenuJump,
    ValidationError,
    ask_column,
    ask_columns,
    ask_float,
    ask_int,
    ask_menu,
    ask_optional_int,
    ask_option,
    ask_path,
    ask_text,
    ask_yes_no,
    print_table,
)

IMPORT_EXTS = importer.SUPPORTED_EXTENSIONS


def run_action(func, state, *args):
    """执行一个功能操作，捕获错误并输出中文提示；菜单切换信号继续向上传递。"""
    try:
        func(state, *args)
    except MenuJump:
        raise
    except ValidationError as exc:
        print(f"输入无效：{exc.message_zh}")
    except Exception as exc:
        print(f"操作失败：{exc}")


def run_menu(state, title: str, items: list) -> None:
    labels = [label for label, _ in items]
    while True:
        choice = ask_menu(title, labels)
        if choice == 0:
            return
        run_action(items[choice - 1][1], state)


def maybe_save(state, df: pd.DataFrame, result_type: str, summary: str) -> None:
    if not ask_yes_no("是否将本次结果保存为 Excel 文件？(y/n，默认 n): "):
        return
    directory = state.ensure_output_dir()
    path = export.unique_file_path(directory, f"{export.safe_file_name(result_type)}.xlsx")
    export.export_excel(df, path, "结果")
    print(f"结果已保存：{path}")
    state.record("统计分析", summary, saved_file_path=path)


def _ask_output_dir(state) -> str:
    raw = ask_text(f"请输入输出目录（留空使用 {state.output_dir}）: ").strip('"')
    path = os.path.abspath(raw) if raw else state.output_dir
    os.makedirs(path, exist_ok=True)
    return path


def _ask_text_mark() -> str:
    return ask_option("请选择文本标记方式", list(transform.TEXT_MARK_LABELS.items()))


# ---------------------------------------------------------------- 数据导入

def menu_import(state) -> None:
    run_menu(state, "数据导入", [
        ("打开Excel工作簿并查看工作表", _open_workbook),
        ("导入工作表（单个 / 多个 / 全部批量）", _import_sheets),
        ("查看当前数据集元数据", _show_metadata),
        ("数据预览", _preview),
        ("切换当前数据集", _switch_dataset),
    ])


def _print_sheets(info) -> None:
    print(f"工作簿：{info.file_path}")
    print(f"格式：{info.file_format}，工作表数量：{info.worksheet_count}")
    for i, name in enumerate(info.sheet_names, 1):
        print(f"  {i}. {name}")


def _open_workbook(state) -> None:
    path = ask_path("请输入Excel文件路径(.xlsx/.xls): ", extensions=IMPORT_EXTS)
    info = importer.open_workbook(path)
    state.workbook = info
    _print_sheets(info)
    state.record("数据导入", f"打开工作簿 {os.path.basename(info.file_path)}，工作表 {info.worksheet_count} 个")


def _import_sheets(state) -> None:
    if state.workbook is None:
        raise ValidationError("请先打开工作簿。")
    info = state.workbook
    _print_sheets(info)
    raw = ask_text("请输入要导入的工作表（编号或名称，多个用逗号分隔，输入 all 批量导入全部）: ",
                   allow_empty=False)
    names = importer.resolve_sheet_selection(info, raw)
    imported = []
    for sheet in names:
        df = importer.read_worksheet(info, sheet)
        dataset_name = state.add_dataset(sheet, df, activate=False)
        imported.append(dataset_name)
        print(f"已导入工作表「{sheet}」→ 数据集「{dataset_name}」，{len(df)} 行 × {len(df.columns)} 列")
    state.active_name = imported[-1]
    state.record("数据导入", f"导入工作表：{', '.join(names)}")


def _show_metadata(state) -> None:
    name, df = state.require_active()
    print(f"数据集：{name}  行数：{len(df)}  列数：{len(df.columns)}")
    print_table(importer.build_metadata(df), max_rows=500)


def _preview(state) -> None:
    name, df = state.require_active()
    n = ask_int("请输入预览行数（默认 10，范围 1-1000）: ", default=10, min_value=1, max_value=1000)
    print_table(importer.preview(df, n), max_rows=n)
    print(f"（数据集「{name}」共 {len(df)} 行 {len(df.columns)} 列，显示前 {min(n, len(df))} 行）")


def _switch_dataset(state) -> None:
    if not state.datasets:
        raise ValidationError("当前没有已导入的数据集。")
    names = list(state.datasets)
    for i, n in enumerate(names, 1):
        mark = "（当前）" if n == state.active_name else ""
        print(f"  {i}. {n}{mark}")
    idx = ask_int("请输入数据集编号: ", min_value=1, max_value=len(names))
    state.active_name = names[idx - 1]
    print(f"已切换到数据集「{state.active_name}」")


# ---------------------------------------------------------------- 数据格式操作

def menu_format(state) -> None:
    run_menu(state, "数据格式操作", [
        ("行列转换（行转列 / 列转行）", _row_column_transform),
        ("枚举值替换（使用映射表）", _enum_replace),
        ("数值格式化（小数位 / 百分比 / 科学计数法）", _numeric_format),
        ("日期标准化", _date_standardize),
        ("字符串处理", _string_process),
    ])


def _row_column_transform(state) -> None:
    name, df = state.require_active()
    mode = ask_option("请选择转换方式", [
        ("r2c", "行转列：按关键字段聚合，值字段以连接符合并"),
        ("c2r", "列转行：按分隔符拆分为多行"),
    ])
    if mode == "r2c":
        key = ask_column(df, "请输入聚合关键字段（名称或编号）: ")
        values = ask_columns(df, "请输入需要合并的值字段（逗号分隔）: ", exclude=[key])
        connector = ask_text("请输入中间连接符（默认 ,）: ", default=",")
        prefix = ask_text("请输入前缀文本（可留空）: ")
        suffix = ask_text("请输入后缀文本（可留空）: ")
        text_mark = _ask_text_mark()
        result = transform.row_to_column(df, key, values, connector, prefix, suffix, text_mark)
        summary = f"行转列 关键字段={key} 值字段={','.join(values)} 连接符={connector}"
    else:
        col = ask_column(df, "请输入需要拆分的字段（名称或编号）: ")
        raw = ask_text("请输入分隔符（逗号/分号/空格/tab，留空自动识别）: ")
        if raw:
            delimiter = transform.parse_delimiter(raw)
        else:
            delimiter = transform.detect_delimiter(df[col])
            if delimiter is None:
                raise ValidationError("未能自动识别分隔符，请手动指定。")
            print(f"自动识别分隔符：{transform.DELIMITER_LABELS.get(delimiter, delimiter)}")
        prefix = ask_text("请输入前缀文本（可留空）: ")
        suffix = ask_text("请输入后缀文本（可留空）: ")
        text_mark = _ask_text_mark()
        result = transform.column_to_row(df, col, delimiter, prefix, suffix, text_mark)
        summary = f"列转行 字段={col} 分隔符={transform.DELIMITER_LABELS.get(delimiter, delimiter)}"
    new_name = state.add_dataset(f"{name}_转换", result)
    print(f"已生成数据集「{new_name}」，共 {len(result)} 行")
    print_table(result, max_rows=10)
    state.record("行列转换", summary)


def _enum_replace(state) -> None:
    name, df = state.require_active()
    col = ask_column(df, "请输入需要替换的字段（名称或编号）: ")
    path = ask_path("请输入映射表路径(.xlsx/.xls/.csv，第一列原值，第二列新值): ",
                    extensions=(".xlsx", ".xls", ".csv"))
    mapping = formatting.load_mapping_table(path)
    result = formatting.replace_enumerated_values(df, col, mapping)
    changed = int((result[col].astype(str) != df[col].astype(str)).sum())
    new_name = state.add_dataset(f"{name}_枚举替换", result)
    print(f"映射条目数：{len(mapping)}，替换记录数：{changed}，生成数据集「{new_name}」")
    state.record("数据格式操作", f"枚举值替换 字段={col} 映射条目={len(mapping)}")


def _numeric_format(state) -> None:
    name, df = state.require_active()
    col = ask_column(df, "请输入数值字段（名称或编号）: ", numeric=True)
    dp = ask_int("请输入保留小数位数（0-10，默认 2）: ", default=2, min_value=0, max_value=10)
    pct = ask_yes_no("是否以百分比显示？(y/n，默认 n): ")
    sci = ask_yes_no("是否以科学计数法显示？(y/n，默认 n): ")
    if pct and sci:
        raise ValidationError("百分比与科学计数法不能同时选择。")
    result = formatting.format_numeric(df, col, dp, pct, sci)
    new_name = state.add_dataset(f"{name}_数值格式化", result)
    print(f"已生成数据集「{new_name}」")
    print_table(result[[col]], max_rows=10)
    state.record("数据格式操作", f"数值格式化 字段={col} 小数位={dp} 百分比={pct} 科学计数={sci}")


def _date_standardize(state) -> None:
    name, df = state.require_active()
    col = ask_column(df, "请输入日期字段（名称或编号）: ")
    fmt_key = ask_option("请选择日期格式", [
        ("iso_date", "ISO 8601 日期：YYYY-MM-DD"),
        ("iso_datetime", "ISO 8601 日期时间：YYYY-MM-DDTHH:MM:SS"),
        ("custom", "自定义格式（strftime 语法，如 %Y/%m/%d）"),
    ])
    if fmt_key == "iso_date":
        fmt = formatting.DATE_FORMAT_ISO
    elif fmt_key == "iso_datetime":
        fmt = formatting.DATE_FORMAT_ISO_DATETIME
    else:
        fmt = ask_text("请输入自定义日期格式: ", allow_empty=False)
    formatting.validate_date_format(fmt)
    result = formatting.standardize_dates(df, col, fmt)
    new_name = state.add_dataset(f"{name}_日期标准化", result)
    print(f"已生成数据集「{new_name}」")
    print_table(result[[col]], max_rows=10)
    state.record("数据格式操作", f"日期标准化 字段={col} 格式={fmt}")


def _string_process(state) -> None:
    name, df = state.require_active()
    col = ask_column(df, "请输入字符串字段（名称或编号）: ")
    mode = ask_option("请选择字符串处理方式", list(formatting.STRING_MODE_LABELS.items()))
    result = formatting.process_strings(df, col, mode)
    new_name = state.add_dataset(f"{name}_字符串处理", result)
    print(f"已生成数据集「{new_name}」")
    print_table(result[[col]], max_rows=10)
    state.record("数据格式操作", f"字符串处理 字段={col} 方式={mode}")


# ---------------------------------------------------------------- 数据内容清洗

def menu_clean(state) -> None:
    run_menu(state, "数据内容清洗", [
        ("缺失值统计（字段 / 记录维度）", _missing_stats),
        ("删除缺失值记录", _delete_missing),
        ("填充缺失值", _fill_missing),
        ("IQR 异常值检测", _iqr_detect),
        ("Z-score 标准化", _zscore_normalize),
        ("异常值处理（标记 / 截断 / 替换 / 删除）", _handle_outliers),
    ])


def _missing_stats(state) -> None:
    name, df = state.require_active()
    stats = data_processor.missing_statistics(df)
    print(f"数据集「{name}」缺失值统计：")
    print_table(stats, max_rows=500)
    state.record("缺失值统计", f"数据集={name}")


def _delete_missing(state) -> None:
    name, df = state.require_active()
    cols = ask_columns(df, "请输入检查缺失的字段（逗号分隔，留空表示全部字段）: ", allow_empty=True)
    result = data_processor.delete_missing_rows(df, cols or None)
    removed = len(df) - len(result)
    new_name = state.add_dataset(f"{name}_删除缺失", result)
    print(f"已删除 {removed} 条记录，生成数据集「{new_name}」（剩余 {len(result)} 行）")
    state.record("缺失值删除", f"删除 {removed} 条记录 字段={','.join(cols) if cols else '全部'}")


def _fill_missing(state) -> None:
    name, df = state.require_active()
    col = ask_column(df, "请输入需要填充的字段（名称或编号）: ")
    method = ask_option("请选择填充方式", [
        ("mean", "均值（数值型）"),
        ("median", "中位数（数值型）"),
        ("mode", "众数"),
        ("zero", "0（数值型）"),
        ("ffill", "前向填充"),
        ("bfill", "后向填充"),
        ("constant", "自定义常量"),
    ])
    if method == "constant":
        value = ask_text("请输入常量值: ", allow_empty=False)
        method_arg = f"constant:{value}"
    else:
        method_arg = method
    result = data_processor.handle_missing_values_fill(df, col, method_arg)
    new_name = state.add_dataset(f"{name}_填充", result)
    remaining = int(result[col].isna().sum())
    print(f"已填充，生成数据集「{new_name}」，字段「{col}」剩余缺失 {remaining} 个")
    state.record("缺失值填充", f"字段={col} 方法={method}")


def _iqr_detect(state) -> None:
    name, df = state.require_active()
    col = ask_column(df, "请输入数值字段（名称或编号）: ", numeric=True)
    num = analysis.to_numeric_series(df[col])
    lower, upper = analysis.iqr_bounds(num)
    outliers = analysis.detect_outliers_iqr(df, col)
    rate = len(outliers) / len(df) if len(df) else 0.0
    print(f"IQR 边界：下限 {lower:.4f}，上限 {upper:.4f}")
    print(f"异常值数量：{len(outliers)}（占比 {rate * 100:.2f}%）")
    print_table(outliers, max_rows=50)
    state.record("异常值检测", f"IQR 字段={col} 异常值={len(outliers)}")


def _zscore_normalize(state) -> None:
    name, df = state.require_active()
    col = ask_column(df, "请输入数值字段（名称或编号）: ", numeric=True)
    z = analysis.zscore_normalize(df, col)
    result = df.copy()
    result[f"{col}_标准化"] = z.values
    new_name = state.add_dataset(f"{name}_标准化", result)
    print(f"已生成数据集「{new_name}」，新增列「{col}_标准化」")
    print_table(result[[col, f"{col}_标准化"]], max_rows=10)
    state.record("Z-score标准化", f"字段={col}")


def _handle_outliers(state) -> None:
    name, df = state.require_active()
    col = ask_column(df, "请输入数值字段（名称或编号）: ", numeric=True)
    method = ask_option("请选择异常值检测算法", [("iqr", "IQR（四分位距）"), ("zscore", "Z-score")])
    z = 3.0
    if method == "zscore":
        z = ask_float("请输入 Z-score 阈值（默认 3.0）: ", default=3.0, min_value=0.0)
        if z <= 0:
            raise ValidationError("Z-score 阈值必须大于 0。")
    mode = ask_option("请选择处理方式", [
        ("mark", "标记异常值（新增标记列）"),
        ("clip", "截断至边界值"),
        ("nan", "替换为空值"),
        ("median", "替换为中位数"),
        ("delete", "删除异常记录"),
    ])
    num = analysis.to_numeric_series(df[col])
    count = int(analysis.outlier_mask(num, method, z).sum())
    result = data_processor.handle_outliers(df, col, mode, method, z)
    new_name = state.add_dataset(f"{name}_异常处理", result)
    print(f"检测到异常值 {count} 个，已处理，生成数据集「{new_name}」（共 {len(result)} 行）")
    state.record("异常值处理", f"字段={col} 算法={method} 方式={mode} 异常数={count}")


# ---------------------------------------------------------------- 统计分析

def menu_analysis(state) -> None:
    run_menu(state, "统计分析", [
        ("描述性统计", _descriptive),
        ("数据分布分析（频数分布）", _frequency),
        ("相关系数分析", _correlation),
    ])


def _descriptive(state) -> None:
    name, df = state.require_active()
    col = ask_column(df, "请输入字段（名称或编号）: ")
    stats = analysis.get_descriptive_stats(df, col)
    if "mean" in stats:
        rows = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差(样本)", stats["std"]),
            ("极差", stats["range"]),
            ("25%分位数(Q1)", stats["quartiles"]["25%"]),
            ("75%分位数(Q3)", stats["quartiles"]["75%"]),
        ]
        result = pd.DataFrame(rows, columns=["指标", "数值"])
        print_table(result, max_rows=50)
    else:
        rows = [(k, stats["counts"][k], stats["frequencies"][k]) for k in stats["counts"]]
        result = pd.DataFrame(rows, columns=["取值", "频数", "频率"])
        print_table(result, max_rows=200)
        print(f"唯一值数量：{stats['unique_count']}")
        print(f"众数：{'、'.join(stats['mode'])}")
    maybe_save(state, result, f"描述性统计_{col}", f"描述性统计 字段={col}")


def _frequency(state) -> None:
    name, df = state.require_active()
    col = ask_column(df, "请输入数值字段（名称或编号）: ", numeric=True)
    method = ask_option("请选择分箱方式", [("equal_width", "等宽分箱"), ("equal_frequency", "等频分箱")])
    bins = ask_int("请输入分箱数量（2-100，默认 10）: ", default=10, min_value=2, max_value=100)
    table = analysis.frequency_distribution(df, col, method, bins)
    print_table(table, max_rows=200)
    maybe_save(state, table, f"频数分布_{col}", f"频数分布 字段={col} 方式={method} 分箱={bins}")


def _correlation(state) -> None:
    name, df = state.require_active()
    mode = ask_option("请选择分析方式", [("pair", "两个数值字段的相关系数"), ("matrix", "数值字段相关矩阵")])
    method = ask_option("请选择相关系数方法", [("pearson", "Pearson"), ("spearman", "Spearman")])
    if mode == "pair":
        a = ask_column(df, "请输入第一个数值字段: ", numeric=True)
        b = ask_column(df, "请输入第二个数值字段: ", numeric=True, exclude=[a])
        value = analysis.correlation_coefficient(df, a, b, method)
        print(f"{method} 相关系数（{a} 与 {b}）：{value:.6f}")
        result = pd.DataFrame([{"字段1": a, "字段2": b, "方法": method, "相关系数": value}])
        maybe_save(state, result, f"相关系数_{a}_{b}", f"相关系数 {a}-{b} 方法={method}")
    else:
        matrix = analysis.correlation_matrix(df, method)
        print_table(matrix.reset_index().rename(columns={"index": "字段"}), max_rows=200)
        matrix.index.name = "字段"
        maybe_save(state, matrix.reset_index(), "相关矩阵", f"相关矩阵 方法={method}")


# ---------------------------------------------------------------- 数据拆分与导出

def menu_export(state) -> None:
    run_menu(state, "数据拆分与导出", [
        ("按字段拆分并导出为多个 Excel 文件", _export_split_excel),
        ("按字段拆分并批量导出为 CSV 文件", _export_split_csv),
        ("导出当前数据集（Excel / CSV）", _export_current),
    ])


def _ask_formatting_rule():
    if not ask_yes_no("是否在导出前应用格式化规则？(y/n，默认 n): "):
        return None
    dp = ask_optional_int("请输入保留小数位数（0-10，留空不处理）: ", 0, 10)
    pct = ask_yes_no("是否按百分比格式输出？(y/n，默认 n): ")
    sci = ask_yes_no("是否按科学计数法输出？(y/n，默认 n): ")
    if pct and sci:
        raise ValidationError("百分比与科学计数法不能同时选择。")
    date_fmt = ask_text("请输入日期格式（如 %Y-%m-%d，留空不处理）: ")
    if date_fmt:
        formatting.validate_date_format(date_fmt)
    string_mode = ask_option("请选择字符串处理方式", [("none", "不处理")] +
                             list(formatting.STRING_MODE_LABELS.items()))
    return formatting.FormattingRule(
        decimal_places=dp,
        is_percentage=pct,
        is_scientific=sci,
        date_format=date_fmt or None,
        string_mode=None if string_mode == "none" else string_mode,
    )


def _ask_csv_options():
    encoding = ask_option("请选择 CSV 编码", [
        ("utf-8-sig", "UTF-8（带 BOM，Excel 兼容）"),
        ("gbk", "GBK"),
        ("utf-8", "UTF-8"),
    ])
    separator = ask_option("请选择 CSV 分隔符", [
        (",", "逗号"),
        (";", "分号"),
        ("\t", "制表符"),
    ])
    return encoding, separator


def _export_split_excel(state) -> None:
    name, df = state.require_active()
    field_name = ask_column(df, "请输入拆分字段（名称或编号）: ")
    rule = _ask_formatting_rule()
    groups = export.split_by_field(df, field_name)
    if len(groups) > 100 and not ask_yes_no(f"拆分后将生成 {len(groups)} 个文件，是否继续？(y/n): "):
        return
    outdir = _ask_output_dir(state)
    paths = export.export_split_excel(groups, outdir, rule)
    print(f"已导出 {len(paths)} 个 Excel 文件到：{outdir}")
    print_table(pd.DataFrame({"文件": [os.path.basename(p) for p in paths]}), max_rows=50)
    state.record("数据拆分与导出", f"按字段「{field_name}」拆分导出Excel，共 {len(paths)} 个文件", outdir)


def _export_split_csv(state) -> None:
    name, df = state.require_active()
    field_name = ask_column(df, "请输入拆分字段（名称或编号）: ")
    rule = _ask_formatting_rule()
    encoding, separator = _ask_csv_options()
    groups = export.split_by_field(df, field_name)
    if len(groups) > 100 and not ask_yes_no(f"拆分后将生成 {len(groups)} 个文件，是否继续？(y/n): "):
        return
    outdir = _ask_output_dir(state)
    paths = export.export_split_csv(groups, outdir, rule, encoding, separator)
    print(f"已导出 {len(paths)} 个 CSV 文件到：{outdir}")
    print_table(pd.DataFrame({"文件": [os.path.basename(p) for p in paths]}), max_rows=50)
    state.record("数据拆分与导出", f"按字段「{field_name}」拆分导出CSV，共 {len(paths)} 个文件", outdir)


def _export_current(state) -> None:
    name, df = state.require_active()
    fmt = ask_option("请选择导出格式", [("xlsx", "Excel (.xlsx)"), ("csv", "CSV (.csv)")])
    rule = _ask_formatting_rule()
    encoding, separator = ("utf-8-sig", ",")
    if fmt == "csv":
        encoding, separator = _ask_csv_options()
    outdir = _ask_output_dir(state)
    path = export.unique_file_path(outdir, f"{export.safe_file_name(name)}.{fmt}")
    export.export_dataframe(df, path, rule, encoding, separator)
    print(f"已导出：{path}")
    state.record("数据拆分与导出", f"导出数据集「{name}」为 {fmt}", path)


# ---------------------------------------------------------------- 操作历史

def menu_history(state) -> None:
    run_menu(state, "操作历史", [
        ("查看当前操作历史", _show_history),
        ("保存操作历史到 JSON 文件", _save_history),
        ("加载历史文件并显示", _load_history),
    ])


def _show_history(state) -> None:
    state.history.display()


def _save_history(state) -> None:
    default_path = os.path.join(state.ensure_output_dir(), "history.json")
    raw = ask_text(f"请输入保存路径（默认 {default_path}）: ", default=default_path).strip('"')
    path = os.path.abspath(raw)
    if not path.lower().endswith(".json"):
        path += ".json"
    state.history.save(path)
    print(f"操作历史已保存：{path}")


def _load_history(state) -> None:
    path = ask_path("请输入历史文件路径(.json): ", extensions=(".json",))
    entries = OperationHistory.load(path)
    print(f"已加载 {len(entries)} 条历史记录：")
    state.history.display(entries)
