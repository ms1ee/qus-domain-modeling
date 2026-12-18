"""命令行菜单模块：实现主菜单各功能模块的交互流程。"""

import json
import os

import pandas as pd

from src import analysis, data_io, data_processor, exporter, format_ops, history_store
from src.utils import (
    ask_choice,
    ask_column,
    ask_columns,
    ask_float,
    ask_index_list,
    ask_int,
    ask_text,
    ask_yes_no,
    print_table,
    print_title,
)

DELIM_OPTIONS = [
    ("comma", "逗号 ,"),
    ("semicolon", "分号 ;"),
    ("pipe", "竖线 |"),
    ("space", "空格"),
    ("tab", "制表符"),
]
CSV_DELIM_OPTIONS = [
    ("comma", "逗号 ,"),
    ("semicolon", "分号 ;"),
    ("tab", "制表符"),
    ("pipe", "竖线 |"),
]
CSV_DELIM_CHARS = {"comma": ",", "semicolon": ";", "tab": "\t", "pipe": "|"}
CSV_ENCODINGS = [("utf-8-sig", "UTF-8（带BOM，适合Excel）"), ("utf-8", "UTF-8"), ("gbk", "GBK")]


# ======================= 公共辅助 =======================

def _require_data(state):
    df = state.current_df()
    if df is None:
        print("当前没有可用数据，请先在【数据导入】中导入Excel文件。")
    return df


def _numeric_columns(df):
    return [c for c in df.columns if analysis.infer_field_type(df[c]) == "numerical"]


def _commit(state, new_df, operation, summary):
    """将修改结果写回当前数据集并记录历史。"""
    state.set_current_df(new_df)
    state.record(operation, summary)
    print(f"操作完成，当前数据集已更新（{len(new_df)} 行 × {len(new_df.columns)} 列）。")


def _offer_result(state, result, name, operation, summary):
    """展示结果表格，可选保存为新数据集，并记录历史。"""
    print_table(result)
    if ask_yes_no("是否将结果保存为新数据集？", default=False):
        new_name = state.add_dataset(name, result, activate=False)
        print(f"已保存为数据集：{new_name}")
    state.record(operation, summary, result=result)


def _maybe_save_rule(state, op, column, params):
    """询问是否将格式操作保存为导出时应用的格式规则。"""
    if ask_yes_no("是否将该格式操作保存为导出格式规则（导出时自动应用）？", default=False):
        state.format_rules.append({"op": op, "column": column, "params": params})
        print("已保存格式规则。")


def _select_rules(state):
    """导出前选择是否应用已配置的格式规则。"""
    if not state.format_rules:
        return None
    print("已配置的格式规则：")
    for i, rule in enumerate(state.format_rules, 1):
        print(f"  {i}. {format_ops.describe_rule(rule)}")
    if ask_yes_no("导出时是否应用以上格式规则？", default=True):
        return list(state.format_rules)
    return None


def _result_kind(result):
    if isinstance(result, pd.DataFrame):
        return "表格"
    if isinstance(result, dict):
        return "统计结果"
    if isinstance(result, str):
        return "文本"
    return "无"


# ======================= 1. 数据导入 =======================

def import_menu(state):
    while True:
        print_title("数据导入")
        choice = ask_choice("请选择操作：", [
            ("import", "导入Excel文件（选择工作表或批量导入）"),
            ("meta", "查看当前数据元数据"),
            ("preview", "数据预览"),
            ("switch", "切换当前数据集"),
            ("back", "返回主菜单"),
        ])
        if choice == "back":
            return
        if choice == "import":
            _import_excel(state)
            continue
        df = _require_data(state)
        if df is None:
            continue
        if choice == "meta":
            _show_metadata(state, df)
        elif choice == "preview":
            _show_preview(state, df)
        elif choice == "switch":
            _switch_dataset(state)


def _import_excel(state):
    path = ask_text("请输入Excel文件路径（.xlsx/.xls）").strip('"').strip("'")
    try:
        sheets = data_io.list_sheet_names(path)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"导入失败：{exc}")
        return
    except Exception as exc:  # noqa: BLE001
        print(f"读取文件失败：{exc}")
        return
    if not sheets:
        print("该文件中没有工作表。")
        return

    print(f"共识别到 {len(sheets)} 个工作表：")
    for i, name in enumerate(sheets, 1):
        print(f"  {i}. {name}")

    mode = ask_choice("请选择导入方式：", [
        ("single", "选择指定工作表（可多选）"),
        ("batch", "批量导入全部工作表"),
    ])
    if mode == "batch":
        selected = list(sheets)
    else:
        indexes = ask_index_list(len(sheets), "请输入要导入的工作表编号（多个用逗号分隔）")
        selected = [sheets[i] for i in indexes]

    try:
        loaded = data_io.read_excel_sheets(path, selected)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"导入失败：{exc}")
        return
    except Exception as exc:  # noqa: BLE001
        print(f"读取工作表失败：{exc}")
        return

    base = os.path.splitext(os.path.basename(path))[0]
    first_name = None
    for sheet in selected:
        if sheet not in loaded:
            continue
        name = state.add_dataset(f"{base}-{sheet}", loaded[sheet], activate=False)
        if first_name is None:
            first_name = name
    if first_name is not None:
        state.current_name = first_name
    state.record("数据导入", f"导入文件 {path} 的工作表：{', '.join(selected)}")
    print(f"导入完成，共 {len(selected)} 个工作表。当前数据集：{state.current_name}")


def _show_metadata(state, df):
    print(f"数据集：{state.current_name}，共 {len(df)} 行 × {len(df.columns)} 列")
    print_table(data_io.parse_metadata(df), max_rows=500)


def _show_preview(state, df):
    n = ask_int("请输入预览行数", default=state.preview_rows, min_value=1, max_value=10000)
    state.preview_rows = n
    print_table(df.head(n), max_rows=n)


def _switch_dataset(state):
    if not state.datasets:
        print("暂无已导入的数据集。")
        return
    options = []
    for name, data in state.datasets.items():
        options.append((name, f"{name}（{len(data)} 行 × {len(data.columns)} 列）"))
    state.current_name = ask_choice("请选择要使用的数据集：", options)
    print(f"当前数据集已切换为：{state.current_name}")


# ======================= 2. 数据格式操作 =======================

def format_menu(state):
    while True:
        print_title("数据格式操作")
        choice = ask_choice("请选择操作：", [
            ("row2col", "行列转换：行转列（按键聚合，值合并为一行）"),
            ("col2row", "行列转换：列转行（逐行拼接，逗号分隔）"),
            ("mapping", "枚举值替换（输入 原值=新值）"),
            ("numeric", "数值格式化（小数位 / 百分比 / 科学计数法）"),
            ("date", "日期标准化（ISO 8601）"),
            ("string", "字符串处理（大小写 / 空格 / 特殊字符）"),
            ("rules", "查看或清空已保存的导出格式规则"),
            ("back", "返回主菜单"),
        ])
        if choice == "back":
            return
        if choice == "rules":
            _rules_menu(state)
            continue
        df = _require_data(state)
        if df is None:
            continue
        if choice == "row2col":
            _row_to_column(state, df)
        elif choice == "col2row":
            _column_to_row(state, df)
        elif choice == "mapping":
            _mapping(state, df)
        elif choice == "numeric":
            _numeric(state, df)
        elif choice == "date":
            _date(state, df)
        elif choice == "string":
            _string(state, df)


def _row_to_column(state, df):
    key = ask_column(df.columns, "请选择聚合键字段（相同键的记录合并为一行）")
    value = ask_column(df.columns, "请选择值字段")
    delim = ask_choice("请选择值之间的分隔符：", DELIM_OPTIONS)
    connector = ask_text("请输入键与值之间的中间连接符", default=":")
    prefix = ask_text("请输入每个值的前缀文本（可留空）", allow_empty=True)
    suffix = ask_text("请输入每个值的后缀文本（可留空）", allow_empty=True)
    try:
        result = format_ops.row_to_column(df, key, value, format_ops.DELIMITERS[delim],
                                          connector, prefix, suffix)
    except (KeyError, ValueError) as exc:
        print(f"转换失败：{exc}")
        return
    summary = f"键={key}，值={value}，分隔符={delim}，连接符={connector!r}，生成 {len(result)} 行"
    _offer_result(state, result, f"行转列-{value}", "行转列", summary)


def _column_to_row(state, df):
    columns = ask_columns(df.columns, "请选择要转换的字段（按输入顺序逐行拼接，分隔符固定为逗号）")
    use_names = ask_yes_no("是否在字段名与值之间插入连接符（如 姓名:张三）？", default=False)
    connector = ask_text("请输入字段名与值之间的连接符", default=":") if use_names else None
    mark = ask_choice("请选择文本标记方式：", [
        ("none", "不加标记"),
        ("single", "单引号 '"),
        ("double", '双引号 "'),
    ])
    prefix = ask_text("请输入每个值的前缀文本（可留空）", allow_empty=True)
    suffix = ask_text("请输入每个值的后缀文本（可留空）", allow_empty=True)
    try:
        result = format_ops.column_to_row(df, columns, connector, prefix, suffix, mark)
    except (KeyError, ValueError) as exc:
        print(f"转换失败：{exc}")
        return
    summary = f"字段={columns}，文本标记={mark}，生成 {len(result)} 行"
    _offer_result(state, result, "列转行", "列转行", summary)


def _mapping(state, df):
    column = ask_column(df.columns, "请选择要替换的字段")
    print("请输入映射关系，格式：原值=新值，多组用逗号分隔，例如：1=男,2=女")
    text = ask_text("映射关系")
    try:
        mapping = format_ops.parse_mapping_text(text)
    except ValueError as exc:
        print(f"输入无效：{exc}")
        return
    new_df = format_ops.replace_enum(df, column, mapping)
    _commit(state, new_df, "枚举值替换", f"字段 {column}，映射 {mapping}")
    _maybe_save_rule(state, "mapping", column, {"mapping": mapping})


def _numeric(state, df):
    nums = _numeric_columns(df)
    if not nums:
        print("当前数据没有数值字段。")
        return
    column = ask_column(nums, "请选择要格式化的数值字段")
    decimals = ask_int("请输入保留小数位数", default=2, min_value=0, max_value=10)
    style = ask_choice("请选择数值格式：", [
        ("fixed", "定点小数（按小数位四舍五入）"),
        ("percent", "百分比（如 12.35%）"),
        ("scientific", "科学计数法（如 1.23e+04）"),
    ])
    try:
        new_df = format_ops.format_numeric(df, column, decimals, style)
    except ValueError as exc:
        print(f"格式化失败：{exc}")
        return
    _commit(state, new_df, "数值格式化", f"字段 {column}，小数位 {decimals}，格式 {style}")
    _maybe_save_rule(state, "numeric", column, {"decimals": decimals, "style": style})


def _date(state, df):
    column = ask_column(df.columns, "请选择日期字段")
    with_time = ask_yes_no("是否包含时间部分（YYYY-MM-DDTHH:MM:SS）？", default=False)
    new_df, invalid = format_ops.standardize_dates(df, column, with_time)
    print(f"无法识别为日期的记录 {invalid} 条，已保留原值。")
    _commit(state, new_df, "日期标准化", f"字段 {column}，含时间 {with_time}，无法识别 {invalid} 条")
    _maybe_save_rule(state, "date", column, {"with_time": with_time})


def _string(state, df):
    column = ask_column(df.columns, "请选择要处理的字段")
    mode = ask_choice("请选择字符串处理方式：", [
        ("upper", "转为大写"),
        ("lower", "转为小写"),
        ("title", "首字母大写"),
        ("trim", "去除首尾空格并压缩中间空格"),
        ("remove_spaces", "去除所有空白字符"),
        ("remove_special", "过滤特殊字符（保留字母、数字、汉字、下划线）"),
    ])
    new_df = format_ops.process_strings(df, column, mode)
    _commit(state, new_df, "字符串处理", f"字段 {column}，方式 {mode}")
    _maybe_save_rule(state, "string", column, {"mode": mode})


def _rules_menu(state):
    if not state.format_rules:
        print("当前没有已保存的格式规则。")
        return
    print("已保存的格式规则：")
    for i, rule in enumerate(state.format_rules, 1):
        print(f"  {i}. {format_ops.describe_rule(rule)}")
    if ask_yes_no("是否清空所有格式规则？", default=False):
        state.format_rules.clear()
        print("格式规则已清空。")


# ======================= 3. 数据内容清洗 =======================

def clean_menu(state):
    while True:
        print_title("数据内容清洗")
        choice = ask_choice("请选择操作：", [
            ("missing_stat", "缺失值统计（按记录维度）"),
            ("missing_del", "删除含缺失值的记录"),
            ("missing_fill", "缺失值填充（仅数值字段：均值/中位数/众数/自定义值）"),
            ("iqr", "IQR异常值检测"),
            ("zscore", "Z-score标准化转换"),
            ("outlier", "异常值处理（标记/删除/替换）"),
            ("back", "返回主菜单"),
        ])
        if choice == "back":
            return
        df = _require_data(state)
        if df is None:
            continue
        if choice == "missing_stat":
            _missing_stat(state, df)
        elif choice == "missing_del":
            _missing_delete(state, df)
        elif choice == "missing_fill":
            _missing_fill(state, df)
        elif choice == "iqr":
            _iqr(state, df)
        elif choice == "zscore":
            _zscore(state, df)
        elif choice == "outlier":
            _outlier(state, df)


def _missing_stat(state, df):
    stats = data_processor.missing_record_statistics(df)
    print(f"总记录数：{stats['total_records']}")
    print(f"含缺失值记录数：{stats['records_with_missing']}（占比 {stats['missing_record_rate']:.2%}）")
    print(f"完整记录数：{stats['complete_records']}")
    print("按缺失字段数分布（缺失字段数: 记录数）：")
    for k, v in stats["missing_count_distribution"].items():
        print(f"  {k} 个字段缺失: {v} 条记录")
    state.record("缺失值统计", f"总记录 {stats['total_records']}，含缺失 {stats['records_with_missing']}",
                 result=None)


def _missing_delete(state, df):
    subset = None
    if ask_yes_no("是否仅依据部分字段判断缺失？", default=False):
        subset = ask_columns(df.columns, "请输入用于判断的字段（序号或名称，逗号分隔）")
    new_df, removed = data_processor.delete_missing_records(df, subset)
    print(f"已删除 {removed} 条含缺失值的记录，剩余 {len(new_df)} 条。")
    _commit(state, new_df, "删除缺失记录", f"删除 {removed} 条，判断字段：{subset or '全部字段'}")


def _missing_fill(state, df):
    nums = _numeric_columns(df)
    if not nums:
        print("当前数据没有数值字段，缺失值填充仅适用于数值字段。")
        return
    column = ask_column(nums, "请选择要填充的数值字段")
    method_choice = ask_choice("请选择填充方式：", [
        ("mean", "均值填充"),
        ("median", "中位数填充"),
        ("mode", "众数填充"),
        ("custom", "自定义值填充"),
    ])
    if method_choice == "custom":
        value = ask_float("请输入自定义填充值")
        method = f"custom:{value}"
    else:
        method = method_choice
    try:
        new_df = data_processor.handle_missing_values_fill(df, column, method)
    except (KeyError, ValueError) as exc:
        print(f"填充失败：{exc}")
        return
    filled = int(df[column].isna().sum()) - int(new_df[column].isna().sum())
    _commit(state, new_df, "缺失值填充", f"字段 {column}，方式 {method}，填充 {filled} 条")


def _iqr(state, df):
    nums = _numeric_columns(df)
    if not nums:
        print("当前数据没有数值字段。")
        return
    column = ask_column(nums, "请选择要检测的数值字段")
    try:
        outliers = analysis.detect_outliers_iqr(df, column)
        lower, upper = analysis.iqr_bounds(df[column])
    except (KeyError, ValueError) as exc:
        print(f"检测失败：{exc}")
        return
    total = len(df)
    print(f"IQR 下界：{lower:.4f}，上界：{upper:.4f}")
    rate = f"{len(outliers) / total:.2%}" if total else "0.00%"
    print(f"检测到异常值 {len(outliers)} 条（占比 {rate}）")
    if len(outliers):
        print_table(outliers, max_rows=50)
    state.record("IQR异常值检测", f"字段 {column}，异常值 {len(outliers)} 条", result=outliers)


def _zscore(state, df):
    nums = _numeric_columns(df)
    if not nums:
        print("当前数据没有数值字段。")
        return
    column = ask_column(nums, "请选择要进行Z-score转换的数值字段")
    threshold = ask_float("请输入Z-score异常阈值（如 3）", default=3.0, min_value=0, strict=True)
    try:
        converted = data_processor.add_zscore(df, column, threshold)
    except ValueError as exc:
        print(f"转换失败：{exc}")
        return
    flag = f"{column}_zscore_outlier"
    count = int(converted[flag].sum())
    print(f"Z-score 阈值：{threshold}，检测到异常值 {count} 条。")
    if count:
        print_table(converted.loc[converted[flag]], max_rows=50)
    if ask_yes_no("是否将Z-score结果写入当前数据集？", default=True):
        _commit(state, converted, "Z-score转换", f"字段 {column}，阈值 {threshold}，异常 {count} 条")
    else:
        state.record("Z-score转换", f"字段 {column}，阈值 {threshold}，异常 {count} 条（未写入）")


def _outlier(state, df):
    nums = _numeric_columns(df)
    if not nums:
        print("当前数据没有数值字段。")
        return
    column = ask_column(nums, "请选择要处理异常值的数值字段")
    detect = ask_choice("请选择异常值检测方法：", [
        ("iqr", "IQR（四分位距）"),
        ("zscore", "Z-score"),
    ])
    threshold = None
    if detect == "zscore":
        threshold = ask_float("请输入Z-score阈值（如 3）", default=3.0, min_value=0, strict=True)
    action = ask_choice("请选择异常值处理方式：", [
        ("mark", "仅标记（新增 字段_outlier 列）"),
        ("remove", "删除异常值记录"),
        ("clip", "截断至边界值"),
        ("median", "替换为中位数"),
        ("mean", "替换为均值"),
        ("nan", "替换为空值"),
    ])
    try:
        new_df, count = data_processor.process_outliers(df, column, detect, action, threshold)
    except ValueError as exc:
        print(f"处理失败：{exc}")
        return
    _commit(state, new_df, "异常值处理", f"字段 {column}，检测 {detect}，处理 {action}，异常 {count} 条")


# ======================= 4. 统计分析 =======================

def stats_menu(state):
    while True:
        print_title("统计分析")
        choice = ask_choice("请选择操作：", [
            ("desc", "描述性统计"),
            ("freq", "数值字段频数分布（等宽/等频分箱）"),
            ("corr", "字段相关系数（Pearson / Spearman）"),
            ("back", "返回主菜单"),
        ])
        if choice == "back":
            return
        df = _require_data(state)
        if df is None:
            continue
        if choice == "desc":
            _descriptive(state, df)
        elif choice == "freq":
            _frequency(state, df)
        elif choice == "corr":
            _correlation(state, df)


def _descriptive(state, df):
    column = ask_column(df.columns, "请选择要统计的字段")
    try:
        stats = analysis.get_descriptive_stats(df, column)
    except (KeyError, ValueError) as exc:
        print(f"统计失败：{exc}")
        return
    if "mean" in stats:
        print(f"字段 {column}（数值型描述性统计）：")
        rows = [
            {"指标": "均值", "数值": stats["mean"]},
            {"指标": "中位数", "数值": stats["median"]},
            {"指标": "标准差", "数值": stats["std"]},
            {"指标": "极差", "数值": stats["range"]},
            {"指标": "25% 分位数（Q1）", "数值": stats["quartiles"]["25%"]},
            {"指标": "75% 分位数（Q3）", "数值": stats["quartiles"]["75%"]},
        ]
        table = pd.DataFrame(rows)
        table["数值"] = table["数值"].map(lambda v: "空" if v is None else round(float(v), 4))
        print_table(table)
    else:
        print(f"字段 {column}（分类/文本字段统计）：")
        keys = list(stats["counts"].keys())
        table = pd.DataFrame({
            "取值": keys,
            "频数": [stats["counts"][k] for k in keys],
            "频率": [f"{stats['frequencies'][k]:.2%}" for k in keys],
        })
        print_table(table, max_rows=100)
        print(f"唯一值数量：{stats['unique_count']}")
        print(f"众数：{stats['mode']}")
    state.record("描述性统计", f"字段 {column}", result=stats)


def _frequency(state, df):
    nums = _numeric_columns(df)
    if not nums:
        print("当前数据没有数值字段。")
        return
    column = ask_column(nums, "请选择要生成频数分布的数值字段")
    method = ask_choice("请选择分箱方式：", [
        ("width", "等宽分箱"),
        ("frequency", "等频分箱"),
    ])
    bins = ask_int("请输入分箱数量", default=10, min_value=1, max_value=200)
    try:
        table = analysis.frequency_distribution(df, column, bins, method)
    except (KeyError, ValueError) as exc:
        print(f"生成失败：{exc}")
        return
    print(f"字段 {column} 频数分布（{'等宽' if method == 'width' else '等频'}，{bins} 箱）：")
    print_table(table, max_rows=200)
    state.record("频数分布", f"字段 {column}，{method}，{bins} 箱", result=table)


def _correlation(state, df):
    nums = _numeric_columns(df)
    if len(nums) < 2:
        print("相关分析至少需要两个数值字段。")
        return
    cols = ask_columns(nums, "请选择参与相关分析的数值字段（至少两个）", min_count=2)
    method = ask_choice("请选择相关系数方法：", [
        ("pearson", "Pearson（线性相关）"),
        ("spearman", "Spearman（秩相关）"),
    ])
    try:
        matrix = analysis.correlation_matrix(df, cols, method)
    except (KeyError, ValueError) as exc:
        print(f"计算失败：{exc}")
        return
    table = matrix.round(4).reset_index().rename(columns={"index": "字段"})
    print(f"{method} 相关系数矩阵：")
    print_table(table)
    state.record("相关系数", f"字段 {cols}，方法 {method}", result=table)


# ======================= 5. 数据拆分与导出 =======================

def export_menu(state):
    while True:
        print_title("数据拆分与导出")
        choice = ask_choice("请选择操作：", [
            ("split", "按分类字段拆分并导出为独立Excel文件"),
            ("csv", "批量导出为CSV文件"),
            ("back", "返回主菜单"),
        ])
        if choice == "back":
            return
        df = _require_data(state)
        if df is None:
            continue
        if choice == "split":
            _split_export(state, df)
        elif choice == "csv":
            _csv_export(state, df)


def _split_export(state, df):
    field = ask_column(df.columns, "请选择用于拆分的分类字段")
    unique_count = int(df[field].nunique(dropna=True))
    if unique_count == 0:
        print("该字段没有有效取值，无法拆分。")
        return
    if unique_count > 200:
        print(f"该字段唯一值数量为 {unique_count}，超过 200 个，请选择更合适的分类字段。")
        return
    print(f"字段 {field} 共 {unique_count} 个取值，将生成 {unique_count} 个Excel文件（空值归入“空值”）。")
    out_dir = ask_text("请输入导出目录", default="output/split")
    rules = _select_rules(state)
    try:
        paths = exporter.export_split_to_excel(df, field, out_dir, rules)
    except (OSError, ValueError, KeyError) as exc:
        print(f"导出失败：{exc}")
        return
    print(f"已导出 {len(paths)} 个Excel文件到：{os.path.abspath(out_dir)}")
    for p in paths:
        print(f"  {p}")
    state.record("数据拆分导出", f"按字段 {field} 拆分导出 {len(paths)} 个Excel文件，目录 {out_dir}")


def _csv_export(state, df):
    scope = ask_choice("请选择导出范围：", [
        ("current", "当前数据集"),
        ("all", "全部已导入数据集"),
    ])
    if scope == "all":
        datasets = dict(state.datasets)
    else:
        datasets = {state.current_name: df}
    delim_key = ask_choice("请选择CSV分隔符：", CSV_DELIM_OPTIONS)
    encoding = ask_choice("请选择文件编码：", CSV_ENCODINGS)
    out_dir = ask_text("请输入导出目录", default="output/csv")
    rules = _select_rules(state)
    try:
        paths = exporter.batch_export_csv(datasets, out_dir, CSV_DELIM_CHARS[delim_key], encoding, rules)
    except (OSError, ValueError, KeyError) as exc:
        print(f"导出失败：{exc}")
        return
    print(f"已导出 {len(paths)} 个CSV文件到：{os.path.abspath(out_dir)}")
    for p in paths:
        print(f"  {p}")
    state.record("批量导出CSV", f"导出 {len(paths)} 个文件，分隔符 {delim_key}，编码 {encoding}")


# ======================= 6. 操作历史记录 =======================

def history_menu(state):
    while True:
        print_title("操作历史记录")
        choice = ask_choice("请选择操作：", [
            ("list", "查看历史记录列表"),
            ("detail", "查看某条记录的结果详情"),
            ("save_one", "保存某条历史结果到文件"),
            ("save_all", "保存全部历史记录到目录"),
            ("load", "加载结果文件（Excel / CSV / 历史索引JSON）"),
            ("back", "返回主菜单"),
        ])
        if choice == "back":
            return
        if choice == "list":
            _history_list(state)
        elif choice == "detail":
            _history_detail(state)
        elif choice == "save_one":
            _history_save_one(state)
        elif choice == "save_all":
            _history_save_all(state)
        elif choice == "load":
            _history_load(state)


def _history_list(state):
    if not state.history:
        print("暂无操作历史记录。")
        return
    table = pd.DataFrame([{
        "编号": e.entry_id,
        "时间": e.time,
        "操作": e.operation,
        "摘要": e.summary,
        "结果类型": _result_kind(e.result),
    } for e in state.history])
    print_table(table, max_rows=500)


def _find_entry(state, entry_id):
    for entry in state.history:
        if entry.entry_id == entry_id:
            return entry
    return None


def _history_detail(state):
    if not state.history:
        print("暂无操作历史记录。")
        return
    entry_id = ask_int("请输入要查看的记录编号", min_value=1)
    entry = _find_entry(state, entry_id)
    if entry is None:
        print("未找到该编号的历史记录。")
        return
    print(f"[{entry.entry_id}] {entry.time} {entry.operation}：{entry.summary}")
    result = entry.result
    if isinstance(result, pd.DataFrame):
        print_table(result, max_rows=100)
        if ask_yes_no("是否将该结果加载为新数据集？", default=False):
            name = state.add_dataset(f"历史结果-{entry.entry_id}", result, activate=False)
            print(f"已加载为数据集：{name}")
    elif isinstance(result, dict):
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    elif isinstance(result, str):
        print(result)
    else:
        print("该记录没有可展示的详细结果。")


def _history_save_one(state):
    if not state.history:
        print("暂无操作历史记录。")
        return
    entry_id = ask_int("请输入要保存的记录编号", min_value=1)
    entry = _find_entry(state, entry_id)
    if entry is None:
        print("未找到该编号的历史记录。")
        return
    directory = ask_text("请输入保存目录", default="output/history")
    try:
        path = history_store.save_entry(entry, directory)
    except OSError as exc:
        print(f"保存失败：{exc}")
        return
    print(f"已保存：{os.path.abspath(path)}")


def _history_save_all(state):
    if not state.history:
        print("暂无操作历史记录。")
        return
    directory = ask_text("请输入保存目录", default="output/history")
    try:
        paths = history_store.save_all(state.history, directory)
    except OSError as exc:
        print(f"保存失败：{exc}")
        return
    print(f"已保存 {len(paths)} 个文件到：{os.path.abspath(directory)}")


def _history_load(state):
    path = ask_text("请输入要加载的文件路径").strip('"').strip("'")
    try:
        message = history_store.load_file(state, path)
    except (FileNotFoundError, ValueError, RuntimeError, OSError) as exc:
        print(f"加载失败：{exc}")
        return
    except Exception as exc:  # noqa: BLE001
        print(f"加载失败：{exc}")
        return
    print(message)
