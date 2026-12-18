"""命令行交互：主菜单、功能子菜单、状态管理与各项操作。"""
import os
from datetime import datetime

import pandas as pd

import analysis
import data_io
import data_processor as dp
import exporter
import transform
from history import OperationHistory
from utils import (
    BackToMain,
    SwitchFunction,
    ask_choice,
    ask_column,
    ask_columns,
    ask_float,
    ask_int,
    ask_multi_choice,
    ask_path,
    ask_text,
    ask_yes_no,
    print_error,
)

OUTPUT_DIR = os.path.join(os.getcwd(), "output")

FILL_OPTIONS = {
    "均值填充": "mean",
    "中位数填充": "median",
    "众数填充": "mode",
    "前向填充": "ffill",
    "后向填充": "bfill",
    "填充为0": "zero",
}
NUMERIC_OPTIONS = {"小数位数": "decimal", "百分比": "percent", "科学计数法": "scientific"}
DATE_OPTIONS = {
    "ISO 8601 日期 (YYYY-MM-DD)": "%Y-%m-%d",
    "ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)": "%Y-%m-%dT%H:%M:%S",
    "自定义格式": None,
}
STRING_OPTIONS = {
    "转大写": "upper",
    "转小写": "lower",
    "首字母大写": "title",
    "去除首尾空格": "trim",
    "去除所有空格": "remove_spaces",
    "过滤特殊字符": "filter_special",
}
QUOTE_OPTIONS = {
    "不加引号": "none",
    "全部双引号": "double",
    "全部单引号": "single",
    "按需双引号": "minimal",
}
SEP_OPTIONS = {"逗号 (,)": ",", "分号 (;)": ";", "制表符 (Tab)": "\t"}
ENCODING_OPTIONS = ["utf-8-sig", "utf-8", "gbk"]
_FRAGMENT_ALIASES = {"空格": " ", "制表符": "\t", "Tab": "\t", "无": ""}


class AppState:
    def __init__(self):
        self.workbook_path = ""
        self.sheets = {}
        self.current_name = None
        self.df = None
        self.preview_rows = 5
        self.format_rules = []
        self.split_parts = None
        self.split_field = None
        self.history = OperationHistory()

    def commit(self):
        """将当前工作表的工作数据写回 sheets。"""
        if self.current_name is not None and self.df is not None:
            self.sheets[self.current_name] = self.df


def _require_data(state):
    if state.df is None:
        print("提示：请先在【数据导入】中打开 Excel 文件。")
        return False
    return True


def _record(state, name, params, content=""):
    return state.history.add(name, params, state.workbook_path, content)


def _apply_change(state, op_name, params, new_df):
    state.df = new_df
    state.commit()
    state.split_parts = None
    _record(state, op_name, params)
    print(f"操作完成，当前行数 {len(new_df)}，列数 {len(new_df.columns)}。预览：")
    print(new_df.head(state.preview_rows).to_string())


def _add_rule(state, op_name, params, rule):
    state.format_rules.append(rule)
    state.split_parts = None
    _record(state, op_name, params)
    print(f"已添加格式化规则（当前共 {len(state.format_rules)} 条，预览与导出时生效）。预览：")
    view = dp.apply_formatting_rules(state.df, state.format_rules)
    print(view.head(state.preview_rows).to_string())


def _ask_fragment(prompt):
    raw = ask_text(prompt, default="")
    return _FRAGMENT_ALIASES.get(raw, raw)


def _timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def run_submenu(title, items, state):
    while True:
        print(f"\n===== {title} =====")
        for number, (label, _) in enumerate(items, 1):
            print(f"  {number}. {label}")
        print("  0. 返回主菜单")
        print("  提示：输入 b 返回主菜单，输入 #编号 直接切换到其他功能")
        index = ask_int("请选择操作编号: ", min_value=0, max_value=len(items))
        if index == 0:
            return
        try:
            items[index - 1][1](state)
        except (BackToMain, SwitchFunction, EOFError):
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")


# ---------------------------------------------------------------- 数据导入

def menu_import(state):
    run_submenu("数据导入", [
        ("打开 Excel 文件（单个或批量工作表）", op_open_workbook),
        ("查看工作簿信息", op_workbook_info),
        ("查看字段元数据", op_show_metadata),
        ("数据预览", op_preview),
        ("切换工作表", op_switch_sheet),
    ], state)


def op_open_workbook(state):
    path = ask_path("请输入 Excel 文件路径(.xlsx/.xls): ", suffixes=(".xlsx", ".xls"))
    sheets = data_io.list_worksheets(path)
    if not sheets:
        print("该文件不包含任何工作表。")
        return
    print(f"共发现 {len(sheets)} 个工作表：")
    for i, name in enumerate(sheets, 1):
        print(f"  {i}. {name}")
    mode = ask_choice("请选择导入方式: ", ["单个工作表", "批量导入多个工作表"])
    if mode == "单个工作表":
        selected = [ask_choice("请选择要导入的工作表: ", sheets)]
    else:
        selected = ask_multi_choice("请输入要导入的工作表编号或名称(逗号分隔，all=全部): ", sheets)
    state.workbook_path = path
    state.sheets = data_io.load_worksheets(path, selected)
    state.current_name = selected[0]
    state.df = state.sheets[selected[0]].copy()
    state.format_rules = []
    state.split_parts = None
    _record(state, "数据导入", f"文件={path}; 工作表={','.join(selected)}")
    print(f"已导入 {len(selected)} 个工作表，当前工作表：{state.current_name}")
    print(f"行数 {len(state.df)}，列数 {len(state.df.columns)}")


def op_workbook_info(state):
    if not state.workbook_path:
        print("尚未导入任何文件。")
        return
    sheets = data_io.list_worksheets(state.workbook_path)
    print(f"文件路径：{state.workbook_path}")
    print(f"文件格式：{os.path.splitext(state.workbook_path)[1].lower()}")
    print(f"工作表数量：{len(sheets)}")
    print("工作表名称：" + "、".join(str(s) for s in sheets))
    print(f"已导入工作表：{'、'.join(str(s) for s in state.sheets)}")
    if state.df is not None:
        summary = data_io.sheet_summary(state.df)
        print(f"当前工作表：{state.current_name}（行数 {summary['rowCount']}，列数 {summary['columnCount']}）")


def op_show_metadata(state):
    if not _require_data(state):
        return
    meta = data_io.build_field_metadata(state.df)
    print(meta.to_string(index=False))


def op_preview(state):
    if not _require_data(state):
        return
    n = ask_int(f"请输入预览行数 (默认 {state.preview_rows}): ", default=state.preview_rows,
                min_value=1, max_value=100000)
    state.preview_rows = n
    print(data_io.preview(state.df, n).to_string())


def op_switch_sheet(state):
    if len(state.sheets) < 2:
        print("当前没有其他已导入的工作表。")
        return
    name = ask_choice("请选择工作表: ", list(state.sheets))
    if name == state.current_name:
        return
    state.commit()
    state.current_name = name
    state.df = state.sheets[name]
    state.split_parts = None
    print(f"已切换到工作表：{name}")


# ---------------------------------------------------------------- 数据格式操作

def menu_format(state):
    run_submenu("数据格式操作", [
        ("行转列（聚合）", op_row_to_column),
        ("列转行（逐行拆分）", op_column_to_row),
        ("枚举值替换（映射表）", op_enum_mapping),
        ("数值格式化", op_numeric_format),
        ("日期标准化", op_date_format),
        ("字符串处理", op_string_format),
        ("查看已配置的格式化规则", op_show_rules),
        ("清除已配置的格式化规则", op_clear_rules),
    ], state)


def op_row_to_column(state):
    if not _require_data(state):
        return
    df = state.df
    key = ask_column("请选择聚合关键字段: ", df)
    if key is None:
        return
    value = ask_column("请选择值字段: ", df)
    if value is None:
        return
    expand = ask_yes_no("是否将同一关键字段下的值展开为多列 (否则合并到一个单元格)?", default=False)
    prefix = _ask_fragment("请输入值的前缀文本(可留空): ")
    suffix = _ask_fragment("请输入值的后缀文本(可留空): ")
    connector = ""
    if not expand:
        connector = _ask_fragment("请输入值之间的连接符(可留空，空格可输入'空格'): ")
    new_df = transform.row_to_column(df, key, value, connector=connector,
                                     prefix=prefix, suffix=suffix, expand=expand)
    _apply_change(state, "行转列",
                  f"key={key}; value={value}; expand={expand}; connector={connector!r}; "
                  f"prefix={prefix!r}; suffix={suffix!r}", new_df)


def op_column_to_row(state):
    if not _require_data(state):
        return
    df = state.df
    column = ask_column("请选择要拆分的字段: ", df)
    if column is None:
        return
    delimiter = None
    if ask_yes_no("是否自动识别分隔符?", default=True):
        delimiter = transform.detect_delimiter(df[column].dropna())
        if delimiter is None:
            print("未能自动识别分隔符，请手动选择。")
        else:
            print(f"自动识别分隔符：{transform.delimiter_name(delimiter)}")
    if delimiter is None:
        name = ask_choice("请选择分隔符: ", list(transform.DELIMITER_OPTIONS))
        delimiter = transform.DELIMITER_OPTIONS[name]
    connector = _ask_fragment("请输入前缀与值之间的连接符(可留空): ")
    prefix = _ask_fragment("请输入值的前缀文本(可留空): ")
    suffix = _ask_fragment("请输入值的后缀文本(可留空): ")
    quote_label = ask_choice("请选择文本标记模式: ", list(QUOTE_OPTIONS))
    quote_mode = QUOTE_OPTIONS[quote_label]
    new_df = transform.column_to_row(df, column, delimiter=delimiter, connector=connector,
                                     prefix=prefix, suffix=suffix, quote_mode=quote_mode)
    _apply_change(state, "列转行",
                  f"column={column}; delimiter={transform.delimiter_name(delimiter)}; "
                  f"connector={connector!r}; prefix={prefix!r}; suffix={suffix!r}; quote={quote_mode}",
                  new_df)


def op_enum_mapping(state):
    if not _require_data(state):
        return
    column = ask_column("请选择要替换的字段: ", state.df)
    if column is None:
        return
    path = ask_path("请输入映射表路径(.csv/.xlsx/.xls，第1列原值，第2列新值): ",
                    suffixes=(".csv", ".xlsx", ".xls"))
    mapping = dp.load_mapping_file(path)
    print(f"已读取映射表，共 {len(mapping)} 条映射。")
    _add_rule(state, "枚举值替换", f"column={column}; mapping_file={path}",
              {"type": "mapping", "column": column, "mapping": mapping})


def op_numeric_format(state):
    if not _require_data(state):
        return
    column = ask_column("请选择数值字段: ", state.df, numeric_only=True)
    if column is None:
        return
    label = ask_choice("请选择格式化方式: ", list(NUMERIC_OPTIONS))
    decimals = ask_int("请输入小数位数 (默认 2): ", default=2, min_value=0, max_value=15)
    mode = NUMERIC_OPTIONS[label]
    _add_rule(state, "数值格式化", f"column={column}; mode={mode}; decimals={decimals}",
              {"type": "numeric", "column": column, "mode": mode, "decimals": decimals})


def op_date_format(state):
    if not _require_data(state):
        return
    column = ask_column("请选择日期字段: ", state.df)
    if column is None:
        return
    label = ask_choice("请选择日期格式: ", list(DATE_OPTIONS))
    date_format = DATE_OPTIONS[label]
    if date_format is None:
        date_format = ask_text("请输入自定义日期格式(如 %Y/%m/%d): ")
    _add_rule(state, "日期标准化", f"column={column}; format={date_format}",
              {"type": "date", "column": column, "date_format": date_format})


def op_string_format(state):
    if not _require_data(state):
        return
    column = ask_column("请选择字符串字段: ", state.df)
    if column is None:
        return
    label = ask_choice("请选择字符串处理模式: ", list(STRING_OPTIONS))
    mode = STRING_OPTIONS[label]
    _add_rule(state, "字符串处理", f"column={column}; mode={mode}",
              {"type": "string", "column": column, "mode": mode})


def op_show_rules(state):
    if not state.format_rules:
        print("当前没有已配置的格式化规则。")
        return
    for number, rule in enumerate(state.format_rules, 1):
        print(f"  {number}. {dp.describe_rule(rule)}")


def op_clear_rules(state):
    state.format_rules = []
    state.split_parts = None
    _record(state, "清除格式化规则", "")
    print("已清除全部格式化规则。")


# ---------------------------------------------------------------- 数据内容清洗

def menu_clean(state):
    run_submenu("数据内容清洗", [
        ("缺失值统计", op_missing_stats),
        ("删除缺失值", op_delete_missing),
        ("填充缺失值", op_fill_missing),
        ("IQR 异常值检测", op_iqr_detect),
        ("Z-score 标准化", op_zscore),
        ("异常值处理（标记/替换）", op_outlier_handle),
    ], state)


def op_missing_stats(state):
    if not _require_data(state):
        return
    stats = dp.missing_statistics(state.df)
    print("按字段统计：")
    print(stats["fields"].to_string(index=False))
    print(f"存在缺失值的记录数：{stats['missing_records']}"
          f"（占比 {stats['missing_record_ratio']:.2%}）")
    print(f"缺失单元格总数：{stats['total_missing_cells']}")


def op_delete_missing(state):
    if not _require_data(state):
        return
    df = state.df
    mode = ask_choice("请选择删除方式: ", ["删除任一字段存在缺失值的记录", "仅根据指定字段删除缺失记录"])
    columns = None
    if mode.startswith("仅"):
        columns = ask_columns("请选择用于判断缺失的字段(逗号分隔): ", df)
        if columns is None:
            return
    new_df = dp.delete_missing_rows(df, columns)
    removed = len(df) - len(new_df)
    _apply_change(state, "删除缺失值", f"mode={mode}; columns={columns}; removed={removed}", new_df)


def op_fill_missing(state):
    if not _require_data(state):
        return
    column = ask_column("请选择要填充的字段: ", state.df)
    if column is None:
        return
    label = ask_choice("请选择填充方式: ", list(FILL_OPTIONS))
    method = FILL_OPTIONS[label]
    new_df = dp.handle_missing_values_fill(state.df, column, method)
    _apply_change(state, "填充缺失值", f"column={column}; method={method}", new_df)


def op_iqr_detect(state):
    if not _require_data(state):
        return
    df = state.df
    column = ask_column("请选择数值字段: ", df, numeric_only=True)
    if column is None:
        return
    _, _, low, high = analysis.iqr_bounds(df[column])
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"IQR 下界={low:.4f}，上界={high:.4f}")
    ratio = len(outliers) / len(df) if len(df) else 0.0
    print(f"检测到异常值 {len(outliers)} 条（占比 {ratio:.2%}）")
    if len(outliers):
        print(outliers.head(state.preview_rows).to_string())
    _record(state, "IQR异常值检测", f"column={column}; outliers={len(outliers)}")


def op_zscore(state):
    if not _require_data(state):
        return
    df = state.df
    column = ask_column("请选择数值字段: ", df, numeric_only=True)
    if column is None:
        return
    threshold = ask_float("请输入 Z-score 阈值 (默认 3.0): ", default=3.0, min_value=0.1, max_value=20)
    count = int(analysis.zscore_outlier_mask(df, column, threshold).sum())
    print(f"超出阈值 ±{threshold} 的记录数：{count}")
    new_df = analysis.zscore_normalize(df, column)
    _apply_change(state, "Z-score标准化", f"column={column}; threshold={threshold}; beyond={count}", new_df)


def op_outlier_handle(state):
    if not _require_data(state):
        return
    df = state.df
    column = ask_column("请选择数值字段: ", df, numeric_only=True)
    if column is None:
        return
    method_label = ask_choice("请选择异常值检测方法: ", ["IQR", "Z-score"])
    method = "iqr" if method_label == "IQR" else "zscore"
    threshold = 3.0
    if method == "zscore":
        threshold = ask_float("请输入 Z-score 阈值 (默认 3.0): ", default=3.0, min_value=0.1, max_value=20)
    action_label = ask_choice("请选择处理方式: ", ["标记异常值（新增标记列）", "替换为边界值"])
    action = "mark" if action_label.startswith("标记") else "replace"
    new_df = analysis.handle_outliers(df, column, method=method, action=action, threshold=threshold)
    _apply_change(state, "异常值处理",
                  f"column={column}; method={method}; action={action}; threshold={threshold}", new_df)


# ---------------------------------------------------------------- 统计分析

def menu_stats(state):
    run_submenu("统计分析", [
        ("描述性统计", op_descriptive),
        ("频数分布表（分箱）", op_frequency),
        ("相关系数矩阵", op_correlation),
    ], state)


def op_descriptive(state):
    if not _require_data(state):
        return
    column = ask_column("请选择字段: ", state.df)
    if column is None:
        return
    stats = analysis.get_descriptive_stats(state.df, column)
    if "quartiles" in stats:
        print(f"字段 {column} 描述性统计（数值型）：")
        print(f"  均值:       {stats['mean']:.4f}")
        print(f"  中位数:     {stats['median']:.4f}")
        print(f"  标准差(样本): {stats['std']:.4f}")
        print(f"  极差:       {stats['range']:.4f}")
        print(f"  25% 分位数: {stats['quartiles']['25%']:.4f}")
        print(f"  75% 分位数: {stats['quartiles']['75%']:.4f}")
    else:
        print(f"字段 {column} 描述性统计（分类型）：")
        print(f"  唯一值数量: {stats['unique_count']}")
        print(f"  众数: {'、'.join(stats['mode'])}")
        table = pd.DataFrame({"频数": stats["counts"], "频率": stats["frequencies"]})
        table.index.name = column
        print(table.to_string())
    _record(state, "描述性统计", f"column={column}")


def op_frequency(state):
    if not _require_data(state):
        return
    column = ask_column("请选择数值字段: ", state.df, numeric_only=True)
    if column is None:
        return
    label = ask_choice("请选择分箱方法: ", ["等宽分箱", "等频分箱"])
    method = "equal_width" if label == "等宽分箱" else "equal_frequency"
    bins = ask_int("请输入分箱数 (默认 10): ", default=10, min_value=1, max_value=1000)
    table = analysis.frequency_distribution(state.df, column, method=method, bins=bins)
    print(table.to_string(index=False))
    _record(state, "频数分布", f"column={column}; method={method}; bins={bins}")


def op_correlation(state):
    if not _require_data(state):
        return
    columns = ask_columns("请选择至少两个数值字段(逗号分隔): ", state.df,
                          numeric_only=True, min_count=2)
    if columns is None:
        return
    label = ask_choice("请选择相关系数方法: ", ["Pearson", "Spearman"])
    method = label.lower()
    matrix = analysis.correlation(state.df, columns, method=method)
    print(matrix.round(4).to_string())
    _record(state, "相关系数", f"columns={columns}; method={method}")


# ---------------------------------------------------------------- 数据拆分与导出

def menu_export(state):
    run_submenu("数据拆分与导出", [
        ("按字段拆分并预览工作表名称", op_split_preview),
        ("导出拆分结果为 Excel（多工作表）", op_export_excel),
        ("批量导出拆分结果为 CSV", op_export_csv_batch),
        ("导出当前数据为 Excel", op_export_current_excel),
        ("导出当前数据为 CSV", op_export_current_csv),
    ], state)


def _do_split(state):
    field = ask_column("请选择拆分字段(建议选择分类型字段): ", state.df)
    if field is None:
        return False
    state.split_parts = exporter.split_by_field(state.df, field)
    state.split_field = field
    _record(state, "数据拆分", f"field={field}; parts={len(state.split_parts)}")
    print(f"已按字段 {field} 拆分为 {len(state.split_parts)} 组。")
    return True


def _export_formatter(state):
    if not state.format_rules:
        return None
    if not ask_yes_no("导出前是否应用已配置的格式化规则?", default=True):
        return None
    rules = list(state.format_rules)
    return lambda sub: dp.apply_formatting_rules(sub, rules)


def op_split_preview(state):
    if not _require_data(state):
        return
    if not _do_split(state):
        return
    rows = exporter.check_split_values(state.split_parts)
    print(pd.DataFrame(rows).to_string(index=False))
    if any(r["是否修改"] == "是" for r in rows):
        print("提示：部分取值包含非法字符或超长，已自动转换为合法工作表名称。")


def op_export_excel(state):
    if not _require_data(state):
        return
    if state.split_parts is None and not _do_split(state):
        return
    formatter = _export_formatter(state)
    default_path = os.path.join(OUTPUT_DIR, f"split_{_timestamp()}.xlsx")
    path = ask_text(f"请输入导出文件路径 (默认 {default_path}): ", default=default_path)
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    path = os.path.abspath(path)
    exporter.export_split_excel(state.split_parts, path, formatter=formatter)
    _record(state, "导出Excel", f"path={path}; field={state.split_field}; formatted={formatter is not None}")
    print(f"已导出 Excel 文件：{path}")


def op_export_csv_batch(state):
    if not _require_data(state):
        return
    if state.split_parts is None and not _do_split(state):
        return
    formatter = _export_formatter(state)
    sep_label = ask_choice("请选择 CSV 分隔符: ", list(SEP_OPTIONS))
    encoding = ask_choice("请选择文件编码: ", ENCODING_OPTIONS)
    default_dir = os.path.join(OUTPUT_DIR, f"csv_{_timestamp()}")
    directory = os.path.abspath(ask_text(f"请输入导出目录 (默认 {default_dir}): ", default=default_dir))
    paths = exporter.export_split_csv(state.split_parts, directory, sep=SEP_OPTIONS[sep_label],
                                      encoding=encoding, formatter=formatter)
    _record(state, "批量导出CSV", f"directory={directory}; files={len(paths)}; encoding={encoding}")
    print(f"已导出 {len(paths)} 个 CSV 文件到：{directory}")


def op_export_current_excel(state):
    if not _require_data(state):
        return
    formatter = _export_formatter(state)
    default_path = os.path.join(OUTPUT_DIR, f"data_{_timestamp()}.xlsx")
    path = ask_text(f"请输入导出文件路径 (默认 {default_path}): ", default=default_path)
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    path = os.path.abspath(path)
    parts = {str(state.current_name or "Sheet1"): state.df}
    exporter.export_split_excel(parts, path, formatter=formatter)
    _record(state, "导出当前数据Excel", f"path={path}; formatted={formatter is not None}")
    print(f"已导出 Excel 文件：{path}")


def op_export_current_csv(state):
    if not _require_data(state):
        return
    formatter = _export_formatter(state)
    sep_label = ask_choice("请选择 CSV 分隔符: ", list(SEP_OPTIONS))
    encoding = ask_choice("请选择文件编码: ", ENCODING_OPTIONS)
    default_path = os.path.join(OUTPUT_DIR, f"data_{_timestamp()}.csv")
    path = ask_text(f"请输入导出文件路径 (默认 {default_path}): ", default=default_path)
    if not path.lower().endswith(".csv"):
        path += ".csv"
    data = formatter(state.df) if formatter else state.df
    exporter.export_dataframe_csv(data, os.path.abspath(path), sep=SEP_OPTIONS[sep_label], encoding=encoding)
    _record(state, "导出当前数据CSV", f"path={path}; formatted={formatter is not None}")
    print(f"已导出 CSV 文件：{os.path.abspath(path)}")


# ---------------------------------------------------------------- 操作历史

def menu_history(state):
    run_submenu("操作历史", [
        ("查看操作历史", op_view_history),
        ("保存当前结果为快照", op_save_snapshot),
        ("查看某条记录的快照内容", op_show_snapshot),
        ("保存历史记录到 JSON", op_save_history),
        ("从 JSON 加载历史记录", op_load_history),
    ], state)


def op_view_history(state):
    if not len(state.history):
        print("暂无操作记录。")
        return
    for line in state.history.format_lines():
        print(line)


def op_save_snapshot(state):
    if not _require_data(state):
        return
    content = state.df.to_csv(index=False)
    record = _record(state, "保存结果快照",
                     f"sheet={state.current_name}; rows={len(state.df)}", content)
    number = len(state.history)
    path = state.history.save_snapshot(number, OUTPUT_DIR)
    print(f"快照已保存：{path}")
    print(f"记录编号：{number}，操作：{record.operation_name}")


def op_show_snapshot(state):
    if not len(state.history):
        print("暂无操作记录。")
        return
    number = ask_int("请输入记录编号: ", min_value=1, max_value=len(state.history))
    record = state.history.get(number)
    print(f"[{record.timestamp}] {record.operation_name} | 参数: {record.parameters}")
    if record.saved_file_path:
        print(f"快照文件：{record.saved_file_path}")
    if record.content:
        lines = record.content.splitlines()
        print("\n".join(lines[:30]))
        if len(lines) > 30:
            print(f"... 共 {len(lines)} 行，仅显示前 30 行")
    else:
        print("该记录没有结果内容。")


def op_save_history(state):
    default_path = os.path.join(OUTPUT_DIR, f"history_{state.history.session_id}.json")
    path = ask_text(f"请输入保存路径 (默认 {default_path}): ", default=default_path)
    if not path.lower().endswith(".json"):
        path += ".json"
    state.history.save_to_json(os.path.abspath(path))
    print(f"已保存 {len(state.history)} 条历史记录到：{os.path.abspath(path)}")


def op_load_history(state):
    from utils import ask_path as _ask_path
    path = _ask_path("请输入历史记录 JSON 文件路径: ", suffixes=(".json",))
    state.history = OperationHistory.load_from_json(path)
    print(f"已加载 {len(state.history)} 条历史记录。")
    op_view_history(state)


# ---------------------------------------------------------------- 主菜单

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
    for number, (label, _) in enumerate(MAIN_MENU, 1):
        print(f"  {number}. {label}")
    print("  0. 退出程序")
    print("  提示：子菜单中输入 b 返回主菜单，输入 #编号 直接切换功能")


def run():
    state = AppState()
    pending = None
    print("欢迎使用命令行数据预处理与分析工具。")
    while True:
        try:
            if pending is not None:
                index = pending
                pending = None
            else:
                _print_main_menu()
                index = ask_int("请输入功能编号: ", min_value=0, max_value=len(MAIN_MENU))
            if index == 0:
                print("感谢使用，再见！")
                return
            MAIN_MENU[index - 1][1](state)
        except BackToMain:
            continue
        except SwitchFunction as exc:
            if 1 <= exc.target <= len(MAIN_MENU):
                pending = exc.target
            else:
                print_error("功能编号不存在。")
        except EOFError:
            print("\n输入结束，程序退出。")
            return
        except Exception as exc:
            print(f"操作失败：{exc}")
