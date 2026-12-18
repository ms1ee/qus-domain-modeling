"""命令行交互菜单：各功能模块的完整操作流程。"""
import data_io
import analysis
import data_processor as dp
from utils import (ExitRequest, ask, ask_choice, ask_column, ask_columns,
                   ask_float, ask_int, ask_path, ask_text, ask_yes_no,
                   parse_connector, parse_index_selection, print_dataframe,
                   print_dict, print_error, print_info, print_title)

MAIN_MENU_KEYS = ("1", "2", "3", "4", "5", "6")
RULE_TYPE_LABELS = {"enum": "枚举值替换", "numeric": "数值格式化",
                    "date": "日期标准化", "string": "字符串处理"}


# ---------------------------------------------------------------- 通用辅助

def run_submenu(title, items, state):
    """运行可循环的子菜单。
    返回 None 表示返回主菜单；'exit' 表示退出程序；功能编号字符串表示直接切换到该功能。
    """
    while True:
        print_title(title)
        for i, (label, _) in enumerate(items, 1):
            print(f"  {i}. {label}")
        print("  m. 返回主菜单    q. 退出程序    *编号. 直接切换功能（如 *3 切换到数据内容清洗）")
        raw = ask("请选择操作: ").lower()
        if raw == "m":
            return None
        if raw == "q":
            return "exit"
        if raw.startswith("*"):
            target = raw[1:]
            if target in MAIN_MENU_KEYS:
                return target
            print_error("无效的功能编号，可选 *1 到 *6。")
            continue
        if not raw.isdigit() or not 1 <= int(raw) <= len(items):
            print_error(f"请输入 1 到 {len(items)} 之间的编号，或 m / q / *编号。")
            continue
        action = items[int(raw) - 1][1]
        try:
            action(state)
        except ExitRequest:
            raise
        except Exception as exc:
            print_error(f"操作失败：{exc}")


def choose_action(title, options):
    """嵌套选择菜单，返回选中的序号（从 1 开始），0 或取消返回 None。"""
    print_title(title)
    for i, label in enumerate(options, 1):
        print(f"  {i}. {label}")
    print("  0. 返回上级菜单")
    while True:
        raw = ask("请选择操作: ")
        if raw == "0":
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw)
        print_error(f"请输入 0 到 {len(options)} 之间的编号。")


def require_df(state):
    df = state.df
    if df is None:
        print_error("当前没有可用数据，请先在【一、数据导入】中导入 Excel 文件。")
    return df


def commit_df(state, result, operation, summary, default_replace=True):
    """展示处理结果，询问是否替换当前工作数据，并记录历史。"""
    print_info(f"{operation}完成：结果共 {len(result)} 行、{result.shape[1]} 列。")
    print_dataframe(result, max_rows=10)
    if ask_yes_no("是否用处理结果替换当前工作数据？", default=default_replace):
        state.set_df(result)
        print_info("当前工作数据已更新。")
    state.history.add(operation, result.copy(), summary)


def offer_format_rule(state, rule):
    if ask_yes_no("是否将该格式化操作加入导出格式规则（导出时自动应用）？", default=False):
        state.format_rules.append(rule)
        print_info(f"已加入导出格式规则，当前共 {len(state.format_rules)} 条。")


def _count_changed(before, after):
    return int((before.astype(str) != after.astype(str)).sum())


def _describe_rule(rule):
    label = RULE_TYPE_LABELS.get(rule.get("type"), "未知")
    text = f"{label}，字段：{rule.get('column')}"
    if "mapping" in rule:
        text += f"，映射 {len(rule['mapping'])} 条"
    extra = {k: v for k, v in rule.items() if k not in ("type", "column", "mapping")}
    if extra:
        text += "，参数：" + ", ".join(f"{k}={v}" for k, v in extra.items())
    return text


def _maybe_rules(state):
    if state.format_rules and ask_yes_no("是否应用已配置的导出格式规则？", default=True):
        return list(state.format_rules)
    return None


def _print_groups(groups):
    print("拆分结果：")
    for name, sub in groups.items():
        print(f"  {name}: {len(sub)} 行")


# ---------------------------------------------------------------- 一、数据导入

def menu_import(state):
    items = [
        ("导入 Excel 文件（选择单个 / 多个工作表或批量导入）", _import_workbook),
        ("查看当前数据元信息", _show_metadata),
        ("数据预览", _preview_data),
        ("切换当前工作表", _switch_sheet),
    ]
    return run_submenu("一、数据导入", items, state)


def _import_workbook(state):
    path = ask_path("请输入 Excel 文件路径（.xlsx / .xls）")
    names = data_io.list_sheet_names(path)
    print_info(f"共识别到 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    while True:
        raw = ask_text("请输入要导入的工作表编号（多个用逗号分隔，输入 all 批量导入全部）")
        try:
            indexes = parse_index_selection(raw, len(names))
            break
        except ValueError as exc:
            print_error(str(exc))
    selected = [names[i] for i in indexes]
    datasets = data_io.load_sheets(path, selected)
    state.workbook_path = path
    state.sheet_names = names
    state.datasets = datasets
    state.current_sheet = selected[0]
    for name, df in datasets.items():
        print_info(f"已导入工作表“{name}”：{len(df)} 行，{df.shape[1]} 列")
    print_info(f"当前工作表：{state.current_sheet}")
    meta = data_io.metadata(datasets[state.current_sheet])
    state.history.add("数据导入", meta, f"文件：{path}；工作表：{', '.join(selected)}")


def _show_metadata(state):
    df = require_df(state)
    if df is None:
        return
    print_info(f"当前工作表：{state.current_sheet}（{len(df)} 行）")
    meta = data_io.metadata(df)
    show = meta.copy()
    show["缺失比例"] = show["缺失比例"].map(lambda x: f"{x:.2%}")
    print(show.to_string(index=False))


def _preview_data(state):
    df = require_df(state)
    if df is None:
        return
    n = ask_int("请输入预览行数", default=10, min_value=1, max_value=1000)
    print_dataframe(df, max_rows=n)


def _switch_sheet(state):
    if len(state.datasets) <= 1:
        print_info("当前仅有一个已导入的工作表。")
        return
    choices = [(name, name) for name in state.datasets]
    state.current_sheet = ask_choice("请选择要切换到的工作表：", choices)
    print_info(f"当前工作表已切换为：{state.current_sheet}")


# ---------------------------------------------------------------- 二、数据格式操作

def menu_format(state):
    items = [
        ("行列转换（行转列 / 列转行）", _transform_menu),
        ("枚举值替换（映射表）", _enum_replace),
        ("数值格式化（小数位 / 百分比 / 科学计数法）", _numeric_format),
        ("日期标准化", _date_standardize),
        ("字符串处理（大小写 / 去空格 / 特殊字符过滤）", _string_process),
        ("查看 / 清空导出格式规则", _manage_rules),
    ]
    return run_submenu("二、数据格式操作", items, state)


def _transform_menu(state):
    choice = choose_action("行列转换", ["行转列（按聚合关键字段汇总值字段）",
                                        "列转行（按分隔符拆分为多行）"])
    if choice is None:
        return
    df = require_df(state)
    if df is None:
        return
    if choice == 1:
        _rows_to_columns(state, df)
    else:
        _columns_to_rows(state, df)


def _rows_to_columns(state, df):
    keys = ask_columns(df, "请选择聚合关键字段（用于分组，逗号分隔）")
    values = ask_columns(df, "请选择需要合并的值字段（逗号分隔）")
    connector = parse_connector(ask_text("请输入值之间的连接符（如 , ; 空格 或 \\t，留空表示无）",
                                         allow_empty=True))
    prefix = ask_text("请输入前缀文本（留空表示无）", allow_empty=True)
    suffix = ask_text("请输入后缀文本（留空表示无）", allow_empty=True)
    result = dp.rows_to_columns(df, keys, values, connector=connector,
                                prefix=prefix, suffix=suffix)
    commit_df(state, result, "行转列",
              f"聚合字段：{', '.join(keys)}；值字段：{', '.join(values)}；连接符：{connector!r}")


def _columns_to_rows(state, df):
    column = ask_column(df, "请选择需要按分隔符拆分的字段")
    detected = dp.detect_delimiter(df[column])
    print_info(f"自动识别的分隔符：{dp.DELIMITER_LABELS.get(detected, detected)}")
    delimiter = ask_choice("请选择分隔符：", [(None, "自动识别（推荐）")] + dp.DELIMITER_OPTIONS)
    prefix = ask_text("请输入前缀文本（留空表示无）", allow_empty=True)
    suffix = ask_text("请输入后缀文本（留空表示无）", allow_empty=True)
    quote_mode = ask_choice("请选择文本标记（引号）模式：", [
        ("none", "不加引号"),
        ("all", "全部加双引号"),
        ("text", "仅文本加双引号（数值不加）"),
    ])
    result = dp.columns_to_rows(df, column, delimiter=delimiter, prefix=prefix,
                                suffix=suffix, quote_mode=quote_mode)
    label = dp.DELIMITER_LABELS.get(delimiter or detected, delimiter or detected)
    commit_df(state, result, "列转行",
              f"字段：{column}；分隔符：{label}；引号模式：{quote_mode}")


def _enum_replace(state):
    df = require_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要替换枚举值的字段")
    path = ask_path("请输入映射表文件路径（.xlsx/.xls/.csv，首行为表头，第一列原值，第二列替换值）")
    mapping = dp.load_mapping_file(path)
    print_info(f"已加载 {len(mapping)} 条映射规则。")
    result = dp.replace_enum(df, column, mapping)
    changed = _count_changed(df[column], result[column])
    commit_df(state, result, "枚举值替换", f"字段：{column}；映射规则 {len(mapping)} 条；替换 {changed} 处")
    offer_format_rule(state, {"type": "enum", "column": column, "mapping": mapping})


def _numeric_format(state):
    df = require_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段", numeric_only=True)
    mode = ask_choice("请选择格式类型：", [
        ("decimal", "保留指定小数位数"),
        ("percent", "百分比（×100 并加 %）"),
        ("scientific", "科学计数法"),
    ])
    decimals = ask_int("请输入小数位数", default=2, min_value=0, max_value=10)
    result = dp.format_numeric(df, column, mode=mode, decimals=decimals)
    commit_df(state, result, "数值格式化", f"字段：{column}；模式：{mode}；小数位：{decimals}")
    offer_format_rule(state, {"type": "numeric", "column": column, "mode": mode, "decimals": decimals})


def _date_standardize(state):
    df = require_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择日期字段")
    choice = ask_choice("请选择输出日期格式：", [
        ("%Y-%m-%d", "ISO 8601（YYYY-MM-DD）"),
        ("%Y/%m/%d", "YYYY/MM/DD"),
        ("%d/%m/%Y", "DD/MM/YYYY"),
        ("custom", "自定义格式"),
    ])
    if choice == "custom":
        fmt = ask_text("请输入自定义格式（如 %Y年%m月%d日）")
    else:
        fmt = choice
    result = dp.standardize_dates(df, column, fmt)
    commit_df(state, result, "日期标准化", f"字段：{column}；格式：{fmt}")
    offer_format_rule(state, {"type": "date", "column": column, "fmt": fmt})


def _string_process(state):
    df = require_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择字符串字段")
    mode = ask_choice("请选择字符串处理模式：", [
        ("upper", "转大写"),
        ("lower", "转小写"),
        ("title", "首字母大写"),
        ("strip", "去除首尾空格"),
        ("remove_spaces", "去除所有空格"),
        ("filter_special", "过滤特殊字符（保留字母、数字、中文、下划线与空格）"),
    ])
    result = dp.string_process(df, column, mode)
    commit_df(state, result, "字符串处理", f"字段：{column}；模式：{mode}")
    offer_format_rule(state, {"type": "string", "column": column, "mode": mode})


def _manage_rules(state):
    if not state.format_rules:
        print_info("当前没有导出格式规则。")
        return
    print("当前导出格式规则：")
    for i, rule in enumerate(state.format_rules, 1):
        print(f"  {i}. {_describe_rule(rule)}")
    if ask_yes_no("是否清空所有导出格式规则？", default=False):
        state.format_rules.clear()
        print_info("已清空导出格式规则。")


# ---------------------------------------------------------------- 三、数据内容清洗

def menu_cleaning(state):
    items = [
        ("缺失值统计（字段维度与记录维度）", _missing_statistics),
        ("删除缺失值", _delete_missing),
        ("缺失值填充", _fill_missing),
        ("IQR 异常值检测", _detect_iqr),
        ("Z-score 标准化与异常检测", _zscore_detect),
        ("异常值处理（标记 / 替换 / 删除）", _handle_outliers),
    ]
    return run_submenu("三、数据内容清洗", items, state)


def _missing_statistics(state):
    df = require_df(state)
    if df is None:
        return
    field_table = dp.field_missing_table(df)
    print("字段维度缺失统计：")
    print(field_table.round(4).to_string(index=False))
    record_table = dp.record_missing_table(df)
    print("记录维度缺失统计：")
    print(record_table.round(4).to_string(index=False))
    total_missing = int(df.isna().sum().sum())
    state.history.add("缺失值统计", field_table, f"共 {len(df)} 条记录，缺失单元格 {total_missing} 个")


def _delete_missing(state):
    df = require_df(state)
    if df is None:
        return
    how = ask_choice("请选择删除规则：", [
        ("any", "删除包含任一缺失值的记录"),
        ("all", "仅删除全部字段均缺失的记录"),
    ])
    subset = None
    if ask_yes_no("是否仅考虑部分字段的缺失情况？", default=False):
        subset = ask_columns(df, "请选择参与判断的字段")
    result = dp.delete_missing(df, how=how, subset=subset)
    removed = len(df) - len(result)
    commit_df(state, result, "删除缺失值", f"规则：{how}；删除 {removed} 条记录")


def _fill_missing(state):
    df = require_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要填充的字段")
    missing = int(df[column].isna().sum())
    if missing == 0:
        print_info("该字段不存在缺失值。")
        return
    options = [("mode", "众数填充"), ("ffill", "前向填充"), ("bfill", "后向填充")]
    if analysis.is_numeric_column(df, column):
        options = [("mean", "均值填充"), ("median", "中位数填充"), ("zero", "填充为 0")] + options
    method = ask_choice("请选择填充方法：", options)
    result = dp.handle_missing_values_fill(df, column, method)
    commit_df(state, result, "缺失值填充", f"字段：{column}；方法：{method}；填补 {missing} 个缺失值")


def _detect_iqr(state):
    df = require_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段", numeric_only=True)
    low, high, q1, q3 = analysis.iqr_bounds(df[column])
    outliers = analysis.detect_outliers_iqr(df, column)
    print_info(f"Q1={q1:.4f}，Q3={q3:.4f}，下界={low:.4f}，上界={high:.4f}")
    ratio = len(outliers) / len(df) if len(df) else 0.0
    print_info(f"检测到异常记录 {len(outliers)} 条（占比 {ratio:.2%}）")
    print_dataframe(outliers, max_rows=20)
    state.history.add("IQR异常检测", outliers.copy(), f"字段：{column}；异常 {len(outliers)} 条")


def _zscore_detect(state):
    df = require_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段", numeric_only=True)
    threshold = ask_float("请输入 Z-score 阈值", default=3.0, min_value=0.1, max_value=10.0)
    result = analysis.zscore_normalize(df, column, threshold)
    flag = f"{column}_Z异常"
    count = int(result[flag].sum())
    print_info(f"|Z| > {threshold} 的异常记录共 {count} 条")
    print_dataframe(result[result[flag]], max_rows=20)
    commit_df(state, result, "Z-score标准化",
              f"字段：{column}；阈值：{threshold}；异常 {count} 条", default_replace=False)


def _handle_outliers(state):
    df = require_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段", numeric_only=True)
    action = ask_choice("请选择异常值处理方式（基于 IQR 边界）：", [
        ("mark", "标记（新增异常标记列）"),
        ("replace", "替换（截断至 IQR 边界）"),
        ("remove", "删除异常记录"),
    ])
    result = dp.handle_outliers(df, column, action)
    commit_df(state, result, "异常值处理", f"字段：{column}；方式：{action}")


# ---------------------------------------------------------------- 四、统计分析

def menu_analysis(state):
    items = [
        ("描述性统计", _descriptive),
        ("数值字段频数分布（等宽 / 等频分箱）", _frequency),
        ("相关系数矩阵（Pearson / Spearman）", _correlation),
    ]
    return run_submenu("四、统计分析", items, state)


def _descriptive(state):
    df = require_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要统计的字段")
    kind = "数值" if analysis.is_numeric_column(df, column) else "分类"
    print_info(f"字段“{column}”类型：{kind}")
    stats = analysis.get_descriptive_stats(df, column)
    print_dict(stats)
    state.history.add("描述性统计", stats, f"字段：{column}（{kind}）")


def _frequency(state):
    df = require_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择数值字段", numeric_only=True)
    bins = ask_int("请输入分箱数量", default=10, min_value=2, max_value=200)
    method = ask_choice("请选择分箱方式：", [
        ("width", "等宽分箱"),
        ("frequency", "等频分箱"),
    ])
    table = analysis.frequency_distribution(df, column, bins=bins, method=method)
    print_dataframe(table, max_rows=200)
    state.history.add("频数分布", table.copy(), f"字段：{column}；分箱数：{bins}；方式：{method}")


def _correlation(state):
    df = require_df(state)
    if df is None:
        return
    columns = ask_columns(df, "请选择数值字段（留空表示全部数值字段）",
                          numeric_only=True, allow_empty=True)
    method = ask_choice("请选择相关系数方法：", [
        ("pearson", "Pearson（线性相关）"),
        ("spearman", "Spearman（秩相关）"),
    ])
    matrix = analysis.correlation_matrix(df, columns or None, method=method)
    print(matrix.round(4).to_string())
    state.history.add("相关系数矩阵", matrix.copy(), f"方法：{method}；字段数：{matrix.shape[0]}")


# ---------------------------------------------------------------- 五、数据拆分与导出

def menu_export(state):
    items = [
        ("按字段拆分并导出为多个 Excel 文件", _export_split_excel),
        ("批量导出为 CSV 文件", _export_csv),
    ]
    return run_submenu("五、数据拆分与导出", items, state)


def _export_split_excel(state):
    df = require_df(state)
    if df is None:
        return
    column = ask_column(df, "请选择用于拆分的分类字段")
    groups = dp.split_by_column(df, column)
    _print_groups(groups)
    out_dir = ask_text("请输入输出目录", default="split_output")
    rules = _maybe_rules(state)
    paths = dp.export_split_excel(groups, out_dir, rules=rules)
    for p in paths:
        print_info(f"已导出：{p}")
    state.history.add("拆分导出Excel", {"导出文件": paths},
                      f"字段：{column}；共 {len(paths)} 个文件")


def _export_csv(state):
    mode = ask_choice("请选择导出范围：", [
        ("split", "按字段拆分后导出"),
        ("sheets", "导出全部已导入工作表"),
    ])
    if mode == "split":
        df = require_df(state)
        if df is None:
            return
        column = ask_column(df, "请选择用于拆分的分类字段")
        groups = dp.split_by_column(df, column)
        _print_groups(groups)
        summary = f"按字段“{column}”拆分"
    else:
        if not state.datasets:
            print_error("没有已导入的工作表。")
            return
        groups = dict(state.datasets)
        summary = f"导出全部工作表（{len(groups)} 个）"
    out_dir = ask_text("请输入输出目录", default="csv_output")
    encoding = ask_choice("请选择文件编码：", [
        ("utf-8-sig", "UTF-8（带 BOM，便于 Excel 打开）"),
        ("gbk", "GBK"),
    ])
    sep = ask_choice("请选择字段分隔符：", [
        (",", "逗号 ,"),
        (";", "分号 ;"),
        ("\t", "制表符 Tab"),
    ])
    rules = _maybe_rules(state)
    paths = dp.export_csv_batch(groups, out_dir, rules=rules, encoding=encoding, sep=sep)
    for p in paths:
        print_info(f"已导出：{p}")
    state.history.add("批量导出CSV", {"导出文件": paths}, f"{summary}；共 {len(paths)} 个文件")


# ---------------------------------------------------------------- 六、历史记录

def menu_history(state):
    items = [
        ("查看历史记录列表", _list_history),
        ("查看某条历史结果详情", _show_result),
        ("保存历史记录到文件", _save_history),
        ("加载历史记录文件", _load_history),
        ("导出某条历史结果到文件", _export_result),
    ]
    return run_submenu("六、历史记录", items, state)


def _list_history(state):
    state.history.show()


def _select_history_index(state):
    if len(state.history) == 0:
        print_info("暂无历史记录。")
        return None
    return ask_int("请输入历史记录序号", min_value=1, max_value=len(state.history))


def _show_result(state):
    index = _select_history_index(state)
    if index is None:
        return
    record = state.history.get(index)
    print_info(f"操作：{record['操作']}  时间：{record['时间']}  摘要：{record['摘要']}")
    result = record["结果"]
    if hasattr(result, "columns"):
        print_dataframe(result, max_rows=50)
    elif isinstance(result, dict):
        print_dict(result)
    else:
        print(result)


def _save_history(state):
    path = ask_text("请输入保存路径", default="history.pkl")
    saved = state.history.save(path)
    print_info(f"历史记录已保存到：{saved}")


def _load_history(state):
    path = ask_path("请输入历史记录文件路径（.pkl）")
    count = state.history.load(path)
    print_info(f"已加载 {count} 条历史记录。")


def _export_result(state):
    index = _select_history_index(state)
    if index is None:
        return
    path = ask_text("请输入导出路径（表格结果导出为 .csv/.xlsx，统计结果导出为 .json）")
    saved = state.history.export_result(index, path)
    print_info(f"历史结果已导出到：{saved}")
