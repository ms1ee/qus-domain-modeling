"""命令行交互菜单：各功能模块的交互流程与功能间直接切换。"""
import os
from datetime import datetime

import pandas as pd

import analysis
import data_io
import data_processor as dp
import exporter
import utils
from app_state import AppState, OUTPUT_DIR

MENU = "menu"
EXIT = "exit"

FEATURES = {
    "import": "数据导入",
    "format": "数据格式操作",
    "clean": "数据内容清洗",
    "analysis": "统计分析",
    "export": "数据拆分与导出",
    "history": "历史记录",
}

MISSING_STATS_NAMES = {
    "field": "字段名", "missing_count": "缺失数", "missing_ratio": "缺失比例(%)",
}
RECORD_STATS_NAMES = {
    "missing_fields": "缺失字段数", "record_count": "记录数", "ratio": "占比(%)",
}
METADATA_NAMES = {
    "field": "字段名", "dtype": "存储类型", "inferred_type": "数据类型",
    "missing_count": "缺失数", "missing_ratio": "缺失比例(%)",
}
FREQUENCY_NAMES = {
    "interval": "区间", "count": "频数", "ratio": "频率(%)", "cumulative_count": "累计频数",
}


# ---------------------------------------------------------------------------
# 通用辅助
# ---------------------------------------------------------------------------
def _require_data(state: AppState) -> bool:
    if not state.has_data:
        utils.print_error("当前没有可用数据，请先执行“数据导入”。")
        return False
    return True


def _columns_of_type(df: pd.DataFrame, col_type: str) -> list:
    return [c for c in df.columns if data_io.infer_column_type(df[c]) == col_type]


def _choose_column(df, prompt, numeric=False) -> str:
    options = _columns_of_type(df, data_io.NUMERICAL) if numeric else list(df.columns)
    if not options:
        raise ValueError("当前数据中没有符合条件的字段。")
    return utils.input_single_choice(prompt, options)


def _choose_date_format() -> str:
    presets = list(dp.DATE_FORMAT_PRESETS.items())
    labels = [name for name, _ in presets] + ["自定义格式"]
    idx = utils.input_choice("请选择日期输出格式: ", labels)
    if idx < len(presets):
        return presets[idx][1]
    while True:
        fmt = utils.input_text("请输入自定义日期格式(如 %d/%m/%Y): ")
        try:
            datetime(2024, 1, 2).strftime(fmt)
            return fmt
        except ValueError:
            utils.print_error("日期格式无效，请重新输入。")


def _choose_number_format():
    keys = list(dp.NUMBER_FORMAT_LABELS)
    idx = utils.input_choice("请选择数值格式: ", list(dp.NUMBER_FORMAT_LABELS.values()))
    decimals = utils.input_int("请输入小数位数(0-10，回车默认 2): ",
                               default=2, min_value=0, max_value=10)
    return decimals, keys[idx]


def _apply_result(state: AppState, operation: str, summary: str, new_df: pd.DataFrame) -> None:
    print("处理结果预览：")
    utils.print_dataframe(new_df, state.preview_rows)
    print(f"结果共 {len(new_df)} 行 {len(new_df.columns)} 列。")
    if utils.input_yes_no("是否将结果应用到当前工作表?", default=True):
        state.df = new_df
        state.history.add(operation, summary, new_df)
        utils.print_success("已应用处理结果，并记录到历史记录。")
    else:
        utils.print_warning("已取消，当前数据未发生改变。")


def _pick_feature() -> str:
    keys = list(FEATURES)
    print("请选择要切换到的功能:")
    idx = utils.input_choice("请输入编号: ", [FEATURES[k] for k in keys])
    return keys[idx]


def _run_menu(title: str, actions: list) -> str:
    """通用子菜单循环。返回 MENU 表示回到主菜单，返回功能键表示直接切换功能。"""
    while True:
        utils.print_title(title)
        for index, (label, _) in enumerate(actions, start=1):
            print(f"  {index}. {label}")
        print("  t. 直接切换到其他功能")
        print("  0. 返回主菜单")
        raw = input("请输入操作编号: ").strip().lower()
        if raw == "0":
            return MENU
        if raw == "t":
            return _pick_feature()
        if raw.isdigit() and 1 <= int(raw) <= len(actions):
            try:
                actions[int(raw) - 1][1]()
            except Exception as exc:  # noqa: BLE001
                utils.print_error(f"操作失败：{exc}")
            continue
        utils.print_error("无效的输入，请输入菜单中的编号、t 或 0。")


# ---------------------------------------------------------------------------
# 数据导入
# ---------------------------------------------------------------------------
def feature_import(state: AppState) -> str:
    actions = [
        ("导入 Excel 文件（选择工作表）", lambda: _import_file(state)),
        ("查看当前数据元数据", lambda: _show_metadata(state)),
        ("数据预览", lambda: _preview(state)),
        ("切换当前工作表", lambda: _switch_sheet(state)),
        ("重置当前工作表为原始数据", lambda: _reset_sheet(state)),
    ]
    return _run_menu("数据导入", actions)


def _import_file(state: AppState) -> None:
    path = utils.input_text("请输入 Excel 文件路径(.xlsx/.xls): ").strip('"').strip("'")
    sheets = data_io.list_sheet_names(path)
    print(f"共发现 {len(sheets)} 个工作表：")
    utils.print_options(sheets)
    mode = utils.input_choice("请选择导入方式: ",
                              ["导入单个工作表", "导入多个工作表", "批量导入全部工作表"])
    if mode == 0:
        selected = [utils.input_single_choice("请选择工作表编号或名称: ", sheets)]
    elif mode == 1:
        selected = utils.input_multi_choice("请输入工作表编号或名称(逗号分隔): ", sheets)
    else:
        selected = list(sheets)
    datasets = data_io.read_sheets(path, selected)
    state.load_sheets(path, datasets)
    utils.print_success(f"已导入 {len(datasets)} 个工作表，当前工作表：{state.current_sheet}")


def _show_metadata(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    print(f"当前工作表：{state.current_sheet}，共 {len(df)} 行 {len(df.columns)} 列")
    meta = data_io.get_metadata(df).rename(columns=METADATA_NAMES)
    utils.print_dataframe(meta)


def _preview(state: AppState) -> None:
    if not _require_data(state):
        return
    rows = utils.input_int(f"请输入预览行数(1-1000，当前 {state.preview_rows}，回车保持不变): ",
                           default=state.preview_rows, min_value=1, max_value=1000)
    state.preview_rows = rows
    utils.print_dataframe(state.df, rows)


def _switch_sheet(state: AppState) -> None:
    if not state.datasets:
        raise ValueError("当前没有已导入的工作表。")
    names = list(state.datasets)
    state.current_sheet = utils.input_single_choice("请选择要切换的工作表: ", names)
    utils.print_success(f"当前工作表已切换为：{state.current_sheet}")


def _reset_sheet(state: AppState) -> None:
    if not _require_data(state):
        return
    if utils.input_yes_no("确认将当前工作表恢复为原始数据?"):
        state.reset_current()
        utils.print_success("已恢复为原始数据。")


# ---------------------------------------------------------------------------
# 数据格式操作
# ---------------------------------------------------------------------------
def feature_format(state: AppState) -> str:
    actions = [
        ("行转列（透视）", lambda: _row_to_column(state)),
        ("列转行（按分隔符拆分）", lambda: _column_to_row(state)),
        ("枚举值替换", lambda: _enum_replace(state)),
        ("数值格式化", lambda: _numeric_format(state)),
        ("日期标准化", lambda: _date_standardize(state)),
        ("字符串处理", lambda: _string_process(state)),
        ("配置导出格式规则", lambda: _configure_format_rules(state)),
    ]
    return _run_menu("数据格式操作", actions)


def _row_to_column(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    cols = list(df.columns)
    keys = utils.input_multi_choice("请选择聚合关键字段（编号或名称，逗号分隔）: ", cols)
    remaining = [c for c in cols if c not in keys]
    if len(remaining) < 2:
        raise ValueError("剩余字段不足，需要至少一个 pivot 字段和一个数值字段。")
    pivot = utils.input_single_choice("请选择用于生成新列标题的字段(pivot): ", remaining)
    value = utils.input_single_choice("请选择数值/内容字段: ",
                                      [c for c in remaining if c != pivot])
    aggfunc = dp.AGGREGATIONS[utils.input_choice("请选择聚合方式: ",
                                                 list(dp.AGGREGATION_LABELS.values()))]
    connector = prefix = suffix = ""
    if aggfunc == "join":
        connector = utils.input_text("请输入中间连接符（如 ; 、，可直接回车表示无）: ",
                                     allow_empty=True)
    prefix = utils.input_text("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = utils.input_text("请输入后缀文本（可留空）: ", allow_empty=True)
    result = dp.row_to_column(df, keys, pivot, value, aggfunc, connector, prefix, suffix)
    _apply_result(state, "行转列",
                  f"keys={keys}, pivot={pivot}, value={value}, agg={aggfunc}", result)


def _column_to_row(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    column = utils.input_single_choice("请选择需要拆分的字段: ", list(df.columns))
    delim_labels = ["自动识别（逗号/分号/空格/制表符）", "逗号 ,", "分号 ;", "空格", "制表符", "自定义分隔符"]
    idx = utils.input_choice("请选择分隔符: ", delim_labels)
    if idx == 5:
        delimiter = utils.input_text("请输入自定义分隔符: ")
    else:
        delimiter = [None, ",", ";", " ", "\t"][idx]
    quote_keys = list(dp.QUOTE_MODE_LABELS)
    q_idx = utils.input_choice("请选择文本标记方式: ", list(dp.QUOTE_MODE_LABELS.values()))
    quote_mode = quote_keys[q_idx]
    prefix = utils.input_text("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = utils.input_text("请输入后缀文本（可留空）: ", allow_empty=True)
    result = dp.column_to_row(df, column, delimiter, prefix, suffix, quote_mode)
    _apply_result(state, "列转行",
                  f"column={column}, delimiter={delimiter!r}, quote={quote_mode}", result)


def _enum_replace(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    column = _choose_column(df, "请选择需替换的字段: ")
    path = utils.input_text("请输入映射文件路径(第一列为原值，第二列为新值，支持 csv/xlsx): ").strip('"')
    mapping = dp.load_mapping_file(path)
    print(f"已加载 {len(mapping)} 条映射关系。")
    result = dp.replace_enum_values(df, column, mapping)
    _apply_result(state, "枚举值替换", f"column={column}, mappings={len(mapping)}", result)


def _numeric_format(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    column = _choose_column(df, "请选择数值字段: ", numeric=True)
    decimals, mode = _choose_number_format()
    result = dp.format_numeric(df, column, decimals, mode)
    _apply_result(state, "数值格式化", f"column={column}, decimals={decimals}, mode={mode}", result)


def _date_standardize(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    column = _choose_column(df, "请选择日期字段: ")
    fmt = _choose_date_format()
    result, invalid = dp.standardize_dates(df, column, fmt)
    if invalid:
        utils.print_warning(f"有 {invalid} 个值无法识别为日期，已置为空值。")
    _apply_result(state, "日期标准化", f"column={column}, format={fmt}", result)


def _string_process(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    column = _choose_column(df, "请选择需处理的字段: ")
    keys = list(dp.STRING_MODE_LABELS)
    idx = utils.input_choice("请选择字符串处理方式: ", list(dp.STRING_MODE_LABELS.values()))
    result = dp.process_strings(df, column, keys[idx])
    _apply_result(state, "字符串处理", f"column={column}, mode={keys[idx]}", result)


def _show_rules(rules: dict) -> None:
    print("当前导出格式规则：")
    print(f"  枚举映射: { {k: len(v) for k, v in rules['enum'].items()} }")
    print(f"  数值格式: {rules['numeric']}")
    print(f"  日期格式: {rules['date']}")
    print(f"  字符串处理: {rules['string']}")


def _configure_format_rules(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    rules = state.format_rules
    idx = utils.input_choice("请选择要配置的规则: ",
                             ["枚举映射规则", "数值格式规则", "日期格式规则",
                              "字符串处理规则", "清空所有规则", "查看当前规则"])
    if idx == 0:
        column = _choose_column(df, "请选择字段: ")
        path = utils.input_text("请输入映射文件路径: ").strip('"')
        rules["enum"][column] = dp.load_mapping_file(path)
        utils.print_success(f"已为字段 '{column}' 配置枚举映射规则。")
    elif idx == 1:
        column = _choose_column(df, "请选择数值字段: ", numeric=True)
        rules["numeric"][column] = _choose_number_format()
        utils.print_success(f"已为字段 '{column}' 配置数值格式规则。")
    elif idx == 2:
        column = _choose_column(df, "请选择日期字段: ")
        rules["date"][column] = _choose_date_format()
        utils.print_success(f"已为字段 '{column}' 配置日期格式规则。")
    elif idx == 3:
        column = _choose_column(df, "请选择字段: ")
        keys = list(dp.STRING_MODE_LABELS)
        s_idx = utils.input_choice("请选择字符串处理方式: ", list(dp.STRING_MODE_LABELS.values()))
        rules["string"][column] = keys[s_idx]
        utils.print_success(f"已为字段 '{column}' 配置字符串处理规则。")
    elif idx == 4:
        for group in rules.values():
            group.clear()
        utils.print_success("已清空所有导出格式规则。")
    else:
        _show_rules(rules)


# ---------------------------------------------------------------------------
# 数据内容清洗
# ---------------------------------------------------------------------------
def feature_clean(state: AppState) -> str:
    actions = [
        ("缺失值统计", lambda: _missing_stats(state)),
        ("删除缺失值", lambda: _delete_missing(state)),
        ("填充缺失值", lambda: _fill_missing(state)),
        ("IQR 异常值检测", lambda: _iqr_detect(state)),
        ("Z-score 标准化", lambda: _zscore(state)),
        ("异常值标记或处理", lambda: _outlier_handle(state)),
    ]
    return _run_menu("数据内容清洗", actions)


def _missing_stats(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    field_stats, record_stats, rows_missing = dp.missing_statistics(df)
    print("按字段统计：")
    utils.print_dataframe(field_stats.rename(columns=MISSING_STATS_NAMES))
    print("\n按记录统计（缺失字段数分布）：")
    utils.print_dataframe(record_stats.rename(columns=RECORD_STATS_NAMES))
    print(f"\n存在缺失值的记录数：{rows_missing} / {len(df)}")


def _delete_missing(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    mode = utils.input_choice("请选择删除方式: ",
                              ["删除含任一缺失值的记录", "仅删除全部字段均缺失的记录"])
    scope = utils.input_choice("请选择检查范围: ", ["所有字段", "指定字段"])
    columns = None
    if scope == 1:
        columns = utils.input_multi_choice("请选择字段（编号或名称，逗号分隔）: ", list(df.columns))
    how = "any" if mode == 0 else "all"
    result = dp.delete_missing_values(df, columns, how)
    print(f"删除前 {len(df)} 行，删除后 {len(result)} 行。")
    _apply_result(state, "删除缺失值", f"how={how}, columns={columns}", result)


def _fill_missing(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    column = _choose_column(df, "请选择需填充的字段: ")
    keys = list(dp.FILL_METHOD_LABELS)
    idx = utils.input_choice("请选择填充方式: ", list(dp.FILL_METHOD_LABELS.values()))
    result = dp.handle_missing_values_fill(df, column, keys[idx])
    _apply_result(state, "填充缺失值", f"column={column}, method={keys[idx]}", result)


def _iqr_detect(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    column = _choose_column(df, "请选择数值字段: ", numeric=True)
    series = analysis.get_numeric_series(df, column)
    lower, upper = analysis.iqr_bounds(series)
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"IQR 边界：下界 = {lower:.4f}，上界 = {upper:.4f}")
    print(f"异常值数量：{len(outliers)} / {len(df)}")
    if not outliers.empty:
        print("异常值明细：")
        utils.print_dataframe(outliers, state.preview_rows)


def _zscore(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    column = _choose_column(df, "请选择数值字段: ", numeric=True)
    new_column = utils.input_text(f"请输入新列名(回车默认 {column}_zscore): ",
                                  allow_empty=True) or f"{column}_zscore"
    result = analysis.zscore_normalize(df, column, new_column)
    _apply_result(state, "Z-score标准化", f"column={column}, new_column={new_column}", result)


def _outlier_handle(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    column = _choose_column(df, "请选择数值字段: ", numeric=True)
    m_idx = utils.input_choice("请选择检测方法: ", ["IQR 四分位距法", "Z-score 法"])
    method = analysis.OUTLIER_METHODS[m_idx]
    threshold = 3.0
    if method == "zscore":
        threshold = utils.input_float("请输入 Z-score 阈值(回车默认 3.0，范围 0.5-10): ",
                                      default=3.0, min_value=0.5, max_value=10)
    action = utils.input_choice("请选择处理方式: ",
                                ["仅标记异常值（新增标记列）", "缩尾处理（替换为边界值）",
                                 "替换为中位数", "替换为空值"])
    if action == 0:
        result, count = analysis.mark_outliers(df, column, method, threshold)
        summary = f"mark column={column}, method={method}, threshold={threshold}"
    else:
        strategy = analysis.REPLACE_STRATEGIES[action - 1]
        result, count = analysis.replace_outliers(df, column, method, strategy, threshold)
        summary = f"replace column={column}, method={method}, strategy={strategy}"
    print(f"共识别出 {count} 个异常值。")
    _apply_result(state, "异常值处理", summary, result)


# ---------------------------------------------------------------------------
# 统计分析
# ---------------------------------------------------------------------------
def feature_analysis(state: AppState) -> str:
    actions = [
        ("描述性统计", lambda: _descriptive(state)),
        ("频数分布（分箱）", lambda: _frequency(state)),
        ("字段相关系数", lambda: _correlation(state)),
    ]
    return _run_menu("统计分析", actions)


def _stats_frame(column: str, stats: dict) -> pd.DataFrame:
    if "mean" in stats:
        return pd.DataFrame({
            "指标": ["均值", "中位数", "标准差", "极差", "25%分位数", "75%分位数"],
            "值": [stats["mean"], stats["median"], stats["std"], stats["range"],
                   stats["quartiles"]["25%"], stats["quartiles"]["75%"]],
        })
    keys = list(stats["counts"].keys())
    return pd.DataFrame({
        "值": [str(k) for k in keys],
        "频数": [stats["counts"][k] for k in keys],
        "频率(%)": [round(stats["frequencies"][k] * 100, 2) for k in keys],
    })


def _descriptive(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    selected = utils.input_multi_choice("请选择要统计的字段（可多选）: ", list(df.columns))
    frames = []
    for column in selected:
        stats = analysis.get_descriptive_stats(df, column)
        print(f"\n字段：{column}")
        if "mean" in stats:
            print(f"  均值: {stats['mean']:.4f}")
            print(f"  中位数: {stats['median']:.4f}")
            print(f"  标准差(样本): {stats['std']:.4f}")
            print(f"  极差: {stats['range']:.4f}")
            print(f"  25% 分位数: {stats['quartiles']['25%']:.4f}")
            print(f"  75% 分位数: {stats['quartiles']['75%']:.4f}")
        else:
            print(f"  唯一值数量: {stats['unique_count']}")
            print(f"  众数: {stats['mode']}")
            table = _stats_frame(column, stats)
            utils.print_dataframe(table, state.preview_rows)
        frames.append((column, _stats_frame(column, stats)))
    if frames and utils.input_yes_no("是否将统计结果保存到历史记录?"):
        for column, frame in frames:
            state.history.add("描述性统计", f"field={column}", frame)
        utils.print_success("统计结果已保存到历史记录。")


def _frequency(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    column = _choose_column(df, "请选择数值字段: ", numeric=True)
    bins = utils.input_int("请输入分箱数量(2-100，回车默认 10): ",
                           default=10, min_value=2, max_value=100)
    m_idx = utils.input_choice("请选择分箱方式: ", ["等宽分箱", "等频分箱"])
    method = analysis.DISTRIBUTION_METHODS[m_idx]
    table = analysis.frequency_distribution(df, column, bins, method)
    utils.print_dataframe(table.rename(columns=FREQUENCY_NAMES))
    if utils.input_yes_no("是否将频数分布保存到历史记录?"):
        state.history.add("频数分布", f"column={column}, bins={bins}, method={method}", table)
        utils.print_success("频数分布已保存到历史记录。")


def _correlation(state: AppState) -> None:
    if not _require_data(state):
        return
    df = state.df
    numeric = _columns_of_type(df, data_io.NUMERICAL)
    if len(numeric) < 2:
        raise ValueError("当前数据中数值型字段不足两个，无法计算相关系数。")
    selected = utils.input_multi_choice("请选择至少两个数值字段（逗号分隔）: ", numeric)
    if len(selected) < 2:
        raise ValueError("至少需要选择两个数值字段。")
    m_idx = utils.input_choice("请选择相关系数方法: ", ["Pearson（线性相关）", "Spearman（秩相关）"])
    method = analysis.CORRELATION_METHODS[m_idx]
    matrix = analysis.correlation_matrix(df, selected, method)
    print(matrix.to_string())
    if utils.input_yes_no("是否将相关系数矩阵保存到历史记录?"):
        state.history.add("相关系数", f"fields={selected}, method={method}",
                          matrix.reset_index().rename(columns={"index": "字段"}))
        utils.print_success("相关系数矩阵已保存到历史记录。")


# ---------------------------------------------------------------------------
# 数据拆分与导出
# ---------------------------------------------------------------------------
def feature_export(state: AppState) -> str:
    actions = [
        ("按分类字段拆分预览", lambda: _split_preview(state)),
        ("拆分并导出为独立 Excel 文件", lambda: _split_export_excel(state)),
        ("批量导出为 CSV 文件", lambda: _batch_export_csv(state)),
    ]
    return _run_menu("数据拆分与导出", actions)


def _choose_split_groups(state: AppState, column_prompt: str):
    df = state.df
    column = utils.input_single_choice(column_prompt, list(df.columns))
    groups = exporter.split_by_column(df, column)
    if len(groups) > 200:
        if not utils.input_yes_no(f"该字段将拆分为 {len(groups)} 组，文件数量较多，是否继续?"):
            raise ValueError("已取消拆分操作。")
    return column, groups


def _ask_output_dir() -> str:
    default = os.path.join(OUTPUT_DIR, "exports")
    raw = utils.input_text(f"请输入导出目录（回车使用默认目录 {default}）: ",
                           allow_empty=True).strip('"')
    return raw or default


def _split_preview(state: AppState) -> None:
    if not _require_data(state):
        return
    column, groups = _choose_split_groups(state, "请选择拆分字段: ")
    table = pd.DataFrame({"分组值": list(groups.keys()),
                          "行数": [len(v) for v in groups.values()]})
    print(f"字段 '{column}' 共拆分为 {len(groups)} 组：")
    utils.print_dataframe(table)


def _split_export_excel(state: AppState) -> None:
    if not _require_data(state):
        return
    column, groups = _choose_split_groups(state, "请选择拆分字段: ")
    rules = state.format_rules if utils.input_yes_no("是否应用已配置的导出格式规则?") else None
    out_dir = _ask_output_dir()
    paths = exporter.export_split_excel(groups, out_dir, state.current_sheet, rules)
    utils.print_success(f"已按字段 '{column}' 拆分导出 {len(paths)} 个 Excel 文件到：{out_dir}")


def _batch_export_csv(state: AppState) -> None:
    if not _require_data(state):
        return
    scope = utils.input_choice("请选择导出范围: ",
                               ["当前工作表按字段拆分后导出", "所有已导入工作表批量导出"])
    enc_idx = utils.input_choice("请选择文件编码: ", ["UTF-8（带 BOM，Excel 友好）", "GBK"])
    encoding = ["utf-8-sig", "gbk"][enc_idx]
    sep_idx = utils.input_choice("请选择分隔符: ", ["逗号 ,", "分号 ;", "制表符"])
    sep = [",", ";", "\t"][sep_idx]
    quote_all = utils.input_yes_no("是否对所有字段加双引号?", default=False)
    rules = state.format_rules if utils.input_yes_no("是否应用已配置的导出格式规则?") else None
    out_dir = _ask_output_dir()
    if scope == 0:
        column, groups = _choose_split_groups(state, "请选择拆分字段: ")
        datasets = groups
        base = f"{state.current_sheet}_{column}"
    else:
        datasets = dict(state.datasets)
        base = os.path.splitext(os.path.basename(state.source_path or "data"))[0]
    paths = exporter.export_csv_batch(datasets, out_dir, base, encoding, sep, quote_all, rules)
    utils.print_success(f"已批量导出 {len(paths)} 个 CSV 文件到：{out_dir}")


# ---------------------------------------------------------------------------
# 历史记录
# ---------------------------------------------------------------------------
def feature_history(state: AppState) -> str:
    actions = [
        ("查看历史记录列表", lambda: state.history.display()),
        ("保存当前工作表到历史记录", lambda: _save_to_history(state)),
        ("查看历史结果内容", lambda: _view_history(state)),
        ("加载历史结果为当前工作表", lambda: _load_history(state)),
    ]
    return _run_menu("历史记录", actions)


def _save_to_history(state: AppState) -> None:
    if not _require_data(state):
        return
    summary = utils.input_text("请输入本次记录说明（可留空）: ", allow_empty=True)
    record = state.history.add("手动保存", summary or f"工作表 {state.current_sheet} 快照", state.df)
    utils.print_success(f"已保存为历史记录，编号：{record['id']}")


def _view_history(state: AppState) -> None:
    record_id = utils.input_int("请输入历史记录编号: ", min_value=1)
    df = state.history.load(record_id)
    print(f"历史记录 {record_id}（共 {len(df)} 行 {len(df.columns)} 列）：")
    utils.print_dataframe(df, state.preview_rows)


def _load_history(state: AppState) -> None:
    record_id = utils.input_int("请输入需要加载的历史记录编号: ", min_value=1)
    df = state.history.load(record_id)
    name = f"历史_{record_id}"
    if name in state.datasets:
        name = f"{name}_{len(state.datasets) + 1}"
    state.add_dataset(name, df)
    utils.print_success(f"历史结果已加载为工作表 '{name}'，并设为当前工作表。")


# ---------------------------------------------------------------------------
# 主菜单与调度
# ---------------------------------------------------------------------------
FEATURE_RUNNERS = {
    "import": feature_import,
    "format": feature_format,
    "clean": feature_clean,
    "analysis": feature_analysis,
    "export": feature_export,
    "history": feature_history,
}


def main_menu(state: AppState) -> str:
    keys = list(FEATURES)
    utils.print_title("主菜单")
    if state.has_data:
        print(f"当前文件：{state.source_path}")
        print(f"当前工作表：{state.current_sheet}（{len(state.df)} 行 {len(state.df.columns)} 列）")
    labels = [FEATURES[k] for k in keys] + ["退出程序"]
    idx = utils.input_choice("请选择功能编号: ", labels)
    return keys[idx] if idx < len(keys) else EXIT


def run_feature(key: str, state: AppState) -> str:
    return FEATURE_RUNNERS[key](state)
