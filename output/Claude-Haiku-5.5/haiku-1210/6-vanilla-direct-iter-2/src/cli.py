"""交互式命令行界面：主菜单、子菜单与各功能的交互流程。"""

import pandas as pd

from analysis import (
    NUMERICAL,
    correlation_matrix,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
)
from data_io import get_metadata, list_sheet_names, load_worksheets
from data_processor.cleaning import (
    drop_missing_values,
    field_missing_stats,
    handle_missing_values_fill,
    handle_outliers,
    record_missing_stats,
    zscore_normalize,
)
from data_processor.formatting import (
    apply_format_rules,
    load_mapping_file,
)
from data_processor.transform import (
    detect_delimiter,
    row_to_column,
    split_column_to_rows,
)
from exporter import (
    export_csv_batch,
    export_excel,
    export_split_excel,
    split_by_field,
)
from history import HistoryManager
from validators import (
    ask_choice,
    ask_column,
    ask_columns,
    ask_directory,
    ask_file_path,
    ask_float,
    ask_int,
    ask_option,
    ask_sheet_selection,
    ask_text,
    ask_yes_no,
)


# ---------------------------------------------------------------------------
# 选项表：key -> (显示名称, 实际取值)
# ---------------------------------------------------------------------------
DELIMITER_OPTIONS = {
    "1": ("自动识别", None),
    "2": ("逗号 ,", ","),
    "3": ("分号 ;", ";"),
    "4": ("空格", " "),
    "5": ("制表符 Tab", "\t"),
}
QUOTE_OPTIONS = {
    "1": ("不加引号", "none"),
    "2": ("单引号 '", "single"),
    "3": ("双引号 \"", "double"),
}
DATE_FORMAT_OPTIONS = {
    "1": ("ISO 8601 (YYYY-MM-DD)", "%Y-%m-%d"),
    "2": ("YYYY/MM/DD", "%Y/%m/%d"),
    "3": ("YYYY年MM月DD日", "%Y年%m月%d日"),
    "4": ("自定义格式", None),
}
NUMERIC_MODE_OPTIONS = {
    "1": ("小数位格式", "decimal"),
    "2": ("百分比格式", "percent"),
    "3": ("科学计数法", "scientific"),
}
STRING_MODE_OPTIONS = {
    "1": ("转大写", "upper"),
    "2": ("转小写", "lower"),
    "3": ("首字母大写", "title"),
    "4": ("去除首尾空格", "strip"),
    "5": ("去除所有空格", "remove_spaces"),
    "6": ("过滤特殊字符", "filter_special"),
}
FILL_OPTIONS = {
    "1": ("均值填充", "mean"),
    "2": ("中位数填充", "median"),
    "3": ("众数填充", "mode"),
    "4": ("自定义值填充", "custom"),
}
DETECTOR_OPTIONS = {
    "1": ("IQR 四分位距法", "iqr"),
    "2": ("Z-score 法", "zscore"),
}
OUTLIER_METHOD_OPTIONS = {
    "1": ("标记异常值（新增标记列）", "mark"),
    "2": ("替换为空值", "nan"),
    "3": ("截断到边界值", "clip"),
    "4": ("替换为非异常值均值", "mean"),
    "5": ("替换为非异常值中位数", "median"),
}
FREQ_METHOD_OPTIONS = {
    "1": ("等宽分箱", "width"),
    "2": ("等频分箱", "frequency"),
}
CORR_METHOD_OPTIONS = {
    "1": ("Pearson 相关系数", "pearson"),
    "2": ("Spearman 秩相关系数", "spearman"),
}
CSV_DELIMITER_OPTIONS = {
    "1": ("逗号 ,", ","),
    "2": ("分号 ;", ";"),
    "3": ("制表符 Tab", "\t"),
    "4": ("竖线 |", "|"),
}
CSV_ENCODING_OPTIONS = {
    "1": ("utf-8-sig（Excel 兼容）", "utf-8-sig"),
    "2": ("utf-8", "utf-8"),
    "3": ("gbk", "gbk"),
}


def _choose(prompt, table):
    """根据选项表让用户选择，返回对应的实际取值。"""
    key = ask_choice(prompt, {k: v[0] for k, v in table.items()})
    return table[key][1]


class AppState:
    """保存命令行程序的运行状态。"""

    def __init__(self):
        self.file_path = None
        self.sheets = {}
        self.current_sheet = None
        self.history = HistoryManager()
        self.format_rules = []

    @property
    def df(self):
        if self.current_sheet is None:
            return None
        return self.sheets.get(self.current_sheet)

    def set_df(self, new_df):
        self.sheets[self.current_sheet] = new_df


def _need_data(state):
    if state.df is None:
        print("提示：请先在【数据导入】中导入数据。")
        return None
    return state.df


def _show_table(df, max_rows=20):
    if df is None or df.empty:
        print("（无数据）")
        return
    with pd.option_context("display.max_columns", None, "display.width", 200):
        print(df.head(max_rows).to_string(index=False))
    if len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")


def _record(state, operation, summary, data=None):
    record_id = state.history.add(operation, summary, data)
    print(f"已记录到操作历史（编号 {record_id}）。")


def _optional_text(prompt, default):
    raw = input(f"{prompt}（直接回车默认为 {default!r}，输入 none 或 无 表示空）: ").strip()
    if raw == "":
        return default
    if raw.lower() in ("none", "无"):
        return ""
    return raw


def _store_as_new_sheet(state, result, label):
    base = f"{state.current_sheet}_{label}"[:31]
    name = base
    index = 2
    while name in state.sheets:
        name = f"{base[:28]}_{index}"
        index += 1
    state.sheets[name] = result
    state.current_sheet = name
    return name


# ---------------------------------------------------------------------------
# 2.1 数据导入与元数据
# ---------------------------------------------------------------------------
def import_data(state):
    path = ask_file_path(
        "请输入 Excel 文件路径（.xlsx/.xls）: ",
        must_exist=True,
        extensions=(".xlsx", ".xls"),
    )
    names = list_sheet_names(path)
    print(f"该文件共包含 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  [{i}] {name}")
    selected = ask_sheet_selection(names)
    sheets = load_worksheets(path, selected)
    state.file_path = path
    state.sheets = sheets
    state.current_sheet = selected[0]
    for name, df in sheets.items():
        print(f"工作表 {name}：{df.shape[0]} 行 × {df.shape[1]} 列")
    print(f"当前工作表已设置为：{selected[0]}")
    _record(state, "数据导入", f"导入文件 {path}，工作表：{', '.join(selected)}")


def switch_sheet(state):
    if not state.sheets:
        print("提示：尚未导入任何数据。")
        return
    name = ask_option("请选择要切换到的工作表：", list(state.sheets.keys()))
    state.current_sheet = name
    print(f"当前工作表已切换为：{name}")


def show_metadata(state):
    df = _need_data(state)
    if df is None:
        return
    meta = get_metadata(df)
    print(f"工作表：{state.current_sheet}  记录数：{len(df)}  字段数：{df.shape[1]}")
    _show_table(meta, max_rows=max(len(meta), 1))


def preview_data(state):
    df = _need_data(state)
    if df is None:
        return
    n = ask_int("请输入预览行数（默认 10）: ", default=10, minimum=1)
    _show_table(df, max_rows=n)


# ---------------------------------------------------------------------------
# 2.2 数据格式操作
# ---------------------------------------------------------------------------
def format_row_to_column(state):
    df = _need_data(state)
    if df is None:
        return
    keys = ask_columns(df, "请选择聚合关键字段：")
    value = ask_column(df, "请选择需要合并的值字段：")
    if value in keys:
        print("输入错误：值字段不能同时作为聚合关键字段。")
        return
    connector = _optional_text("请输入连接符", ",")
    prefix = _optional_text("请输入前缀文本", "")
    suffix = _optional_text("请输入后缀文本", "")
    pivot = None
    if ask_yes_no("是否按某字段展开为列（透视模式）？", default=False):
        pivot = ask_column(df, "请选择展开为列标题的字段：")
        if pivot in keys or pivot == value:
            print("输入错误：展开字段不能与关键字段或值字段重复。")
            return
    result = row_to_column(
        df,
        keys,
        value,
        connector=connector,
        prefix=prefix,
        suffix=suffix,
        pivot_column=pivot,
    )
    name = _store_as_new_sheet(state, result, "行转列")
    print(f"转换完成，结果已保存为新工作表：{name}")
    _show_table(result)
    _record(state, "行转列", f"字段 {value} 按 {keys} 聚合", result)


def format_column_to_row(state):
    df = _need_data(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要拆分的字段：")
    delimiter = _choose("请选择分隔符：", DELIMITER_OPTIONS)
    if delimiter is None:
        detected = detect_delimiter(df[column])
        if detected is None:
            print("提示：未能自动识别分隔符，请手动指定分隔符。")
            return
        names = {",": "逗号", ";": "分号", " ": "空格", "\t": "制表符"}
        print(f"自动识别的分隔符为：{names.get(detected, detected)}")
        delimiter = detected
    quote = _choose("请选择文本标记方式：", QUOTE_OPTIONS)
    prefix = _optional_text("请输入前缀文本", "")
    suffix = _optional_text("请输入后缀文本", "")
    connector = _optional_text("请输入中间连接符", "")
    result = split_column_to_rows(
        df,
        column,
        delimiter=delimiter,
        quote=quote,
        prefix=prefix,
        suffix=suffix,
        connector=connector,
    )
    name = _store_as_new_sheet(state, result, "列转行")
    print(f"拆分完成，共 {len(result)} 行，结果已保存为新工作表：{name}")
    _show_table(result)
    _record(state, "列转行", f"字段 {column} 逐行拆分，共 {len(result)} 行", result)


def _apply_rule(state, rule, operation):
    df = _need_data(state)
    if df is None:
        return
    result = apply_format_rules(df, [rule])
    state.set_df(result)
    _show_table(result)
    if ask_yes_no("是否将该规则保存为导出时应用的格式规则？", default=False):
        state.format_rules.append(rule)
        print("格式规则已保存。")
    _record(state, operation, f"字段 {rule['column']}：{operation}")


def format_enum_replace(state):
    df = _need_data(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要替换枚举值的字段：")
    path = ask_file_path(
        "请输入映射表文件路径（csv/xlsx，第一列原值，第二列新值）: ",
        must_exist=True,
        extensions=(".csv", ".xlsx", ".xls"),
    )
    mapping = load_mapping_file(path)
    print(f"已读取 {len(mapping)} 条映射规则。")
    rule = {"type": "enum", "column": column, "params": {"mapping": mapping}}
    _apply_rule(state, rule, "枚举值替换")


def format_numeric_op(state):
    df = _need_data(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要格式化的数值字段：", numeric_only=True)
    mode = _choose("请选择数值格式：", NUMERIC_MODE_OPTIONS)
    decimals = ask_int("请输入小数位数（默认 2）: ", default=2, minimum=0, maximum=15)
    rule = {
        "type": "numeric",
        "column": column,
        "params": {"mode": mode, "decimals": decimals},
    }
    _apply_rule(state, rule, "数值格式化")


def format_date_op(state):
    df = _need_data(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要标准化的日期字段：")
    fmt = _choose("请选择日期格式：", DATE_FORMAT_OPTIONS)
    if fmt is None:
        fmt = ask_text("请输入自定义日期格式（如 %Y-%m-%d）: ")
    rule = {"type": "date", "column": column, "params": {"fmt": fmt}}
    _apply_rule(state, rule, "日期标准化")


def format_string_op(state):
    df = _need_data(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要处理的字符串字段：")
    mode = _choose("请选择字符串处理方式：", STRING_MODE_OPTIONS)
    rule = {"type": "string", "column": column, "params": {"mode": mode}}
    _apply_rule(state, rule, "字符串处理")


def show_format_rules(state):
    if not state.format_rules:
        print("当前没有已保存的格式规则。")
        return
    for i, rule in enumerate(state.format_rules, 1):
        params = {k: v for k, v in rule["params"].items() if k != "mapping"}
        extra = f"，映射条目 {len(rule['params']['mapping'])} 条" if "mapping" in rule["params"] else ""
        print(f"  [{i}] 类型={rule['type']} 字段={rule['column']} 参数={params}{extra}")


def clear_format_rules(state):
    state.format_rules = []
    print("已清空所有格式规则。")


# ---------------------------------------------------------------------------
# 2.3 数据内容清洗
# ---------------------------------------------------------------------------
def clean_missing_stats(state):
    df = _need_data(state)
    if df is None:
        return
    print("按字段统计：")
    _show_table(field_missing_stats(df), max_rows=max(df.shape[1], 1))
    print("按记录统计（每条记录的缺失字段数分布）：")
    _show_table(record_missing_stats(df), max_rows=50)
    _record(state, "缺失值统计", f"记录数 {len(df)}，字段数 {df.shape[1]}")


def clean_drop_missing(state):
    df = _need_data(state)
    if df is None:
        return
    if ask_yes_no("是否仅针对部分字段删除缺失值？", default=False):
        columns = ask_columns(df, "请选择字段：")
    else:
        columns = None
    how = "any" if ask_yes_no("只要任一所选字段缺失即删除该记录？（否则仅全部缺失时删除）", default=True) else "all"
    before = len(df)
    result = drop_missing_values(df, columns=columns, how=how)
    state.set_df(result)
    print(f"删除完成：{before} 行 → {len(result)} 行。")
    _record(state, "删除缺失值", f"删除 {before - len(result)} 行缺失记录", None)


def clean_fill_missing(state):
    df = _need_data(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要填充缺失值的字段：")
    method = _choose("请选择填充方式：", FILL_OPTIONS)
    if method == "custom":
        method = ask_text("请输入自定义填充值: ")
    missing_before = int(df[column].isna().sum())
    result = handle_missing_values_fill(df, column, method)
    state.set_df(result)
    print(f"已填充 {missing_before} 个缺失值。")
    _show_table(result)
    _record(state, "缺失值填充", f"字段 {column} 使用 {method} 填充 {missing_before} 个缺失值")


def clean_iqr_detect(state):
    df = _need_data(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要进行 IQR 异常检测的数值字段：", numeric_only=True)
    outliers = detect_outliers_iqr(df, column)
    print(f"字段 {column} 共检测到 {len(outliers)} 个异常值。")
    _show_table(outliers, max_rows=50)
    _record(state, "IQR异常检测", f"字段 {column} 检测到 {len(outliers)} 个异常值", outliers)


def clean_zscore(state):
    df = _need_data(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要 Z-score 标准化的数值字段：", numeric_only=True)
    threshold = ask_float("请输入 Z-score 异常阈值（默认 3.0）: ", default=3.0, minimum=0.000001)
    result = zscore_normalize(df, column, threshold)
    state.set_df(result)
    flagged = int(result[f"{column}_outlier"].sum())
    print(f"已新增列 {column}_zscore 与 {column}_outlier，阈值 {threshold}，异常 {flagged} 个。")
    _show_table(result)
    _record(state, "Z-score标准化", f"字段 {column}，阈值 {threshold}，异常 {flagged} 个")


def clean_outlier_handle(state):
    df = _need_data(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要处理异常值的数值字段：", numeric_only=True)
    detector = _choose("请选择异常检测方法：", DETECTOR_OPTIONS)
    threshold = 3.0
    if detector == "zscore":
        threshold = ask_float("请输入 Z-score 异常阈值（默认 3.0）: ", default=3.0, minimum=0.000001)
    method = _choose("请选择异常值处理方式：", OUTLIER_METHOD_OPTIONS)
    result = handle_outliers(df, column, method=method, detector=detector, threshold=threshold)
    state.set_df(result)
    print("异常值处理完成。")
    _show_table(result)
    _record(state, "异常值处理", f"字段 {column}，检测 {detector}，处理 {method}")


# ---------------------------------------------------------------------------
# 2.4 统计分析
# ---------------------------------------------------------------------------
def stat_descriptive(state):
    df = _need_data(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要统计的字段：")
    stats = get_descriptive_stats(df, column)
    if "mean" in stats:
        lines = [
            f"字段 {column}（数值型）",
            f"  均值：{stats['mean']:.4f}",
            f"  中位数：{stats['median']:.4f}",
            f"  标准差：{stats['std']:.4f}",
            f"  极差：{stats['range']:.4f}",
            f"  25% 分位数：{stats['quartiles']['25%']:.4f}",
            f"  75% 分位数：{stats['quartiles']['75%']:.4f}",
        ]
        for line in lines:
            print(line)
    else:
        keys = list(stats["counts"].keys())
        table = pd.DataFrame({
            "取值": keys,
            "频数": [stats["counts"][k] for k in keys],
            "频率": [f"{stats['frequencies'][k]:.2%}" for k in keys],
        })
        lines = [
            f"字段 {column}（分类型）",
            f"  唯一值数量：{stats['unique_count']}",
            f"  众数：{stats['mode']}",
        ]
        for line in lines:
            print(line)
        _show_table(table, max_rows=50)
    _record(state, "描述性统计", "\n".join(lines))


def stat_frequency(state):
    df = _need_data(state)
    if df is None:
        return
    column = ask_column(df, "请选择需要分箱的数值字段：", numeric_only=True)
    method = _choose("请选择分箱方式：", FREQ_METHOD_OPTIONS)
    bins = ask_int("请输入箱数（默认 10）: ", default=10, minimum=1, maximum=1000)
    table = frequency_distribution(df, column, bins=bins, method=method)
    _show_table(table, max_rows=100)
    _record(state, "频数分布", f"字段 {column}，{method} 分箱 {bins} 箱", table)


def stat_correlation(state):
    df = _need_data(state)
    if df is None:
        return
    method = _choose("请选择相关系数方法：", CORR_METHOD_OPTIONS)
    matrix = correlation_matrix(df, method=method)
    with pd.option_context("display.max_columns", None, "display.width", 200):
        print(matrix.round(4).to_string())
    _record(state, "相关系数", f"{method} 相关系数矩阵，{matrix.shape[0]} 个数值字段",
            matrix.reset_index().rename(columns={"index": "字段"}))


# ---------------------------------------------------------------------------
# 2.5 数据拆分与导出
# ---------------------------------------------------------------------------
def _export_rules_if_wanted(state):
    if not state.format_rules:
        return None
    if ask_yes_no("导出时是否应用已配置的格式规则？", default=True):
        return list(state.format_rules)
    return None


def export_split_to_excel(state):
    df = _need_data(state)
    if df is None:
        return
    column = ask_column(df, "请选择用于拆分的分类字段：")
    groups = split_by_field(df, column)
    print(f"按字段 {column} 共拆分为 {len(groups)} 个分组。")
    rules = _export_rules_if_wanted(state)
    path = ask_file_path(
        "请输入导出 Excel 文件路径（默认 拆分结果.xlsx）: ",
        must_exist=False,
        extensions=(".xlsx",),
    ) if False else ask_text("请输入导出 Excel 文件路径（默认 拆分结果.xlsx）: ", default="拆分结果.xlsx")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    mapping = export_split_excel(groups, path, rules=rules)
    print("工作表名映射（原值 → 工作表名）：")
    for original, sheet in mapping:
        print(f"  {original} → {sheet}")
    print(f"已导出至：{path}")
    _record(state, "拆分导出Excel", f"字段 {column}，{len(groups)} 个工作表，文件 {path}")


def export_csv(state):
    df = _need_data(state)
    if df is None:
        return
    if ask_yes_no("是否按字段拆分为多个 CSV 文件？", default=True):
        column = ask_column(df, "请选择用于拆分的字段：")
        groups = split_by_field(df, column)
    else:
        groups = {str(state.current_sheet): df}
    delimiter = _choose("请选择 CSV 分隔符：", CSV_DELIMITER_OPTIONS)
    encoding = _choose("请选择文件编码：", CSV_ENCODING_OPTIONS)
    directory = ask_directory("请输入导出目录", default="导出结果")
    rules = _export_rules_if_wanted(state)
    paths = export_csv_batch(groups, directory, delimiter=delimiter, encoding=encoding, rules=rules)
    for p in paths:
        print(f"已生成：{p}")
    _record(state, "批量导出CSV", f"共 {len(paths)} 个文件，目录 {directory}")


def export_current_excel(state):
    df = _need_data(state)
    if df is None:
        return
    rules = _export_rules_if_wanted(state)
    path = ask_text("请输入导出 Excel 文件路径（默认 导出结果.xlsx）: ", default="导出结果.xlsx")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    export_excel(df, path, sheet_name=str(state.current_sheet)[:31] or "Sheet1", rules=rules)
    print(f"已导出至：{path}")
    _record(state, "导出Excel", f"工作表 {state.current_sheet}，文件 {path}")


# ---------------------------------------------------------------------------
# 2.6 历史记录
# ---------------------------------------------------------------------------
def history_list(state):
    records = state.history.records()
    if not records:
        print("暂无操作历史记录。")
        return
    table = pd.DataFrame({
        "编号": [r["id"] for r in records],
        "时间": [r["time"] for r in records],
        "操作": [r["operation"] for r in records],
        "摘要": [str(r["summary"]).splitlines()[0] if r["summary"] else "" for r in records],
    })
    _show_table(table, max_rows=len(table))


def history_show(state):
    if len(state.history) == 0:
        print("暂无操作历史记录。")
        return
    record_id = ask_int("请输入要查看的记录编号: ", minimum=1)
    try:
        record = state.history.get(record_id)
    except KeyError:
        print("输入错误：该编号的记录不存在。")
        return
    print(f"编号：{record['id']}  时间：{record['time']}  操作：{record['operation']}")
    print(record["summary"])
    if record["data"] is not None:
        _show_table(record["data"], max_rows=20)


def history_save(state):
    if len(state.history) == 0:
        print("暂无操作历史记录。")
        return
    if ask_yes_no("是否保存全部历史记录？", default=True):
        ids = None
    else:
        raw = ask_text("请输入要保存的记录编号（多个用逗号分隔）: ")
        try:
            ids = [int(x) for x in raw.replace("，", ",").split(",") if x.strip()]
        except ValueError:
            print("输入错误：编号必须为整数。")
            return
        for rid in ids:
            try:
                state.history.get(rid)
            except KeyError:
                print(f"输入错误：编号 {rid} 不存在。")
                return
    path = ask_text("请输入保存路径（默认 history.json）: ", default="history.json")
    if not path.lower().endswith(".json"):
        path += ".json"
    state.history.save(path, record_ids=ids)
    print(f"历史结果已保存至：{path}")


def history_load(state):
    path = ask_file_path("请输入历史结果文件路径（.json）: ", must_exist=True, extensions=(".json",))
    count = state.history.load(path)
    print(f"已加载 {count} 条历史记录。")


# ---------------------------------------------------------------------------
# 菜单结构与调度
# ---------------------------------------------------------------------------
DATA_IMPORT_ACTIONS = {
    "a": ("导入 Excel 数据（支持选择或批量导入工作表）", import_data),
    "b": ("切换当前工作表", switch_sheet),
    "c": ("查看数据元数据", show_metadata),
    "d": ("数据预览", preview_data),
}
FORMAT_ACTIONS = {
    "a": ("行转列（聚合）", format_row_to_column),
    "b": ("列转行（逐行拆分）", format_column_to_row),
    "c": ("枚举值替换", format_enum_replace),
    "d": ("数值格式化", format_numeric_op),
    "e": ("日期标准化", format_date_op),
    "f": ("字符串处理", format_string_op),
    "g": ("查看已保存的格式规则", show_format_rules),
    "h": ("清空格式规则", clear_format_rules),
}
CLEANING_ACTIONS = {
    "a": ("缺失值统计", clean_missing_stats),
    "b": ("删除缺失值", clean_drop_missing),
    "c": ("填充缺失值", clean_fill_missing),
    "d": ("IQR 异常值检测", clean_iqr_detect),
    "e": ("Z-score 标准化", clean_zscore),
    "f": ("异常值处理（标记/替换）", clean_outlier_handle),
}
ANALYSIS_ACTIONS = {
    "a": ("描述性统计", stat_descriptive),
    "b": ("数值字段频数分布", stat_frequency),
    "c": ("字段间相关系数", stat_correlation),
}
EXPORT_ACTIONS = {
    "a": ("按字段拆分并导出为多工作表 Excel", export_split_to_excel),
    "b": ("批量导出 CSV", export_csv),
    "c": ("导出当前工作表为 Excel", export_current_excel),
}
HISTORY_ACTIONS = {
    "a": ("查看历史记录列表", history_list),
    "b": ("查看历史记录详情", history_show),
    "c": ("保存历史结果", history_save),
    "d": ("加载历史结果", history_load),
}

MAIN_SECTIONS = {
    "1": ("数据导入", DATA_IMPORT_ACTIONS),
    "2": ("数据格式操作", FORMAT_ACTIONS),
    "3": ("数据内容清洗", CLEANING_ACTIONS),
    "4": ("统计分析", ANALYSIS_ACTIONS),
    "5": ("数据拆分与导出", EXPORT_ACTIONS),
    "6": ("操作历史", HISTORY_ACTIONS),
}


def _run_section(state, key):
    """运行一个功能子菜单。返回用户请求切换到的主菜单编号，或 None。"""
    title, actions = MAIN_SECTIONS[key]
    while True:
        print("")
        print(f"===== {title} =====")
        for k, (label, _) in actions.items():
            print(f"  [{k}] {label}")
        print("  [0] 返回主菜单")
        print("  提示：可直接输入主菜单编号 1-6 切换到其他功能。")
        choice = input("请选择操作: ").strip().lower()
        if choice == "0":
            return None
        if choice in MAIN_SECTIONS and choice not in actions:
            return choice
        if choice in actions:
            try:
                actions[choice][1](state)
            except KeyboardInterrupt:
                raise
            except Exception as exc:  # 保证程序不因单次操作异常而退出
                print(f"操作失败：{exc}")
            continue
        print("输入错误：无效的操作编号，请重新选择。")


def _show_main_menu():
    print("")
    print("==================== 主菜单 ====================")
    for key, (title, _) in MAIN_SECTIONS.items():
        print(f"  [{key}] {title}")
    print("  [0] 退出程序")


def run():
    """程序主循环。"""
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具。")
    pending = None
    try:
        while True:
            if pending is None:
                _show_main_menu()
                choice = input("请选择功能编号: ").strip()
            else:
                choice = pending
                pending = None
            if choice == "0":
                print("程序已退出，再见！")
                break
            if choice not in MAIN_SECTIONS:
                print("输入错误：无效的功能编号，请重新输入。")
                continue
            pending = _run_section(state, choice)
    except KeyboardInterrupt:
        print("\n程序已被用户中断。")
