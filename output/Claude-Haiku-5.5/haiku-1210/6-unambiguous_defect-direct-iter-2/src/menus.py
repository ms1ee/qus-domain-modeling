"""命令行子菜单：各功能模块的交互流程。"""

import os
import re

import pandas as pd

from src import analysis, data_io, data_processor as dp, exporter
from src.cli_utils import (
    ask,
    ask_choice,
    ask_column,
    ask_columns,
    ask_file_path,
    ask_float,
    ask_int,
    ask_nonempty,
    ask_save_path,
    ask_yes_no,
    print_error,
    print_info,
)


# ------------------------------------------------------------ 通用辅助

def _require_data(session):
    if not session.has_data():
        print_error("尚未导入数据，请先在【数据导入】中导入工作表。")
        return False
    return True


def _record(session, operation, summary, result=None):
    entry_id = session.history.record(operation, summary, result)
    print_info(f"已记录到历史记录（编号 {entry_id}）。")


def _numeric_columns(df):
    return [c for c in df.columns if analysis.is_numeric_column(df[c])]


def _print_table(df, max_rows=50):
    print(df.head(max_rows).to_string())
    if len(df) > max_rows:
        print_info(f"（仅显示前 {max_rows} 行，共 {len(df)} 行）")


# ------------------------------------------------------------ 数据导入

def import_menu(session):
    items = [
        ("1", "选择工作簿并导入单个工作表"),
        ("2", "批量导入多个工作表"),
        ("3", "查看数据元信息"),
        ("4", "数据预览"),
        ("5", "切换当前工作表"),
        ("0", "返回主菜单"),
    ]
    while True:
        print_info("\n========== 数据导入 ==========")
        choice = ask_choice("请选择操作编号：", items)
        if choice == "0":
            return
        if choice == "1":
            _import_workbook(session, batch=False)
        elif choice == "2":
            _import_workbook(session, batch=True)
        elif choice == "3":
            _show_metadata(session)
        elif choice == "4":
            _preview(session)
        elif choice == "5":
            _switch_sheet(session)


def _import_workbook(session, batch):
    path = ask_file_path("请输入Excel文件路径（.xlsx/.xls）：", extensions=(".xlsx", ".xls"))
    try:
        names = data_io.list_sheet_names(path)
    except Exception as exc:
        print_error(str(exc))
        return
    if not names:
        print_error("该工作簿中没有工作表。")
        return
    print_info(f"检测到 {len(names)} 个工作表：")
    for index, name in enumerate(names, 1):
        print_info(f"  {index}. {name}")
    selected = _ask_sheet_selection(names) if batch else [_ask_single_sheet(names)]

    loaded = {}
    for name in selected:
        try:
            loaded[name] = data_io.load_sheet(path, name)
        except Exception as exc:
            print_error(f"工作表 {name} 读取失败：{exc}")
    if not loaded:
        return
    session.source_path = path
    session.sheets = loaded
    session.current_sheet = next(iter(loaded))
    session.reset_working()
    for name, df in loaded.items():
        print_info(f"已导入工作表 {name}：{len(df)} 行，{df.shape[1]} 列")
    _record(session, "数据导入", f"{os.path.basename(path)}: {', '.join(loaded)}")


def _ask_single_sheet(names):
    while True:
        text = ask_nonempty("请输入要导入的工作表编号或名称：")
        if text in names:
            return text
        if text.isdigit() and 1 <= int(text) <= len(names):
            return names[int(text) - 1]
        print_error("工作表不存在，请重新输入。")


def _ask_sheet_selection(names):
    while True:
        text = ask_nonempty("请输入要批量导入的工作表编号（逗号分隔，输入 all 导入全部）：")
        if text.lower() == "all":
            return list(names)
        tokens = [t.strip() for t in re.split(r"[,，]", text) if t.strip()]
        chosen = []
        valid = True
        for token in tokens:
            if token in names:
                name = token
            elif token.isdigit() and 1 <= int(token) <= len(names):
                name = names[int(token) - 1]
            else:
                print_error(f"无效的工作表：{token}")
                valid = False
                break
            if name not in chosen:
                chosen.append(name)
        if valid and chosen:
            return chosen


def _show_metadata(session):
    if not _require_data(session):
        return
    df = session.working
    print_info(f"当前工作表：{session.current_sheet}  行数：{len(df)}  列数：{df.shape[1]}")
    print(pd.DataFrame(data_io.get_metadata(df)).to_string(index=False))


def _preview(session):
    if not _require_data(session):
        return
    n = ask_int("请输入预览行数（默认10）：", default=10, min_value=1, max_value=1000)
    _print_table(data_io.preview(session.working, n), max_rows=n)


def _switch_sheet(session):
    names = list(session.sheets)
    if len(names) < 2:
        print_info("当前仅导入了一个工作表，无需切换。")
        return
    options = [(str(i), name) for i, name in enumerate(names, 1)]
    choice = ask_choice("请选择要切换到的工作表：", options)
    session.current_sheet = names[int(choice) - 1]
    session.reset_working()
    print_info(f"已切换到工作表 {session.current_sheet}，工作数据已重置为原始数据。")


# ------------------------------------------------------------ 数据格式操作

DELIMITER_MAP = {"1": ",", "2": ";", "3": " ", "4": "\t", "5": "auto"}
QUOTE_MAP = {"1": "none", "2": "double", "3": "single", "4": "nonnumeric"}


def format_menu(session):
    items = [
        ("1", "行列转换（行转列 / 列转行）"),
        ("2", "数据格式化（枚举替换 / 数值 / 日期 / 字符串）"),
        ("0", "返回主菜单"),
    ]
    while True:
        print_info("\n========== 数据格式操作 ==========")
        choice = ask_choice("请选择操作编号：", items)
        if choice == "0":
            return
        if choice == "1":
            _transform_menu(session)
        elif choice == "2":
            _formatting_menu(session)


def _transform_menu(session):
    items = [("1", "行转列（按关键字段聚合）"), ("2", "列转行（分隔符拆分）"), ("0", "返回")]
    while True:
        choice = ask_choice("请选择行列转换方式：", items)
        if choice == "0":
            return
        if not _require_data(session):
            return
        if choice == "1":
            _row_to_column(session)
        else:
            _column_to_row(session)


def _row_to_column(session):
    df = session.working
    keys = ask_columns(df.columns, "请选择聚合关键字段（逗号分隔）：")
    value_column = ask_column([c for c in df.columns if c not in keys],
                              "请选择值字段：")
    mode = ask_choice("转换方式：", [("1", "展开为多列（spread）"),
                                    ("2", "合并到单个单元格（join）")])
    mode_name = "spread" if mode == "1" else "join"
    connector = ";"
    if mode_name == "join":
        connector = ask("请输入值之间的连接符（默认 ;）：") or ";"
    prefix = ask("请输入值前缀（可留空）：")
    suffix = ask("请输入值后缀（可留空）：")
    try:
        result = dp.row_to_column(df, keys, value_column, mode=mode_name,
                                  connector=connector, prefix=prefix, suffix=suffix)
    except (KeyError, ValueError) as exc:
        print_error(str(exc))
        return
    session.working = result
    print_info(f"行转列完成，结果 {len(result)} 行，{result.shape[1]} 列。")
    _record(session, "行转列", f"关键字段={keys}, 值字段={value_column}, 方式={mode_name}", result)


def _column_to_row(session):
    df = session.working
    column = ask_column(df.columns, "请选择包含多个值的字段：")
    delimiter_choice = ask_choice("请选择分隔符：", [
        ("1", "逗号 ,"), ("2", "分号 ;"), ("3", "空格"),
        ("4", "Tab 制表符"), ("5", "自动识别"),
    ])
    quote_choice = ask_choice("请选择文本标记方式：", [
        ("1", "不加引号"), ("2", "双引号 \"\""), ("3", "单引号 ''"),
        ("4", "仅非数值加双引号"),
    ])
    output_choice = ask_choice("输出方式：", [
        ("1", "拆分为多行（rows）"), ("2", "使用连接符合并为单个单元格（join）"),
    ])
    output_mode = "rows" if output_choice == "1" else "join"
    connector = " "
    if output_mode == "join":
        connector = ask("请输入连接符（默认空格）：") or " "
    prefix = ask("请输入前缀文本（可留空）：")
    suffix = ask("请输入后缀文本（可留空）：")
    try:
        result = dp.column_to_row(
            df, column, delimiter=DELIMITER_MAP[delimiter_choice],
            quote_mode=QUOTE_MAP[quote_choice], prefix=prefix, suffix=suffix,
            output_mode=output_mode, connector=connector)
    except (KeyError, ValueError) as exc:
        print_error(str(exc))
        return
    session.working = result
    print_info(f"列转行完成，结果 {len(result)} 行。")
    _record(session, "列转行", f"字段={column}, 输出方式={output_mode}", result)


def _formatting_menu(session):
    items = [
        ("1", "枚举值替换（使用映射文件）"),
        ("2", "数值格式化（小数位 / 百分比 / 科学计数法）"),
        ("3", "日期标准化"),
        ("4", "字符串处理"),
        ("5", "查看已配置的格式化规则"),
        ("6", "清空已配置的格式化规则"),
        ("0", "返回"),
    ]
    while True:
        choice = ask_choice("请选择格式化操作：", items)
        if choice == "0":
            return
        if choice == "5":
            _show_rules(session)
            continue
        if choice == "6":
            session.format_rules = []
            print_info("已清空格式化规则。")
            continue
        if not _require_data(session):
            return
        if choice == "1":
            _enum_rule(session)
        elif choice == "2":
            _numeric_rule(session)
        elif choice == "3":
            _date_rule(session)
        elif choice == "4":
            _string_rule(session)


def _show_rules(session):
    if not session.format_rules:
        print_info("当前没有已配置的格式化规则。")
        return
    for index, rule in enumerate(session.format_rules, 1):
        print_info(f"  {index}. {dp.describe_rule(rule)}")


def _add_rule(session, rule):
    session.format_rules.append(rule)
    print_info(f"已添加规则：{dp.describe_rule(rule)}")
    if ask_yes_no("是否立即应用到当前数据？", default=True):
        try:
            session.working = dp.apply_format_rules(session.working, [rule])
        except (KeyError, ValueError) as exc:
            print_error(str(exc))
            session.format_rules.pop()
            return
        _record(session, "数据格式化", dp.describe_rule(rule), session.working)


def _enum_rule(session):
    path = ask_file_path("请输入映射文件路径（.csv/.xlsx/.xls/.json）：",
                         extensions=(".csv", ".xlsx", ".xls", ".json"))
    try:
        mapping = dp.load_mapping_file(path)
    except Exception as exc:
        print_error(f"映射文件读取失败：{exc}")
        return
    column = ask_column(session.working.columns, "请选择要替换的字段：")
    print_info(f"已读取 {len(mapping)} 条映射关系。")
    _add_rule(session, {"type": "enum", "column": column, "mapping": mapping})


def _numeric_rule(session):
    column = ask_column(session.working.columns, "请选择数值字段：")
    decimals = ask_int("请输入小数位数（默认2）：", default=2, min_value=0, max_value=10)
    mode = ask_choice("格式类型：", [("1", "固定小数位"), ("2", "百分比"), ("3", "科学计数法")])
    mode_name = {"1": "fixed", "2": "percent", "3": "scientific"}[mode]
    _add_rule(session, {"type": "numeric", "column": column,
                        "decimals": decimals, "mode": mode_name})


def _date_rule(session):
    column = ask_column(session.working.columns, "请选择日期字段：")
    choice = ask_choice("日期格式：", [
        ("1", "ISO 8601 日期（YYYY-MM-DD）"),
        ("2", "ISO 8601 日期时间（YYYY-MM-DDTHH:MM:SS）"),
        ("3", "自定义格式（strftime 语法，如 %Y/%m/%d）"),
    ])
    if choice == "1":
        fmt = dp.DATE_FORMATS["iso"]
    elif choice == "2":
        fmt = dp.DATE_FORMATS["iso_datetime"]
    else:
        fmt = ask_nonempty("请输入自定义日期格式：")
    _add_rule(session, {"type": "date", "column": column, "fmt": fmt})


def _string_rule(session):
    column = ask_column(session.working.columns, "请选择文本字段：")
    mode = ask_choice("字符串处理方式：", [
        ("1", "转大写"), ("2", "转小写"), ("3", "首字母大写"),
        ("4", "去除首尾空格"), ("5", "去除所有空格"), ("6", "过滤特殊字符"),
    ])
    mode_name = {"1": "upper", "2": "lower", "3": "title", "4": "strip",
                 "5": "remove_spaces", "6": "filter_special"}[mode]
    _add_rule(session, {"type": "string", "column": column, "mode": mode_name})


# ------------------------------------------------------------ 数据清洗

def clean_menu(session):
    items = [
        ("1", "缺失值统计"),
        ("2", "删除缺失值"),
        ("3", "填充缺失值"),
        ("4", "IQR 异常值检测与处理"),
        ("5", "Z-score 标准化与异常标记"),
        ("0", "返回主菜单"),
    ]
    while True:
        print_info("\n========== 数据内容清洗 ==========")
        choice = ask_choice("请选择操作编号：", items)
        if choice == "0":
            return
        if not _require_data(session):
            return
        if choice == "1":
            _missing_statistics(session)
        elif choice == "2":
            _drop_missing(session)
        elif choice == "3":
            _fill_missing(session)
        elif choice == "4":
            _outlier_menu(session)
        elif choice == "5":
            _zscore_menu(session)


def _missing_statistics(session):
    df = session.working
    stats = dp.missing_statistics(df)
    print_info("按字段统计：")
    print(stats["field_stats"].to_string(index=False))
    print_info(f"含缺失值的记录数：{stats['rows_with_missing']}（共 {len(df)} 条）")
    print_info("按记录统计（缺失字段数分布）：")
    print(stats["row_distribution"].to_string(index=False))


def _drop_missing(session):
    choice = ask_choice("请选择删除方式：", [
        ("1", "删除包含缺失值的记录"),
        ("2", "删除缺失比例超过阈值的字段"),
        ("0", "返回"),
    ])
    if choice == "0":
        return
    df = session.working
    try:
        if choice == "1":
            how_choice = ask_choice("删除规则：", [
                ("1", "任一字段缺失即删除（any）"),
                ("2", "全部字段缺失才删除（all）"),
            ])
            how = "any" if how_choice == "1" else "all"
            result = dp.drop_missing_rows(df, how=how)
            operation = f"删除缺失记录({how})"
        else:
            ratio = ask_float("请输入缺失比例阈值（0-1，如 0.3 表示 30%，默认0.5）：",
                              default=0.5, min_value=0, max_value=1)
            result = dp.drop_missing_columns(df, ratio)
            operation = f"删除缺失字段(阈值={ratio})"
    except ValueError as exc:
        print_error(str(exc))
        return
    print_info(f"处理完成：{len(df)} 行/{df.shape[1]} 列 -> {len(result)} 行/{result.shape[1]} 列。")
    session.working = result
    _record(session, operation, f"结果 {len(result)} 行", result)


def _fill_missing(session):
    df = session.working
    column = ask_column(df.columns, "请选择要填充的字段：")
    method = ask_choice("请选择填充方法：", [
        ("1", "均值（mean）"), ("2", "中位数（median）"), ("3", "众数（mode）"),
        ("4", "零值（zero）"), ("5", "前向填充（ffill）"), ("6", "后向填充（bfill）"),
        ("7", "指定常量"),
    ])
    method_map = {"1": "mean", "2": "median", "3": "mode", "4": "zero",
                  "5": "ffill", "6": "bfill"}
    try:
        if method == "7":
            value = ask_nonempty("请输入填充常量：")
            result = dp.fill_missing_constant(df, column, value)
            method_name = f"常量({value})"
        else:
            result = dp.handle_missing_values_fill(df, column, method_map[method])
            method_name = method_map[method]
    except (KeyError, ValueError) as exc:
        print_error(str(exc))
        return
    session.working = result
    print_info(f"字段 {column} 缺失值已填充，剩余缺失数：{int(result[column].isna().sum())}。")
    _record(session, "填充缺失值", f"字段={column}, 方法={method_name}", result)


def _outlier_menu(session):
    df = session.working
    numeric = _numeric_columns(df)
    if not numeric:
        print_error("当前数据没有数值型字段。")
        return
    column = ask_column(numeric, "请选择数值字段进行IQR异常检测：")
    try:
        _, _, low, high = analysis.iqr_bounds(pd.to_numeric(df[column], errors="coerce"))
        outliers = analysis.detect_outliers_iqr(df, column)
    except (KeyError, ValueError) as exc:
        print_error(str(exc))
        return
    print_info(f"IQR 边界：下界={low:.4f}，上界={high:.4f}")
    print_info(f"检测到异常值 {len(outliers)} 条。")
    if len(outliers):
        _print_table(outliers, max_rows=10)
    choice = ask_choice("请选择异常值处理方式：", [
        ("1", "仅标记异常值（新增标记列）"),
        ("2", "删除异常记录"),
        ("3", "用正常值中位数替换异常值"),
        ("4", "截断至上下界（Winsorize）"),
        ("0", "不处理"),
    ])
    if choice == "0":
        return
    method = {"1": "mark", "2": "remove", "3": "median", "4": "clip"}[choice]
    try:
        result = dp.handle_outliers(df, column, method)
    except (KeyError, ValueError) as exc:
        print_error(str(exc))
        return
    session.working = result
    print_info(f"异常值处理完成（方式：{method}），当前 {len(result)} 行。")
    _record(session, "IQR异常值处理", f"字段={column}, 方式={method}", result)


def _zscore_menu(session):
    df = session.working
    numeric = _numeric_columns(df)
    if not numeric:
        print_error("当前数据没有数值型字段。")
        return
    column = ask_column(numeric, "请选择数值字段进行Z-score标准化：")
    threshold = ask_float("请输入Z-score异常阈值（默认3.0）：", default=3.0, min_value=0.0001)
    try:
        result = analysis.zscore_normalize(df, column, threshold)
    except (KeyError, ValueError) as exc:
        print_error(str(exc))
        return
    flagged = int(result[f"{column}_Z异常"].sum())
    print_info(f"Z-score 标准化完成，阈值 {threshold}，异常值 {flagged} 条（已新增 Z 值与异常标记列）。")
    session.working = result
    _record(session, "Z-score标准化", f"字段={column}, 阈值={threshold}", result)


# ------------------------------------------------------------ 统计分析

def stats_menu(session):
    items = [
        ("1", "描述统计"),
        ("2", "数值字段频数分布"),
        ("3", "字段相关系数"),
        ("0", "返回主菜单"),
    ]
    while True:
        print_info("\n========== 统计分析 ==========")
        choice = ask_choice("请选择操作编号：", items)
        if choice == "0":
            return
        if not _require_data(session):
            return
        if choice == "1":
            _descriptive(session)
        elif choice == "2":
            _distribution(session)
        elif choice == "3":
            _correlation(session)


def _descriptive(session):
    df = session.working
    column = ask_column(df.columns, "请选择字段：")
    try:
        stats = analysis.get_descriptive_stats(df, column)
    except (KeyError, ValueError) as exc:
        print_error(str(exc))
        return
    if "counts" in stats:
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [round(stats["frequencies"][k], 4) for k in stats["counts"]],
        })
        print(table.to_string(index=False))
        print_info(f"众数：{', '.join(stats['mode'])}")
        print_info(f"唯一值数量：{stats['unique_count']}")
        _record(session, "描述统计", f"分类字段={column}", table)
    else:
        print_info(f"均值：{stats['mean']:.4f}")
        print_info(f"中位数：{stats['median']:.4f}")
        print_info(f"标准差（样本）：{stats['std']:.4f}")
        print_info(f"极差：{stats['range']:.4f}")
        print_info(f"四分位数：25% = {stats['quartiles']['25%']:.4f}，"
                   f"75% = {stats['quartiles']['75%']:.4f}")
        _record(session, "描述统计", f"数值字段={column}, 均值={stats['mean']:.4f}")


def _distribution(session):
    df = session.working
    numeric = _numeric_columns(df)
    if not numeric:
        print_error("当前数据没有数值型字段。")
        return
    column = ask_column(numeric, "请选择数值字段：")
    bins = ask_int("请输入分箱数量（默认10）：", default=10, min_value=2, max_value=200)
    method = ask_choice("分箱方式：", [("1", "等宽分箱（width）"), ("2", "等频分箱（frequency）")])
    method_name = "width" if method == "1" else "frequency"
    try:
        table = analysis.frequency_distribution(df, column, bins=bins, method=method_name)
    except (KeyError, ValueError) as exc:
        print_error(str(exc))
        return
    print(table.to_string(index=False))
    _record(session, "频数分布", f"字段={column}, 分箱={bins}, 方式={method_name}", table)


def _correlation(session):
    df = session.working
    numeric = _numeric_columns(df)
    if len(numeric) < 2:
        print_error("相关分析至少需要两个数值型字段。")
        return
    columns = ask_columns(numeric, "请选择至少两个数值字段（逗号分隔）：")
    if len(columns) < 2:
        print_error("请至少选择两个字段。")
        return
    method = ask_choice("相关系数方法：", [("1", "Pearson"), ("2", "Spearman")])
    method_name = "pearson" if method == "1" else "spearman"
    try:
        matrix = analysis.correlation_matrix(df, columns, method=method_name)
    except (KeyError, ValueError) as exc:
        print_error(str(exc))
        return
    print(matrix.to_string())
    table = matrix.reset_index().rename(columns={"index": "字段"})
    _record(session, "相关系数", f"字段={columns}, 方法={method_name}", table)


# ------------------------------------------------------------ 数据拆分与导出

def export_menu(session):
    items = [
        ("1", "按字段拆分并导出"),
        ("2", "导出当前数据为单个文件"),
        ("0", "返回主菜单"),
    ]
    while True:
        print_info("\n========== 数据拆分与导出 ==========")
        choice = ask_choice("请选择操作编号：", items)
        if choice == "0":
            return
        if not _require_data(session):
            return
        if choice == "1":
            _export_split(session)
        elif choice == "2":
            _export_single(session)


def _prepare_export_data(session):
    df = session.working
    if session.format_rules and ask_yes_no("是否应用已配置的格式化规则？", default=True):
        try:
            df = dp.apply_format_rules(df, session.format_rules)
        except (KeyError, ValueError) as exc:
            print_error(f"应用格式化规则失败：{exc}")
            return None
    return df


def _export_split(session):
    df = _prepare_export_data(session)
    if df is None:
        return
    column = ask_column(df.columns, "请选择拆分字段（按取值拆分）：")
    try:
        groups = exporter.split_by_column(df, column)
    except KeyError as exc:
        print_error(str(exc))
        return
    print_info(f"按字段 {column} 共拆分为 {len(groups)} 组：")
    for label, part in groups.items():
        ok, _ = exporter.check_sheet_name(label)
        note = "" if ok else "（不能直接作为工作表名，将自动修正）"
        print_info(f"  {label}：{len(part)} 行 {note}")

    mode = ask_choice("导出方式：", [
        ("1", "单个Excel工作簿（每个取值一张工作表）"),
        ("2", "独立Excel文件（每个取值一个文件，内含同名工作表）"),
        ("3", "批量导出CSV文件"),
        ("0", "取消"),
    ])
    if mode == "0":
        return
    out_dir = ask("请输入输出目录（默认 output/export）：") or "output/export"
    try:
        if mode == "1":
            file_name = exporter.make_file_name(f"拆分_{column}") + ".xlsx"
            path = exporter.export_split_workbook(groups, os.path.join(out_dir, file_name))
            outputs = [path]
            operation = "导出Excel工作簿"
        elif mode == "2":
            outputs = exporter.export_split_files(groups, out_dir, file_format="xlsx")
            operation = "导出独立Excel文件"
        else:
            enc_choice = ask_choice("CSV 编码：", [("1", "UTF-8（带BOM，Excel推荐）"), ("2", "GBK")])
            encoding = "utf-8-sig" if enc_choice == "1" else "gbk"
            sep_choice = ask_choice("CSV 分隔符：", [("1", "逗号 ,"), ("2", "分号 ;"), ("3", "Tab")])
            sep = {"1": ",", "2": ";", "3": "\t"}[sep_choice]
            outputs = exporter.export_split_files(groups, out_dir, file_format="csv",
                                                  encoding=encoding, sep=sep)
            operation = "批量导出CSV"
    except (OSError, ValueError) as exc:
        print_error(f"导出失败：{exc}")
        return
    print_info("导出完成，生成文件：")
    for path in outputs:
        print_info(f"  {path}")
    _record(session, operation, f"字段={column}, 分组数={len(groups)}")


def _export_single(session):
    df = _prepare_export_data(session)
    if df is None:
        return
    path = ask_save_path("请输入导出文件路径（.xlsx/.csv，默认 output/export/数据.csv）：",
                         extensions=(".xlsx", ".csv"), default="output/export/数据.csv")
    try:
        result_path = exporter.export_single_file(df, path)
    except (OSError, ValueError) as exc:
        print_error(f"导出失败：{exc}")
        return
    print_info(f"已导出到：{result_path}")
    _record(session, "导出单个文件", result_path)


# ------------------------------------------------------------ 历史记录

def history_menu(session):
    items = [
        ("1", "查看历史记录列表"),
        ("2", "查看某条历史结果"),
        ("3", "保存某条历史结果到文件"),
        ("4", "保存历史记录到 JSON 文件"),
        ("5", "从 JSON 文件加载历史记录"),
        ("0", "返回主菜单"),
    ]
    while True:
        print_info("\n========== 历史记录 ==========")
        choice = ask_choice("请选择操作编号：", items)
        if choice == "0":
            return
        if choice == "1":
            _show_history(session)
        elif choice == "2":
            _view_result(session)
        elif choice == "3":
            _save_result(session)
        elif choice == "4":
            _save_history_file(session)
        elif choice == "5":
            _load_history_file(session)


def _show_history(session):
    entries = session.history.list_entries()
    if not entries:
        print_info("暂无历史记录。")
        return
    table = pd.DataFrame(entries)
    print(table.to_string(index=False))


def _ask_entry_id(session):
    ids = {int(entry["id"]) for entry in session.history.entries}
    if not ids:
        print_error("暂无历史记录。")
        return None
    while True:
        entry_id = ask_int("请输入历史记录编号：", min_value=1)
        if entry_id in ids:
            return entry_id
        print_error("历史记录编号不存在，请重新输入。")


def _view_result(session):
    entry_id = _ask_entry_id(session)
    if entry_id is None:
        return
    try:
        df = session.history.load_result(entry_id)
    except (KeyError, FileNotFoundError) as exc:
        print_error(str(exc))
        return
    if df is None:
        print_info("该历史记录没有保存结果数据。")
        return
    _print_table(df)


def _save_result(session):
    entry_id = _ask_entry_id(session)
    if entry_id is None:
        return
    path = ask_save_path("请输入保存路径（.xlsx/.csv）：", extensions=(".xlsx", ".csv"),
                         default=f"output/history_export_{entry_id}.csv")
    try:
        result_path = session.history.export_result(entry_id, path)
    except (KeyError, ValueError, FileNotFoundError, OSError) as exc:
        print_error(str(exc))
        return
    print_info(f"历史结果已保存到：{result_path}")


def _save_history_file(session):
    if not session.history.entries:
        print_error("暂无历史记录可保存。")
        return
    path = ask_save_path("请输入历史记录保存路径（.json）：", extensions=(".json",),
                         default="output/history.json")
    try:
        saved = session.history.save_to_file(path)
    except OSError as exc:
        print_error(f"保存失败：{exc}")
        return
    print_info(f"历史记录已保存到：{saved}")


def _load_history_file(session):
    path = ask_file_path("请输入历史记录文件路径（.json）：", extensions=(".json",))
    try:
        count = session.history.load_from_file(path)
    except (ValueError, OSError) as exc:
        print_error(f"加载失败：{exc}")
        return
    print_info(f"已加载 {count} 条历史记录。")
