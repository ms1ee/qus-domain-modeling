"""命令行交互界面：主菜单、各功能子菜单与历史记录管理。"""

import json
import os

import pandas as pd

from src import analysis, data_io
from src import data_processor as dp
from src import exporter
from src.state import Session, to_jsonable
from src.utils import (
    NavigateSignal,
    QuitSignal,
    infer_column_type,
    print_error,
    print_info,
    print_table,
    print_title,
    prompt_choice,
    prompt_column,
    prompt_columns,
    prompt_int,
    prompt_menu,
    prompt_text,
    prompt_yes_no,
    parse_selection,
    ask,
)

NAV_HINT = "提示：输入 m 返回主菜单，输入 @编号 直接切换功能模块（如 @3），输入 q 退出程序。"

MAIN_MENU = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "历史记录"),
]

DELIMITER_OPTIONS = [
    (",", "逗号 ,"),
    (";", "分号 ;"),
    ("|", "竖线 |"),
    (" ", "空格"),
    ("\n", "换行符"),
    ("custom", "自定义分隔符"),
]


# ====================================================================== 通用辅助

def _submenu(title, options, handlers, session):
    """通用子菜单循环：handler 抛出 ValueError 时显示中文错误并继续。"""
    while True:
        print_title(title)
        for key, label in options:
            print_info(f"  {key}. {label}")
        print_info("  0. 返回主菜单")
        print_info(NAV_HINT)
        choice = prompt_menu(["0"] + [k for k, _ in options])
        if choice == "0":
            return
        try:
            handlers[choice](session)
        except (NavigateSignal, QuitSignal):
            raise
        except ValueError as exc:
            print_error(str(exc))
        except Exception as exc:  # 保证程序不会因单次操作异常而崩溃
            print_error(f"操作失败：{exc}")


def _ask_path(prompt: str) -> str:
    raw = prompt_text(prompt)
    return raw.strip().strip('"').strip("'")


def _columns_of_type(df, types):
    return [c for c in df.columns if infer_column_type(df[c]) in types]


def _finish_operation(session, operation, summary, result, apply=True):
    print_info(f"【{operation}】结果预览（最多显示前 20 行，共 {len(result)} 行）:")
    print_table(result.head(20))
    session.add_history(operation, summary, result)
    if apply and prompt_yes_no("是否将该结果替换为当前工作数据？", default=True):
        session.set_working(result.reset_index(drop=True))
        print_info("已更新当前工作数据。")
    else:
        print_info("结果已记录到历史记录中（未替换当前工作数据）。")


def _prompt_delimiter() -> str:
    choice = prompt_choice("请选择分隔符:", DELIMITER_OPTIONS)
    if choice == "custom":
        return prompt_text("请输入自定义分隔符: ")
    return choice


def _load_mapping_interactive() -> dict:
    path = _ask_path("请输入映射表文件路径（.xlsx/.csv，首行为表头，第一列原值，第二列新值）: ")
    mapping = dp.load_mapping_file(path)
    print_info(f"已加载 {len(mapping)} 条映射规则。")
    return mapping


def _print_stats(stats: dict) -> None:
    for key, value in stats.items():
        if key in ("counts", "frequencies"):
            continue
        if isinstance(value, dict):
            text = ", ".join(f"{k}={_fmt(v)}" for k, v in value.items())
            print_info(f"  {key}: {text}")
        else:
            print_info(f"  {key}: {_fmt(value)}")
    if "counts" in stats:
        counts = stats["counts"]
        table = pd.DataFrame({
            "取值": [str(k) for k in counts.keys()],
            "频数": list(counts.values()),
            "频率": [round(stats["frequencies"][k], 4) for k in counts.keys()],
        })
        print_info("频数统计（最多显示前 30 项）:")
        print_table(table.head(30))


def _fmt(value) -> str:
    if value is None:
        return "无"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


# ====================================================================== 主菜单与调度

def _show_main_menu(session) -> str:
    print_title("命令行数据预处理与分析工具 - 主菜单")
    print_info(f"当前文件: {session.source_path or '未导入'} | 当前工作表: {session.current_sheet or '-'}")
    for key, label in MAIN_MENU:
        print_info(f"  {key}. {label}")
    print_info("  0. 退出程序")
    print_info(NAV_HINT)
    return prompt_menu(["0"] + [k for k, _ in MAIN_MENU])


def run() -> None:
    session = Session()
    print_title("欢迎使用命令行数据预处理与分析工具")
    pending = None
    while True:
        try:
            if pending is None:
                choice = _show_main_menu(session)
                if choice == "0":
                    print_info("感谢使用，再见！")
                    break
                pending = choice
            else:
                MODULES[pending](session)
                pending = None
        except NavigateSignal as nav:
            pending = None if nav.target == "main" else nav.target
        except QuitSignal:
            print_info("感谢使用，再见！")
            break
        except (EOFError, KeyboardInterrupt):
            print_info("\n程序已退出。")
            break


# ====================================================================== 1. 数据导入

def menu_import(session) -> None:
    _submenu("一、数据导入与元数据", [
        ("1", "导入 Excel 文件（选择工作表）"),
        ("2", "查看当前数据元数据"),
        ("3", "数据预览"),
        ("4", "切换当前工作表"),
    ], {
        "1": _import_file,
        "2": _show_metadata,
        "3": _preview,
        "4": _switch_sheet,
    }, session)


def _prompt_sheet_multi(sheets):
    print_info("可选工作表：")
    for i, name in enumerate(sheets, 1):
        print_info(f"  {i}. {name}")
    while True:
        raw = ask("请输入要导入的工作表编号或名称（逗号分隔，输入 all 导入全部）: ")
        if raw.lower() in ("all", "全部"):
            return list(sheets)
        try:
            return parse_selection(sheets, raw)
        except ValueError as exc:
            print_error(str(exc))


def _import_file(session) -> None:
    path = _ask_path("请输入 Excel 文件路径（.xlsx/.xls）: ")
    if not os.path.isfile(path):
        raise ValueError("文件不存在，请检查路径。")
    if os.path.splitext(path)[1].lower() not in (".xlsx", ".xls"):
        raise ValueError("仅支持 .xlsx 或 .xls 格式文件。")
    sheets = data_io.list_sheet_names(path)
    print_info(f"共发现 {len(sheets)} 个工作表: {', '.join(sheets)}")
    mode = prompt_choice("请选择导入方式:", [
        ("single", "选择单个工作表"),
        ("batch", "批量导入多个工作表（可输入 all 导入全部）"),
    ])
    if mode == "single":
        name = prompt_choice("请选择工作表:", [(n, n) for n in sheets])
        selected = [name]
    else:
        selected = _prompt_sheet_multi(sheets)
    datasets = data_io.load_sheets(path, selected)
    session.set_datasets(path, datasets)
    session.add_history("数据导入", f"文件={path}, 工作表={', '.join(selected)}")
    print_info(f"导入成功，当前工作表: {session.current_sheet}")
    _show_metadata(session)


def _show_metadata(session) -> None:
    df = session.require_data()
    print_info(f"当前工作表: {session.current_sheet}，共 {len(df)} 行 × {df.shape[1]} 列")
    print_table(data_io.get_metadata(df))


def _preview(session) -> None:
    df = session.require_data()
    n = prompt_int("请输入预览行数 N（1-1000，直接回车默认 5）: ", 1, 1000, default=5)
    session.preview_rows = n
    print_info(f"前 {min(n, len(df))} 行数据:")
    print_table(data_io.preview_data(df, n))


def _switch_sheet(session) -> None:
    if not session.datasets:
        raise ValueError("尚未导入数据。")
    names = list(session.datasets)
    if len(names) == 1:
        print_info("当前仅导入了一个工作表。")
        return
    name = prompt_choice("请选择要切换的工作表:", [(n, n) for n in names])
    session.switch_sheet(name)
    print_info(f"已切换到工作表: {name}")


# ====================================================================== 2. 数据格式操作

def menu_transform(session) -> None:
    _submenu("二、数据格式操作", [
        ("1", "行转列（按聚合键合并值）"),
        ("2", "列转行（宽表转长表）"),
        ("3", "行模式文本生成（支持文本标记）"),
        ("4", "枚举值替换（映射表）"),
        ("5", "数值格式化（小数位/百分比/科学计数法）"),
        ("6", "日期标准化"),
        ("7", "字符串处理"),
        ("8", "恢复原始数据"),
    ], {
        "1": _row_to_column,
        "2": _column_to_row,
        "3": _row_by_row,
        "4": _enum_replace,
        "5": _numeric_format,
        "6": _date_standardize,
        "7": _string_process,
        "8": _restore_original,
    }, session)


def _row_to_column(session) -> None:
    df = session.require_data()
    cols = [str(c) for c in df.columns]
    key = prompt_column(cols, "请选择聚合键字段（相同键值的记录将被合并）:")
    value = prompt_column([c for c in cols if c != key], "请选择需要合并的值字段:")
    delimiter = _prompt_delimiter()
    connector = prompt_text("请输入连接符（插入在分隔符之后，可留空；首尾空白会被去除）: ", allow_empty=True)
    prefix = prompt_text("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = prompt_text("请输入后缀文本（可留空）: ", allow_empty=True)
    result = dp.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    summary = (f"聚合键={key}, 值字段={value}, 分隔符={delimiter!r}, "
               f"连接符={connector!r}, 前缀={prefix!r}, 后缀={suffix!r}")
    _finish_operation(session, "行转列", summary, result)


def _column_to_row(session) -> None:
    df = session.require_data()
    cols = [str(c) for c in df.columns]
    id_cols = prompt_columns(cols, "请选择标识列（保留的字段，可直接回车留空）:", allow_empty=True)
    value_cols = prompt_columns([c for c in cols if c not in id_cols],
                                "请选择需要转为行的值字段:")
    result = dp.column_to_row(df, id_cols, value_cols)
    summary = f"标识列={id_cols}, 值字段={value_cols}"
    _finish_operation(session, "列转行", summary, result)


def _row_by_row(session) -> None:
    df = session.require_data()
    cols = [str(c) for c in df.columns]
    selected = prompt_columns(cols, "请选择参与拼接的字段（按输入顺序拼接）:")
    delimiter = _prompt_delimiter()
    connector = prompt_text("请输入连接符（插入在分隔符之后，可留空）: ", allow_empty=True)
    prefix = prompt_text("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = prompt_text("请输入后缀文本（可留空）: ", allow_empty=True)
    quote = prompt_choice("请选择文本标记方式:", [
        ("none", "不加标记"),
        ("single", "单引号 '"),
        ("double", "双引号 \""),
    ])
    result = dp.row_by_row_text(df, selected, delimiter, connector, prefix, suffix, quote)
    summary = (f"字段={selected}, 分隔符={delimiter!r}, 连接符={connector!r}, "
               f"前缀={prefix!r}, 后缀={suffix!r}, 标记={quote}")
    _finish_operation(session, "行模式文本", summary, result, apply=False)


def _enum_replace(session) -> None:
    df = session.require_data()
    col = prompt_column([str(c) for c in df.columns], "请选择需要替换枚举值的字段:")
    mapping = _load_mapping_interactive()
    result = dp.replace_enum_values(df, col, mapping)
    _finish_operation(session, "枚举值替换", f"字段={col}, 映射条目数={len(mapping)}", result)


def _numeric_format(session) -> None:
    df = session.require_data()
    num_cols = _columns_of_type(df, ("numerical",))
    if not num_cols:
        raise ValueError("当前数据中没有可用的数值型字段。")
    col = prompt_column(num_cols, "请选择数值型字段:")
    mode = prompt_choice("请选择格式化方式:", [
        ("fixed", "固定小数位"),
        ("percent", "百分比（如 0.1234 → 12.34%）"),
        ("scientific", "科学计数法"),
    ])
    decimals = prompt_int("请输入小数位数（0-10，直接回车默认 2）: ", 0, 10, default=2)
    result = dp.format_numeric(df, col, decimals, mode)
    _finish_operation(session, "数值格式化", f"字段={col}, 方式={mode}, 小数位={decimals}", result)


DATE_FORMAT_CHOICES = dp.DATE_FORMAT_OPTIONS


def _pick_date_columns(df):
    cands = _columns_of_type(df, ("date",))
    if not cands:
        print_info("未识别到日期型字段，将显示全部字段供选择。")
        cands = [str(c) for c in df.columns]
    return cands


def _date_standardize(session) -> None:
    df = session.require_data()
    col = prompt_column(_pick_date_columns(df), "请选择日期型字段:")
    fmt = prompt_choice("请选择目标日期格式:", DATE_FORMAT_CHOICES)
    result = dp.standardize_dates(df, col, fmt)
    _finish_operation(session, "日期标准化", f"字段={col}, 格式={fmt}", result)


def _string_process(session) -> None:
    df = session.require_data()
    col = prompt_column([str(c) for c in df.columns], "请选择需要处理的字段:")
    mode = prompt_choice("请选择字符串处理方式:", list(dp.STRING_MODES.items()))
    result = dp.process_strings(df, col, mode)
    _finish_operation(session, "字符串处理", f"字段={col}, 方式={mode}", result)


def _restore_original(session) -> None:
    session.require_data()
    session.reset_working()
    print_info("已恢复为原始数据。")
    session.add_history("恢复原始数据", f"工作表={session.current_sheet}")


# ====================================================================== 3. 数据内容清洗

def menu_clean(session) -> None:
    _submenu("三、数据内容清洗", [
        ("1", "缺失值统计（按字段/按记录）"),
        ("2", "缺失值填充或删除（按字段）"),
        ("3", "删除含缺失值的记录"),
        ("4", "IQR 异常值检测"),
        ("5", "异常值处理（标记/截断/中位数替换/删除）"),
        ("6", "Z-score 标准化"),
    ], {
        "1": _missing_stats,
        "2": _fill_missing,
        "3": _drop_missing_records,
        "4": _outlier_detect,
        "5": _outlier_handle,
        "6": _zscore,
    }, session)


def _missing_stats(session) -> None:
    df = session.require_data()
    print_info("按字段统计缺失情况:")
    print_table(dp.missing_by_field(df))
    rec = dp.missing_by_record(df)
    print_info(f"按记录统计：存在缺失值的记录 {len(rec)} 条，完整记录 {len(df) - len(rec)} 条（显示前 20 条）:")
    print_table(rec.head(20))
    session.add_history("缺失值统计", f"记录数={len(df)}, 含缺失记录数={len(rec)}")


def _fill_missing(session) -> None:
    df = session.require_data()
    cols_missing = [str(c) for c in df.columns if df[c].isna().any()]
    if not cols_missing:
        print_info("当前数据不存在缺失值。")
        return
    col = prompt_column(cols_missing, "请选择需要处理缺失值的字段:")
    method = prompt_choice("请选择处理方法:", [
        ("mean", "均值填充（数值型）"),
        ("median", "中位数填充（数值型）"),
        ("mode", "众数填充"),
        ("zero", "填充为 0"),
        ("ffill", "前向填充"),
        ("bfill", "后向填充"),
        ("drop", "删除该字段缺失的记录"),
    ])
    result = dp.handle_missing_values_fill(df, col, method)
    _finish_operation(session, "缺失值处理", f"字段={col}, 方法={method}", result)


def _drop_missing_records(session) -> None:
    df = session.require_data()
    cols = [str(c) for c in df.columns]
    selected = prompt_columns(cols, "请选择判断缺失的字段（直接回车表示全部字段）:", allow_empty=True)
    how = prompt_choice("请选择删除条件:", [
        ("any", "任一判断字段缺失即删除"),
        ("all", "所有判断字段均缺失才删除"),
    ])
    result = dp.drop_missing_rows(df, selected or None, how)
    summary = f"判断字段={selected or '全部'}, 条件={how}, 删除记录数={len(df) - len(result)}"
    _finish_operation(session, "删除缺失记录", summary, result)


def _outlier_detect(session) -> None:
    df = session.require_data()
    num_cols = _columns_of_type(df, ("numerical",))
    if not num_cols:
        raise ValueError("当前数据中没有可用的数值型字段。")
    col = prompt_column(num_cols, "请选择数值型字段进行 IQR 异常值检测:")
    bounds = analysis.iqr_bounds(df, col)
    print_info(f"Q1={bounds['q1']:.4f}, Q3={bounds['q3']:.4f}, IQR={bounds['iqr']:.4f}")
    print_info(f"异常值边界: [{bounds['lower']:.4f}, {bounds['upper']:.4f}]")
    outliers = analysis.detect_outliers_iqr(df, col)
    print_info(f"检测到异常值 {len(outliers)} 条（显示前 20 条）:")
    print_table(outliers.head(20))
    session.add_history("异常值检测", f"字段={col}, 异常值数={len(outliers)}", outliers)


def _outlier_handle(session) -> None:
    df = session.require_data()
    num_cols = _columns_of_type(df, ("numerical",))
    if not num_cols:
        raise ValueError("当前数据中没有可用的数值型字段。")
    col = prompt_column(num_cols, "请选择需要处理异常值的数值型字段:")
    action = prompt_choice("请选择异常值处理方式:", [
        ("mark", "标记异常值（新增标记列）"),
        ("clip", "截断为 IQR 边界值"),
        ("median", "替换为中位数"),
        ("remove", "删除异常值所在记录"),
    ])
    result = analysis.handle_outliers(df, col, action)
    _finish_operation(session, "异常值处理", f"字段={col}, 方式={action}", result)


def _zscore(session) -> None:
    df = session.require_data()
    num_cols = _columns_of_type(df, ("numerical",))
    if not num_cols:
        raise ValueError("当前数据中没有可用的数值型字段。")
    col = prompt_column(num_cols, "请选择需要标准化的数值型字段:")
    new_name = prompt_text(f"请输入标准化结果列名（直接回车默认 {col}_zscore）: ",
                           default=f"{col}_zscore")
    if new_name in df.columns:
        if not prompt_yes_no(f"字段 {new_name} 已存在，是否覆盖？", default=False):
            print_info("已取消操作。")
            return
    result = analysis.zscore_normalize(df, col, new_name)
    _finish_operation(session, "Z-score标准化", f"字段={col}, 新字段={new_name}", result)


# ====================================================================== 4. 统计分析

def menu_analysis(session) -> None:
    _submenu("四、统计分析", [
        ("1", "描述性统计"),
        ("2", "数值字段频数分布（等宽/等频分箱）"),
        ("3", "字段间相关系数（Pearson/Spearman）"),
    ], {
        "1": _descriptive,
        "2": _distribution,
        "3": _correlation,
    }, session)


def _descriptive(session) -> None:
    df = session.require_data()
    col = prompt_column([str(c) for c in df.columns], "请选择需要统计的字段:")
    stats = analysis.get_descriptive_stats(df, col)
    print_info(f"字段【{col}】描述性统计:")
    _print_stats(stats)
    session.add_history("描述性统计", f"字段={col}", to_jsonable(stats))


def _distribution(session) -> None:
    df = session.require_data()
    num_cols = _columns_of_type(df, ("numerical",))
    if not num_cols:
        raise ValueError("当前数据中没有可用的数值型字段。")
    col = prompt_column(num_cols, "请选择数值型字段:")
    method = prompt_choice("请选择分箱方式:", [
        ("equal_width", "等宽分箱（按数值区间等分）"),
        ("equal_frequency", "等频分箱（每箱样本数大致相等）"),
    ])
    bins = prompt_int("请输入分箱数量（2-100，直接回车默认 10）: ", 2, 100, default=10)
    table = analysis.frequency_distribution(df, col, bins, method)
    print_info(f"字段【{col}】频数分布表:")
    print_table(table)
    session.add_history("频数分布", f"字段={col}, 方式={method}, 分箱数={bins}", table)


def _correlation(session) -> None:
    df = session.require_data()
    num_cols = _columns_of_type(df, ("numerical",))
    if len(num_cols) < 2:
        raise ValueError("数值型字段不足两个，无法计算相关系数。")
    while True:
        cols = prompt_columns(num_cols, "请选择两个或以上数值型字段:")
        if len(cols) >= 2:
            break
        print_error("请至少选择两个字段。")
    method = prompt_choice("请选择相关系数方法:", [
        ("pearson", "Pearson 皮尔逊相关系数"),
        ("spearman", "Spearman 斯皮尔曼秩相关系数"),
    ])
    corr = analysis.correlation(df, cols, method)
    table = corr.reset_index().rename(columns={"index": "字段"})
    print_info(f"相关系数矩阵（{method}）:")
    print_table(table)
    session.add_history("相关系数", f"字段={cols}, 方法={method}", table)


# ====================================================================== 5. 数据拆分与导出

def menu_export(session) -> None:
    _submenu("五、数据拆分与导出", [
        ("1", "按分类字段拆分数据"),
        ("2", "导出拆分结果（每组一个 Excel 文件）"),
        ("3", "导出当前工作数据为单个 Excel 文件"),
        ("4", "配置导出时应用的格式化规则"),
    ], {
        "1": _split_by_field,
        "2": _export_split,
        "3": _export_single,
        "4": _format_rules_menu,
    }, session)


def _split_by_field(session) -> None:
    df = session.require_data()
    col = prompt_column([str(c) for c in df.columns], "请选择用于拆分的分类字段:")
    groups = exporter.split_by_column(df, col)
    session.split_groups = groups
    session.split_column = col
    print_info(f"按字段【{col}】拆分为 {len(groups)} 组:")
    for idx, (name, sub) in enumerate(groups.items(), 1):
        if idx > 50:
            print_info("  ...（其余组略）")
            break
        print_info(f"  {name}: {len(sub)} 行")
    session.add_history("数据拆分", f"字段={col}, 组数={len(groups)}")


def _choose_format_config(session):
    if not session.format_config:
        return None
    if prompt_yes_no(f"是否应用已配置的 {len(session.format_config)} 条格式化规则？", default=True):
        return list(session.format_config)
    return None


def _export_split(session) -> None:
    if not session.split_groups:
        print_info("尚未执行拆分，请先选择拆分字段。")
        _split_by_field(session)
    out_dir = _ask_path("请输入导出目录路径（不存在时将自动创建）: ")
    if not out_dir:
        raise ValueError("导出目录不能为空。")
    config = _choose_format_config(session)
    files = exporter.export_split_files(session.split_groups, out_dir, config)
    print_info(f"导出完成，共生成 {len(files)} 个 Excel 文件:")
    for path in files:
        print_info(f"  {path}")
    session.add_history("数据导出", f"目录={out_dir}, 文件数={len(files)}, "
                                    f"应用格式规则={'是' if config else '否'}")


def _export_single(session) -> None:
    df = session.require_data()
    path = _ask_path("请输入导出文件路径（.xlsx）: ")
    if not path:
        raise ValueError("导出文件路径不能为空。")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    config = _choose_format_config(session)
    exporter.export_single(df, path, format_config=config)
    print_info(f"已导出: {path}")
    session.add_history("数据导出", f"文件={path}, 应用格式规则={'是' if config else '否'}")


def _format_rules_menu(session) -> None:
    _submenu("导出格式化规则配置", [
        ("1", "添加枚举值替换规则"),
        ("2", "添加数值格式规则"),
        ("3", "添加日期标准化规则"),
        ("4", "添加字符串处理规则"),
        ("5", "查看已配置的规则"),
        ("6", "清空所有规则"),
    ], {
        "1": _add_enum_rule,
        "2": _add_numeric_rule,
        "3": _add_date_rule,
        "4": _add_string_rule,
        "5": _view_rules,
        "6": _clear_rules,
    }, session)


def _add_enum_rule(session) -> None:
    df = session.require_data()
    col = prompt_column([str(c) for c in df.columns], "请选择需要替换枚举值的字段:")
    mapping = _load_mapping_interactive()
    session.format_config.append({"op": "enum", "column": col, "mapping": mapping})
    print_info(f"已添加枚举替换规则：字段={col}，条目数={len(mapping)}")


def _add_numeric_rule(session) -> None:
    df = session.require_data()
    num_cols = _columns_of_type(df, ("numerical",))
    if not num_cols:
        raise ValueError("当前数据中没有可用的数值型字段。")
    col = prompt_column(num_cols, "请选择数值型字段:")
    mode = prompt_choice("请选择格式化方式:", [
        ("fixed", "固定小数位"),
        ("percent", "百分比"),
        ("scientific", "科学计数法"),
    ])
    decimals = prompt_int("请输入小数位数（0-10，直接回车默认 2）: ", 0, 10, default=2)
    session.format_config.append({"op": "numeric", "column": col, "mode": mode, "decimals": decimals})
    print_info(f"已添加数值格式规则：字段={col}，方式={mode}，小数位={decimals}")


def _add_date_rule(session) -> None:
    df = session.require_data()
    col = prompt_column(_pick_date_columns(df), "请选择日期型字段:")
    fmt = prompt_choice("请选择目标日期格式:", DATE_FORMAT_CHOICES)
    session.format_config.append({"op": "date", "column": col, "format": fmt})
    print_info(f"已添加日期标准化规则：字段={col}，格式={fmt}")


def _add_string_rule(session) -> None:
    df = session.require_data()
    col = prompt_column([str(c) for c in df.columns], "请选择需要处理的字段:")
    mode = prompt_choice("请选择字符串处理方式:", list(dp.STRING_MODES.items()))
    session.format_config.append({"op": "string", "column": col, "mode": mode})
    print_info(f"已添加字符串处理规则：字段={col}，方式={mode}")


OP_LABELS = {"enum": "枚举值替换", "numeric": "数值格式化", "date": "日期标准化", "string": "字符串处理"}


def _view_rules(session) -> None:
    if not session.format_config:
        print_info("当前没有已配置的格式化规则。")
        return
    for idx, rule in enumerate(session.format_config, 1):
        detail = {k: v for k, v in rule.items() if k not in ("op", "column", "mapping")}
        if "mapping" in rule:
            detail["映射条目数"] = len(rule["mapping"])
        print_info(f"  {idx}. {OP_LABELS.get(rule['op'], rule['op'])} | 字段={rule['column']} | {detail}")


def _clear_rules(session) -> None:
    if not session.format_config:
        print_info("当前没有需要清空的规则。")
        return
    if prompt_yes_no("确认清空全部格式化规则？", default=False):
        session.format_config = []
        print_info("已清空全部格式化规则。")


# ====================================================================== 6. 历史记录

def menu_history(session) -> None:
    _submenu("六、历史记录", [
        ("1", "查看历史记录列表"),
        ("2", "查看某条记录详情"),
        ("3", "保存历史结果到目录"),
        ("4", "从目录加载历史结果"),
        ("5", "清空历史记录"),
    ], {
        "1": _history_list,
        "2": _history_detail,
        "3": _history_save,
        "4": _history_load,
        "5": _history_clear,
    }, session)


def _result_kind(result) -> str:
    if result is None:
        return "无"
    if isinstance(result, pd.DataFrame):
        return "表格"
    if isinstance(result, dict):
        return "统计结果"
    if isinstance(result, str):
        return "文本"
    return "其他"


def _history_list(session) -> None:
    if not session.history:
        print_info("暂无历史记录。")
        return
    table = pd.DataFrame([{
        "编号": r.index, "时间": r.time, "操作": r.operation,
        "摘要": r.summary, "结果类型": _result_kind(r.result),
    } for r in session.history])
    print_table(table)


def _history_detail(session) -> None:
    if not session.history:
        raise ValueError("暂无历史记录。")
    idx = prompt_int(f"请输入要查看的记录编号（1-{len(session.history)}）: ",
                     1, len(session.history))
    record = session.history[idx - 1]
    print_info(f"编号={record.index} | 时间={record.time} | 操作={record.operation}")
    print_info(f"摘要: {record.summary}")
    result = record.result
    if isinstance(result, pd.DataFrame):
        print_info(f"结果表格（最多显示前 50 行，共 {len(result)} 行）:")
        print_table(result.head(50))
    elif isinstance(result, dict):
        print_info(json.dumps(to_jsonable(result), ensure_ascii=False, indent=2))
    elif isinstance(result, str):
        print_info(result)
    else:
        print_info("（该记录无结果数据）")


def _history_save(session) -> None:
    if not session.history:
        raise ValueError("暂无历史记录可保存。")
    directory = _ask_path("请输入保存目录路径: ")
    if not directory:
        raise ValueError("保存目录不能为空。")
    count = session.save_history(directory)
    print_info(f"已保存 {count} 条历史记录到: {directory}")


def _history_load(session) -> None:
    directory = _ask_path("请输入历史记录所在目录路径: ")
    if not os.path.isdir(directory):
        raise ValueError("目录不存在，请检查路径。")
    count = session.load_history(directory)
    print_info(f"已加载 {count} 条历史记录，当前共 {len(session.history)} 条。")


def _history_clear(session) -> None:
    if not session.history:
        print_info("历史记录已为空。")
        return
    if prompt_yes_no("确认清空全部历史记录？", default=False):
        session.history.clear()
        print_info("历史记录已清空。")


MODULES = {
    "1": menu_import,
    "2": menu_transform,
    "3": menu_clean,
    "4": menu_analysis,
    "5": menu_export,
    "6": menu_history,
}
