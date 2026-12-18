"""交互式命令行菜单：各功能模块的入口与交互流程。"""
import os

import pandas as pd

from analysis import (
    correlation_coefficient,
    correlation_matrix,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
    iqr_bounds,
    numeric_column_names,
)
from cli_utils import (
    ask,
    ask_choice,
    ask_column,
    ask_columns,
    ask_int,
    ask_yes_no,
    print_df,
    print_title,
)
from data_processor import (
    DataFormattingRule,
    TransformationConfig,
    apply_mapping,
    column_to_row,
    drop_missing,
    format_dates,
    format_numeric,
    handle_missing_values_fill,
    handle_outliers,
    load_mapping_file,
    mark_outliers,
    missing_value_statistics,
    process_strings,
    row_to_column,
    zscore_normalize,
)
from excel_io import get_field_metadata, list_worksheets, read_worksheet
from exporter import export_dataframe, export_splits
from state import AppState

DTYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}
STAT_LABELS = {
    "mean": "均值", "median": "中位数", "std": "标准差", "range": "极差",
    "quartiles": "四分位数", "mode": "众数", "unique_count": "唯一值数量",
}
DATE_FORMAT_OPTIONS = [
    ("%Y-%m-%d", "2024-01-31 格式（%Y-%m-%d）"),
    ("%Y/%m/%d", "2024/01/31 格式（%Y/%m/%d）"),
    ("%Y年%m月%d日", "2024年01月31日 格式（%Y年%m月%d日）"),
    ("%Y%m%d", "20240131 格式（%Y%m%d）"),
    ("custom", "自定义格式"),
]


class SwitchFunction(Exception):
    """在功能之间直接切换（不返回主菜单）时抛出。"""

    def __init__(self, index):
        super().__init__(index)
        self.index = index


def require_data(state):
    if not state.has_data():
        print("提示：当前没有数据，请先执行“数据导入”。")
        return False
    return True


def choose_top_function():
    """列出一级功能供直接切换，返回索引或 None（取消）。"""
    print_title("切换功能")
    for i, (name, _) in enumerate(TOP_MENU, 1):
        print(f"  {i}. {name}")
    print("  0. 取消")
    while True:
        raw = input("请输入功能编号: ").strip()
        if raw == "0":
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(TOP_MENU):
            return int(raw) - 1
        print("输入错误：请输入有效的功能编号。")


def run_submenu(title, actions):
    """通用子菜单循环。actions 为 (标签, 无参函数) 列表。"""
    while True:
        print_title(title)
        for i, (label, _) in enumerate(actions, 1):
            print(f"  {i}. {label}")
        print("  s. 切换到其他功能（不返回主菜单）")
        print("  0. 返回主菜单")
        raw = input("请选择操作编号: ").strip().lower()
        if raw == "0":
            return
        if raw == "s":
            index = choose_top_function()
            if index is not None:
                raise SwitchFunction(index)
            continue
        if not raw.isdigit() or not (1 <= int(raw) <= len(actions)):
            print("输入错误：请输入菜单中列出的编号。")
            continue
        try:
            actions[int(raw) - 1][1]()
        except SwitchFunction:
            raise
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")


def _print_stats(stats):
    for key, value in stats.items():
        label = STAT_LABELS.get(key, key)
        if key == "counts":
            continue
        if key == "frequencies":
            continue
        if key == "quartiles":
            print(f"{label}：25% = {value['25%']:.4f}，75% = {value['75%']:.4f}")
        elif isinstance(value, float):
            print(f"{label}：{value:.4f}")
        else:
            print(f"{label}：{value}")
    if "counts" in stats:
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [f"{stats['frequencies'][k]:.2%}" for k in stats["counts"].keys()],
        })
        print_df(table)


def _apply_and_confirm(state, new_df, operation, summary):
    print_title("处理结果预览（最多显示20行）")
    print_df(new_df.head(20))
    if ask_yes_no("是否将结果应用到当前工作数据?", default=True):
        state.set_working_df(new_df)
        state.add_history(operation, summary)
        print("已更新当前工作数据。")
    else:
        print("已取消应用。")


# ---------------- 数据导入 ----------------

def _ask_multi_sheets(sheets):
    while True:
        raw = ask("请输入要导入的工作表编号（多个用逗号分隔，输入 all 表示全部）: ").lower()
        if raw == "all":
            return list(sheets)
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        if parts and all(p.isdigit() and 1 <= int(p) <= len(sheets) for p in parts):
            unique_indexes = list(dict.fromkeys(int(p) for p in parts))
            return [sheets[i - 1] for i in unique_indexes]
        print("输入错误：请输入有效的工作表编号（或 all）。")


def _import_excel(state):
    raw_path = ask("请输入Excel文件路径(.xlsx/.xls): ")
    path = raw_path.strip().strip('"').strip("'")
    sheets = list_worksheets(path)
    print(f"该文件共有 {len(sheets)} 个工作表：")
    for i, name in enumerate(sheets, 1):
        print(f"  {i}. {name}")
    mode = ask_choice("请选择导入方式：", [
        ("single", "导入单个工作表"),
        ("batch", "批量导入多个工作表"),
    ])
    if mode == "single":
        index = ask_int("请输入工作表编号: ", 1, len(sheets)) - 1
        chosen = [sheets[index]]
    else:
        chosen = _ask_multi_sheets(sheets)
    base = os.path.splitext(os.path.basename(path))[0]
    for name in chosen:
        df = read_worksheet(path, name)
        final = state.add_dataset(f"{base}-{name}", df, path)
        print(f"已导入工作表“{name}”为数据集“{final}”：{len(df)} 行 × {len(df.columns)} 列")


def _preview(state):
    if not require_data(state):
        return
    n = ask_int("请输入预览行数N(1-1000，直接回车默认5): ", 1, 1000, default=5)
    print_df(state.working_df.head(n))


def _metadata(state):
    if not require_data(state):
        return
    df = state.working_df
    rows = get_field_metadata(df)
    table = pd.DataFrame({
        "字段": [r["name"] for r in rows],
        "数据类型": [DTYPE_LABELS.get(r["dataType"], r["dataType"]) for r in rows],
        "缺失比例": [f"{r['missingRatio']:.2%}" for r in rows],
    })
    print(f"数据集：{state.current_name}，共 {len(df)} 行 × {len(df.columns)} 列")
    print_df(table)


def _switch_dataset(state):
    names = list(state.datasets.keys())
    if not names:
        print("提示：当前没有已导入的数据集。")
        return
    name = ask_choice("请选择要切换的数据集：", [(n, n) for n in names])
    state.switch_dataset(name)
    print(f"当前数据集已切换为：{name}")


def menu_import(state):
    run_submenu("数据导入", [
        ("导入Excel文件（单个或批量工作表）", lambda: _import_excel(state)),
        ("数据预览（前N行）", lambda: _preview(state)),
        ("查看数据元数据（字段/类型/缺失比例）", lambda: _metadata(state)),
        ("切换当前数据集", lambda: _switch_dataset(state)),
    ])


# ---------------- 数据格式操作 ----------------

def _transform(state):
    if not require_data(state):
        return
    df = state.working_df
    mode = ask_choice("请选择转换模式：", [
        ("row_to_column", "行转列（按键字段聚合，值字段合并为一个单元格）"),
        ("column_to_row", "列转行（逐行模式，每行生成一条文本）"),
    ])
    delimiter = ask("请输入分隔符（直接回车默认为逗号）: ", allow_empty=True) or ","
    connector = ask("请输入连接符（直接回车表示无）: ", allow_empty=True)
    prefix = ask("请输入前缀文本（直接回车表示无）: ", allow_empty=True)
    suffix = ask("请输入后缀文本（直接回车表示无）: ", allow_empty=True)
    marking = "none"
    if mode == "column_to_row":
        marking = ask_choice("请选择文本标记方式：", [
            ("single", "单引号，如 'value'"),
            ("double", '双引号，如 "value"'),
            ("none", "不加标记"),
        ])
    include_key = ask_yes_no("是否包含字段名（字段名+连接符+内容）?", default=False)
    config = TransformationConfig(
        mode=mode, delimiter=delimiter, connector=connector,
        prefix=prefix, suffix=suffix, text_marking=marking, include_key=include_key,
    )
    if mode == "row_to_column":
        key = ask_column(df, "请选择聚合键字段（编号或字段名）: ")
        values = ask_columns(df, "请选择值字段（多个用逗号分隔）: ", exclude=[key])
        result = row_to_column(df, key, values, config)
        summary = f"行转列：键字段={key}，值字段={values}，分隔符={delimiter!r}"
    else:
        columns = ask_columns(df, "请选择参与逐行转换的字段（多个用逗号分隔）: ")
        result = column_to_row(df, columns, config)
        summary = f"列转行（逐行模式）：字段={columns}，标记={marking}"
    print_title("转换结果预览（最多显示50行）")
    print_df(result.head(50))
    state.add_history("数据格式操作-行列转换", summary, result=result)
    if ask_yes_no("是否将转换结果设为当前工作数据?", default=False):
        state.set_working_df(result)
        print("已更新当前工作数据。")


def _mapping(state):
    if not require_data(state):
        return
    df = state.working_df
    col = ask_column(df, "请选择需要替换枚举值的字段（编号或字段名）: ")
    path = ask("请输入映射表路径(.xlsx/.xls/.csv，第一列原值，第二列替换值): ").strip('"')
    mapping = load_mapping_file(path)
    new_df = apply_mapping(df, col, mapping)
    print(f"已加载映射条目 {len(mapping)} 条。")
    _apply_and_confirm(state, new_df, "数据格式操作-枚举值替换",
                       f"字段={col}，映射文件={path}，条目数={len(mapping)}")


def _numeric(state):
    if not require_data(state):
        return
    df = state.working_df
    col = ask_column(df, "请选择数值字段（编号或字段名）: ")
    decimals = ask_int("请输入小数位数(0-10，直接回车默认2): ", 0, 10, default=2)
    fmt = ask_choice("请选择数值格式：", [
        ("decimal", "普通小数（保留指定小数位）"),
        ("percent", "百分比（如 12.35%）"),
        ("scientific", "科学计数法（如 1.23e+04）"),
    ])
    new_df = format_numeric(df, col, decimals, fmt)
    _apply_and_confirm(state, new_df, "数据格式操作-数值格式化",
                       f"字段={col}，格式={fmt}，小数位={decimals}")


def _ask_date_format(optional=False):
    options = list(DATE_FORMAT_OPTIONS)
    if optional:
        options.append(("none", "不处理日期"))
    fmt = ask_choice("请选择日期格式：", options)
    if fmt == "none":
        return None
    if fmt == "custom":
        return ask("请输入自定义日期格式（如 %Y-%m-%d）: ")
    return fmt


def _date(state):
    if not require_data(state):
        return
    df = state.working_df
    col = ask_column(df, "请选择日期字段（编号或字段名）: ")
    fmt = _ask_date_format()
    new_df = format_dates(df, col, fmt)
    _apply_and_confirm(state, new_df, "数据格式操作-日期标准化", f"字段={col}，格式={fmt}")


def _string(state):
    if not require_data(state):
        return
    df = state.working_df
    col = ask_column(df, "请选择字符串字段（编号或字段名）: ")
    mode = ask_choice("请选择字符串处理方式：", [
        ("upper", "转为大写"),
        ("lower", "转为小写"),
        ("title", "首字母大写"),
        ("strip", "去除首尾空格"),
        ("remove_spaces", "去除所有空格"),
        ("filter_special", "过滤特殊字符（保留文字、数字与空格）"),
    ])
    new_df = process_strings(df, col, mode)
    _apply_and_confirm(state, new_df, "数据格式操作-字符串处理", f"字段={col}，方式={mode}")


def menu_format(state):
    run_submenu("数据格式操作", [
        ("行列转换（行转列 / 列转行）", lambda: _transform(state)),
        ("枚举值替换（映射表）", lambda: _mapping(state)),
        ("数值格式化", lambda: _numeric(state)),
        ("日期标准化", lambda: _date(state)),
        ("字符串处理", lambda: _string(state)),
    ])


# ---------------- 数据内容清洗 ----------------

def _missing_stats(state):
    if not require_data(state):
        return
    stats = missing_value_statistics(state.working_df)
    print_title("字段维度缺失统计")
    print_df(stats["field"])
    summary = stats["record_summary"]
    print(f"记录维度：共 {summary['totalRecords']} 条记录，含缺失值的记录 "
          f"{summary['recordsWithMissing']} 条，占比 {summary['recordMissingRatio']:.2%}")
    if len(stats["record_detail"]):
        print("含缺失值的记录（最多显示20条）：")
        print_df(stats["record_detail"].head(20))
    state.add_history("数据清洗-缺失值统计",
                      f"记录缺失占比={summary['recordMissingRatio']:.2%}",
                      result=stats["field"])


def _drop_missing(state):
    if not require_data(state):
        return
    df = state.working_df
    scope = ask_choice("请选择删除范围：", [
        ("all", "删除所有字段中含缺失值的记录"),
        ("selected", "仅考虑指定字段中的缺失值"),
    ])
    columns = None
    if scope == "selected":
        columns = ask_columns(df, "请选择字段（多个用逗号分隔）: ")
    new_df = drop_missing(df, columns)
    removed = len(df) - len(new_df)
    print(f"将删除 {removed} 条记录，剩余 {len(new_df)} 条。")
    _apply_and_confirm(state, new_df, "数据清洗-删除缺失值",
                       f"范围={'全部字段' if columns is None else columns}，删除{removed}条")


def _fill_missing(state):
    if not require_data(state):
        return
    df = state.working_df
    col = ask_column(df, "请选择需要填充的字段（编号或字段名）: ")
    method = ask_choice("请选择填充方式：", [
        ("mean", "均值（仅数值型）"),
        ("median", "中位数（仅数值型）"),
        ("mode", "众数"),
        ("ffill", "前向填充"),
        ("bfill", "后向填充"),
        ("constant", "自定义常量"),
    ])
    if method == "constant":
        method = ask("请输入填充常量: ")
    new_df = handle_missing_values_fill(df, col, method)
    _apply_and_confirm(state, new_df, "数据清洗-缺失值填充", f"字段={col}，方式={method}")


def _iqr_detect(state):
    if not require_data(state):
        return
    df = state.working_df
    col = ask_column(df, "请选择数值字段（编号或字段名）: ")
    q1, q3, lower, upper = iqr_bounds(df, col)
    outliers = detect_outliers_iqr(df, col)
    print(f"Q1={q1:.4f}，Q3={q3:.4f}，IQR下界={lower:.4f}，上界={upper:.4f}")
    print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / len(df):.2%}）")
    print_df(outliers.head(50))
    state.add_history("数据清洗-IQR异常值检测",
                      f"字段={col}，异常值数={len(outliers)}", result=outliers)


def _outlier_handle(state):
    if not require_data(state):
        return
    df = state.working_df
    col = ask_column(df, "请选择数值字段（编号或字段名）: ")
    mode = ask_choice("请选择异常值处理方式：", [
        ("mark", "标记（新增异常标记列）"),
        ("remove", "删除异常记录"),
        ("cap", "截断为IQR边界值"),
        ("null", "替换为空值"),
    ])
    if mode == "mark":
        new_df = mark_outliers(df, col)
    else:
        new_df = handle_outliers(df, col, mode)
    _apply_and_confirm(state, new_df, "数据清洗-异常值处理", f"字段={col}，方式={mode}")


def _zscore(state):
    if not require_data(state):
        return
    df = state.working_df
    col = ask_column(df, "请选择数值字段（编号或字段名）: ")
    new_df, stats = zscore_normalize(df, col)
    print(f"均值={stats['mean']:.4f}，标准差={stats['standardDeviation']:.4f}")
    _apply_and_confirm(state, new_df, "数据清洗-Z-score标准化",
                       f"字段={col}，均值={stats['mean']:.4f}，标准差={stats['standardDeviation']:.4f}")


def menu_clean(state):
    run_submenu("数据内容清洗", [
        ("缺失值统计（字段/记录维度）", lambda: _missing_stats(state)),
        ("删除缺失值", lambda: _drop_missing(state)),
        ("缺失值填充", lambda: _fill_missing(state)),
        ("IQR异常值检测", lambda: _iqr_detect(state)),
        ("异常值处理（标记/删除/截断/置空）", lambda: _outlier_handle(state)),
        ("Z-score标准化", lambda: _zscore(state)),
    ])


# ---------------- 统计分析 ----------------

def _descriptive(state):
    if not require_data(state):
        return
    df = state.working_df
    col = ask_column(df, "请选择字段（编号或字段名）: ")
    stats = get_descriptive_stats(df, col)
    print_title(f"字段“{col}”描述性统计")
    _print_stats(stats)
    state.add_history("统计分析-描述性统计", f"字段={col}", result=stats)


def _distribution(state):
    if not require_data(state):
        return
    df = state.working_df
    col = ask_column(df, "请选择数值字段（编号或字段名）: ")
    method = ask_choice("请选择分箱方式：", [
        ("width", "等宽分箱"),
        ("frequency", "等频分箱"),
    ])
    bins = ask_int("请输入分箱数(2-100，直接回车默认10): ", 2, 100, default=10)
    table = frequency_distribution(df, col, method, bins)
    print_title(f"字段“{col}”频数分布")
    print_df(table)
    state.add_history("统计分析-频数分布", f"字段={col}，方式={method}，分箱数={bins}", result=table)


def _correlation(state):
    if not require_data(state):
        return
    df = state.working_df
    method = ask_choice("请选择相关系数方法：", [
        ("pearson", "Pearson 相关系数"),
        ("spearman", "Spearman 秩相关系数"),
    ])
    scope = ask_choice("请选择计算范围：", [
        ("pair", "两个字段之间的相关系数"),
        ("matrix", "所有数值字段的相关矩阵"),
    ])
    if scope == "pair":
        col_a = ask_column(df, "请选择第一个数值字段: ")
        col_b = ask_column(df, "请选择第二个数值字段: ")
        coef = correlation_coefficient(df, col_a, col_b, method)
        print(f"{col_a} 与 {col_b} 的 {method} 相关系数：{coef:.4f}")
        state.add_history("统计分析-相关系数", f"{method}：{col_a} vs {col_b} = {coef:.4f}")
    else:
        if len(numeric_column_names(df)) < 2:
            raise ValueError("数值字段不足两个，无法计算相关矩阵")
        matrix = correlation_matrix(df, method)
        print_title(f"{method} 相关矩阵")
        print(matrix.round(4).to_string())
        state.add_history("统计分析-相关矩阵", f"方法={method}", result=matrix.round(6).reset_index())


def menu_stats(state):
    run_submenu("统计分析", [
        ("描述性统计（数值/分类字段）", lambda: _descriptive(state)),
        ("频数分布（等宽/等频分箱）", lambda: _distribution(state)),
        ("相关系数（Pearson/Spearman）", lambda: _correlation(state)),
    ])


# ---------------- 数据拆分与导出 ----------------

def _ask_formatting_rule():
    decimals = ask_int("请输入数值保留小数位数(0-10，直接回车默认2): ", 0, 10, default=2)
    number_format = ask_choice("请选择数值格式：", [
        ("none", "不处理数值"),
        ("decimal", "普通小数"),
        ("percent", "百分比"),
        ("scientific", "科学计数法"),
    ])
    date_format = _ask_date_format(optional=True)
    string_mode = ask_choice("请选择字符串处理方式：", [
        ("none", "不处理"),
        ("upper", "转为大写"),
        ("lower", "转为小写"),
        ("title", "首字母大写"),
        ("strip", "去除首尾空格"),
        ("remove_spaces", "去除所有空格"),
        ("filter_special", "过滤特殊字符"),
    ])
    rule = DataFormattingRule(
        decimal_places=decimals,
        number_format=number_format,
        date_format=date_format,
        string_mode=None if string_mode == "none" else string_mode,
    )
    rule.validate()
    return rule


def _split_export(state):
    if not require_data(state):
        return
    df = state.working_df
    col = ask_column(df, "请选择拆分字段（分类字段，编号或字段名）: ")
    default_dir = os.path.join(os.getcwd(), "output")
    out_dir = ask(f"请输入输出目录（直接回车默认 {default_dir}）: ", allow_empty=True) or default_dir
    base_name = ask(f"请输入文件名前缀（直接回车默认 {state.current_name}）: ", allow_empty=True) \
        or str(state.current_name)
    apply_format = ask_yes_no("是否应用格式化规则后再导出?", default=False)
    rule = _ask_formatting_rule() if apply_format else None
    results = export_splits(df, col, out_dir, base_name, apply_format, rule)
    print_title(f"已导出 {len(results)} 个文件")
    for item in results:
        flag = "（工作表名已调整为合法名称）" if item["renamed"] else ""
        print(f"  {item['filePath']}  工作表：{item['worksheetName']}  行数：{item['rowCount']} {flag}")
    state.add_history("数据拆分导出", f"字段={col}，文件数={len(results)}，输出目录={out_dir}",
                      result=pd.DataFrame(results))


def _export_current(state):
    if not require_data(state):
        return
    path = ask("请输入导出文件路径(.xlsx，如 D:/out/result.xlsx): ").strip('"')
    saved = export_dataframe(state.working_df, path, state.current_name or "数据")
    print(f"已导出到：{saved}")
    state.add_history("数据导出", f"导出当前工作数据到 {saved}")


def menu_export(state):
    run_submenu("数据拆分与导出", [
        ("按分类字段拆分并导出为多个Excel文件", lambda: _split_export(state)),
        ("导出当前工作数据为Excel文件", lambda: _export_current(state)),
    ])


# ---------------- 操作历史 ----------------

def _show_history(state):
    if not state.history:
        print("暂无操作历史。")
        return
    table = pd.DataFrame({
        "序号": [i + 1 for i in range(len(state.history))],
        "时间": [e.get("timestamp") for e in state.history],
        "操作": [e.get("operationType") for e in state.history],
        "数据集": [e.get("datasetName") for e in state.history],
        "摘要": [e.get("summary") for e in state.history],
        "已保存结果": ["是" if e.get("resultSaved") else "否" for e in state.history],
    })
    print_df(table)


def _select_history_index(state):
    if not state.history:
        print("暂无操作历史。")
        return None
    return ask_int(f"请输入历史序号(1-{len(state.history)}): ", 1, len(state.history)) - 1


def _view_result(state):
    index = _select_history_index(state)
    if index is None:
        return
    result = state.get_result(index)
    if result is None:
        print("该记录没有结果数据。")
    elif isinstance(result, pd.DataFrame):
        print_df(result)
    elif isinstance(result, dict):
        _print_stats(result)
    else:
        print(result)


def _save_result(state):
    index = _select_history_index(state)
    if index is None:
        return
    default_dir = os.path.join(os.getcwd(), "output", "history")
    out_dir = ask(f"请输入保存目录（直接回车默认 {default_dir}）: ", allow_empty=True) or default_dir
    path = state.save_result(index, out_dir)
    print(f"结果已保存到：{path}")


def _save_history(state):
    default_path = os.path.join(os.getcwd(), "output", "history.json")
    path = ask(f"请输入保存路径（直接回车默认 {default_path}）: ", allow_empty=True) or default_path
    state.save_history(path)
    print(f"操作历史已保存到：{path}")


def _load_history(state):
    path = ask("请输入历史记录JSON文件路径: ").strip('"')
    count = state.load_history(path)
    print(f"已加载 {count} 条历史记录。")


def menu_history(state):
    run_submenu("操作历史", [
        ("查看操作历史", lambda: _show_history(state)),
        ("查看某条历史结果", lambda: _view_result(state)),
        ("保存某条历史结果到文件", lambda: _save_result(state)),
        ("保存操作历史到JSON文件", lambda: _save_history(state)),
        ("加载操作历史JSON文件", lambda: _load_history(state)),
    ])


TOP_MENU = [
    ("数据导入", menu_import),
    ("数据格式操作", menu_format),
    ("数据内容清洗", menu_clean),
    ("统计分析", menu_stats),
    ("数据拆分与导出", menu_export),
    ("操作历史", menu_history),
]


def show_main_menu():
    print_title("命令行数据预处理与分析工具")
    for i, (name, _) in enumerate(TOP_MENU, 1):
        print(f"  {i}. {name}")
    print("  0. 退出程序")
    while True:
        raw = input("请选择功能编号: ").strip()
        if raw == "0":
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(TOP_MENU):
            return int(raw) - 1
        print("输入错误：请输入菜单中的编号。")


def run_app():
    """程序主循环。"""
    state = AppState()
    pending = None
    try:
        while True:
            if pending is None:
                index = show_main_menu()
                if index is None:
                    print("程序已退出。")
                    return
            else:
                index = pending
                pending = None
            try:
                TOP_MENU[index][1](state)
            except SwitchFunction as switch:
                pending = switch.index
    except (EOFError, KeyboardInterrupt):
        print("\n程序已退出。")
