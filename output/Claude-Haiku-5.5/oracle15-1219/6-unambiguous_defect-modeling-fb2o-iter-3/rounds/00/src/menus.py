"""命令行交互菜单与各功能流程的实现。"""
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

import analysis
import data_import as di
import data_processor as dp
import exporter
from history import OperationHistory
from validators import (
    NavigateSignal, parse_column_selection, prompt_float, prompt_index, prompt_int,
    prompt_path, prompt_text, prompt_yes_no,
)

DATA_TYPE_LABELS = {"numerical": "数值", "categorical": "分类", "date": "日期"}

DELIMITER_OPTIONS = [("自动识别", None), ("逗号 ,", ","), ("分号 ;", ";"),
                     ("空格", " "), ("Tab 制表符", "\t")]
QUALIFIER_OPTIONS = [("无", "none"), ('双引号 "', "double"), ("单引号 '", "single"),
                     ("反引号 `", "backtick")]
NUMBER_FORMAT_OPTIONS = [("普通小数", "fixed"), ("百分比", "percent"), ("科学计数法", "scientific")]
DATE_FORMAT_OPTIONS = [("ISO 8601 日期 (YYYY-MM-DD)", "ISO"),
                       ("ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)", "ISO_DATETIME"),
                       ("自定义格式", "custom")]
STRING_MODE_OPTIONS = [("转大写", "upper"), ("转小写", "lower"), ("首字母大写", "title"),
                       ("去除首尾空格", "strip"), ("去除所有空格", "remove_spaces"),
                       ("过滤特殊字符", "filter_special")]
STRING_MODE_WITH_NONE = [("不处理", "none")] + STRING_MODE_OPTIONS
MISSING_METHOD_OPTIONS = [("均值", "mean"), ("中位数", "median"), ("众数", "mode"),
                          ("填充为0", "zero"), ("前值填充", "ffill"), ("后值填充", "bfill"),
                          ("自定义常量", "constant")]
OUTLIER_ACTION_OPTIONS = [("标记异常值（新增标记列）", "mark"), ("截断为边界值", "clip"),
                          ("替换为空值", "nan"), ("删除异常记录", "remove")]
OUTLIER_METHOD_OPTIONS = [("IQR 四分位距算法", "iqr"), ("Z-score 阈值法", "zscore")]
BINNING_OPTIONS = [("等宽分箱", "equal_width"), ("等频分箱", "equal_frequency")]
CORRELATION_OPTIONS = [("Pearson", "pearson"), ("Spearman", "spearman")]
ROW_DELETE_OPTIONS = [("任一字段缺失即删除该记录", "any"), ("所有字段均缺失时才删除", "all")]
CSV_ENCODING_OPTIONS = [("UTF-8 带BOM（Excel 兼容）", "utf-8-sig"), ("UTF-8", "utf-8"),
                        ("GBK", "gbk")]
CSV_SEP_OPTIONS = [("逗号 ,", ","), ("分号 ;", ";"), ("Tab 制表符", "\t")]


@dataclass
class Session:
    """会话状态：已导入的数据文件、工作表、活动数据与历史管理器。"""
    history: OperationHistory
    data_file: Optional[di.DataFile] = None
    sheets: dict = field(default_factory=dict)
    all_sheet_names: list = field(default_factory=list)
    active_sheet: Optional[str] = None
    preview_rows: int = di.DEFAULT_PREVIEW_ROWS
    mapping: Optional[dict] = None

    @property
    def df(self):
        if self.active_sheet is None:
            return None
        return self.sheets.get(self.active_sheet)

    def set_working_data(self, df, name=None):
        if self.active_sheet is None:
            self.active_sheet = name or "历史快照"
        self.sheets[self.active_sheet] = df


# ---------------------------------------------------------------- 通用辅助

def _require(session):
    df = session.df
    if df is None:
        print("提示：当前没有可用数据，请先在“数据导入”中导入 Excel 文件。")
        return None
    return df


def _print_columns(df):
    print("可选字段：")
    for i, col in enumerate(df.columns, 1):
        print(f"  {i}. {col}")


def _choose(prompt, options):
    """展示选项列表并返回所选项的值。"""
    for i, (label, _) in enumerate(options, 1):
        print(f"  {i}. {label}")
    idx = prompt_index(prompt, len(options), allow_zero=False)
    return options[idx - 1][1]


def _ask_columns(df, prompt, multiple=True, allow_all=False, numeric=False):
    """读取字段选择（支持编号/名称），失败时反复提示直到输入合法。"""
    while True:
        raw = prompt_text(prompt)
        if raw == "" and allow_all:
            cols = list(df.columns)
        else:
            try:
                cols = parse_column_selection(raw, df.columns, multiple)
            except ValueError as exc:
                print(f"输入无效：{exc}")
                continue
            cols = cols if multiple else [cols]
        if numeric:
            bad = [c for c in cols if not pd.api.types.is_numeric_dtype(df[c])]
            if bad:
                print(f"输入无效：以下字段不是数值字段：{'、'.join(map(str, bad))}")
                continue
        return cols


def _ask_custom_date_format():
    while True:
        fmt = prompt_text("请输入自定义日期格式（如 %Y/%m/%d）: ", allow_empty=False)
        try:
            pd.Timestamp(2024, 1, 2).strftime(fmt)
            return fmt
        except ValueError:
            print("输入无效：日期格式不合法，请重新输入。")


def _finish(session, operation, params, result):
    """统一的结果展示、应用与历史记录流程。"""
    print("\n结果预览：")
    print(result.head(session.preview_rows).to_string())
    print(f"结果共 {len(result)} 行，{result.shape[1]} 列。")
    if prompt_yes_no("是否将结果应用为当前工作表数据？(y/n，默认 n): ", default=False):
        session.set_working_data(result)
        print("已应用到当前工作表。")
    session.history.record(operation, params, result)
    print("操作已记录到历史。")


# ---------------------------------------------------------------- 数据导入

def _ask_sheet_list(names):
    while True:
        raw = prompt_text("请输入工作表编号（多个用逗号分隔，如 1,3）: ", allow_empty=False)
        tokens = [t.strip() for t in raw.replace("，", ",").split(",") if t.strip()]
        if not tokens or not all(t.isdigit() and 1 <= int(t) <= len(names) for t in tokens):
            print("输入无效，请输入有效的工作表编号。")
            continue
        selected = []
        for token in tokens:
            name = names[int(token) - 1]
            if name not in selected:
                selected.append(name)
        return selected


def action_import(session):
    path = prompt_path("请输入 Excel 文件路径（.xlsx/.xls）: ")
    names = di.list_sheet_names(path)
    print(f"该文件共包含 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    mode = _choose("请选择导入方式:", [("导入单个工作表", "single"),
                                       ("导入多个工作表", "multi"),
                                       ("导入全部工作表", "all")])
    if mode == "single":
        idx = prompt_index("请输入工作表编号: ", len(names), allow_zero=False)
        selected = [names[idx - 1]]
    elif mode == "multi":
        selected = _ask_sheet_list(names)
    else:
        selected = list(names)
    data_file, sheets = di.import_excel(path, selected)
    session.data_file = data_file
    session.sheets = sheets
    session.all_sheet_names = names
    session.active_sheet = selected[0]
    print(f"导入成功：共导入 {len(sheets)} 个工作表，活动工作表为“{selected[0]}”。")
    session.history.record("数据导入", {"file": path, "sheets": selected})


def action_metadata(session):
    df = _require(session)
    if df is None:
        return
    ws = di.build_worksheet(session.active_sheet, df)
    print(f"\n文件：{session.data_file.file_path}")
    print(f"工作表总数：{session.data_file.sheet_count}")
    print(f"当前工作表：{ws.name} | 行数：{ws.row_count} | 列数：{ws.column_count}")
    metas = di.get_field_metadata(df)
    table = pd.DataFrame([{
        "字段名": m.name,
        "数据类型": DATA_TYPE_LABELS.get(m.data_type, m.data_type),
        "缺失率": f"{m.missing_rate:.2%}",
    } for m in metas])
    print(table.to_string(index=False))


def action_preview(session):
    df = _require(session)
    if df is None:
        return
    rows = prompt_int(f"请输入预览行数（默认 {session.preview_rows}，范围 1-1000）: ",
                      default=session.preview_rows, min_value=1, max_value=1000)
    session.preview_rows = rows
    print(df.head(rows).to_string())


def action_switch_sheet(session):
    if session.data_file is None:
        print("提示：请先导入数据文件。")
        return
    names = list(session.sheets.keys())
    print("已导入的工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    idx = prompt_index("请选择活动工作表编号: ", len(names), allow_zero=False)
    session.active_sheet = names[idx - 1]
    print(f"当前活动工作表已切换为“{session.active_sheet}”。")


# ---------------------------------------------------------------- 数据格式操作

def action_row_to_column(session):
    df = _require(session)
    if df is None:
        return
    _print_columns(df)
    key = _ask_columns(df, "请输入聚合关键字段（编号或名称）: ", multiple=False)[0]
    values = _ask_columns(df, "请输入需要聚合的值字段（多个用逗号分隔）: ", multiple=True)
    connector = prompt_text("请输入连接符（默认 \", \"，可输入空格）: ", default=", ",
                            keep_spaces=True)
    prefix = prompt_text("请输入前缀文本（可留空）: ", default="", keep_spaces=True)
    suffix = prompt_text("请输入后缀文本（可留空）: ", default="", keep_spaces=True)
    result = dp.row_to_column(df, key, values, connector, prefix, suffix)
    _finish(session, "行转列", {"key": key, "values": values, "connector": connector,
                                "prefix": prefix, "suffix": suffix}, result)


def action_column_to_row(session):
    df = _require(session)
    if df is None:
        return
    _print_columns(df)
    column = _ask_columns(df, "请输入需要拆分的字段（编号或名称）: ", multiple=False)[0]
    print("请选择分隔符：")
    delimiter = _choose("请选择分隔符: ", DELIMITER_OPTIONS)
    print("请选择文本标记方式：")
    qualifier = _choose("请选择文本标记方式: ", QUALIFIER_OPTIONS)
    prefix = prompt_text("请输入前缀文本（可留空）: ", default="", keep_spaces=True)
    connector = prompt_text("请输入中间连接符（可留空）: ", default="", keep_spaces=True)
    suffix = prompt_text("请输入后缀文本（可留空）: ", default="", keep_spaces=True)
    result = dp.column_to_row(df, column, delimiter, qualifier, prefix, connector, suffix)
    _finish(session, "列转行", {"column": column, "delimiter": delimiter,
                                "text_qualifier": qualifier, "prefix": prefix,
                                "connector": connector, "suffix": suffix}, result)


def action_map_enum(session):
    df = _require(session)
    if df is None:
        return
    path = prompt_path("请输入映射文件路径（csv/xlsx/xls，第一列原值、第二列替换值）: ",
                       extensions=(".csv", ".xlsx", ".xls"))
    mapping = dp.load_mapping_file(path)
    session.mapping = mapping
    print(f"已加载映射关系 {len(mapping)} 条。")
    _print_columns(df)
    column = _ask_columns(df, "请输入需要替换枚举值的字段: ", multiple=False)[0]
    result = dp.map_enum_values(df, column, mapping)
    _finish(session, "枚举值替换", {"mapping_file": path, "column": column}, result)


def action_format_number(session):
    df = _require(session)
    if df is None:
        return
    _print_columns(df)
    columns = _ask_columns(df, "请输入需要格式化的数值字段（多个用逗号分隔）: ",
                           multiple=True, numeric=True)
    decimals = prompt_int("请输入小数位数（0-10，默认 2）: ", default=2, min_value=0, max_value=10)
    number_format = _choose("请选择数值格式:", NUMBER_FORMAT_OPTIONS)
    result = dp.format_numbers(df, columns, decimals, number_format)
    _finish(session, "数值格式化", {"columns": columns, "decimal_places": decimals,
                                    "number_format": number_format}, result)


def action_format_date(session):
    df = _require(session)
    if df is None:
        return
    _print_columns(df)
    columns = _ask_columns(df, "请输入需要标准化的日期字段（多个用逗号分隔）: ", multiple=True)
    date_format = _choose("请选择日期格式:", DATE_FORMAT_OPTIONS)
    if date_format == "custom":
        date_format = _ask_custom_date_format()
    result = dp.standardize_dates(df, columns, date_format)
    _finish(session, "日期标准化", {"columns": columns, "date_format": date_format}, result)


def action_format_string(session):
    df = _require(session)
    if df is None:
        return
    _print_columns(df)
    columns = _ask_columns(df, "请输入需要处理的字段（多个用逗号分隔）: ", multiple=True)
    mode = _choose("请选择字符串处理方式:", STRING_MODE_OPTIONS)
    result = dp.process_strings(df, columns, mode)
    _finish(session, "字符串处理", {"columns": columns, "mode": mode}, result)


# ---------------------------------------------------------------- 数据内容清洗

def action_missing_stats(session):
    df = _require(session)
    if df is None:
        return
    by_field, by_record = dp.missing_statistics(df)
    print("\n按字段统计：")
    print(by_field.to_string(index=False))
    affected = by_record[by_record["缺失字段数"] > 0]
    print(f"\n按记录统计：共 {len(affected)} 条记录存在缺失值（显示前 20 条）")
    print(affected.head(20).to_string(index=False))
    session.history.record("缺失值统计", {"rows": len(df)}, by_field)


def action_delete_missing(session):
    df = _require(session)
    if df is None:
        return
    how = _choose("请选择删除规则:", ROW_DELETE_OPTIONS)
    _print_columns(df)
    subset = _ask_columns(df, "请输入参与判断的字段（多个用逗号分隔，回车表示全部字段）: ",
                          multiple=True, allow_all=True)
    result = dp.delete_missing(df, how, subset)
    print(f"删除前 {len(df)} 行，删除后 {len(result)} 行。")
    _finish(session, "删除缺失值", {"how": how, "subset": subset}, result)


def action_fill_missing(session):
    df = _require(session)
    if df is None:
        return
    _print_columns(df)
    column = _ask_columns(df, "请输入需要填充的字段（编号或名称）: ", multiple=False)[0]
    method = _choose("请选择填充方式:", MISSING_METHOD_OPTIONS)
    if method == "constant":
        value = prompt_text("请输入填充常量: ", allow_empty=False)
        method = f"constant:{value}"
    result = dp.handle_missing_values_fill(df, column, method)
    print(f"填充后该字段剩余缺失值：{int(result[column].isna().sum())} 个")
    _finish(session, "填充缺失值", {"column": column, "method": method}, result)


def action_iqr_detect(session):
    df = _require(session)
    if df is None:
        return
    _print_columns(df)
    column = _ask_columns(df, "请输入需要检测的数值字段: ", multiple=False, numeric=True)[0]
    multiplier = prompt_float("请输入 IQR 倍数（默认 1.5）: ", default=1.5, min_value=0.1)
    outliers = analysis.detect_outliers_iqr(df, column, multiplier)
    print(f"检测到异常值 {len(outliers)} 条。")
    if len(outliers):
        print(outliers.head(session.preview_rows).to_string())
    session.history.record("IQR异常值检测", {"column": column, "multiplier": multiplier},
                           outliers if len(outliers) else None)


def action_outlier_handle(session):
    df = _require(session)
    if df is None:
        return
    _print_columns(df)
    column = _ask_columns(df, "请输入需要处理的数值字段: ", multiple=False, numeric=True)[0]
    method = _choose("请选择异常值检测方法:", OUTLIER_METHOD_OPTIONS)
    multiplier = 1.5
    threshold = 3.0
    if method == "iqr":
        multiplier = prompt_float("请输入 IQR 倍数（默认 1.5）: ", default=1.5, min_value=0.1)
    else:
        threshold = prompt_float("请输入 Z-score 阈值（默认 3.0）: ", default=3.0, min_value=0.1)
    action = _choose("请选择异常值处理方式:", OUTLIER_ACTION_OPTIONS)
    result = analysis.handle_outliers(df, column, method, action, multiplier, threshold)
    _finish(session, "异常值处理", {"column": column, "method": method, "action": action,
                                    "iqr_multiplier": multiplier, "z_threshold": threshold},
            result)


def action_zscore(session):
    df = _require(session)
    if df is None:
        return
    _print_columns(df)
    column = _ask_columns(df, "请输入需要标准化的数值字段: ", multiple=False, numeric=True)[0]
    result = df.copy()
    result[f"{column}_zscore"] = analysis.zscore_normalize(df, column).values
    _finish(session, "Z-score标准化", {"column": column}, result)


# ---------------------------------------------------------------- 统计分析

def _flatten_stats(column, stats):
    rows = []
    if "mean" in stats:
        rows += [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差(样本)", stats["std"]),
            ("极差", stats["range"]),
            ("25%分位数(Q1)", stats["quartiles"]["25%"]),
            ("75%分位数(Q3)", stats["quartiles"]["75%"]),
        ]
    else:
        rows.append(("唯一值数量", stats["unique_count"]))
        rows.append(("众数", "、".join(stats["mode"])))
        for value, count in stats["counts"].items():
            rows.append((f"取值[{value}]频数", count))
            rows.append((f"取值[{value}]频率", round(stats["frequencies"][value], 4)))
    return [{"字段": column, "指标": k, "值": v} for k, v in rows]


def action_descriptive(session):
    df = _require(session)
    if df is None:
        return
    _print_columns(df)
    columns = _ask_columns(df, "请输入需要统计的字段（多个用逗号分隔，回车表示全部字段）: ",
                           multiple=True, allow_all=True)
    rows = []
    for column in columns:
        rows.extend(_flatten_stats(column, analysis.get_descriptive_stats(df, column)))
    table = pd.DataFrame(rows)
    print(table.to_string(index=False))
    session.history.record("描述性统计", {"columns": columns}, table)


def action_distribution(session):
    df = _require(session)
    if df is None:
        return
    _print_columns(df)
    column = _ask_columns(df, "请输入需要分析分布的数值字段: ", multiple=False, numeric=True)[0]
    method = _choose("请选择分箱方式:", BINNING_OPTIONS)
    bins = prompt_int("请输入分箱数（2-100，默认 10）: ", default=10, min_value=2, max_value=100)
    table = analysis.frequency_distribution(df, column, method, bins)
    print(table.to_string(index=False))
    session.history.record("频数分布", {"column": column, "method": method, "bins": bins}, table)


def action_correlation(session):
    df = _require(session)
    if df is None:
        return
    _print_columns(df)
    columns = _ask_columns(df, "请输入需要计算相关系数的数值字段（至少两个，逗号分隔）: ",
                           multiple=True, numeric=True)
    if len(columns) < 2:
        raise ValueError("相关系数分析至少需要两个数值字段。")
    method = _choose("请选择相关系数方法:", CORRELATION_OPTIONS)
    corr = analysis.correlation_matrix(df, columns, method)
    print(corr.round(4).to_string())
    snapshot = corr.reset_index().rename(columns={"index": "字段"})
    session.history.record("相关系数分析", {"columns": columns, "method": method}, snapshot)


# ---------------------------------------------------------------- 数据拆分与导出

def _ask_split(df):
    _print_columns(df)
    column = _ask_columns(df, "请选择拆分依据字段（分类字段编号或名称）: ", multiple=False)[0]
    groups = exporter.split_by_field(df, column)
    print(f"按字段“{column}”共拆分为 {len(groups)} 组。")
    return column, groups


def _ask_formatting_rule(session):
    if not prompt_yes_no("是否应用数据格式化规则？(y/n，默认 n): ", default=False):
        return None, None
    decimals = prompt_int("请输入小数位数（0-10，默认 2）: ", default=2, min_value=0, max_value=10)
    number_format = _choose("请选择数值格式:", NUMBER_FORMAT_OPTIONS)
    date_format = _choose("请选择日期格式:", DATE_FORMAT_OPTIONS)
    if date_format == "custom":
        date_format = _ask_custom_date_format()
    string_mode = _choose("请选择字符串处理方式:", STRING_MODE_WITH_NONE)
    mapping = None
    if session.mapping and prompt_yes_no("是否应用已加载的枚举值映射？(y/n，默认 n): ",
                                         default=False):
        mapping = session.mapping
    rule = dp.FormattingRule(decimal_places=decimals, number_format=number_format,
                             date_format=date_format, string_processing_mode=string_mode)
    return rule, mapping


def action_split_preview(session):
    df = _require(session)
    if df is None:
        return
    column, groups = _ask_split(df)
    table = pd.DataFrame([{"取值": k, "记录数": len(v)} for k, v in groups.items()])
    print(table.to_string(index=False))
    session.history.record("拆分预览", {"column": column, "groups": len(groups)}, table)


def action_export_excel(session):
    df = _require(session)
    if df is None:
        return
    column, groups = _ask_split(df)
    single = prompt_yes_no("是否合并为一个 Excel 文件的多个工作表？(y/n，默认 n 表示每个取值输出独立文件): ",
                           default=False)
    out_dir = prompt_text("请输入输出目录（默认 output）: ", default="output")
    rule, mapping = _ask_formatting_rule(session)
    base_name = f"{session.active_sheet}_按{column}拆分"
    exports = exporter.export_split_excel(groups, out_dir, base_name, rule, mapping, single)
    print(f"导出完成，共生成 {len(exports)} 个工作表/文件：")
    for item in exports:
        print(f"  {item.file_path} | 工作表：{item.sheet_name}")
    session.history.record("拆分导出Excel", {"column": column, "single_workbook": single,
                                              "output_dir": out_dir,
                                              "files": [e.file_path for e in exports]})


def action_export_csv(session):
    df = _require(session)
    if df is None:
        return
    column, groups = _ask_split(df)
    out_dir = prompt_text("请输入输出目录（默认 output）: ", default="output")
    encoding = _choose("请选择 CSV 编码:", CSV_ENCODING_OPTIONS)
    sep = _choose("请选择 CSV 分隔符:", CSV_SEP_OPTIONS)
    rule, mapping = _ask_formatting_rule(session)
    base_name = f"{session.active_sheet}_按{column}拆分"
    exports = exporter.export_split_csv(groups, out_dir, base_name, rule, mapping, encoding, sep)
    print(f"导出完成，共生成 {len(exports)} 个 CSV 文件：")
    for item in exports:
        print(f"  {item.file_path}")
    session.history.record("拆分导出CSV", {"column": column, "output_dir": out_dir,
                                            "encoding": encoding, "sep": sep,
                                            "files": [e.file_path for e in exports]})


# ---------------------------------------------------------------- 操作历史

def action_view_history(session):
    entries = session.history.entries
    if not entries:
        print("暂无历史记录。")
        return
    table = pd.DataFrame([{
        "序号": i,
        "操作类型": e.operation_type,
        "时间": e.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
        "参数": e.parameters,
        "结果快照": "有" if e.result_snapshot_path else "无",
    } for i, e in enumerate(entries, 1)])
    print(table.to_string(index=False))


def action_view_snapshot(session):
    entries = session.history.entries
    if not entries:
        print("暂无历史记录。")
        return
    idx = prompt_index("请输入要查看的历史序号: ", len(entries), allow_zero=False)
    df = session.history.load_snapshot(idx - 1)
    print(df.head(session.preview_rows).to_string())


def action_load_snapshot(session):
    entries = session.history.entries
    if not entries:
        print("暂无历史记录。")
        return
    idx = prompt_index("请输入要加载为当前数据的历史序号: ", len(entries), allow_zero=False)
    df = session.history.load_snapshot(idx - 1)
    print(df.head(session.preview_rows).to_string())
    if prompt_yes_no("是否将该快照设为当前工作数据？(y/n，默认 n): ", default=False):
        session.set_working_data(df, "历史快照")
        session.history.record("加载历史快照", {"history_index": idx})
        print("已加载为当前工作数据。")


def action_save_current(session):
    df = _require(session)
    if df is None:
        return
    name = prompt_text("请输入本次保存的说明名称（可留空）: ", default="手动保存")
    session.history.record("手动保存", {"name": name, "sheet": session.active_sheet}, df)
    print("当前数据已保存为历史快照。")


# ---------------------------------------------------------------- 菜单结构与运行

MODULES = [
    ("数据导入", [
        ("导入 Excel 文件（选择工作表）", action_import),
        ("查看元数据（字段名、数据类型、缺失率）", action_metadata),
        ("数据预览", action_preview),
        ("切换活动工作表", action_switch_sheet),
    ]),
    ("数据格式操作", [
        ("行转列（聚合）", action_row_to_column),
        ("列转行（按分隔符拆分）", action_column_to_row),
        ("枚举值替换（映射表）", action_map_enum),
        ("数值格式化", action_format_number),
        ("日期标准化", action_format_date),
        ("字符串处理", action_format_string),
    ]),
    ("数据内容清洗", [
        ("缺失值统计", action_missing_stats),
        ("删除缺失值", action_delete_missing),
        ("填充缺失值", action_fill_missing),
        ("IQR 异常值检测", action_iqr_detect),
        ("异常值处理（标记/截断/置空/删除）", action_outlier_handle),
        ("Z-score 标准化", action_zscore),
    ]),
    ("统计分析", [
        ("描述性统计", action_descriptive),
        ("频数分布（等宽/等频分箱）", action_distribution),
        ("相关系数分析", action_correlation),
    ]),
    ("数据拆分与导出", [
        ("按字段拆分预览", action_split_preview),
        ("拆分导出为 Excel", action_export_excel),
        ("批量导出为 CSV", action_export_csv),
    ]),
    ("操作历史记录", [
        ("查看历史记录", action_view_history),
        ("查看历史结果快照", action_view_snapshot),
        ("加载历史快照为当前数据", action_load_snapshot),
        ("保存当前数据为历史快照", action_save_current),
    ]),
]
HISTORY_MODULE_INDEX = 6


def _print_main_menu():
    print("\n===== 主菜单 =====")
    for i, (title, _) in enumerate(MODULES, 1):
        print(f"{i}. {title}")
    print("0. 退出程序")
    print("快捷指令：m 主菜单 | h 历史记录 | q 退出 | @编号 直接切换模块")


def run_submenu(title, options, session):
    """运行子菜单循环；选择 0 返回主菜单。"""
    while True:
        print(f"\n===== {title} =====")
        for i, (label, _) in enumerate(options, 1):
            print(f"{i}. {label}")
        print("0. 返回主菜单")
        print("快捷指令：m 主菜单 | h 历史记录 | q 退出 | @编号 直接切换模块")
        choice = prompt_index("请选择功能编号: ", len(options), allow_zero=True)
        if choice == 0:
            return
        handler = options[choice - 1][1]
        try:
            handler(session)
        except (NavigateSignal, EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # 将业务错误转换为中文提示，避免程序崩溃
            print(f"操作失败：{exc}")


def _run_module(session, index):
    title, options = MODULES[index - 1]
    run_submenu(title, options, session)


def run_app():
    """程序主循环：主菜单与子菜单之间可直接切换。"""
    session = Session(history=OperationHistory())
    print("欢迎使用命令行数据预处理与分析工具")
    target = None
    try:
        while True:
            try:
                if target is None:
                    _print_main_menu()
                    target = prompt_index("请选择功能编号（0 退出）: ", len(MODULES),
                                          allow_zero=True)
                    if target == 0:
                        break
                _run_module(session, target)
                target = None
            except NavigateSignal as signal:
                if signal.target == "quit":
                    break
                if signal.target == "main":
                    target = None
                elif signal.target == "history":
                    target = HISTORY_MODULE_INDEX
                else:
                    number = int(signal.target.split(":", 1)[1])
                    if 1 <= number <= len(MODULES):
                        target = number
                    else:
                        print("提示：无效的模块编号，已返回主菜单。")
                        target = None
    except (EOFError, KeyboardInterrupt):
        print("\n检测到输入中断，程序即将退出。")
    print("感谢使用，再见！")
