"""命令行功能模块：各功能菜单及其交互流程。"""
import os

import pandas as pd

from utils import (
    choose_option,
    print_title,
    prompt_int,
    prompt_yes_no,
    prompt_text,
    prompt_file_path,
    prompt_output_path,
    prompt_column,
    prompt_columns,
    prompt_index_list,
    print_df,
    NavigateMain,
    NavigateTo,
)
from data_io import list_sheet_names, read_sheets, get_metadata
from data_processor import (
    DELIMITER_OPTIONS,
    QUOTE_MODES,
    NUMERIC_FORMAT_MODES,
    DATE_FORMAT_OPTIONS,
    STRING_MODES,
    FILL_METHODS,
    row_to_column,
    column_to_row,
    replace_enum,
    load_mapping_file,
    format_numeric,
    standardize_dates,
    process_strings,
    missing_stats,
    delete_missing,
    handle_missing_values_fill,
    apply_format_rules,
    describe_rule,
)
from analysis import (
    OUTLIER_ACTIONS,
    iqr_bounds,
    detect_outliers_iqr,
    handle_outliers,
    zscore_normalize,
    get_descriptive_stats,
    frequency_distribution,
    correlation_matrix,
)
from exporter import (
    split_by_column,
    export_split_workbook,
    export_split_files,
    export_result,
    safe_file_name,
)


# ---------------------------------------------------------------- 公共工具
def safe_call(func, *args):
    """执行单个操作，捕获并以中文提示错误，保证菜单不中断。"""
    try:
        return func(*args)
    except (NavigateMain, NavigateTo, EOFError, KeyboardInterrupt):
        raise
    except Exception as exc:
        print(f"操作失败：{exc}")
        return None


def require_data(session):
    if session.current is None:
        print("尚未导入数据，请先在“数据导入”中导入 Excel 文件。")
        return False
    return True


def _pick(title, options_dict):
    """从字典中选择一项，返回键；选择返回时返回 None。"""
    keys = list(options_dict.keys())
    idx = choose_option(title, [options_dict[k] for k in keys])
    return None if idx is None else keys[idx]


def _commit(session, operation, detail, new_df, rule=None):
    """展示处理结果，并询问是否替换当前数据、是否保存为导出格式规则。"""
    print("\n处理结果预览（前 10 行）：")
    print_df(new_df, 10)
    print(f"结果规模：{new_df.shape[0]} 行 × {new_df.shape[1]} 列")
    if prompt_yes_no("是否将该结果设为当前工作数据？", default=True):
        session.current = new_df
        print("已更新当前工作数据。")
    if rule is not None and prompt_yes_no("是否将该格式化操作加入导出格式规则？", default=False):
        session.format_rules.append(rule)
        print("已加入导出格式规则。")
    name = session.record(operation, detail, new_df)
    print(f"已记录到操作历史，结果名称：{name}")


# ---------------------------------------------------------------- 数据导入
IMPORT_OPTIONS = [
    "导入 Excel 文件（选择工作表）",
    "查看当前数据元数据",
    "数据预览",
    "切换 / 批量加载工作表",
    "恢复当前工作表为原始数据",
]


def run_data_import(session):
    handlers = [_import_workbook, _show_metadata, _preview_data, _switch_sheet, _restore_sheet]
    while True:
        idx = choose_option("数据导入", IMPORT_OPTIONS)
        if idx is None:
            return
        if idx != 0 and idx != 3 and not require_data(session):
            continue
        safe_call(handlers[idx], session)


def _import_workbook(session):
    path = prompt_file_path("请输入 Excel 文件路径（.xlsx/.xls）", extensions=(".xlsx", ".xls"))
    names = list_sheet_names(path)
    print(f"共识别到 {len(names)} 个工作表：")
    for i, name in enumerate(names, start=1):
        print(f"  {i}. {name}")
    mode = choose_option("加载方式", ["选择单个工作表", "选择多个工作表（批量导入）", "导入全部工作表"])
    if mode is None:
        return
    if mode == 0:
        idxs = prompt_index_list(names, "请输入工作表编号", single=True)
    elif mode == 1:
        idxs = prompt_index_list(names, "请输入工作表编号（多个用逗号分隔）")
    else:
        idxs = list(range(len(names)))
    selected = [names[i] for i in idxs]
    datasets = read_sheets(path, selected)
    if session.source_path != path:
        session.datasets = {}
    session.source_path = path
    session.sheet_names = names
    session.datasets.update(datasets)
    session.set_active(selected[0])
    session.record("数据导入", f"文件 {os.path.basename(path)}，工作表：{', '.join(selected)}")
    print("导入成功：")
    for name in selected:
        df = datasets[name]
        print(f"  {name}: {df.shape[0]} 行 × {df.shape[1]} 列")
    print(f"当前工作表已设为：{selected[0]}")


def _show_metadata(session):
    if not require_data(session):
        return
    meta = get_metadata(session.current)
    print_title(f"数据元数据（工作表：{session.active_sheet}）")
    print_df(meta, len(meta) if len(meta) else 1)


def _preview_data(session):
    if not require_data(session):
        return
    n = prompt_int("请输入预览行数（1-1000）", 1, 1000, default=session.preview_rows)
    session.preview_rows = n
    print_title(f"数据预览（前 {n} 行，共 {len(session.current)} 行）")
    print_df(session.current, n)


def _switch_sheet(session):
    if not session.sheet_names:
        print("尚未导入任何工作簿，请先导入 Excel 文件。")
        return
    labels = []
    for name in session.sheet_names:
        tag = "（已加载）" if name in session.datasets else "（未加载）"
        labels.append(name + tag)
    idx = choose_option("选择工作表", labels)
    if idx is None:
        return
    name = session.sheet_names[idx]
    if name not in session.datasets:
        session.datasets.update(read_sheets(session.source_path, [name]))
    session.set_active(name)
    session.record("切换工作表", f"当前工作表：{name}")
    print(f"当前工作表已切换为：{name}")


def _restore_sheet(session):
    if session.active_sheet is None:
        print("尚未选择工作表。")
        return
    session.set_active(session.active_sheet)
    print("已恢复为原始数据。")


# ---------------------------------------------------------------- 数据格式操作
FORMAT_OPTIONS = [
    "行列转换（行转列 / 列转行）",
    "枚举值替换",
    "数值格式化",
    "日期标准化",
    "字符串处理",
    "管理导出格式规则",
]


def run_data_format(session):
    handlers = [_row_column_transform, _enum_replace, _numeric_format,
                _date_standardize, _string_process, _manage_rules]
    while True:
        idx = choose_option("数据格式操作", FORMAT_OPTIONS)
        if idx is None:
            return
        if idx != 5 and not require_data(session):
            continue
        safe_call(handlers[idx], session)


def _choose_delimiter():
    labels = [label for label, _ in DELIMITER_OPTIONS] + ["自定义分隔符"]
    idx = choose_option("选择分隔符", labels)
    if idx is None:
        return None
    if idx < len(DELIMITER_OPTIONS):
        return DELIMITER_OPTIONS[idx][1]
    return prompt_text("请输入自定义分隔符", allow_empty=False)


def _row_column_transform(session):
    df = session.current
    idx = choose_option("行列转换", ["行转列（按关键字段聚合）", "列转行（逐行合并，支持文本标记）"])
    if idx is None:
        return
    delimiter = _choose_delimiter()
    if delimiter is None:
        return
    if idx == 0:
        key = prompt_column(df, "请选择聚合关键字段（编号或名称）")
        values = prompt_columns(df, "请选择值字段（多个用逗号分隔）", exclude=[key])
        connector = prompt_text("请输入值字段之间的连接符（可留空）", allow_empty=True)
        prefix = prompt_text("请输入前缀文本（可留空）", allow_empty=True)
        suffix = prompt_text("请输入后缀文本（可留空）", allow_empty=True)
        new_df = row_to_column(df, key, values, delimiter, connector, prefix, suffix)
        detail = f"行转列：关键字段 {key}，值字段 {values}，分隔符 {delimiter!r}"
    else:
        columns = prompt_columns(df, "请选择参与逐行合并的字段（多个用逗号分隔）")
        q_idx = choose_option("选择文本标记模式", list(QUOTE_MODES.values()))
        if q_idx is None:
            return
        quote_mode = list(QUOTE_MODES.keys())[q_idx]
        include_labels = prompt_yes_no("是否在每个值前加入字段名及连接符？", default=False)
        connector = ":"
        if include_labels:
            connector = prompt_text("请输入字段名与值之间的连接符", default=":", allow_empty=False)
        prefix = prompt_text("请输入前缀文本（可留空）", allow_empty=True)
        suffix = prompt_text("请输入后缀文本（可留空）", allow_empty=True)
        new_df = column_to_row(df, columns, delimiter, connector, prefix, suffix,
                               quote_mode, include_labels)
        detail = (f"列转行：字段 {columns}，分隔符 {delimiter!r}，"
                  f"文本标记 {QUOTE_MODES[quote_mode]}")
    _commit(session, "行列转换", detail, new_df)


def _enum_replace(session):
    df = session.current
    column = prompt_column(df, "请选择需要替换枚举值的字段")
    path = prompt_file_path(
        "请输入映射表文件路径（.json/.csv/.xlsx/.xls，前两列为原值、替换值）",
        extensions=(".json", ".csv", ".xlsx", ".xls"))
    mapping = load_mapping_file(path)
    print(f"已加载 {len(mapping)} 条映射规则。")
    new_df = replace_enum(df, column, mapping)
    rule = {"kind": "mapping", "column": column, "params": {"mapping": mapping}}
    _commit(session, "枚举值替换",
            f"字段 {column}，映射文件 {os.path.basename(path)}，{len(mapping)} 条规则",
            new_df, rule)


def _numeric_format(session):
    df = session.current
    column = prompt_column(df, "请选择数值字段", numeric_only=True)
    decimals = prompt_int("请输入保留小数位数（0-10）", 0, 10, default=2)
    mode = _pick("选择数值格式化方式", NUMERIC_FORMAT_MODES)
    if mode is None:
        return
    new_df = format_numeric(df, column, decimals, mode)
    rule = {"kind": "numeric", "column": column, "params": {"decimals": decimals, "mode": mode}}
    _commit(session, "数值格式化", f"字段 {column}，{NUMERIC_FORMAT_MODES[mode]}，小数位 {decimals}",
            new_df, rule)


def _date_standardize(session):
    df = session.current
    column = prompt_column(df, "请选择日期字段")
    labels = [f"{example}（{fmt}）" for fmt, example in DATE_FORMAT_OPTIONS]
    idx = choose_option("选择目标日期格式", labels)
    if idx is None:
        return
    fmt = DATE_FORMAT_OPTIONS[idx][0]
    new_df = standardize_dates(df, column, fmt)
    rule = {"kind": "date", "column": column, "params": {"format": fmt}}
    _commit(session, "日期标准化", f"字段 {column}，格式 {fmt}", new_df, rule)


def _string_process(session):
    df = session.current
    column = prompt_column(df, "请选择需要处理的字段")
    mode = _pick("选择字符串处理方式", STRING_MODES)
    if mode is None:
        return
    new_df = process_strings(df, column, mode)
    rule = {"kind": "string", "column": column, "params": {"mode": mode}}
    _commit(session, "字符串处理", f"字段 {column}，{STRING_MODES[mode]}", new_df, rule)


def _manage_rules(session):
    rules = session.format_rules
    if not rules:
        print("当前没有导出格式规则。")
        return
    print_title("当前导出格式规则")
    for i, rule in enumerate(rules, start=1):
        print(f"  {i}. {describe_rule(rule)}")
    idx = choose_option("管理导出格式规则", ["删除某条规则", "清空所有规则"])
    if idx is None:
        return
    if idx == 0:
        n = prompt_index_list([describe_rule(r) for r in rules], "请输入要删除的规则编号", single=True)
        removed = session.format_rules.pop(n[0])
        print(f"已删除规则：{describe_rule(removed)}")
    else:
        session.format_rules.clear()
        print("已清空所有导出格式规则。")


# ---------------------------------------------------------------- 数据内容清洗
CLEAN_OPTIONS = [
    "缺失值统计",
    "删除缺失值",
    "缺失值填充",
    "异常值检测（IQR）",
    "异常值处理",
    "Z-score 标准化",
]


def run_data_cleaning(session):
    handlers = [_missing_statistics, _delete_missing_values, _fill_missing_values,
                _detect_outliers, _handle_outliers, _zscore]
    while True:
        idx = choose_option("数据内容清洗", CLEAN_OPTIONS)
        if idx is None:
            return
        if not require_data(session):
            continue
        safe_call(handlers[idx], session)


def _missing_statistics(session):
    df = session.current
    by_field, by_record = missing_stats(df)
    print_title("按字段统计缺失值")
    print_df(by_field, len(by_field) if len(by_field) else 1)
    total_missing = int(by_field["缺失数量"].sum()) if len(by_field) else 0
    rows_with_missing = int((by_record > 0).sum())
    print_title("按记录统计缺失值")
    print(f"存在缺失值的记录数：{rows_with_missing} / {len(df)}")
    print(f"缺失值总数：{total_missing}")
    if len(by_record):
        dist = by_record.value_counts().sort_index().rename_axis("每行缺失数").reset_index(name="记录数")
        print_df(dist, 50)
    session.record("缺失值统计", f"缺失值总数 {total_missing}，含缺失记录 {rows_with_missing} 条",
                   by_field)


def _delete_missing_values(session):
    df = session.current
    mode_idx = choose_option("删除方式", ["删除含缺失值的记录", "删除含缺失值的字段"])
    if mode_idx is None:
        return
    columns = None
    if mode_idx == 0:
        scope = choose_option("删除范围", ["针对全部字段", "仅针对指定字段"])
        if scope is None:
            return
        if scope == 1:
            columns = prompt_columns(df, "请选择需要检查缺失值的字段")
        mode = "rows"
    else:
        scope = choose_option("删除范围", ["针对全部字段", "仅针对指定字段"])
        if scope is None:
            return
        if scope == 1:
            columns = prompt_columns(df, "请选择需要检查的字段")
        mode = "columns"
    new_df = delete_missing(df, mode, columns)
    detail = f"删除模式 {mode}，原 {len(df)} 行 {len(df.columns)} 列，现 {len(new_df)} 行 {len(new_df.columns)} 列"
    _commit(session, "删除缺失值", detail, new_df)


def _fill_missing_values(session):
    df = session.current
    column = prompt_column(df, "请选择需要填充缺失值的字段")
    method = _pick("选择填充方式", FILL_METHODS)
    if method is None:
        return
    new_df = handle_missing_values_fill(df, column, method)
    remaining = int(new_df[column].isna().sum())
    print(f"填充后该字段剩余缺失值：{remaining}")
    _commit(session, "缺失值填充", f"字段 {column}，方式 {FILL_METHODS[method]}", new_df)


def _detect_outliers(session):
    df = session.current
    column = prompt_column(df, "请选择数值字段进行异常值检测", numeric_only=True)
    lower, upper = iqr_bounds(df, column)
    outliers = detect_outliers_iqr(df, column)
    print(f"IQR 判定边界：下界 {lower:.4f}，上界 {upper:.4f}")
    print(f"异常值数量：{len(outliers)}")
    print_df(outliers, 20)
    session.record("异常值检测", f"字段 {column}，异常值 {len(outliers)} 条", outliers)


def _handle_outliers(session):
    df = session.current
    column = prompt_column(df, "请选择数值字段", numeric_only=True)
    action = _pick("选择异常值处理方式", OUTLIER_ACTIONS)
    if action is None:
        return
    new_df = handle_outliers(df, column, action)
    _commit(session, "异常值处理", f"字段 {column}，方式 {OUTLIER_ACTIONS[action]}", new_df)


def _zscore(session):
    df = session.current
    column = prompt_column(df, "请选择数值字段", numeric_only=True)
    default_name = f"{column}_zscore"
    new_col = prompt_text("请输入新列名称", default=default_name, allow_empty=False)
    new_df = zscore_normalize(df, column, new_col)
    _commit(session, "Z-score 标准化", f"字段 {column}，新列 {new_col}", new_df)


# ---------------------------------------------------------------- 统计分析
STAT_OPTIONS = [
    "描述性统计",
    "数值字段频数分布（等宽 / 等频分箱）",
    "相关系数矩阵（Pearson / Spearman）",
]


def run_statistics(session):
    handlers = [_descriptive_stats, _distribution, _correlation]
    while True:
        idx = choose_option("统计分析", STAT_OPTIONS)
        if idx is None:
            return
        if not require_data(session):
            continue
        safe_call(handlers[idx], session)


def _descriptive_stats(session):
    df = session.current
    column = prompt_column(df, "请选择需要统计的字段")
    stats = get_descriptive_stats(df, column)
    print_title(f"描述性统计：{column}")
    if "counts" in stats:
        counts = stats["counts"]
        freq = stats["frequencies"]
        table = pd.DataFrame({
            "取值": list(counts.keys()),
            "频数": list(counts.values()),
            "频率": [freq[k] for k in counts],
        })
        print_df(table, 50)
        print(f"众数：{stats['mode']}")
        print(f"唯一值数量：{stats['unique_count']}")
        result = table
    else:
        q = stats["quartiles"]
        indicators = ["均值", "中位数", "标准差", "极差", "25%分位数", "75%分位数"]
        values = [stats["mean"], stats["median"], stats["std"], stats["range"], q["25%"], q["75%"]]
        result = pd.DataFrame({"指标": indicators, "数值": values})
        print_df(result, 10)
    session.record("描述性统计", f"字段 {column}", result)


def _distribution(session):
    df = session.current
    column = prompt_column(df, "请选择数值字段", numeric_only=True)
    method = _pick("选择分箱方式", {"width": "等宽分箱", "frequency": "等频分箱"})
    if method is None:
        return
    bins = prompt_int("请输入分箱数量（1-1000）", 1, 1000, default=10)
    table = frequency_distribution(df, column, bins, method)
    print_title(f"频数分布：{column}")
    print_df(table, 100)
    session.record("频数分布", f"字段 {column}，{'等宽' if method == 'width' else '等频'}分箱 {bins} 组",
                   table)


def _correlation(session):
    df = session.current
    columns = prompt_columns(df, "请选择至少两个数值字段（逗号分隔）", numeric_only=True)
    if len(columns) < 2:
        print("至少需要选择两个数值字段。")
        return
    method = _pick("选择相关系数方法", {"pearson": "Pearson", "spearman": "Spearman"})
    if method is None:
        return
    corr = correlation_matrix(df, columns, method)
    print_title(f"相关系数矩阵（{method}）")
    print_df(corr.round(4), 50)
    session.record("相关系数矩阵", f"字段 {columns}，方法 {method}", corr.reset_index().rename(
        columns={"index": "字段"}))


# ---------------------------------------------------------------- 数据拆分与导出
SPLIT_OPTIONS = [
    "按字段取值拆分（预览分组）",
    "导出为单个 Excel 工作簿（每个取值一个工作表）",
    "导出为多个独立 Excel 文件（每个取值一个文件）",
]


def run_split_export(session):
    while True:
        idx = choose_option("数据拆分与导出", SPLIT_OPTIONS)
        if idx is None:
            return
        if not require_data(session):
            continue
        safe_call(_split_export_action, session, idx)


def _build_groups(session):
    df = session.current
    column = prompt_column(df, "请选择拆分字段（取值将作为工作表名或文件名）")
    groups = split_by_column(df, column)
    if not groups:
        print("该字段没有有效取值，无法拆分。")
        return None, None
    print(f"共拆分为 {len(groups)} 个分组：")
    for name, data in groups.items():
        print(f"  {name}: {len(data)} 行")
    return groups, column


def _choose_formatter(session):
    if not session.format_rules:
        print("未配置导出格式规则，将以当前格式导出。")
        return None
    if not prompt_yes_no("导出时是否应用已配置的格式化规则？", default=True):
        return None
    rules = list(session.format_rules)
    return lambda data: apply_format_rules(data, rules)


def _split_export_action(session, idx):
    if idx == 0:
        _build_groups(session)
        return
    groups, column = _build_groups(session)
    if groups is None:
        return
    formatter = _choose_formatter(session)
    if idx == 1:
        path = prompt_output_path("请输入导出工作簿文件名", "split_output.xlsx", ".xlsx")
        mapping = export_split_workbook(groups, path, formatter)
        print(f"已导出到：{os.path.abspath(path)}")
        for original, sheet in mapping.items():
            print(f"  取值 {original} -> 工作表 {sheet}")
        session.record("数据拆分导出", f"按 {column} 拆分为 {len(groups)} 个工作表，文件 {path}")
    else:
        out_dir = prompt_text("请输入导出目录", default="split_output", allow_empty=False)
        paths = export_split_files(groups, out_dir, formatter)
        print(f"已生成 {len(paths)} 个文件：")
        for p in paths:
            print(f"  {os.path.abspath(p)}")
        session.record("数据拆分导出", f"按 {column} 拆分为 {len(paths)} 个独立文件，目录 {out_dir}")


# ---------------------------------------------------------------- 操作历史
HISTORY_OPTIONS = [
    "查看操作历史",
    "查看历史结果 / 显示某个结果",
    "将历史结果导出为 Excel",
    "保存历史记录与结果",
    "加载历史记录与结果",
]


def run_history(session):
    handlers = [_show_history, _show_result, _export_result, _save_history, _load_history]
    while True:
        idx = choose_option("操作历史", HISTORY_OPTIONS)
        if idx is None:
            return
        safe_call(handlers[idx], session)


def _show_history(session):
    if not session.history:
        print("暂无操作历史记录。")
        return
    print_title("操作历史")
    print_df(pd.DataFrame(session.history), len(session.history))


def _choose_result(session):
    names = list(session.results.keys())
    if not names:
        print("暂无历史结果。")
        return None
    idx = choose_option("选择历史结果", names)
    if idx is None:
        return None
    return names[idx]


def _show_result(session):
    name = _choose_result(session)
    if name is None:
        return
    n = prompt_int("请输入显示行数（1-1000）", 1, 1000, default=20)
    print_title(f"历史结果：{name}")
    print_df(session.results[name], n)


def _export_result_action(session):
    name = _choose_result(session)
    if name is None:
        return
    path = prompt_output_path("请输入导出文件名", f"{safe_file_name(name)}.xlsx", ".xlsx")
    export_result(session.results[name], path)
    print(f"已导出到：{os.path.abspath(path)}")


def _export_result(session):
    _export_result_action(session)


def _save_history(session):
    directory = prompt_text("请输入保存目录", default="history_store", allow_empty=False)
    count = session.save_history(directory)
    print(f"已保存 {len(session.history)} 条操作记录和 {count} 个历史结果到：{os.path.abspath(directory)}")


def _load_history(session):
    directory = prompt_text("请输入历史记录目录", default="history_store", allow_empty=False)
    count = session.load_history(directory)
    print(f"已加载 {len(session.history)} 条操作记录和 {count} 个历史结果。")
