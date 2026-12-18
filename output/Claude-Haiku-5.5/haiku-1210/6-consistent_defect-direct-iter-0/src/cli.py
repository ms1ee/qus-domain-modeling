"""Interactive command-line menus."""

import codecs
from typing import Any, Dict, Optional

import pandas as pd

from . import analysis, data_io, data_processor as dp, exporter
from .state import Session
from .utils import (
    BackToMain,
    ExitProgram,
    ShowHistory,
    SwitchMenu,
    MAIN_MENU_COUNT,
    ask_float,
    ask_int,
    ask_items,
    ask_menu,
    ask_text,
    ask_yes_no,
    pick_option,
    print_dataframe,
    print_error,
    print_options,
    print_title,
)

MAIN_OPTIONS = ["数据导入", "数据格式操作", "数据内容清洗", "统计分析", "数据拆分与导出", "历史记录"]
DELIMITER_LABELS = list(dp.DELIMITERS.keys())
TEXT_MARK_LABELS = ["不加标记", "单引号 '", "双引号 \""]
TEXT_MARK_KEYS = ["none", "single", "double"]
STRING_LABELS = ["转大写", "转小写", "首字母大写", "去除首尾空格", "去除所有空格", "过滤特殊字符"]
STRING_KEYS = ["upper", "lower", "title", "strip", "remove_spaces", "remove_special"]


# ---------------------------------------------------------------- helpers

def _require_df(session: Session) -> Optional[pd.DataFrame]:
    df = session.current_df
    if df is None:
        print("提示：当前没有数据，请先在【数据导入】中导入Excel文件。")
    return df


def _offer_save(result: pd.DataFrame) -> None:
    if ask_yes_no("是否将该结果保存为文件？(y/n): "):
        path = ask_text("请输入保存路径（.xlsx 或 .csv）: ")
        try:
            saved = exporter.export_dataframe(result, path)
            print(f"已保存：{saved}")
        except (OSError, ValueError) as exc:
            print_error(f"保存失败：{exc}")


def show_result(session: Session, result: pd.DataFrame, operation: str,
                description: str) -> None:
    """Preview a result, record it in history and offer saving (no replacement)."""
    print_title(f"{operation} 结果预览")
    print_dataframe(result, max_rows=10)
    session.history.add(operation, description, result)
    _offer_save(result)


def apply_result(session: Session, result: pd.DataFrame, operation: str,
                 description: str) -> None:
    """Preview a result, optionally replace the current worksheet data, record history."""
    print_title(f"{operation} 结果预览")
    print_dataframe(result, max_rows=10)
    replace = ask_yes_no("是否用该结果替换当前工作表数据？(y/n): ")
    if replace:
        session.set_current_df(result)
        print("已替换当前工作表数据。")
    session.history.add(operation, description + ("（已替换当前数据）" if replace else "（未替换）"), result)
    _offer_save(result)


def ask_numeric_column(df: pd.DataFrame, prompt: str):
    columns = list(df.columns)
    while True:
        column = ask_items(prompt, columns, single=True)[0]
        if analysis.is_numeric_field(df[column]):
            return column
        print(f"输入无效：字段 '{column}' 不是数值字段。")


def _format_stats(stats: Dict[str, Any]) -> None:
    if "mean" in stats:
        print(f"  均值      : {stats['mean']:.4f}")
        print(f"  中位数    : {stats['median']:.4f}")
        print(f"  标准差    : {stats['std']:.4f}")
        print(f"  极差      : {stats['range']:.4f}")
        print(f"  25%分位数 : {stats['quartiles']['25%']:.4f}")
        print(f"  75%分位数 : {stats['quartiles']['75%']:.4f}")
    else:
        print(f"  唯一值数量: {stats['unique_count']}")
        print(f"  众数      : {stats['mode']}")
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [stats["frequencies"][k] for k in stats["counts"].keys()],
        })
        print_dataframe(table, max_rows=30)


def _ask_formatter(df: pd.DataFrame):
    if not ask_yes_no("是否应用格式化规则（数值字段统一保留小数位）？(y/n): "):
        return None
    decimals = ask_int("请输入小数位数（0-10，默认2）: ", 0, 10, default=2)
    numeric_cols = [c for c in df.columns if analysis.is_numeric_field(df[c])]

    def _formatter(part: pd.DataFrame) -> pd.DataFrame:
        cols = [c for c in numeric_cols if c in part.columns]
        return dp.format_numeric(part, cols, "decimal", decimals) if cols else part

    return _formatter


# ---------------------------------------------------------------- menus

def menu_import(session: Session) -> None:
    while True:
        print_title("数据导入")
        print_options(["导入Excel文件（选择工作表）", "查看当前数据元信息",
                       "数据预览", "切换当前工作表"])
        choice = ask_menu(4)
        if choice == 0:
            return
        if choice == 1:
            import_file(session)
            continue
        if session.current_df is None and choice in (2, 3, 4):
            print("提示：当前没有数据，请先导入Excel文件。")
            continue
        if choice == 2:
            print_title("数据元信息")
            print_dataframe(data_io.get_metadata(session.current_df), max_rows=500)
        elif choice == 3:
            n = ask_int("请输入预览行数（默认10）: ", min_value=1, default=10)
            print_title(f"数据预览（当前工作表：{session.current_sheet}）")
            print_dataframe(data_io.preview(session.current_df, n), max_rows=n)
        elif choice == 4:
            switch_sheet(session)


def import_file(session: Session) -> None:
    path = ask_text("请输入Excel文件路径: ").strip('"')
    try:
        data_io.validate_file_path(path)
        names = data_io.list_sheet_names(path)
    except data_io.DataImportError as exc:
        print_error(str(exc))
        return
    print(f"检测到 {len(names)} 个工作表：")
    for index, name in enumerate(names, start=1):
        print(f"  {index}. {name}")
    raw = ask_text("请输入要导入的工作表编号或名称（多个用逗号分隔，输入 all 批量导入全部）: ")
    selected = None
    if raw.lower() != "all":
        try:
            selected = ask_items_from_text(raw, names)
        except ValueError as exc:
            print_error(str(exc))
            return
    try:
        workbook = data_io.read_sheets(path, selected)
    except data_io.DataImportError as exc:
        print_error(str(exc))
        return
    session.workbook = workbook
    session.source_path = path
    session.current_sheet = next(iter(workbook))
    print(f"导入成功，已导入工作表：{', '.join(workbook.keys())}")
    print(f"当前工作表：{session.current_sheet}")
    session.history.add("数据导入", f"导入文件 {path}，工作表：{', '.join(workbook.keys())}")


def ask_items_from_text(raw: str, options) -> list:
    from .utils import resolve_items
    return resolve_items(raw, options)


def switch_sheet(session: Session) -> None:
    names = list(session.workbook.keys())
    idx = pick_option(names, "请选择要切换的工作表")
    if idx is None:
        return
    session.current_sheet = names[idx]
    print(f"已切换到工作表：{session.current_sheet}")


def menu_format(session: Session) -> None:
    while True:
        print_title("数据格式操作")
        print_options(["行列转换", "枚举值替换", "数值格式化", "日期标准化", "字符串处理"])
        choice = ask_menu(5)
        if choice == 0:
            return
        df = _require_df(session)
        if df is None:
            continue
        if choice == 1:
            transform_menu(session, df)
        elif choice == 2:
            mapping_flow(session, df)
        elif choice == 3:
            numeric_format_flow(session, df)
        elif choice == 4:
            date_flow(session, df)
        else:
            string_flow(session, df)


def transform_menu(session: Session, df: pd.DataFrame) -> None:
    print_title("行列转换")
    print_options(["行转列（按聚合键汇总）", "列转行（逐行模式，分隔符固定为逗号）"])
    choice = ask_menu(2)
    if choice == 0:
        return
    columns = list(df.columns)
    if choice == 1:
        key = ask_items("请选择聚合键字段（字段名或编号）: ", columns, single=True)[0]
        value = ask_items("请选择值字段（字段名或编号）: ", columns, single=True)[0]
        idx = pick_option(DELIMITER_LABELS, "请选择分隔符")
        if idx is None:
            return
        delimiter = dp.DELIMITERS[DELIMITER_LABELS[idx]]
        connector = ask_text("请输入连接符（可留空直接回车）: ", allow_empty=True, strip=False)
        prefix = ask_text("请输入前缀文本（可留空）: ", allow_empty=True, strip=False)
        suffix = ask_text("请输入后缀文本（可留空）: ", allow_empty=True, strip=False)
        result = dp.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
        apply_result(session, result, "行转列",
                     f"聚合键 {key}，值字段 {value}，分隔符 '{DELIMITER_LABELS[idx]}'")
    else:
        cols = ask_items("请选择要合并的字段（多个用逗号分隔）: ", columns)
        idx = pick_option(TEXT_MARK_LABELS, "请选择文本标记方式")
        if idx is None:
            return
        connector = ask_text("请输入连接符（可留空直接回车）: ", allow_empty=True, strip=False)
        prefix = ask_text("请输入前缀文本（可留空）: ", allow_empty=True, strip=False)
        suffix = ask_text("请输入后缀文本（可留空）: ", allow_empty=True, strip=False)
        result = dp.column_to_row(df, cols, connector, prefix, suffix, TEXT_MARK_KEYS[idx])
        apply_result(session, result, "列转行",
                     f"字段 {', '.join(map(str, cols))}，文本标记 {TEXT_MARK_LABELS[idx]}")


def mapping_flow(session: Session, df: pd.DataFrame) -> None:
    column = ask_items("请选择要替换枚举值的字段: ", list(df.columns), single=True)[0]
    uniques = df[column].dropna().unique()[:20]
    print("该字段的部分取值：" + ", ".join(str(v) for v in uniques))
    raw = ask_text("请输入映射关系（格式 原值=新值，多组用逗号或分号分隔）: ")
    mapping: Dict[str, str] = {}
    try:
        import re
        for pair in re.split(r"[,，;；]", raw):
            pair = pair.strip()
            if not pair:
                continue
            if "=" not in pair:
                raise ValueError(f"映射项 '{pair}' 缺少等号，应为 原值=新值。")
            key, value = [part.strip() for part in pair.split("=", 1)]
            if not key:
                raise ValueError("映射的原值不能为空。")
            if key in mapping:
                raise ValueError(f"原值 '{key}' 重复定义。")
            mapping[key] = value
        if not mapping:
            raise ValueError("未输入有效的映射关系。")
    except ValueError as exc:
        print_error(str(exc))
        return
    present = [k for k in mapping if k in set(str(v) for v in df[column].dropna())]
    if not present:
        print("提示：映射中的原值在该字段中均未出现，结果与原数据一致。")
    result = dp.map_values(df, column, mapping)
    apply_result(session, result, "枚举值替换", f"字段 {column}，映射 {mapping}")


def numeric_format_flow(session: Session, df: pd.DataFrame) -> None:
    numeric_cols = [c for c in df.columns if analysis.is_numeric_field(df[c])]
    if not numeric_cols:
        print("提示：当前数据没有数值字段。")
        return
    cols = ask_items("请选择要格式化的数值字段（多个用逗号分隔）: ", numeric_cols)
    idx = pick_option(["小数位保留", "百分比", "科学计数法"], "请选择格式化方式")
    if idx is None:
        return
    mode = dp.NUMBER_FORMAT_MODES[idx]
    decimals = ask_int("请输入小数位数（0-15，默认2）: ", 0, 15, default=2)
    result = dp.format_numeric(df, cols, mode, decimals)
    apply_result(session, result, "数值格式化",
                 f"字段 {', '.join(map(str, cols))}，模式 {mode}，小数位 {decimals}")


def date_flow(session: Session, df: pd.DataFrame) -> None:
    column = ask_items("请选择日期字段: ", list(df.columns), single=True)[0]
    idx = pick_option(["ISO 8601 日期 (YYYY-MM-DD)", "ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)"],
                      "请选择日期输出格式")
    if idx is None:
        return
    result = dp.standardize_dates(df, column, include_time=(idx == 1))
    apply_result(session, result, "日期标准化", f"字段 {column}，格式 {'日期时间' if idx else '日期'}")


def string_flow(session: Session, df: pd.DataFrame) -> None:
    cols = ask_items("请选择要处理的字符串字段（多个用逗号分隔）: ", list(df.columns))
    idx = pick_option(STRING_LABELS, "请选择字符串处理方式")
    if idx is None:
        return
    result = dp.process_strings(df, cols, STRING_KEYS[idx])
    apply_result(session, result, "字符串处理", f"字段 {', '.join(map(str, cols))}，{STRING_LABELS[idx]}")


def menu_clean(session: Session) -> None:
    while True:
        print_title("数据内容清洗")
        print_options(["缺失值统计", "缺失值处理（删除/填充）", "IQR异常值检测",
                       "异常值处理（标记/替换）", "Z-score标准化与阈值检测"])
        choice = ask_menu(5)
        if choice == 0:
            return
        df = _require_df(session)
        if df is None:
            continue
        if choice == 1:
            missing_stats_flow(session, df)
        elif choice == 2:
            missing_handle_flow(session, df)
        elif choice == 3:
            iqr_detect_flow(session, df)
        elif choice == 4:
            outlier_handle_flow(session, df)
        else:
            zscore_flow(session, df)


def missing_stats_flow(session: Session, df: pd.DataFrame) -> None:
    stats = dp.missing_record_stats(df)
    print_title("缺失值统计（按记录维度）")
    for key, value in stats.items():
        if "占比" in key:
            print(f"  {key}: {value:.2%}")
        else:
            print(f"  {key}: {value}")
    session.history.add("缺失值统计", "按记录维度统计缺失值", stats)


def missing_handle_flow(session: Session, df: pd.DataFrame) -> None:
    idx = pick_option(["删除含缺失值的记录", "填充数值字段的缺失值"], "请选择处理方式")
    if idx is None:
        return
    if idx == 0:
        cols = ask_items("请选择判断缺失的字段（直接回车表示全部字段）: ",
                         list(df.columns), allow_empty=True)
        result = dp.delete_missing_rows(df, cols or None)
        apply_result(session, result, "删除缺失值",
                     f"删除前 {len(df)} 行，删除后 {len(result)} 行")
    else:
        column = ask_numeric_column(df, "请选择要填充的数值字段（字段名或编号）: ")
        m = pick_option(["均值", "中位数", "众数", "自定义值"], "请选择填充方式")
        if m is None:
            return
        if m == 3:
            method = str(ask_float("请输入自定义填充值: "))
        else:
            method = ["mean", "median", "mode"][m]
        result = dp.handle_missing_values_fill(df, column, method)
        apply_result(session, result, "缺失值填充", f"字段 {column}，填充方式 {method}")


def iqr_detect_flow(session: Session, df: pd.DataFrame) -> None:
    column = ask_numeric_column(df, "请选择要检测异常值的数值字段（字段名或编号）: ")
    numeric = analysis.numeric_column(df, column)
    lower, upper, q1, q3, iqr = analysis.iqr_bounds(numeric)
    print_title("IQR异常值检测")
    print(f"  Q1={q1:.4f}  Q3={q3:.4f}  IQR={iqr:.4f}")
    print(f"  正常范围: [{lower:.4f}, {upper:.4f}]")
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"  异常值数量: {len(outliers)}")
    show_result(session, outliers, "IQR异常值检测",
                f"字段 {column}，范围 [{lower:.4f}, {upper:.4f}]，异常值 {len(outliers)} 条")


def outlier_handle_flow(session: Session, df: pd.DataFrame) -> None:
    column = ask_numeric_column(df, "请选择要处理异常值的数值字段（字段名或编号）: ")
    m = pick_option(["IQR算法", "Z-score算法"], "请选择异常值检测方法")
    if m is None:
        return
    method = "iqr" if m == 0 else "zscore"
    threshold = 3.0
    if method == "zscore":
        threshold = ask_float("请输入Z-score阈值（默认3.0，需大于0）: ", min_value=1e-9, default=3.0)
    action = pick_option(["标记异常值（新增标记列）", "替换为非异常值中位数",
                          "截断至IQR边界（仅IQR算法）"], "请选择处理方式")
    if action is None:
        return
    if action == 2 and method != "iqr":
        print_error("截断至IQR边界仅适用于IQR算法。")
        return
    if action == 0:
        result = dp.mark_outliers(df, column, method, threshold)
        operation_desc = "标记异常值"
    elif action == 1:
        result = dp.replace_outliers(df, column, method, "median", threshold)
        operation_desc = "替换为中位数"
    else:
        result = dp.replace_outliers(df, column, "iqr", "clip", threshold)
        operation_desc = "截断至IQR边界"
    apply_result(session, result, "异常值处理",
                 f"字段 {column}，方法 {method}，{operation_desc}")


def zscore_flow(session: Session, df: pd.DataFrame) -> None:
    column = ask_numeric_column(df, "请选择数值字段（字段名或编号）: ")
    threshold = ask_float("请输入Z-score阈值（默认3.0，需大于0）: ", min_value=1e-9, default=3.0)
    result = dp.zscore_transform(df, column, threshold)
    apply_result(session, result, "Z-score标准化",
                 f"字段 {column}，阈值 {threshold}")


def menu_stats(session: Session) -> None:
    while True:
        print_title("统计分析")
        print_options(["描述性统计", "数据分布分析（频数分布）", "相关系数分析"])
        choice = ask_menu(3)
        if choice == 0:
            return
        df = _require_df(session)
        if df is None:
            continue
        if choice == 1:
            descriptive_flow(session, df)
        elif choice == 2:
            distribution_flow(session, df)
        else:
            correlation_flow(session, df)


def descriptive_flow(session: Session, df: pd.DataFrame) -> None:
    cols = ask_items("请选择要统计的字段（多个用逗号分隔，直接回车表示全部）: ",
                     list(df.columns), allow_empty=True) or list(df.columns)
    all_stats: Dict[str, Any] = {}
    for column in cols:
        try:
            stats = analysis.get_descriptive_stats(df, column)
        except ValueError as exc:
            print_error(str(exc))
            continue
        all_stats[str(column)] = stats
        print_title(f"字段：{column}（{'数值型' if 'mean' in stats else '分类型'}）")
        _format_stats(stats)
    if all_stats:
        session.history.add("描述性统计", f"字段 {', '.join(map(str, cols))}", all_stats)


def distribution_flow(session: Session, df: pd.DataFrame) -> None:
    column = ask_numeric_column(df, "请选择数值字段（字段名或编号）: ")
    idx = pick_option(["等宽分箱", "等频分箱"], "请选择分箱方式")
    if idx is None:
        return
    method = "width" if idx == 0 else "frequency"
    bins = ask_int("请输入分箱数量（1-200，默认10）: ", 1, 200, default=10)
    table = analysis.frequency_distribution(df, column, bins, method)
    show_result(session, table, "频数分布",
                f"字段 {column}，{'等宽' if method == 'width' else '等频'}分箱 {bins} 组")


def correlation_flow(session: Session, df: pd.DataFrame) -> None:
    numeric_cols = [c for c in df.columns if analysis.is_numeric_field(df[c])]
    cols = ask_items("请选择数值字段（多个用逗号分隔，直接回车表示全部数值字段）: ",
                     numeric_cols, allow_empty=True)
    idx = pick_option(["Pearson", "Spearman"], "请选择相关系数方法")
    if idx is None:
        return
    method = "pearson" if idx == 0 else "spearman"
    corr = analysis.correlation_matrix(df, cols or None, method)
    table = corr.reset_index().rename(columns={"index": "字段"})
    show_result(session, table, "相关系数分析", f"方法 {method}")


def menu_export(session: Session) -> None:
    while True:
        print_title("数据拆分与导出")
        print_options(["按分类字段拆分并导出Excel（多工作表）", "批量导出CSV"])
        choice = ask_menu(2)
        if choice == 0:
            return
        df = _require_df(session)
        if df is None:
            continue
        try:
            if choice == 1:
                split_excel_flow(session, df)
            else:
                split_csv_flow(session, df)
        except (OSError, ValueError) as exc:
            print_error(f"导出失败：{exc}")


def _split_column(df: pd.DataFrame):
    return ask_items("请选择用于拆分的分类字段（字段名或编号）: ", list(df.columns), single=True)[0]


def split_excel_flow(session: Session, df: pd.DataFrame) -> None:
    column = _split_column(df)
    parts = exporter.split_by_column(df, column)
    print(f"将拆分为 {len(parts)} 个工作表：{', '.join(parts.keys())}")
    formatter = _ask_formatter(df)
    path = ask_text("请输入输出Excel文件路径（.xlsx）: ")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    saved = exporter.export_split_excel(parts, path, formatter)
    print(f"导出成功：{saved}")
    session.history.add("数据拆分导出(Excel)", f"字段 {column}，工作表 {len(parts)} 个，文件 {saved}")


def split_csv_flow(session: Session, df: pd.DataFrame) -> None:
    column = _split_column(df)
    parts = exporter.split_by_column(df, column)
    print(f"将拆分为 {len(parts)} 个CSV文件")
    idx = pick_option(DELIMITER_LABELS, "请选择CSV分隔符")
    if idx is None:
        return
    delimiter = dp.DELIMITERS[DELIMITER_LABELS[idx]]
    encoding = ask_text("请输入编码（默认 utf-8-sig）: ", allow_empty=True) or "utf-8-sig"
    try:
        codecs.lookup(encoding)
    except LookupError:
        print_error(f"无效的编码：{encoding}")
        return
    formatter = _ask_formatter(df)
    directory = ask_text("请输入导出目录: ")
    files = exporter.export_csv_batch(parts, directory, delimiter, encoding, formatter)
    print(f"导出成功，共 {len(files)} 个文件：")
    for file_path in files:
        print(f"  {file_path}")
    session.history.add("批量导出CSV", f"字段 {column}，文件数 {len(files)}，目录 {directory}")


def menu_history(session: Session) -> None:
    while True:
        print_title("历史记录")
        print_options(["查看历史列表", "查看某条记录的结果", "保存历史记录到JSON文件",
                       "从JSON文件加载历史记录"])
        choice = ask_menu(4)
        if choice == 0:
            return
        try:
            if choice == 1:
                session.history.show_list()
            elif choice == 2:
                index = ask_int("请输入记录序号: ", min_value=1)
                session.history.show_detail(index)
            elif choice == 3:
                path = ask_text("请输入保存路径（.json）: ")
                session.history.save(path)
                print(f"历史记录已保存：{path}")
            else:
                path = ask_text("请输入历史文件路径（.json）: ")
                count = session.history.load(path)
                print(f"已加载 {count} 条历史记录。")
        except (ValueError, OSError) as exc:
            print_error(str(exc))


HANDLERS = {
    1: menu_import,
    2: menu_format,
    3: menu_clean,
    4: menu_stats,
    5: menu_export,
    6: menu_history,
}


def run() -> None:
    """Start the interactive program."""
    session = Session()
    print("欢迎使用命令行数据预处理与分析工具")
    print("提示：输入 m 返回主菜单，输入 m<编号> 直接切换功能（如 m3），输入 h 查看历史，输入 q 退出。")
    pending: Optional[int] = None
    while True:
        try:
            if pending is None:
                print_title("主菜单")
                print_options(MAIN_OPTIONS, zero_label="退出程序")
                choice = ask_menu(len(MAIN_OPTIONS))
                if choice == 0:
                    break
                pending = choice
            HANDLERS[pending](session)
            pending = None
        except SwitchMenu as exc:
            pending = exc.target
        except BackToMain:
            pending = None
        except ShowHistory:
            session.history.show_list()
            pending = None
        except ExitProgram:
            break
        except (EOFError, KeyboardInterrupt):
            print()
            break
        except Exception as exc:  # keep the session alive on unexpected errors
            print_error(f"操作失败：{exc}")
            pending = None
    print("程序已退出。")
