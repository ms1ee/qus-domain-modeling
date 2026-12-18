"""交互式命令行菜单：各主功能的子菜单与操作流程。"""
import os

import pandas as pd

import analysis as an
import data_io
import data_processor as dp
import exporter as ex
from app_state import AppState
from utils import (NavigationSignal, OperationError, ask_valid, parse_index_list,
                   prompt_choice, prompt_float, prompt_int, prompt_path,
                   prompt_text, prompt_yes_no)

SEPARATOR = "=" * 56
DELIMITER_CHOICES = [("逗号 ,", ","), ("分号 ;", ";"), ("空格", " "), ("Tab 制表符", "\t")]


# ---------------------------------------------------------------- 通用工具

def _print_header(title: str) -> None:
    print("\n" + SEPARATOR)
    print(f"  {title}")
    print(SEPARATOR)


def _show_options(items) -> None:
    for i, item in enumerate(items, 1):
        print(f"  {i}. {item}")


def _run_operation(state: AppState, name: str, func) -> None:
    try:
        func()
    except NavigationSignal:
        raise
    except (EOFError, KeyboardInterrupt):
        raise
    except OperationError as exc:
        print(f"操作失败：{exc}")
        state.history.record(name, "失败")
    except Exception as exc:  # 兜底，保证程序不会因单次操作崩溃
        print(f"操作出现异常：{exc}")
        state.history.record(name, "失败")
    else:
        state.history.record(name, "成功")


def run_submenu(state: AppState, title: str, options) -> None:
    """通用子菜单循环。options 为 [(标签, 回调函数)]；输入 0 返回主菜单。"""
    while True:
        state.session.currentMenu = title
        _print_header(title)
        for i, (label, _) in enumerate(options, 1):
            print(f"  {i}. {label}")
        print("  0. 返回主菜单")
        print("  提示：输入 m 返回主菜单，q 退出程序，#编号 直接切换到对应主功能")
        idx = prompt_int("请输入功能编号: ", min_value=0, max_value=len(options))
        if idx == 0:
            return
        label, func = options[idx - 1]
        _run_operation(state, f"{title}-{label}", func)


def _require_workbook(state: AppState):
    if state.workbook is None:
        raise OperationError("尚未导入Excel文件，请先选择文件。")
    return state.workbook


def _require_working(state: AppState):
    if state.working_df is None:
        raise OperationError("尚未选择工作数据集，请先在“数据导入”中导入工作表。")
    return state.working_name, state.working_df


def _columns_for_kind(df: pd.DataFrame, kind):
    cols = list(df.columns)
    if kind == "numeric":
        return [c for c in cols if data_io.is_numeric_series(df[c])]
    if kind == "text":
        return [c for c in cols if not data_io.is_numeric_series(df[c])
                and not pd.api.types.is_datetime64_any_dtype(df[c])]
    return cols


def pick_columns(df: pd.DataFrame, prompt: str, multi: bool = False, kind=None):
    """展示字段列表并让用户选择（循环直到输入有效）。"""
    cols = _columns_for_kind(df, kind)
    if not cols:
        raise OperationError("当前数据中没有符合条件的字段。")
    _show_options(cols)

    def parser(text):
        idxs = parse_index_list(text, len(cols))
        if not multi and len(idxs) != 1:
            raise OperationError("本步骤只能选择一个字段。")
        chosen = [cols[i] for i in idxs]
        return chosen if multi else chosen[0]

    return ask_valid(prompt, parser)


def _commit(state: AppState, new_df: pd.DataFrame, message: str) -> None:
    state.update_working(new_df)
    print(message)
    print(f"当前数据：{len(new_df)} 行 × {new_df.shape[1]} 列，预览前 5 行：")
    print(new_df.head(5).to_string())


def _offer_save(state: AppState, text: str) -> None:
    if prompt_yes_no("是否将本次结果保存到 outputs 目录?", default=False):
        result = state.history.save_result(text, name="analysis")
        print(f"结果已保存：{result.savedPath}")


def _validate_strftime(text: str) -> str:
    from datetime import datetime
    if not text:
        raise OperationError("日期格式不能为空。")
    try:
        datetime(2000, 1, 2, 3, 4, 5).strftime(text)
    except ValueError as exc:
        raise OperationError(f"日期格式不合法：{exc}")
    return text


# ---------------------------------------------------------------- 数据导入

def import_menu(state: AppState) -> None:
    run_submenu(state, "数据导入", [
        ("选择 Excel 文件并解析工作表", lambda: _import_select_file(state)),
        ("选择工作表导入（单个 / 多个 / 全部）", lambda: _import_sheets(state)),
        ("查看当前数据集元数据", lambda: _show_metadata(state)),
        ("数据预览", lambda: _preview(state)),
        ("切换当前工作数据集", lambda: _switch_dataset(state)),
        ("恢复当前数据集为原始数据", lambda: _reset_dataset(state)),
    ])


def _import_select_file(state: AppState) -> None:
    path = prompt_path("请输入 Excel 文件路径（.xlsx/.xls）: ")
    wb = data_io.load_workbook(path)
    state.workbook = wb
    state.datasets.clear()
    state.working_name = None
    state.working_df = None
    print(f"文件：{wb.fileName}    格式：{wb.fileFormat}    工作表数量：{wb.worksheetCount}")
    _show_options(wb.sheetNames)


def _import_sheets(state: AppState) -> None:
    wb = _require_workbook(state)
    _show_options(wb.sheetNames)
    names = ask_valid(
        "请输入要导入的工作表编号（如 1,3 或 1-2；输入 all 导入全部）: ",
        lambda t: [wb.sheetNames[i] for i in parse_index_list(t, len(wb.sheetNames))],
    )
    for name in names:
        df = data_io.read_worksheet(wb, name)
        state.datasets[name] = df
        print(f"已导入工作表“{name}”：{len(df)} 行 × {df.shape[1]} 列")
    if state.working_name is None or state.working_name not in state.datasets:
        state.select_dataset(names[0])
        print(f"当前工作数据集已设置为“{names[0]}”。")


def _choose_dataset(state: AppState) -> str:
    if not state.datasets:
        raise OperationError("尚未导入任何工作表。")
    names = list(state.datasets.keys())
    _show_options(names)
    return ask_valid("请选择数据集编号: ",
                     lambda t: names[parse_index_list(t, len(names))[0]] if len(parse_index_list(t, len(names))) == 1
                     else (_ for _ in ()).throw(OperationError("只能选择一个数据集。")))


def _switch_dataset(state: AppState) -> None:
    name = _choose_dataset(state)
    state.select_dataset(name)
    print(f"当前工作数据集已切换为“{name}”。")


def _reset_dataset(state: AppState) -> None:
    _, _ = _require_working(state)
    state.reset_working()
    print("已恢复为原始数据。")


def _show_metadata(state: AppState) -> None:
    name, df = _require_working(state)
    print(f"数据集：{name}    行数：{len(df)}    列数：{df.shape[1]}")
    print(data_io.describe_fields(df).to_string(index=False, float_format=lambda v: f"{v:.2%}"))


def _preview(state: AppState) -> None:
    name, df = _require_working(state)
    n = prompt_int("请输入预览行数（默认 10）: ", default=10, min_value=1, max_value=1000)
    print(f"数据集 {name} 前 {min(n, len(df))} 行：")
    print(df.head(n).to_string())


# ---------------------------------------------------------------- 数据格式操作

def format_menu(state: AppState) -> None:
    run_submenu(state, "数据格式操作", [
        ("行转列（聚合键 + 值字段，聚合为单列）", lambda: _row_to_column(state)),
        ("列转行（自动识别分隔符，逐行拆分）", lambda: _column_to_row(state)),
        ("枚举值替换（映射表）", lambda: _enum_replace(state)),
        ("数值格式化（小数位 / 百分比 / 科学计数法）", lambda: _number_format(state)),
        ("日期标准化（ISO 8601 / 自定义格式）", lambda: _date_standardize(state)),
        ("字符串处理（大小写 / 去空格 / 去特殊字符）", lambda: _string_process(state)),
    ])


def _ask_transform_config(auto_delimiter: bool, needs_delimiter: bool, needs_connector: bool):
    config_delimiter = ","
    if needs_delimiter:
        options = ([("自动识别", "auto")] if auto_delimiter else []) + DELIMITER_CHOICES
        idx = prompt_choice("请选择分隔符：", [label for label, _ in options])
        config_delimiter = options[idx][1]
    connector = prompt_text("请输入中间连接符（可留空）: ") if needs_connector else ""
    prefix = prompt_text("请输入前缀文本（可留空）: ")
    suffix = prompt_text("请输入后缀文本（可留空）: ")
    mark_idx = prompt_choice("请选择文本标记方式：", ["无标记", "单引号 '文本'", '双引号 "文本"'])
    mode = ["none", "single", "double"][mark_idx]
    return dp.TransformationConfig(delimiter=config_delimiter, connector=connector,
                                   prefix=prefix, suffix=suffix, text_marking_mode=mode)


def _row_to_column(state: AppState) -> None:
    _, df = _require_working(state)
    mode = prompt_choice("请选择行转列方式：", ["聚合为单列（同键值合并到一个单元格）",
                                            "宽表展开（同键多行展开为多列）"])
    key = pick_columns(df, "请选择聚合键字段编号: ")
    if mode == 0:
        value = pick_columns(df, "请选择值字段编号（单个）: ")
        config = _ask_transform_config(auto_delimiter=False, needs_delimiter=True, needs_connector=True)
        new_df = dp.row_to_column_aggregate(df, key, value, config)
        msg = f"行转列（聚合）完成：聚合键“{key}”，值字段“{value}”。"
    else:
        values = pick_columns(df, "请选择值字段编号（可多个，逗号分隔）: ", multi=True)
        values = [v for v in values if v != key]
        if not values:
            raise OperationError("值字段不能只包含聚合键字段。")
        config = _ask_transform_config(auto_delimiter=False, needs_delimiter=False, needs_connector=False)
        new_df = dp.row_to_column_wide(df, key, values, config)
        msg = f"行转列（宽表）完成：聚合键“{key}”。"
    _commit(state, new_df, msg)


def _column_to_row(state: AppState) -> None:
    _, df = _require_working(state)
    col = pick_columns(df, "请选择需要拆分的字段编号: ")
    config = _ask_transform_config(auto_delimiter=True, needs_delimiter=True, needs_connector=False)
    new_df = dp.column_to_row(df, col, config)
    _commit(state, new_df, f"列转行完成：字段“{col}”已按分隔符拆分为多行。")


def _enum_replace(state: AppState) -> None:
    _, df = _require_working(state)
    path = prompt_path("请输入映射表文件路径（两列：原值、新值，支持 .csv/.xlsx/.xls）: ")
    mapping = dp.load_mapping_file(path)
    print(f"已加载映射关系 {len(mapping)} 条。")
    col = pick_columns(df, "请选择需要替换的字段编号: ")
    new_df = dp.replace_enum_values(df, col, mapping)
    changed = int((df[col].astype(str) != new_df[col].astype(str)).sum())
    _commit(state, new_df, f"枚举值替换完成：字段“{col}”共替换 {changed} 处。")


def _number_format(state: AppState) -> None:
    _, df = _require_working(state)
    cols = pick_columns(df, "请选择数值字段编号（可多个，逗号分隔）: ", multi=True, kind="numeric")
    decimals = prompt_int("请输入小数位数（默认 2）: ", default=2, min_value=0, max_value=10)
    idx = prompt_choice("请选择数值格式：", ["普通小数（四舍五入）", "百分比", "科学计数法"])
    number_format = ["decimal", "percent", "scientific"][idx]
    new_df = dp.format_numbers(df, cols, decimals, number_format)
    _commit(state, new_df, f"数值格式化完成：字段 {', '.join(cols)}。")


def _date_standardize(state: AppState) -> None:
    _, df = _require_working(state)
    col = pick_columns(df, "请选择日期字段编号: ")
    idx = prompt_choice("请选择日期输出格式：", ["ISO 8601（YYYY-MM-DD）", "自定义格式"])
    fmt = dp.DATE_FORMAT_ISO
    if idx == 1:
        fmt = ask_valid("请输入自定义格式（如 %Y/%m/%d，支持 %Y %m %d %H %M %S）: ", _validate_strftime)
    new_df = dp.standardize_dates(df, col, fmt)
    _commit(state, new_df, f"日期标准化完成：字段“{col}”，格式 {fmt}。")


def _string_process(state: AppState) -> None:
    _, df = _require_working(state)
    cols = pick_columns(df, "请选择文本字段编号（可多个，逗号分隔）: ", multi=True, kind="text")
    modes = list(dp.STRING_MODE_LABELS.keys())
    idx = prompt_choice("请选择字符串处理方式：", [dp.STRING_MODE_LABELS[m] for m in modes])
    new_df = dp.process_strings(df, cols, modes[idx])
    _commit(state, new_df, f"字符串处理完成：{dp.STRING_MODE_LABELS[modes[idx]]}。")


# ---------------------------------------------------------------- 数据内容清洗

def cleaning_menu(state: AppState) -> None:
    run_submenu(state, "数据内容清洗", [
        ("缺失值统计（字段维度 / 记录维度）", lambda: _missing_stats(state)),
        ("缺失值处理（删除 / 均值 / 中位数 / 众数 / 自定义值）", lambda: _fill_missing(state)),
        ("IQR 异常值检测", lambda: _iqr_detect(state)),
        ("Z-score 标准化与异常检测", lambda: _zscore_detect(state)),
        ("异常值处理（标记 / 替换 / 删除）", lambda: _outlier_handle(state)),
    ])


def _missing_stats(state: AppState) -> None:
    _, df = _require_working(state)
    info = dp.missing_statistics(df)
    print("按字段统计：")
    print(info["field_table"].to_string(index=False, float_format=lambda v: f"{v:.2%}"))
    print(f"\n按记录统计：总记录数 {info['total_records']}，含缺失值的记录 "
          f"{info['record_missing_count']}（{info['record_missing_rate']:.2%}）")


def _fill_missing(state: AppState) -> None:
    _, df = _require_working(state)
    col = pick_columns(df, "请选择需要处理缺失值的字段编号: ")
    idx = prompt_choice("请选择处理方式：", ["删除该字段为缺失值的记录", "均值填充（仅数值）",
                                           "中位数填充（仅数值）", "众数填充", "自定义值填充"])
    if idx == 4:
        method = "custom:" + prompt_text("请输入自定义填充值: ", allow_empty=False)
    else:
        method = ["drop", "mean", "median", "mode"][idx]
    new_df = dp.handle_missing_values_fill(df, col, method)
    _commit(state, new_df, f"缺失值处理完成：字段“{col}”。")


def _iqr_detect(state: AppState) -> None:
    _, df = _require_working(state)
    col = pick_columns(df, "请选择数值字段编号: ", kind="numeric")
    lower, upper = an.outlier_bounds(df, col, "iqr")
    outliers = an.detect_outliers_iqr(df, col)
    text = (f"字段“{col}”IQR 异常值检测：下界 {lower:.4f}，上界 {upper:.4f}，"
            f"异常记录数 {len(outliers)}")
    print(text)
    if not outliers.empty:
        print(outliers.head(50).to_string())
    state.last_result = text + ("\n" + outliers.to_string(index=False) if not outliers.empty else "")
    _offer_save(state, state.last_result)


def _zscore_detect(state: AppState) -> None:
    _, df = _require_working(state)
    col = pick_columns(df, "请选择数值字段编号: ", kind="numeric")
    threshold = prompt_float("请输入 Z-score 阈值（默认 3.0，必须大于 0）: ", default=3.0, min_value=0.0001)
    outliers = an.detect_outliers_zscore(df, col, threshold)
    text = f"字段“{col}”Z-score 异常值检测（阈值 {threshold}）：异常记录数 {len(outliers)}"
    print(text)
    if not outliers.empty:
        print(outliers.head(50).to_string())
    state.last_result = text
    if prompt_yes_no("是否将 Z 分数标准化列添加到当前数据?", default=False):
        new_df = an.add_zscore_column(df, col)
        _commit(state, new_df, f"已新增列“{col}_Z分数”。")


def _outlier_handle(state: AppState) -> None:
    _, df = _require_working(state)
    col = pick_columns(df, "请选择数值字段编号: ", kind="numeric")
    det = prompt_choice("请选择检测方法：", ["IQR（四分位距）", "Z-score"])
    method = ["iqr", "zscore"][det]
    threshold = 3.0
    if method == "zscore":
        threshold = prompt_float("请输入 Z-score 阈值（默认 3.0）: ", default=3.0, min_value=0.0001)
    handle_idx = prompt_choice("请选择处理方式：", ["标记异常值（新增标记列）", "替换为边界值",
                                                  "替换为中位数", "删除异常记录"])
    handling = ["mark", "replace_bounds", "replace_median", "remove"][handle_idx]
    new_df, count = an.handle_outliers(df, col, method, handling, threshold)
    _commit(state, new_df, f"异常值处理完成：字段“{col}”共识别异常值 {count} 个。")


# ---------------------------------------------------------------- 统计分析

def stats_menu(state: AppState) -> None:
    run_submenu(state, "统计分析", [
        ("描述性统计（数值 / 分类字段）", lambda: _stats_descriptive(state)),
        ("数值字段频率分布（等宽 / 等频分箱）", lambda: _stats_frequency(state)),
        ("相关系数（Pearson / Spearman）", lambda: _stats_correlation(state)),
    ])


def _format_stats(column: str, stats: dict) -> str:
    lines = [f"字段：{column}"]
    if "mean" in stats:
        lines += [
            f"  均值: {stats['mean']:.4f}",
            f"  中位数: {stats['median']:.4f}",
            f"  标准差: {stats['std']:.4f}",
            f"  极差: {stats['range']:.4f}",
            f"  Q1(25%): {stats['quartiles']['25%']:.4f}",
            f"  Q3(75%): {stats['quartiles']['75%']:.4f}",
        ]
    else:
        lines.append(f"  唯一值数量: {stats['unique_count']}")
        lines.append(f"  众数: {stats['mode']}")
        lines.append("  取值分布（频数 / 频率）:")
        for key, count in stats["counts"].items():
            lines.append(f"    {key}: {count} / {stats['frequencies'][key]:.2%}")
    return "\n".join(lines)


def _stats_descriptive(state: AppState) -> None:
    _, df = _require_working(state)
    _show_options(list(df.columns))
    cols = ask_valid("请输入要统计的字段编号（多个用逗号分隔，all 为全部字段）: ",
                     lambda t: [df.columns[i] for i in parse_index_list(t, len(df.columns))])
    text = "\n\n".join(_format_stats(c, an.get_descriptive_stats(df, c)) for c in cols)
    print(text)
    state.last_result = text
    _offer_save(state, text)


def _stats_frequency(state: AppState) -> None:
    _, df = _require_working(state)
    col = pick_columns(df, "请选择数值字段编号: ", kind="numeric")
    idx = prompt_choice("请选择分箱方式：", ["等宽分箱", "等频分箱"])
    method = ["equal_width", "equal_frequency"][idx]
    bins = prompt_int("请输入分箱数量（默认 10）: ", default=10, min_value=1, max_value=500)
    table = an.frequency_distribution(df, col, method, bins)
    text = f"字段“{col}”频率分布（{'等宽' if method == 'equal_width' else '等频'}，{bins} 组）\n" + \
        table.to_string(index=False, float_format=lambda v: f"{v:.4f}")
    print(text)
    state.last_result = text
    _offer_save(state, text)


def _stats_correlation(state: AppState) -> None:
    _, df = _require_working(state)
    idx = prompt_choice("请选择相关系数方法：", ["Pearson", "Spearman"])
    method = ["pearson", "spearman"][idx]
    mode = prompt_choice("请选择计算方式：", ["两个字段之间的相关系数", "多个字段的相关矩阵"])
    if mode == 0:
        cols = pick_columns(df, "请输入两个数值字段编号（逗号分隔）: ", multi=True, kind="numeric")
        if len(cols) != 2:
            raise OperationError("请恰好选择两个数值字段。")
        coef = an.correlation(df, cols[0], cols[1], method)
        text = f"{method.capitalize()} 相关系数（{cols[0]} 与 {cols[1]}）: {coef:.4f}"
    else:
        cols = pick_columns(df, "请输入多个数值字段编号（至少两个，逗号分隔）: ", multi=True, kind="numeric")
        if len(cols) < 2:
            raise OperationError("相关矩阵至少需要两个数值字段。")
        matrix = an.correlation_matrix(df, cols, method)
        text = f"{method.capitalize()} 相关矩阵:\n" + matrix.round(4).to_string()
    print(text)
    state.last_result = text
    _offer_save(state, text)


# ---------------------------------------------------------------- 数据拆分与导出

def export_menu(state: AppState) -> None:
    run_submenu(state, "数据拆分与导出", [
        ("按分类字段拆分预览（查看工作表名与行数）", lambda: _export_preview(state)),
        ("拆分并导出 Excel（单文件多工作表 / 每值独立文件）", lambda: _export_excel(state)),
        ("拆分并批量导出 CSV", lambda: _export_csv(state)),
    ])


def _ask_formatter(state: AppState):
    if not prompt_yes_no("是否应用格式化规则到导出数据?", default=False):
        return None
    rule = _ask_formatting_rule()
    return lambda frame: dp.apply_formatting_rule(frame, rule)


def _ask_formatting_rule() -> dp.FormattingRule:
    decimals = prompt_int("请输入数值小数位数（默认 2）: ", default=2, min_value=0, max_value=10)
    num_idx = prompt_choice("数值格式：", ["保持不变", "普通小数（四舍五入）", "百分比", "科学计数法"])
    number_format = [None, "decimal", "percent", "scientific"][num_idx]
    date_idx = prompt_choice("日期格式：", ["保持不变", "ISO 8601（YYYY-MM-DD）", "自定义格式"])
    date_format = None
    if date_idx == 1:
        date_format = dp.DATE_FORMAT_ISO
    elif date_idx == 2:
        date_format = ask_valid("请输入自定义日期格式（如 %Y/%m/%d）: ", _validate_strftime)
    str_options = ["保持不变"] + [dp.STRING_MODE_LABELS[m] for m in dp.STRING_MODE_LABELS]
    str_idx = prompt_choice("字符串处理：", str_options)
    string_mode = None if str_idx == 0 else list(dp.STRING_MODE_LABELS.keys())[str_idx - 1]
    return dp.FormattingRule(decimal_places=decimals, number_format=number_format,
                             date_format=date_format, string_processing_mode=string_mode)


def _choose_split(df: pd.DataFrame):
    field = pick_columns(df, "请选择分类字段编号: ")
    return field, ex.split_by_field(df, field)


def _export_preview(state: AppState) -> None:
    _, df = _require_working(state)
    field, groups = _choose_split(df)
    table = pd.DataFrame([{"原始取值": g.value, "工作表名": g.sheetName, "行数": len(g.data)}
                          for g in groups])
    print(f"按字段“{field}”拆分结果（共 {len(groups)} 组）：")
    print(table.to_string(index=False))


def _export_excel(state: AppState) -> None:
    name, df = _require_working(state)
    field, groups = _choose_split(df)
    mode = prompt_choice("请选择导出方式：", ["单个 Excel 文件（每个取值一个工作表）",
                                            "每个取值输出一个独立 Excel 文件"])
    formatter = _ask_formatter(state)
    default_dir = os.path.join(state.output_dir, "exports")
    out_dir = prompt_text(f"请输入输出目录（默认 {default_dir}）: ", default=default_dir)
    base = prompt_text(f"请输入文件名前缀（默认 {name}）: ", default=str(name))
    if mode == 0:
        path = os.path.join(out_dir, f"{base}.xlsx")
        ex.export_excel_single(groups, path, formatter)
        print(f"已导出：{path}")
    else:
        paths = ex.export_excel_separate(groups, out_dir, base, formatter)
        for p in paths:
            print(f"已导出：{p}")


def _export_csv(state: AppState) -> None:
    name, df = _require_working(state)
    field, groups = _choose_split(df)
    idx = prompt_choice("请选择 CSV 分隔符：", [label for label, _ in DELIMITER_CHOICES])
    delimiter = DELIMITER_CHOICES[idx][1]
    enc_idx = prompt_choice("请选择编码：", ["UTF-8", "UTF-8（带 BOM，Excel 兼容）", "GBK"])
    encoding = ["utf-8", "utf-8-sig", "gbk"][enc_idx]
    formatter = _ask_formatter(state)
    default_dir = os.path.join(state.output_dir, "exports")
    out_dir = prompt_text(f"请输入输出目录（默认 {default_dir}）: ", default=default_dir)
    base = prompt_text(f"请输入文件名前缀（默认 {name}）: ", default=str(name))
    paths = ex.export_csv_batch(groups, out_dir, base, delimiter, encoding, formatter)
    for p in paths:
        print(f"已导出：{p}")


# ---------------------------------------------------------------- 操作历史

def history_menu(state: AppState) -> None:
    run_submenu(state, "操作历史与结果管理", [
        ("查看操作历史", lambda: _show_history(state)),
        ("保存最近一次分析结果", lambda: _save_last_result(state)),
        ("查看已保存的分析结果", lambda: _view_saved_results(state)),
        ("保存操作历史到文件", lambda: _save_history(state)),
        ("加载操作历史文件", lambda: _load_history(state)),
    ])


def _show_history(state: AppState) -> None:
    lines = state.history.format_records()
    if not lines:
        print("暂无操作记录。")
        return
    print("\n".join(lines))


def _save_last_result(state: AppState) -> None:
    if state.last_result is None:
        raise OperationError("暂无可保存的分析结果，请先执行统计分析。")
    result = state.history.save_result(state.last_result, name="analysis")
    print(f"分析结果已保存：{result.savedPath}")


def _view_saved_results(state: AppState) -> None:
    paths = state.history.list_saved_results()
    if not paths:
        raise OperationError("暂无已保存的分析结果。")
    _show_options([os.path.basename(p) for p in paths])
    path = ask_valid("请选择要查看的结果编号: ",
                     lambda t: paths[parse_index_list(t, len(paths))[0]] if len(parse_index_list(t, len(paths))) == 1
                     else (_ for _ in ()).throw(OperationError("只能选择一个结果。")))
    print(state.history.load_result(path))


def _save_history(state: AppState) -> None:
    default_path = os.path.join(state.output_dir, "history.json")
    path = prompt_text(f"请输入保存路径（默认 {default_path}）: ", default=default_path)
    saved = state.history.save_history(path)
    print(f"操作历史已保存：{saved}")


def _load_history(state: AppState) -> None:
    path = prompt_path("请输入历史文件路径（.json）: ")
    count = state.history.load_history(path)
    print(f"已加载 {count} 条操作记录。")
