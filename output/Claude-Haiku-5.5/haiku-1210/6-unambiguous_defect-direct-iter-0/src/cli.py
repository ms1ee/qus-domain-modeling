"""交互式命令行界面模块。"""

import json

import pandas as pd

from src import analysis, data_io, data_processor, exporter
from src import validators as V
from src.history import HistoryManager
from src.validators import NavigateSignal

PREVIEW_ROWS = 10
MAIN_OPTIONS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "历史记录"),
    ("0", "退出程序"),
]
MAIN_KEYS = {k for k, _ in MAIN_OPTIONS}

DELIMITER_CHOICES = [
    ("自动识别", None),
    ("逗号 ,", ","),
    ("分号 ;", ";"),
    ("空格", " "),
    ("Tab 制表符", "\t"),
]
QUOTE_CHOICES = [
    ("不加引号", "none"),
    ("双引号包裹", "double"),
    ("单引号包裹", "single"),
    ("按需加引号（含连接符/引号/换行时加双引号）", "minimal"),
]
NUMERIC_CHOICES = [
    ("小数格式（保留指定位数）", "decimal"),
    ("百分比格式", "percent"),
    ("科学计数法", "scientific"),
]
DATE_CHOICES = [
    ("ISO 8601 日期 (YYYY-MM-DD)", "%Y-%m-%d"),
    ("ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)", "%Y-%m-%dT%H:%M:%S"),
    ("自定义格式", "custom"),
]
STRING_CHOICES = [
    ("转大写", "upper"),
    ("转小写", "lower"),
    ("首字母大写", "title"),
    ("去除首尾空格", "strip"),
    ("去除所有空格", "remove_spaces"),
    ("过滤特殊字符", "filter_special"),
]
FILL_CHOICES = [
    ("均值（数值型）", "mean"),
    ("中位数（数值型）", "median"),
    ("众数", "mode"),
    ("填充 0（数值型）", "zero"),
    ("前向填充", "ffill"),
    ("后向填充", "bfill"),
    ("填充 '未知'", "unknown"),
]
OUTLIER_DETECTOR_CHOICES = [
    ("IQR（四分位距）", "iqr"),
    ("Z-score（阈值法）", "zscore"),
]
OUTLIER_METHOD_CHOICES = [
    ("仅标记异常值（新增标记列）", "mark"),
    ("删除异常记录", "remove"),
    ("用中位数替换", "replace_median"),
    ("截断到边界值（clip）", "clip"),
]
BINNING_CHOICES = [
    ("等宽分箱", "width"),
    ("等频分箱", "frequency"),
]
CORRELATION_CHOICES = [
    ("Pearson 相关系数", "pearson"),
    ("Spearman 秩相关系数", "spearman"),
]
ENCODING_CHOICES = [
    ("UTF-8 带BOM（Excel 兼容）", "utf-8-sig"),
    ("UTF-8", "utf-8"),
    ("GBK", "gbk"),
]
SEPARATOR_CHOICES = [
    ("逗号 ,", ","),
    ("分号 ;", ";"),
    ("Tab 制表符", "\t"),
]


class Session:
    """保存程序运行期间的全部状态。"""

    def __init__(self, history_dir="history_store"):
        self.file_path = None
        self.sheets = {}
        self.active_sheet = None
        self.format_config = {}
        self.history = HistoryManager(history_dir)

    def has_data(self):
        return self.active_sheet is not None and self.active_sheet in self.sheets

    def current_df(self):
        return self.sheets[self.active_sheet]

    def replace_current(self, df):
        self.sheets[self.active_sheet] = df

    def format_rule_count(self):
        return sum(len(v) for v in self.format_config.values() if isinstance(v, dict))


# ---------------------------------------------------------------------------
# 通用界面辅助函数
# ---------------------------------------------------------------------------

def print_title(title):
    print("\n" + "=" * 60)
    print(f" {title}")
    print("=" * 60)


def ask_menu(title, options):
    """显示子菜单并返回用户选择的编号。"""
    print_title(title)
    for key, label in options:
        print(f"  {key}. {label}")
    keys = {k for k, _ in options}
    while True:
        raw = V.read_input("请输入功能编号: ")
        if raw in keys:
            return raw
        print("输入错误：请输入菜单中列出的编号。")


def ensure_data(session):
    if not session.has_data():
        print("提示：当前没有可用数据，请先在【数据导入】中导入 Excel 文件。")
        return False
    return True


def show_table(df, title=None, max_rows=50):
    if title:
        print(f"\n--- {title} ---")
    print(f"（共 {len(df)} 行，{len(df.columns)} 列，显示前 {min(len(df), max_rows)} 行）")
    with pd.option_context("display.max_columns", None, "display.width", 200):
        print(df.head(max_rows).to_string(index=False))


def _candidates(df, predicate):
    return [c for c in df.columns if predicate is None or predicate(df[c])]


def pick_column(df, prompt, predicate=None):
    """选择单个字段，返回字段名；无可选字段时返回 None。"""
    names = _candidates(df, predicate)
    if not names:
        print("提示：没有符合条件的字段。")
        return None
    labels = [f"{n}  [{data_io.infer_column_type(df[n])}]" for n in names]
    idx = V.ask_single(prompt, labels)
    return names[idx]


def pick_columns(df, prompt, predicate=None, min_count=1):
    """选择多个字段，返回字段名列表；无可选字段时返回空列表。"""
    names = _candidates(df, predicate)
    if len(names) < min_count:
        print("提示：符合条件的字段数量不足。")
        return []
    labels = [f"{n}  [{data_io.infer_column_type(df[n])}]" for n in names]
    idxs = V.ask_multi(prompt, labels, min_count=min_count)
    return [names[i] for i in idxs]


def choose(prompt, choices):
    """从 (显示文本, 值) 列表中选择，返回对应的值。"""
    idx = V.ask_single(prompt, [label for label, _ in choices])
    return choices[idx][1]


def _delimiter_label(delim):
    for label, value in DELIMITER_CHOICES:
        if value == delim:
            return label
    return repr(delim)


def commit_result(session, new_df, operation, params, summary=None):
    """展示处理结果，确认后替换当前工作表数据，并记录历史。"""
    print(f"\n处理完成：结果共 {len(new_df)} 行，{len(new_df.columns)} 列。")
    show_table(new_df, "结果预览", max_rows=PREVIEW_ROWS)
    if V.ask_yes_no("是否将结果替换当前工作表数据", default=True):
        session.replace_current(new_df)
        print("已更新当前工作表数据。")
    else:
        print("已保留原数据，本次结果未应用到当前工作表。")
    if summary is None:
        summary = f"{operation}：{len(new_df)}行×{len(new_df.columns)}列"
    session.history.add(operation, params, summary, result_df=new_df)


def _ensure_config(session):
    cfg = session.format_config
    for key in ("enum_mappings", "numeric", "date", "string"):
        cfg.setdefault(key, {})
    return cfg


# ---------------------------------------------------------------------------
# 1. 数据导入
# ---------------------------------------------------------------------------

def module_import(session):
    options = [
        ("1", "导入Excel文件"),
        ("2", "查看数据元数据"),
        ("3", "数据预览"),
        ("4", "切换当前工作表"),
        ("0", "返回主菜单"),
    ]
    while True:
        choice = ask_menu("数据导入", options)
        if choice == "0":
            return
        if choice == "1":
            import_file(session)
        elif choice == "2":
            if ensure_data(session):
                show_metadata(session)
        elif choice == "3":
            if ensure_data(session):
                preview_data(session)
        elif choice == "4":
            if ensure_data(session):
                switch_sheet(session)


def import_file(session):
    path = V.ask_file("请输入Excel文件路径（.xlsx/.xls）: ")
    try:
        names = data_io.list_sheet_names(path)
    except Exception as exc:
        print(f"错误：无法读取文件（{exc}）")
        return
    if not names:
        print("错误：该文件中没有工作表。")
        return
    print(f"\n该文件共包含 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")

    mode = V.ask_single("请选择导入方式", ["导入单个工作表", "导入多个工作表（批量）", "导入全部工作表"])
    if mode == 0:
        idx = V.ask_single("请选择要导入的工作表", names)
        chosen = [names[idx]]
    elif mode == 1:
        idxs = V.ask_multi("请输入要导入的工作表编号（多个用逗号分隔）: ", names)
        chosen = [names[i] for i in idxs]
    else:
        chosen = list(names)

    try:
        sheets = data_io.read_sheets(path, chosen)
    except Exception as exc:
        print(f"错误：读取工作表失败（{exc}）")
        return

    session.file_path = path
    session.sheets = sheets
    session.active_sheet = chosen[0]
    if len(chosen) > 1:
        idx = V.ask_single("请选择当前工作表", chosen)
        session.active_sheet = chosen[idx]

    df = session.current_df()
    print(f"\n导入成功：已导入 {len(chosen)} 个工作表，当前工作表为 '{session.active_sheet}'"
          f"（{len(df)} 行，{len(df.columns)} 列）。")
    session.history.add("数据导入", {"文件": path, "工作表": chosen},
                        f"导入{len(chosen)}个工作表，当前：{session.active_sheet}")


def show_metadata(session):
    meta = data_io.build_metadata(session.current_df())
    show_table(meta, f"数据元数据（工作表：{session.active_sheet}）", max_rows=500)


def preview_data(session):
    n = V.ask_int(f"请输入预览行数（默认 {PREVIEW_ROWS}）: ", default=PREVIEW_ROWS,
                  min_value=1, max_value=1000)
    show_table(data_io.preview_data(session.current_df(), n), "数据预览", max_rows=n)


def switch_sheet(session):
    names = list(session.sheets.keys())
    if len(names) <= 1:
        print("提示：当前只有一个工作表，无需切换。")
        return
    idx = V.ask_single("请选择要切换的工作表", names)
    session.active_sheet = names[idx]
    print(f"已切换到工作表 '{session.active_sheet}'。")


# ---------------------------------------------------------------------------
# 2. 数据格式操作
# ---------------------------------------------------------------------------

def module_format(session):
    options = [
        ("1", "行列转换（行转列 / 列转行 / 逐行模式）"),
        ("2", "枚举值替换"),
        ("3", "数值格式化"),
        ("4", "日期标准化"),
        ("5", "字符串处理"),
        ("0", "返回主菜单"),
    ]
    while True:
        choice = ask_menu("数据格式操作", options)
        if choice == "0":
            return
        if not ensure_data(session):
            continue
        if choice == "1":
            transform_menu(session)
        elif choice == "2":
            enum_replace_flow(session)
        elif choice == "3":
            numeric_format_flow(session)
        elif choice == "4":
            date_format_flow(session)
        elif choice == "5":
            string_process_flow(session)


def transform_menu(session):
    options = [
        ("1", "行转列（选择聚合关键字段与值字段）"),
        ("2", "列转行（按分隔符拆分为多行）"),
        ("3", "逐行文本合并（逐行模式，支持文本标记）"),
        ("0", "返回上级"),
    ]
    while True:
        choice = ask_menu("行列转换", options)
        if choice == "0":
            return
        if not ensure_data(session):
            return
        df = session.current_df()
        if choice == "1":
            rows_to_columns_flow(session, df)
        elif choice == "2":
            explode_flow(session, df)
        else:
            row_join_flow(session, df)


def rows_to_columns_flow(session, df):
    keys = pick_columns(df, "请选择聚合关键字段编号（可多选，逗号分隔）: ")
    if not keys:
        return
    value = pick_column(df, "请选择值字段编号: ")
    if value is None:
        return
    if value in keys:
        print("错误：值字段不能与聚合关键字段相同。")
        return
    prefix = V.ask_str("请输入前缀文本（直接回车留空）: ", allow_empty=True)
    suffix = V.ask_str("请输入后缀文本（直接回车留空）: ", allow_empty=True)
    connector = V.ask_str("请输入连接符（直接回车使用默认 _）: ", default="_")
    try:
        new_df = data_processor.rows_to_columns(df, keys, value, prefix, suffix, connector)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    commit_result(session, new_df, "行转列",
                  {"聚合字段": keys, "值字段": value, "前缀": prefix, "后缀": suffix, "连接符": connector})


def explode_flow(session, df):
    col = pick_column(df, "请选择需要拆分的字段编号: ")
    if col is None:
        return
    idx = V.ask_single("请选择分隔符", [label for label, _ in DELIMITER_CHOICES])
    _, delim = DELIMITER_CHOICES[idx]
    if delim is None:
        delim = data_processor.detect_delimiter(df[col])
        print(f"自动识别的分隔符：{_delimiter_label(delim)}")
    prefix = V.ask_str("请输入前缀文本（直接回车留空）: ", allow_empty=True)
    suffix = V.ask_str("请输入后缀文本（直接回车留空）: ", allow_empty=True)
    try:
        new_df = data_processor.columns_to_rows_explode(df, col, delim, prefix, suffix)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    commit_result(session, new_df, "列转行",
                  {"字段": col, "分隔符": _delimiter_label(delim), "前缀": prefix, "后缀": suffix})


def row_join_flow(session, df):
    cols = pick_columns(df, "请选择需要合并的字段编号（可多选）: ")
    if not cols:
        return
    connector = V.ask_str("请输入连接符（直接回车使用默认逗号）: ", default=",")
    prefix = V.ask_str("请输入前缀文本（直接回车留空）: ", allow_empty=True)
    suffix = V.ask_str("请输入后缀文本（直接回车留空）: ", allow_empty=True)
    output = V.ask_str("请输入结果字段名（直接回车使用默认 合并文本）: ", default="合并文本")
    quote = choose("请选择文本标记方式", QUOTE_CHOICES)
    try:
        new_df = data_processor.rows_join_text(df, cols, output, connector, prefix, suffix, quote)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    commit_result(session, new_df, "逐行文本合并",
                  {"字段": cols, "连接符": connector, "前缀": prefix, "后缀": suffix,
                   "结果字段": output, "文本标记": quote})


def enum_replace_flow(session):
    df = session.current_df()
    col = pick_column(df, "请选择需要替换枚举值的字段编号: ")
    if col is None:
        return
    path = V.ask_file("请输入映射表文件路径（.xlsx/.xls/.csv，第一列为原值，第二列为新值）: ")
    try:
        mapping = data_processor.load_mapping_table(path)
    except Exception as exc:
        print(f"错误：映射表读取失败（{exc}）")
        return
    if not mapping:
        print("错误：映射表为空，无法进行替换。")
        return
    try:
        new_df = data_processor.replace_enum_values(df, col, mapping)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    _ensure_config(session)["enum_mappings"][col] = mapping
    commit_result(session, new_df, "枚举值替换", {"字段": col, "映射规则数": len(mapping), "映射文件": path})


def numeric_format_flow(session):
    df = session.current_df()
    cols = pick_columns(df, "请选择需要格式化的数值字段编号（可多选）: ",
                        predicate=analysis.is_numeric_column)
    if not cols:
        return
    decimals = V.ask_int("请输入保留小数位数（0-10，默认 2）: ", default=2, min_value=0, max_value=10)
    mode = choose("请选择数值格式", NUMERIC_CHOICES)
    try:
        new_df = data_processor.format_numeric(df, cols, decimals, mode)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    cfg = _ensure_config(session)
    for col in cols:
        cfg["numeric"][col] = {"decimals": decimals, "mode": mode}
    commit_result(session, new_df, "数值格式化", {"字段": cols, "小数位数": decimals, "格式": mode})


def date_format_flow(session):
    df = session.current_df()
    cols = pick_columns(df, "请选择需要标准化的日期字段编号（可多选）: ")
    if not cols:
        return
    fmt = choose("请选择日期输出格式", DATE_CHOICES)
    if fmt == "custom":
        fmt = V.ask_str("请输入自定义日期格式（如 %Y/%m/%d）: ")
    try:
        pd.Timestamp(2000, 1, 1).strftime(fmt)
    except ValueError:
        print("错误：日期格式不合法。")
        return
    try:
        new_df = data_processor.standardize_dates(df, cols, fmt)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    cfg = _ensure_config(session)
    for col in cols:
        cfg["date"][col] = fmt
    commit_result(session, new_df, "日期标准化", {"字段": cols, "日期格式": fmt})


def string_process_flow(session):
    df = session.current_df()
    cols = pick_columns(df, "请选择需要处理的字段编号（可多选）: ")
    if not cols:
        return
    mode = choose("请选择字符串处理方式", STRING_CHOICES)
    try:
        new_df = data_processor.process_strings(df, cols, mode)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    cfg = _ensure_config(session)
    for col in cols:
        cfg["string"][col] = mode
    commit_result(session, new_df, "字符串处理", {"字段": cols, "处理方式": mode})


# ---------------------------------------------------------------------------
# 3. 数据内容清洗
# ---------------------------------------------------------------------------

def module_clean(session):
    options = [
        ("1", "缺失值统计"),
        ("2", "缺失值处理（删除 / 填充）"),
        ("3", "异常值检测（IQR）"),
        ("4", "Z-score 标准化"),
        ("5", "异常值处理（标记 / 删除 / 替换 / 截断）"),
        ("0", "返回主菜单"),
    ]
    while True:
        choice = ask_menu("数据内容清洗", options)
        if choice == "0":
            return
        if not ensure_data(session):
            continue
        df = session.current_df()
        if choice == "1":
            missing_stats_flow(session, df)
        elif choice == "2":
            missing_handle_flow(session, df)
        elif choice == "3":
            iqr_flow(session, df)
        elif choice == "4":
            zscore_flow(session, df)
        elif choice == "5":
            outlier_handle_flow(session, df)


def missing_stats_flow(session, df):
    field_df, summary = data_processor.missing_statistics(df)
    field_df["缺失比例"] = field_df["缺失比例"].map(lambda x: f"{x:.2%}")
    show_table(field_df, "字段级缺失统计", max_rows=500)
    print("\n--- 记录级缺失统计 ---")
    print(f"总记录数：{summary['总记录数']}")
    print(f"含缺失值记录数：{summary['含缺失值记录数']}")
    print(f"完整记录数：{summary['完整记录数']}")
    print(f"含缺失值记录比例：{summary['含缺失值记录比例']:.2%}")
    session.history.add("缺失值统计", {}, f"总记录{summary['总记录数']}，含缺失{summary['含缺失值记录数']}",
                        result_df=field_df)


def missing_handle_flow(session, df):
    options = [
        ("1", "删除含缺失值的记录"),
        ("2", "按字段填充缺失值"),
        ("0", "返回上级"),
    ]
    choice = ask_menu("缺失值处理", options)
    if choice == "0":
        return
    if choice == "1":
        cols = pick_columns(df, "请选择参与判断的字段编号（可多选）: ")
        if not cols:
            return
        how = choose("请选择删除规则", [("任一选中字段缺失即删除", "any"),
                                       ("所有选中字段均缺失才删除", "all")])
        new_df = data_processor.drop_missing(df, cols, how)
        commit_result(session, new_df, "删除缺失值记录", {"字段": cols, "规则": how})
    else:
        col = pick_column(df, "请选择需要填充的字段编号: ")
        if col is None:
            return
        method = choose("请选择填充方法", FILL_CHOICES)
        try:
            new_df = data_processor.handle_missing_values_fill(df, col, method)
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        commit_result(session, new_df, "缺失值填充", {"字段": col, "方法": method})


def iqr_flow(session, df):
    col = pick_column(df, "请选择数值字段编号: ", predicate=analysis.is_numeric_column)
    if col is None:
        return
    try:
        low, high = analysis.iqr_bounds(df[col])
        outliers = analysis.detect_outliers_iqr(df, col)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    total = int(df[col].notna().sum())
    ratio = len(outliers) / total if total else 0.0
    print(f"\nIQR 下界：{low:.4f}    上界：{high:.4f}")
    print(f"异常值数量：{len(outliers)}（占有效数据 {ratio:.2%}）")
    if len(outliers):
        show_table(outliers, "异常值记录", max_rows=100)
    session.history.add("IQR异常值检测", {"字段": col},
                        f"异常值{len(outliers)}条，边界[{low:.4f}, {high:.4f}]",
                        result_df=outliers)


def zscore_flow(session, df):
    col = pick_column(df, "请选择数值字段编号: ", predicate=analysis.is_numeric_column)
    if col is None:
        return
    try:
        new_df = data_processor.zscore_normalize(df, col)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    commit_result(session, new_df, "Z-score标准化", {"字段": col})


def outlier_handle_flow(session, df):
    col = pick_column(df, "请选择数值字段编号: ", predicate=analysis.is_numeric_column)
    if col is None:
        return
    detector = choose("请选择异常值检测方法", OUTLIER_DETECTOR_CHOICES)
    threshold = 3.0
    if detector == "zscore":
        threshold = V.ask_float("请输入 Z-score 阈值（默认 3.0）: ", default=3.0, min_value=0.0001)
    method = choose("请选择异常值处理方式", OUTLIER_METHOD_CHOICES)
    try:
        new_df = data_processor.handle_outliers(df, col, method, detector, threshold)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    commit_result(session, new_df, "异常值处理",
                  {"字段": col, "检测方法": detector, "阈值": threshold, "处理方式": method})


# ---------------------------------------------------------------------------
# 4. 统计分析
# ---------------------------------------------------------------------------

def module_stats(session):
    options = [
        ("1", "描述性统计"),
        ("2", "数值字段频数分布"),
        ("3", "字段相关系数"),
        ("0", "返回主菜单"),
    ]
    while True:
        choice = ask_menu("统计分析", options)
        if choice == "0":
            return
        if not ensure_data(session):
            continue
        df = session.current_df()
        if choice == "1":
            descriptive_flow(session, df)
        elif choice == "2":
            frequency_flow(session, df)
        elif choice == "3":
            correlation_flow(session, df)


def descriptive_flow(session, df):
    col = pick_column(df, "请选择需要统计的字段编号: ")
    if col is None:
        return
    try:
        stats = analysis.get_descriptive_stats(df, col)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    print_title(f"描述性统计：{col}")
    if "mean" in stats:
        rows = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差（样本）", stats["std"]),
            ("极差", stats["range"]),
            ("25% 分位数（Q1）", stats["quartiles"]["25%"]),
            ("75% 分位数（Q3）", stats["quartiles"]["75%"]),
        ]
        table = pd.DataFrame(rows, columns=["指标", "数值"])
        table["数值"] = table["数值"].map(lambda x: f"{x:.4f}")
        show_table(table, max_rows=100)
        result_table = pd.DataFrame(rows, columns=["指标", "数值"])
        summary = f"均值{stats['mean']:.4f}，中位数{stats['median']:.4f}"
    else:
        print(f"唯一值数量：{stats['unique_count']}")
        print(f"众数：{', '.join(stats['mode'])}")
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [stats["frequencies"][k] for k in stats["counts"]],
        })
        result_table = table.copy()
        table["频率"] = table["频率"].map(lambda x: f"{x:.2%}")
        show_table(table, max_rows=100)
        summary = f"唯一值{stats['unique_count']}，众数{', '.join(stats['mode'])}"
    session.history.add("描述性统计", {"字段": col}, summary, result_df=result_table)


def frequency_flow(session, df):
    col = pick_column(df, "请选择数值字段编号: ", predicate=analysis.is_numeric_column)
    if col is None:
        return
    bins = V.ask_int("请输入分箱数（默认 10）: ", default=10, min_value=1, max_value=200)
    method = choose("请选择分箱方式", BINNING_CHOICES)
    try:
        table = analysis.frequency_distribution(df, col, bins, method)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    show_table(table, f"频数分布：{col}（{bins}箱，{'等宽' if method == 'width' else '等频'}）", max_rows=200)
    session.history.add("频数分布", {"字段": col, "分箱数": bins, "方式": method},
                        f"{col} 分为 {len(table)} 个区间", result_df=table)


def correlation_flow(session, df):
    cols = pick_columns(df, "请选择数值字段编号（至少 2 个，多个用逗号分隔）: ",
                        predicate=analysis.is_numeric_column, min_count=2)
    if not cols:
        return
    method = choose("请选择相关系数方法", CORRELATION_CHOICES)
    try:
        corr = analysis.correlation_matrix(df, cols, method)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    table = corr.round(4)
    table.insert(0, "字段", table.index)
    table = table.reset_index(drop=True)
    show_table(table, f"相关系数矩阵（{method}）", max_rows=200)
    session.history.add("相关系数分析", {"字段": cols, "方法": method},
                        f"{len(cols)}个字段的{method}相关系数", result_df=table)


# ---------------------------------------------------------------------------
# 5. 数据拆分与导出
# ---------------------------------------------------------------------------

def module_export(session):
    options = [
        ("1", "按字段拆分预览（分组与合法工作表名）"),
        ("2", "拆分导出为独立 Excel 文件"),
        ("3", "拆分批量导出为 CSV 文件"),
        ("4", "导出当前工作表为单个文件（.xlsx/.csv）"),
        ("0", "返回主菜单"),
    ]
    while True:
        choice = ask_menu("数据拆分与导出", options)
        if choice == "0":
            return
        if not ensure_data(session):
            continue
        df = session.current_df()
        if choice == "1":
            split_preview_flow(session, df)
        elif choice == "2":
            split_excel_flow(session, df)
        elif choice == "3":
            split_csv_flow(session, df)
        elif choice == "4":
            export_current_flow(session, df)


def choose_format_config(session):
    """询问导出时是否应用已配置的格式化规则。"""
    count = session.format_rule_count()
    if count == 0:
        return None
    if V.ask_yes_no(f"是否应用已配置的格式化规则（共 {count} 项）", default=True):
        return session.format_config
    return None


def split_preview_flow(session, df):
    col = pick_column(df, "请选择拆分字段编号（建议选择分类型字段）: ")
    if col is None:
        return
    groups = exporter.split_by_column(df, col)
    table = pd.DataFrame({
        "分组取值": list(groups.keys()),
        "工作表名": [exporter.sanitize_sheet_name(k) for k in groups.keys()],
        "记录数": [len(g) for g in groups.values()],
    })
    show_table(table, f"拆分预览：共 {len(groups)} 个分组", max_rows=500)


def split_excel_flow(session, df):
    col = pick_column(df, "请选择拆分字段编号（建议选择分类型字段）: ")
    if col is None:
        return
    groups = exporter.split_by_column(df, col)
    out_dir = V.ask_str("请输入输出目录（直接回车使用默认 export_output）: ", default="export_output")
    cfg = choose_format_config(session)
    try:
        paths = exporter.export_split_excel(groups, out_dir, cfg)
    except Exception as exc:
        print(f"错误：导出失败（{exc}）")
        return
    print(f"\n导出完成，共生成 {len(paths)} 个 Excel 文件：")
    for p in paths:
        print(f"  {p}")
    session.history.add("拆分导出Excel", {"字段": col, "目录": out_dir, "应用格式化": cfg is not None},
                        f"生成{len(paths)}个Excel文件")


def split_csv_flow(session, df):
    col = pick_column(df, "请选择拆分字段编号（建议选择分类型字段）: ")
    if col is None:
        return
    groups = exporter.split_by_column(df, col)
    encoding = choose("请选择 CSV 编码", ENCODING_CHOICES)
    sep = choose("请选择 CSV 分隔符", SEPARATOR_CHOICES)
    out_dir = V.ask_str("请输入输出目录（直接回车使用默认 csv_output）: ", default="csv_output")
    cfg = choose_format_config(session)
    try:
        paths = exporter.export_split_csv(groups, out_dir, cfg, encoding, sep)
    except Exception as exc:
        print(f"错误：导出失败（{exc}）")
        return
    print(f"\n批量导出完成，共生成 {len(paths)} 个 CSV 文件：")
    for p in paths:
        print(f"  {p}")
    session.history.add("拆分批量导出CSV", {"字段": col, "目录": out_dir, "编码": encoding},
                        f"生成{len(paths)}个CSV文件")


def export_current_flow(session, df):
    path = V.ask_output_file("请输入输出文件路径（.xlsx 或 .csv）: ", (".xlsx", ".csv"))
    encoding, sep = "utf-8-sig", ","
    if path.lower().endswith(".csv"):
        encoding = choose("请选择 CSV 编码", ENCODING_CHOICES)
        sep = choose("请选择 CSV 分隔符", SEPARATOR_CHOICES)
    cfg = choose_format_config(session)
    try:
        exporter.export_dataframe(df, path, cfg, encoding, sep)
    except Exception as exc:
        print(f"错误：导出失败（{exc}）")
        return
    print(f"导出成功：{path}")
    session.history.add("导出当前数据", {"文件": path, "应用格式化": cfg is not None},
                        f"导出{len(df)}行数据")


# ---------------------------------------------------------------------------
# 6. 历史记录
# ---------------------------------------------------------------------------

def module_history(session):
    options = [
        ("1", "查看历史记录列表"),
        ("2", "查看记录详情与结果预览"),
        ("3", "加载历史结果为当前数据"),
        ("4", "保存历史结果到文件"),
        ("0", "返回主菜单"),
    ]
    while True:
        choice = ask_menu("历史记录", options)
        if choice == "0":
            return
        if choice == "1":
            list_history_flow(session)
        elif choice == "2":
            detail_history_flow(session)
        elif choice == "3":
            load_history_flow(session)
        elif choice == "4":
            save_history_flow(session)


def _select_record(session):
    records = session.history.list_records()
    if not records:
        print("提示：暂无历史记录。")
        return None
    rid = V.ask_int("请输入历史记录编号: ", min_value=1)
    record = session.history.get(rid)
    if record is None:
        print("错误：未找到该编号的历史记录。")
        return None
    return record


def list_history_flow(session):
    records = session.history.list_records()
    if not records:
        print("提示：暂无历史记录。")
        return
    table = pd.DataFrame([{
        "编号": r["id"],
        "时间": r["time"],
        "操作": r["operation"],
        "摘要": r["summary"],
        "结果数据": "有" if r.get("result_file") else "无",
    } for r in records])
    show_table(table, "历史记录列表", max_rows=1000)


def detail_history_flow(session):
    record = _select_record(session)
    if record is None:
        return
    print_title(f"历史记录详情 #{record['id']}")
    print(f"时间：{record['time']}")
    print(f"操作：{record['operation']}")
    print(f"摘要：{record['summary']}")
    print("参数：" + json.dumps(record.get("params", {}), ensure_ascii=False, default=str))
    if record.get("result_file"):
        try:
            df = session.history.load_result(record["id"])
            show_table(df, "结果预览", max_rows=PREVIEW_ROWS)
        except Exception as exc:
            print(f"错误：无法加载结果（{exc}）")
    else:
        print("该记录没有保存结果数据。")


def load_history_flow(session):
    record = _select_record(session)
    if record is None:
        return
    try:
        df = session.history.load_result(record["id"])
    except Exception as exc:
        print(f"错误：无法加载结果（{exc}）")
        return
    if session.has_data() and V.ask_yes_no("是否用该结果替换当前工作表数据", default=False):
        session.replace_current(df)
        print("已用历史结果替换当前工作表数据。")
    else:
        name = f"历史结果_{record['id']}"
        base, idx = name, 1
        while name in session.sheets:
            name = f"{base}_{idx}"
            idx += 1
        session.sheets[name] = df
        session.active_sheet = name
        print(f"已将历史结果加载为新工作表 '{name}'（共 {len(df)} 行）。")


def save_history_flow(session):
    record = _select_record(session)
    if record is None:
        return
    if not record.get("result_file"):
        print("提示：该记录没有保存结果数据，无法导出。")
        return
    path = V.ask_output_file("请输入保存路径（.csv 或 .xlsx）: ", (".csv", ".xlsx"))
    try:
        session.history.export_result(record["id"], path)
    except Exception as exc:
        print(f"错误：保存失败（{exc}）")
        return
    print(f"历史结果已保存到：{path}")


# ---------------------------------------------------------------------------
# 主循环与模块调度
# ---------------------------------------------------------------------------

MODULE_HANDLERS = {
    "1": module_import,
    "2": module_format,
    "3": module_clean,
    "4": module_stats,
    "5": module_export,
    "6": module_history,
}


def main_menu_choice():
    print_title("主菜单")
    for key, label in MAIN_OPTIONS:
        print(f"  {key}. {label}")
    while True:
        try:
            raw = V.read_input("请输入功能编号（子菜单中可输入 #编号 直接跳转）: ")
        except NavigateSignal as signal:
            return signal.target
        if raw in MAIN_KEYS:
            return raw
        print("输入错误：请输入主菜单中列出的编号。")


def dispatch(session, key):
    """运行指定模块；模块内请求跳转时切换到目标模块，返回主菜单时结束。"""
    while key and key != "0":
        handler = MODULE_HANDLERS.get(key)
        if handler is None:
            return
        try:
            handler(session)
            return
        except NavigateSignal as signal:
            key = signal.target
        except (KeyboardInterrupt, EOFError):
            raise
        except Exception as exc:
            print(f"错误：操作失败（{exc}），已返回主菜单。")
            return


def run_app():
    """程序入口：启动交互式命令行主循环。"""
    session = Session()
    print("欢迎使用命令行数据预处理与分析工具")
    try:
        while True:
            key = main_menu_choice()
            if key == "0":
                print("感谢使用，再见！")
                return
            dispatch(session, key)
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
