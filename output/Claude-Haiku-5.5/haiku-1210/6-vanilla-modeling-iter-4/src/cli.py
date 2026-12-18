"""Interactive command-line menus. All user-facing messages are in Chinese."""
from __future__ import annotations

import os
from typing import Callable, List, Optional, Tuple

import pandas as pd

from analysis import (
    correlation_coefficient,
    correlation_matrix,
    detect_outliers_iqr,
    detect_outliers_zscore,
    frequency_distribution,
    get_descriptive_stats,
    iqr_bounds,
    zscore_bounds,
)
from data_io import describe_fields, open_workbook, preview_frame, read_sheets
from data_processor import (
    delete_missing_rows,
    handle_missing_values_fill,
    handle_outliers,
    missing_statistics_by_field,
    missing_statistics_by_record,
    zscore_normalize,
)
from export import export_split_csv, export_split_excel, split_by_field
from formatting import FormattingRule, apply_formatting, load_mapping_table
from session import Session
from transform import TEXT_MARKS, column_to_row, row_to_column
from utils import (
    ExitProgram,
    SwitchMenu,
    ask,
    print_dataframe,
    print_error,
    print_info,
    print_numbered,
    print_title,
    prompt_column,
    prompt_columns,
    prompt_float,
    prompt_index,
    prompt_int,
    prompt_text,
    prompt_yes_no,
    column_candidates,
)

MAIN_MENU_ITEMS = [
    "数据导入",
    "数据格式操作",
    "数据内容清洗",
    "统计分析",
    "数据拆分与导出",
    "操作历史",
]
CSV_DELIMITERS: List[Tuple[str, str]] = [(",", "逗号 ,"), (";", "分号 ;"), ("\t", "Tab 制表符"), (" ", "空格")]
TRANSFORM_DELIMITERS: List[Tuple[Optional[str], str]] = [(None, "自动识别(推荐)")] + CSV_DELIMITERS
TEXT_MARK_OPTIONS: List[Tuple[str, str]] = [("single", "单引号 '"), ("double", '双引号 "'), ("none", "不加标记")]
CSV_ENCODINGS = [("utf-8", "UTF-8"), ("utf-8-sig", "UTF-8 (带BOM，Excel兼容)"), ("gbk", "GBK")]


# ---------------------------------------------------------------- helpers

def _safe(action: Callable, *args) -> None:
    """Run an action, printing Chinese error messages. Navigation exceptions pass through."""
    try:
        action(*args)
    except (SwitchMenu, ExitProgram):
        raise
    except Exception as exc:  # noqa: BLE001 - report any operation failure to the user
        print_error(str(exc) or exc.__class__.__name__)


def _commit_result(session: Session, name: str, df: pd.DataFrame) -> None:
    print_info(f"处理完成: 共 {len(df)} 行, {df.shape[1]} 列")
    print_dataframe(df, limit=session.preview_rows)
    if prompt_yes_no("是否将结果设为当前工作表数据? (y/n): ", default=False):
        session.set_current_df(df)
        print_info("已更新当前数据。")
    _offer_save(session, name, df)


def _offer_save(session: Session, name: str, df: Optional[pd.DataFrame]) -> None:
    if df is not None and prompt_yes_no("是否保存本次结果到历史记录并导出CSV? (y/n): ", default=True):
        record = session.history.add(name, df)
        print_info(f"结果已保存至: {record.result_path}")
    else:
        session.history.add(name)
        print_info("已记录到操作历史。")


def _output_dir(session: Session, sub: str) -> str:
    default = os.path.join(session.output_dir, sub)
    return prompt_text(f"请输入输出目录 (默认 {default}): ", default=default)


def _ask_apply_formatting(session: Session) -> bool:
    if session.formatting_rule is None:
        return False
    return prompt_yes_no("是否应用已配置的格式化规则? (y/n): ", default=True)


def _apply_if(session: Session, df: pd.DataFrame, apply: bool) -> pd.DataFrame:
    if apply and session.formatting_rule is not None:
        return apply_formatting(df, session.formatting_rule)
    return df


def run_submenu(title: str, options: List[Tuple[str, Callable[[], None]]]) -> None:
    while True:
        print_title(title)
        for index, (label, _) in enumerate(options, 1):
            print(f"  {index}. {label}")
        print("  0. 返回主菜单")
        choice = prompt_int("请选择操作编号: ", min_value=0, max_value=len(options))
        if choice == 0:
            return
        _safe(options[choice - 1][1])


def show_main_menu() -> int:
    print_title("主菜单")
    for index, item in enumerate(MAIN_MENU_ITEMS, 1):
        print(f"  {index}. {item}")
    print("  0. 退出程序")
    print("提示: 输入 m 返回主菜单；输入 @编号 直接切换功能（如 @3）。")
    return prompt_int("请选择功能编号: ", min_value=0, max_value=len(MAIN_MENU_ITEMS))


# ---------------------------------------------------------------- 1. data import

def action_import(session: Session) -> None:
    path = prompt_text("请输入 Excel 文件路径 (.xlsx/.xls): ").strip('"')
    workbook = open_workbook(path)
    print_info(f"文件格式: {workbook.format}, 工作表数量: {workbook.sheet_count}")
    print_numbered(workbook.sheet_names)
    print_info("输入单个编号选择一个工作表；输入多个编号(逗号分隔)批量导入；输入 all 导入全部。")
    selected = _select_sheets(workbook.sheet_names)
    datasets = read_sheets(workbook.file_path, selected)
    session.file_path = workbook.file_path
    session.sheet_names = list(workbook.sheet_names)
    session.datasets = datasets
    session.current_sheet = selected[0]
    print_info(f"已导入 {len(selected)} 个工作表，当前工作表: {selected[0]}")


def _select_sheets(names: List[str]) -> List[str]:
    while True:
        text = prompt_text("请选择工作表编号: ").lower()
        if text == "all":
            return list(names)
        parts = [p.strip() for p in text.replace("，", ",").split(",") if p.strip()]
        try:
            indices = [int(p) for p in parts]
        except ValueError:
            print_error("请输入工作表编号、多个编号(逗号分隔)或 all。")
            continue
        if not indices or any(i < 1 or i > len(names) for i in indices):
            print_error("工作表编号超出范围。")
            continue
        selected: List[str] = []
        for i in indices:
            if names[i - 1] not in selected:
                selected.append(names[i - 1])
        return selected


def action_switch_sheet(session: Session) -> None:
    if not session.datasets:
        raise ValueError("请先导入数据。")
    names = list(session.datasets.keys())
    print_numbered(names)
    index = prompt_int("请选择要切换到的工作表编号: ", min_value=1, max_value=len(names))
    session.current_sheet = names[index - 1]
    print_info(f"当前工作表已切换为: {session.current_sheet}")


def action_metadata(session: Session) -> None:
    df = session.require_df()
    print_info(f"当前工作表: {session.current_sheet}，行数: {len(df)}，列数: {df.shape[1]}")
    meta = describe_fields(df)
    meta["缺失比例"] = meta["缺失比例"].map(lambda x: f"{x:.2%}")
    print_dataframe(meta)


def action_preview(session: Session) -> None:
    df = session.require_df()
    rows = prompt_int(f"请输入预览行数 (当前 {session.preview_rows}，回车保持不变): ",
                      default=session.preview_rows, min_value=1, max_value=100000)
    session.preview_rows = rows
    print_dataframe(preview_frame(df, rows))


def menu_import(session: Session) -> None:
    run_submenu("数据导入", [
        ("导入 Excel 文件", lambda: action_import(session)),
        ("切换当前工作表", lambda: action_switch_sheet(session)),
        ("查看数据元信息", lambda: action_metadata(session)),
        ("数据预览", lambda: action_preview(session)),
    ])


# ---------------------------------------------------------------- 2. format operations

def action_transform(session: Session) -> None:
    df = session.require_df()
    index = prompt_index("请选择转换方式:", [
        "行转列 (按聚合键汇总，值展开为多列)",
        "列转行 (按分隔符逐行拆分)",
    ])
    if index == 0:
        key = prompt_column(df, "请选择聚合键字段(编号或名称): ")
        value = prompt_column(df, "请选择值字段(编号或名称): ")
        connector = prompt_text("请输入中间连接符(用于生成列名，回车默认 '_'): ",
                                default="_", allow_empty=True)
        prefix = prompt_text("请输入前缀文本(可留空): ", allow_empty=True)
        suffix = prompt_text("请输入后缀文本(可留空): ", allow_empty=True)
        result = row_to_column(df, key, value, connector, prefix, suffix)
        _commit_result(session, "行转列", result)
    else:
        column = prompt_column(df, "请选择需要拆分的字段(编号或名称): ")
        d_index = prompt_index("请选择分隔符:", [label for _, label in TRANSFORM_DELIMITERS])
        delimiter = TRANSFORM_DELIMITERS[d_index][0]
        m_index = prompt_index("请选择文本标记方式:", [label for _, label in TEXT_MARK_OPTIONS])
        text_mark = TEXT_MARK_OPTIONS[m_index][0]
        prefix = prompt_text("请输入前缀文本(可留空): ", allow_empty=True)
        suffix = prompt_text("请输入后缀文本(可留空): ", allow_empty=True)
        connector = prompt_text("请输入中间连接符(用于生成合并列，留空则不生成): ", allow_empty=True) or None
        result = column_to_row(df, column, delimiter, prefix, suffix, text_mark, connector)
        _commit_result(session, "列转行", result)


def action_formatting(session: Session) -> None:
    df = session.require_df()
    rule = FormattingRule()
    if prompt_yes_no("是否进行枚举值替换(映射表)? (y/n): ", default=False):
        path = prompt_text("请输入映射表路径(xlsx/xls/csv，第一列原值、第二列替换值，首行为表头): ").strip('"')
        mapping = load_mapping_table(path)
        print_info(f"映射表已加载，共 {len(mapping)} 条映射。")
        rule.mapping_file_path = path
    if prompt_yes_no("是否设置小数位数? (y/n): ", default=False):
        rule.decimal_places = prompt_int("请输入小数位数 (0-10): ", min_value=0, max_value=10)
    n_index = prompt_index("请选择数值格式:", ["保持原格式", "百分比格式", "科学计数法"])
    rule.number_format = [None, "percent", "scientific"][n_index]
    if prompt_yes_no("是否标准化日期字段? (y/n): ", default=False):
        d_index = prompt_index("请选择日期格式:", [
            "ISO 8601 (YYYY-MM-DD)",
            "自定义格式 (支持 YYYY MM DD HH mm ss，如 YYYY/MM/DD HH:mm:ss)",
        ])
        if d_index == 0:
            rule.date_format = "ISO"
        else:
            rule.date_format = prompt_text("请输入自定义日期格式: ")
        rule.date_columns = prompt_columns(
            df, "请输入需要标准化的日期字段(编号或名称，逗号分隔，留空仅处理日期类型字段): ",
            allow_empty=True)
    s_index = prompt_index("请选择字符串处理方式:", [
        "转大写", "转小写", "首字母大写", "去除所有空白字符", "过滤特殊字符", "不处理"])
    rule.string_processing_mode = [
        "upper", "lower", "title", "remove_spaces", "filter_special", None][s_index]
    if rule.mapping_file_path or rule.string_processing_mode:
        rule.target_columns = prompt_columns(
            df, "请输入应用映射/文本处理的字段(编号或名称，留空表示所有文本字段): ", allow_empty=True)
    session.formatting_rule = rule
    result = apply_formatting(df, rule)
    _commit_result(session, "数据格式化", result)


def menu_format(session: Session) -> None:
    run_submenu("数据格式操作", [
        ("行列转换", lambda: action_transform(session)),
        ("数据格式化", lambda: action_formatting(session)),
    ])


# ---------------------------------------------------------------- 3. cleaning

def action_missing_stats(session: Session) -> None:
    df = session.require_df()
    print_info("按字段统计:")
    by_field = missing_statistics_by_field(df)
    by_field["缺失比例"] = by_field["缺失比例"].map(lambda x: f"{x:.2%}")
    print_dataframe(by_field)
    record = missing_statistics_by_record(df)
    print_info("按记录统计:")
    print_info(f"  记录总数: {record['total_records']}")
    print_info(f"  含缺失值记录数: {record['records_with_missing']}")
    print_info(f"  含缺失值记录占比: {record['missing_ratio']:.2%}")


def action_missing_handle(session: Session) -> None:
    df = session.require_df()
    print_info("当前缺失值情况:")
    print_dataframe(missing_statistics_by_field(df))
    index = prompt_index("请选择缺失值处理方式:", ["删除含缺失值的记录", "填充缺失值"])
    if index == 0:
        scope = prompt_index("请选择删除范围:", ["所有字段", "指定字段"])
        columns = None if scope == 0 else prompt_columns(df, "请输入字段(编号或名称，逗号分隔): ")
        result = delete_missing_rows(df, columns)
        name = "删除缺失值记录"
    else:
        column = prompt_column(df, "请选择需要填充的字段(编号或名称): ")
        f_index = prompt_index("请选择填充方式:", ["均值", "中位数", "众数", "自定义值"])
        if f_index == 3:
            method = prompt_text("请输入自定义填充值: ")
        else:
            method = ["mean", "median", "mode"][f_index]
        result = handle_missing_values_fill(df, column, method)
        name = "缺失值填充"
    _commit_result(session, name, result)


def action_iqr_detect(session: Session) -> None:
    df = session.require_df()
    column = prompt_column(df, "请选择数值字段(编号或名称): ", numeric_only=True)
    bounds = iqr_bounds(df, column)
    print_info(f"Q1={bounds['q1']:.4f}, Q3={bounds['q3']:.4f}, IQR={bounds['iqr']:.4f}")
    print_info(f"异常值边界: 下限 {bounds['lower']:.4f}, 上限 {bounds['upper']:.4f}")
    outliers = detect_outliers_iqr(df, column)
    print_info(f"检测到异常值记录 {len(outliers)} 条。")
    if len(outliers):
        print_dataframe(outliers, limit=session.preview_rows)
    _offer_save(session, "IQR异常值检测", outliers if len(outliers) else None)


def action_zscore(session: Session) -> None:
    df = session.require_df()
    column = prompt_column(df, "请选择数值字段(编号或名称): ", numeric_only=True)
    index = prompt_index("请选择操作:", ["计算 Z-score 标准化列", "Z-score 阈值异常值检测"])
    if index == 0:
        result = zscore_normalize(df, column)
        _commit_result(session, "Z-score标准化", result)
    else:
        threshold = prompt_float("请输入 Z-score 阈值 (默认 3.0): ", default=3.0,
                                 min_value=0.0001)
        outliers = detect_outliers_zscore(df, column, threshold)
        print_info(f"阈值 {threshold} 下检测到异常值记录 {len(outliers)} 条。")
        if len(outliers):
            print_dataframe(outliers, limit=session.preview_rows)
        _offer_save(session, "Z-score异常值检测", outliers if len(outliers) else None)


def action_outlier_handle(session: Session) -> None:
    df = session.require_df()
    column = prompt_column(df, "请选择数值字段(编号或名称): ", numeric_only=True)
    index = prompt_index("请选择异常值检测方法:", ["IQR 四分位距法", "Z-score 阈值法"])
    if index == 0:
        bounds = iqr_bounds(df, column)
        lower, upper = bounds["lower"], bounds["upper"]
    else:
        threshold = prompt_float("请输入 Z-score 阈值 (默认 3.0): ", default=3.0, min_value=0.0001)
        bounds = zscore_bounds(df, column, threshold)
        lower, upper = bounds["lower"], bounds["upper"]
    print_info(f"异常值边界: 下限 {lower:.4f}, 上限 {upper:.4f}")
    a_index = prompt_index("请选择异常值处理方式:", [
        "标记异常值 (新增标记列)", "替换为边界值 (Winsorize)", "删除异常记录"])
    action = ["mark", "replace", "remove"][a_index]
    result = handle_outliers(df, column, action, lower, upper)
    _commit_result(session, "异常值处理", result)


def menu_clean(session: Session) -> None:
    run_submenu("数据内容清洗", [
        ("缺失值统计", lambda: action_missing_stats(session)),
        ("缺失值处理", lambda: action_missing_handle(session)),
        ("IQR 异常值检测", lambda: action_iqr_detect(session)),
        ("Z-score 标准化 / 异常值检测", lambda: action_zscore(session)),
        ("异常值处理", lambda: action_outlier_handle(session)),
    ])


# ---------------------------------------------------------------- 4. statistics

def _print_descriptive(stats: dict) -> pd.DataFrame:
    if "mean" in stats:
        rows = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差", stats["std"]),
            ("极差", stats["range"]),
            ("25%分位数(Q1)", stats["quartiles"]["25%"]),
            ("75%分位数(Q3)", stats["quartiles"]["75%"]),
        ]
        table = pd.DataFrame(rows, columns=["指标", "数值"])
        table["数值"] = table["数值"].map(lambda v: f"{v:.4f}")
        print_dataframe(table)
        return table
    counts = stats["counts"]
    freqs = stats["frequencies"]
    table = pd.DataFrame({
        "取值": [str(k) for k in counts],
        "频数": list(counts.values()),
        "频率": [f"{freqs[k]:.2%}" for k in counts],
    })
    print_dataframe(table, limit=50)
    print_info(f"众数: {stats['mode']}，唯一值数量: {stats['unique_count']}")
    return table


def action_descriptive(session: Session) -> None:
    df = session.require_df()
    column = prompt_column(df, "请选择字段(编号或名称): ")
    stats = get_descriptive_stats(df, column)
    table = _print_descriptive(stats)
    _offer_save(session, f"描述性统计-{column}", table)


def action_frequency(session: Session) -> None:
    df = session.require_df()
    column = prompt_column(df, "请选择数值字段(编号或名称): ", numeric_only=True)
    index = prompt_index("请选择分箱方式:", ["等宽分箱", "等频分箱"])
    method = ["width", "frequency"][index]
    bins = prompt_int("请输入分箱数量 (2-100，默认 10): ", default=10, min_value=2, max_value=100)
    table = frequency_distribution(df, column, method, bins)
    print_dataframe(table)
    _offer_save(session, "频数分布", table)


def action_correlation(session: Session) -> None:
    df = session.require_df()
    if len(column_candidates(df, numeric_only=True)) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    m_index = prompt_index("请选择相关系数方法:", ["Pearson", "Spearman"])
    method = ["pearson", "spearman"][m_index]
    s_index = prompt_index("请选择计算范围:", ["全部数值字段相关矩阵", "两个字段的相关系数"])
    if s_index == 0:
        corr = correlation_matrix(df, method)
        corr.index.name = "字段"
        print_dataframe(corr.reset_index())
        _offer_save(session, f"相关矩阵-{method}", corr.reset_index())
    else:
        col_a = prompt_column(df, "请选择第一个数值字段: ", numeric_only=True)
        col_b = prompt_column(df, "请选择第二个数值字段: ", numeric_only=True)
        value = correlation_coefficient(df, col_a, col_b, method)
        print_info(f"{method} 相关系数 ({col_a}, {col_b}) = {value:.4f}")
        _offer_save(session, f"相关系数-{method}", None)


def menu_stats(session: Session) -> None:
    run_submenu("统计分析", [
        ("描述性统计", lambda: action_descriptive(session)),
        ("频数分布", lambda: action_frequency(session)),
        ("相关系数", lambda: action_correlation(session)),
    ])


# ---------------------------------------------------------------- 5. split & export

def action_split_excel(session: Session) -> None:
    df = session.require_df()
    field = prompt_column(df, "请选择拆分依据的分类字段(编号或名称): ")
    apply = _ask_apply_formatting(session)
    df = _apply_if(session, df, apply)
    groups = split_by_field(df, field)
    print_info(f"按字段 {field} 拆分为 {len(groups)} 组。")
    out_dir = _output_dir(session, "split_excel")
    results = export_split_excel(groups, out_dir)
    for item in results:
        note = "（工作表名已按合法名称调整）" if item["renamed"] else ""
        print_info(f"  {item['group']} -> {item['file']} [工作表: {item['sheet']}] {note}")
    session.history.add(f"按{field}拆分导出Excel")


def action_export_csv(session: Session) -> None:
    index = prompt_index("请选择导出范围:", ["按字段拆分后批量导出", "导出全部已导入工作表"])
    apply = _ask_apply_formatting(session)
    if index == 0:
        df = session.require_df()
        field = prompt_column(df, "请选择拆分依据的分类字段(编号或名称): ")
        groups = split_by_field(_apply_if(session, df, apply), field)
    else:
        if not session.datasets:
            raise ValueError("请先导入数据。")
        groups = {name: _apply_if(session, data, apply) for name, data in session.datasets.items()}
    d_index = prompt_index("请选择CSV分隔符:", [label for _, label in CSV_DELIMITERS])
    delimiter = CSV_DELIMITERS[d_index][0]
    e_index = prompt_index("请选择编码:", [label for _, label in CSV_ENCODINGS])
    encoding = CSV_ENCODINGS[e_index][0]
    out_dir = _output_dir(session, "csv_export")
    paths = export_split_csv(groups, out_dir, delimiter, encoding)
    for path in paths:
        print_info(f"  已导出: {path}")
    session.history.add("批量导出CSV")


def menu_export(session: Session) -> None:
    run_submenu("数据拆分与导出", [
        ("按字段拆分并导出 Excel", lambda: action_split_excel(session)),
        ("批量导出 CSV", lambda: action_export_csv(session)),
    ])


# ---------------------------------------------------------------- 6. history

def action_history_view(session: Session) -> None:
    records = session.history.records
    if not records:
        print_info("暂无历史记录。")
        return
    rows = [{
        "编号": i,
        "操作名称": r.operation_name,
        "时间": r.timestamp,
        "结果文件": r.result_path or "-",
    } for i, r in enumerate(records, 1)]
    print_dataframe(pd.DataFrame(rows))


def action_history_result(session: Session) -> None:
    records = session.history.records
    if not records:
        raise ValueError("暂无历史记录。")
    index = prompt_int("请输入历史记录编号: ", min_value=1, max_value=len(records))
    record = records[index - 1]
    df = session.history.load_result(record.result_path)
    print_info(f"历史结果: {record.operation_name} ({record.timestamp})")
    print_dataframe(df, limit=session.preview_rows)


def action_history_save(session: Session) -> None:
    default = os.path.join(session.output_dir, "history.json")
    path = prompt_text(f"请输入保存路径 (默认 {default}): ", default=default).strip('"')
    saved = session.history.save_to_file(path)
    print_info(f"历史记录已保存至: {saved}")


def action_history_load(session: Session) -> None:
    default = os.path.join(session.output_dir, "history.json")
    path = prompt_text(f"请输入历史记录文件路径 (默认 {default}): ", default=default).strip('"')
    count = session.history.load_from_file(path)
    print_info(f"已加载 {count} 条历史记录。")


def menu_history(session: Session) -> None:
    run_submenu("操作历史", [
        ("查看历史记录", lambda: action_history_view(session)),
        ("查看历史结果", lambda: action_history_result(session)),
        ("保存历史记录到文件", lambda: action_history_save(session)),
        ("加载历史记录文件", lambda: action_history_load(session)),
    ])


# ---------------------------------------------------------------- main loop

MENU_HANDLERS: dict = {
    1: menu_import,
    2: menu_format,
    3: menu_clean,
    4: menu_stats,
    5: menu_export,
    6: menu_history,
}


def run(session: Session) -> None:
    print_info("欢迎使用命令行数据预处理与分析工具。")
    pending: Optional[int] = None
    while True:
        try:
            if pending is None:
                choice = show_main_menu()
                if choice == 0:
                    print_info("感谢使用，再见！")
                    return
                pending = choice
            handler = MENU_HANDLERS[pending]
            pending = None
            handler(session)
        except SwitchMenu as switch:
            pending = switch.target if switch.target else None
