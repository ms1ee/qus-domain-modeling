"""命令行交互界面：主菜单、子菜单及各功能的交互流程。"""

import json
import os
import re
from functools import partial
from typing import Any, Callable, List, Optional, Tuple

import pandas as pd

from src import analysis, data_processor, exporter, transform
from src.data_io import (DataImportError, get_metadata, list_sheet_names, load_sheets,
                         preview_data, validate_excel_path)
from src.state import AppState, to_jsonable
from src.utils import (NavigationRequest, ask_choice, ask_columns, ask_float, ask_int,
                       ask_text, ask_yes_no, pick_option, print_df, print_error,
                       print_info, print_title)

MAIN_MENU = [
    (1, "数据导入"),
    (2, "数据格式操作"),
    (3, "数据内容清洗"),
    (4, "统计分析"),
    (5, "数据拆分与导出"),
    (6, "历史记录"),
]


# ---------- 通用辅助 ----------

def _print_main_menu() -> None:
    print_title("数据预处理与分析工具")
    for num, label in MAIN_MENU:
        print(f"  {num}. {label}")
    print("  0. 退出程序")
    print("提示：在任意输入处输入 /数字（如 /3）可直接切换到对应功能，输入 /0 返回主菜单。")


def _submenu(title: str, items: List[Tuple[int, str]]) -> int:
    print_title(title)
    for num, label in items:
        print(f"  {num}. {label}")
    print("  0. 返回主菜单")
    return ask_choice("请输入操作编号：", [0] + [n for n, _ in items])


def _need_data(state: AppState) -> bool:
    if not state.has_data():
        print_error("当前没有可用数据，请先在「数据导入」中导入 Excel 文件。")
        return False
    return True


def _fmt_num(value: Any) -> str:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    if v != v or v in (float("inf"), float("-inf")):
        return "无法计算"
    return f"{v:.4f}"


def _compose_rules(rules: List[Tuple[str, Callable]]) -> Callable[[pd.DataFrame], pd.DataFrame]:
    funcs = [func for _, func in rules]

    def apply(df: pd.DataFrame) -> pd.DataFrame:
        result = df
        for func in funcs:
            result = func(result)
        return result

    return apply


def _finish_data(state: AppState, operation: str, summary: str, result: pd.DataFrame) -> None:
    """数据变换类结果的通用后续处理：预览、记录历史、可选替换当前数据。"""
    print("结果预览：")
    print_df(result, max_rows=state.preview_rows)
    index = state.record(operation, summary, result)
    print_info(f"本次操作已记录为历史编号 {index}。")
    if ask_yes_no("是否用此结果替换当前数据？(y/n，默认 y)：", default=True):
        state.df = result
        print_info("当前数据已更新。")


def _apply_format(state: AppState, operation: str, summary: str,
                  rule: Callable[[pd.DataFrame], pd.DataFrame], description: str) -> None:
    """格式化类操作：先预览，再由用户选择替换当前数据、加入导出规则或放弃。"""
    try:
        result = rule(state.df.copy())
    except Exception as exc:
        print_error(f"格式化失败：{exc}")
        return
    print("格式化结果预览：")
    print_df(result, max_rows=state.preview_rows)
    print("后续操作：")
    print("  1. 替换当前数据")
    print("  2. 仅加入导出规则（当前数据保持不变，导出时应用）")
    print("  3. 放弃本次结果")
    choice = ask_choice("请输入编号：", [1, 2, 3])
    if choice == 3:
        print_info("已放弃本次结果。")
        return
    index = state.record(operation, summary, result)
    if choice == 1:
        state.df = result
        print_info(f"当前数据已更新（历史编号 {index}）。")
    else:
        state.format_rules.append((f"{operation}：{description}", rule))
        print_info(f"已加入导出规则（历史编号 {index}），共 {len(state.format_rules)} 条规则。")


def _print_result(obj: Any) -> None:
    if obj is None:
        print("（该记录没有可显示的结果）")
    elif isinstance(obj, pd.DataFrame):
        print_df(obj, max_rows=200)
    else:
        print(json.dumps(to_jsonable(obj), ensure_ascii=False, indent=2))


# ---------- 主流程 ----------

HANDLERS: dict = {}


def run() -> None:
    state = AppState()
    pending: Optional[int] = None
    while True:
        try:
            if pending is None:
                _print_main_menu()
                choice = ask_choice("请输入功能编号：", [0, 1, 2, 3, 4, 5, 6])
                if choice == 0:
                    print("程序已退出，谢谢使用。")
                    return
            else:
                choice, pending = pending, None
            HANDLERS[choice](state)
        except NavigationRequest as nav:
            if nav.target == 0:
                pending = None
            else:
                pending = nav.target
        except KeyboardInterrupt:
            print("\n已取消当前操作，返回主菜单。")
            pending = None


# ---------- 一、数据导入 ----------

def menu_import(state: AppState) -> None:
    while True:
        choice = _submenu("一、数据导入与元数据", [
            (1, "导入 Excel 文件（选择工作表）"),
            (2, "查看当前数据元数据"),
            (3, "数据预览"),
            (4, "切换当前工作表"),
        ])
        if choice == 0:
            return
        if choice == 1:
            _import_excel(state)
        elif choice == 2:
            if _need_data(state):
                meta = get_metadata(state.df)
                print_df(meta, max_rows=500)
                state.record("元数据查看", f"字段数 {len(meta)}", meta)
        elif choice == 3:
            if _need_data(state):
                n = ask_int(f"请输入预览行数（默认 {state.preview_rows}）：",
                            default=state.preview_rows, min_value=1, max_value=100000)
                print_df(preview_data(state.df, n), max_rows=n)
        elif choice == 4:
            _switch_sheet(state)


def _ask_sheet_selection(names: List[str]) -> List[str]:
    while True:
        raw = ask_text("请输入要导入的工作表编号（多个用逗号分隔，输入 all 导入全部）：")
        if raw.lower() == "all":
            return list(names)
        parts = [p.strip() for p in re.split(r"[,，]", raw) if p.strip()]
        chosen: List[str] = []
        valid = True
        for part in parts:
            if not part.isdigit() or not (1 <= int(part) <= len(names)):
                print_error(f"工作表编号 '{part}' 无效，请输入 1 到 {len(names)} 之间的编号。")
                valid = False
                break
            name = names[int(part) - 1]
            if name not in chosen:
                chosen.append(name)
        if valid and chosen:
            return chosen
        if valid:
            print_error("请至少选择一个工作表。")


def _import_excel(state: AppState) -> None:
    raw_path = ask_text("请输入 Excel 文件路径（.xlsx/.xls）：")
    try:
        path = validate_excel_path(raw_path)
        names = list_sheet_names(path)
    except DataImportError as exc:
        print_error(str(exc))
        return
    print_info(f"检测到 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    selected = _ask_sheet_selection(names)
    try:
        sheets = load_sheets(path, selected)
    except DataImportError as exc:
        print_error(str(exc))
        return
    except Exception as exc:
        print_error(f"读取工作表失败：{exc}")
        return
    state.set_workbook(path, sheets)
    if len(selected) == 1:
        state.set_active_sheet(selected[0])
    else:
        print("请选择当前工作表（用于后续处理与分析）：")
        for i, name in enumerate(selected, 1):
            print(f"  {i}. {name}")
        idx = ask_choice("请输入编号：", range(1, len(selected) + 1))
        state.set_active_sheet(selected[idx - 1])
    df = state.df
    state.record("数据导入", f"文件 {os.path.basename(path)}，导入工作表 {', '.join(selected)}，"
                             f"当前 {state.active_sheet}（{len(df)} 行 × {len(df.columns)} 列）")
    print_info(f"导入成功：当前工作表 '{state.active_sheet}'，共 {len(df)} 行、{len(df.columns)} 列。")


def _switch_sheet(state: AppState) -> None:
    if not state.workbook:
        print_error("尚未导入任何工作表。")
        return
    names = list(state.workbook.keys())
    print("已导入的工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    idx = ask_choice("请选择要切换到的工作表编号：", range(1, len(names) + 1))
    state.set_active_sheet(names[idx - 1])
    print_info(f"已切换到工作表 '{state.active_sheet}'。")


# ---------- 二、数据格式操作 ----------

def menu_format(state: AppState) -> None:
    while True:
        choice = _submenu("二、数据格式操作", [
            (1, "行列转换（行转列 / 列转行）"),
            (2, "枚举值替换"),
            (3, "数值格式化"),
            (4, "日期标准化"),
            (5, "字符串处理"),
        ])
        if choice == 0:
            return
        if not _need_data(state):
            continue
        if choice == 1:
            _row_column_transform(state)
        elif choice == 2:
            _enum_replace(state)
        elif choice == 3:
            _numeric_format(state)
        elif choice == 4:
            _date_format(state)
        elif choice == 5:
            _string_format(state)


def _row_column_transform(state: AppState) -> None:
    direction = pick_option("转换方向：", [("行转列（按聚合键合并同一键下的多行值）", 1),
                                           ("列转行（按分隔符拆分为多行）", 2)])[1]
    if direction == 1:
        _rows_to_columns(state)
    else:
        _columns_to_rows(state)


def _rows_to_columns(state: AppState) -> None:
    key = ask_columns(state.df, "请选择聚合键字段：")
    if not key:
        return
    value = ask_columns(state.df, "请选择值字段：")
    if not value:
        return
    if key[0] == value[0]:
        print_error("聚合键字段与值字段不能相同。")
        return
    mode = pick_option("输出方式：", [("合并为单个单元格（使用连接符）", "join"),
                                      ("展开为多列", "expand")])[1]
    connector = ask_text("请输入中间连接符（默认 ,，直接回车使用默认值）：", default=",")
    prefix = ask_text("请输入每个值的前缀文本（可留空）：", allow_empty=True)
    suffix = ask_text("请输入每个值的后缀文本（可留空）：", allow_empty=True)
    try:
        result = transform.row_to_column(state.df, key[0], value[0], mode,
                                         connector, prefix, suffix)
    except (KeyError, ValueError) as exc:
        print_error(str(exc))
        return
    _finish_data(state, "行转列", f"聚合键 {key[0]}，值字段 {value[0]}，方式 {mode}", result)


def _columns_to_rows(state: AppState) -> None:
    cols = ask_columns(state.df, "请选择要拆分的字段：")
    if not cols:
        return
    _, delimiter = pick_option("请选择分隔符（自动识别可自动判断逗号/分号/空格/Tab）：",
                               transform.DELIMITER_CHOICES)
    _, marking = pick_option("请选择文本标记方式：", transform.MARKING_CHOICES)
    prefix = ask_text("请输入每个值的前缀文本（可留空）：", allow_empty=True)
    suffix = ask_text("请输入每个值的后缀文本（可留空）：", allow_empty=True)
    try:
        result = transform.column_to_row(state.df, cols[0], delimiter, prefix, suffix, marking)
    except (KeyError, ValueError) as exc:
        print_error(str(exc))
        return
    _finish_data(state, "列转行", f"字段 {cols[0]}，分隔符 {delimiter or '自动识别'}，标记 {marking}",
                 result)


def _enum_replace(state: AppState) -> None:
    path = ask_text("请输入映射文件路径（.csv/.xlsx，首行为表头，第一列为原值，第二列为新值）：")
    try:
        mapping = transform.load_mapping(path)
    except Exception as exc:
        print_error(f"映射文件加载失败：{exc}")
        return
    print_info(f"已加载 {len(mapping)} 条映射关系。")
    cols = ask_columns(state.df, "请选择要替换的字段（可多选，逗号分隔）：", multiple=True)
    if not cols:
        return
    rule = partial(transform.replace_enum, columns=cols, mapping=mapping)
    _apply_format(state, "枚举值替换", f"字段 {', '.join(cols)}，映射 {len(mapping)} 条",
                  rule, f"字段 {', '.join(cols)} 枚举替换")


def _numeric_format(state: AppState) -> None:
    cols = ask_columns(state.df, "请选择要格式化的数值字段（可多选）：",
                       numeric_only=True, multiple=True)
    if not cols:
        return
    decimals = ask_int("请输入小数位数（0-10，默认 2）：", default=2, min_value=0, max_value=10)
    label, mode = pick_option("请选择数值格式：", transform.NUMERIC_FORMAT_CHOICES)
    rule = partial(transform.format_numeric, columns=cols, decimals=decimals, mode=mode)
    _apply_format(state, "数值格式化", f"字段 {', '.join(cols)}，{label}，{decimals} 位小数",
                  rule, f"{', '.join(cols)}（{label}，{decimals}位小数）")


def _date_format(state: AppState) -> None:
    cols = ask_columns(state.df, "请选择要标准化的日期字段（可多选）：", multiple=True)
    if not cols:
        return
    label, fmt = pick_option("请选择输出日期格式：", transform.DATE_FORMAT_CHOICES)
    rule = partial(transform.standardize_dates, columns=cols, output_format=fmt)
    _apply_format(state, "日期标准化", f"字段 {', '.join(cols)}，格式 {label}",
                  rule, f"{', '.join(cols)}（{label}）")


def _string_format(state: AppState) -> None:
    cols = ask_columns(state.df, "请选择要处理的字段（可多选）：", multiple=True)
    if not cols:
        return
    label, mode = pick_option("请选择字符串处理方式：", transform.STRING_MODE_CHOICES)
    rule = partial(transform.process_strings, columns=cols, mode=mode)
    _apply_format(state, "字符串处理", f"字段 {', '.join(cols)}，{label}",
                  rule, f"{', '.join(cols)}（{label}）")


# ---------- 三、数据内容清洗 ----------

def menu_cleaning(state: AppState) -> None:
    handlers = {
        1: _clean_missing_stats,
        2: _clean_delete_missing,
        3: _clean_fill_missing,
        4: _clean_iqr_detect,
        5: _clean_zscore,
        6: _clean_outlier_handle,
    }
    while True:
        choice = _submenu("三、数据内容清洗", [
            (1, "缺失值统计（按字段 / 按记录）"),
            (2, "删除缺失值"),
            (3, "缺失值填充"),
            (4, "异常值检测（IQR）"),
            (5, "Z-score 标准化"),
            (6, "异常值处理（标记 / 替换）"),
        ])
        if choice == 0:
            return
        if not _need_data(state):
            continue
        handlers[choice](state)


def _clean_missing_stats(state: AppState) -> None:
    stats = data_processor.missing_statistics(state.df)
    fs = stats["field_stats"].copy()
    print("按字段统计缺失情况：")
    show = fs.copy()
    show["缺失比例"] = show["缺失比例"].map(lambda v: f"{v:.2%}")
    print_df(show, max_rows=500)
    s = stats["record_summary"]
    print(f"记录总数：{s['总记录数']}，含缺失值记录：{s['含缺失值记录数']}"
          f"（{s['含缺失值记录比例']:.2%}），完整记录：{s['完整记录数']}")
    print("按记录的缺失字段数分布：")
    print_df(stats["record_distribution"], max_rows=500)
    state.record("缺失值统计", f"含缺失值记录 {s['含缺失值记录数']} 条",
                 {"字段统计": fs.to_dict(orient="records"), "记录汇总": s})


def _clean_delete_missing(state: AppState) -> None:
    scope = ask_choice("删除范围：\n  1. 仅检查指定字段\n  2. 检查全部字段\n请输入编号：", [1, 2])
    columns = None
    if scope == 1:
        columns = ask_columns(state.df, "请选择要检查的字段（可多选）：", multiple=True)
        if not columns:
            return
    how = pick_option("删除条件：", [("任一检查字段缺失即删除", "any"),
                                    ("检查字段全部缺失才删除", "all")])[1]
    before = len(state.df)
    try:
        result = data_processor.delete_missing(state.df, columns, how)
    except (KeyError, ValueError) as exc:
        print_error(str(exc))
        return
    print_info(f"删除前 {before} 行，删除后 {len(result)} 行，共删除 {before - len(result)} 行。")
    _finish_data(state, "删除缺失值", f"字段 {columns or '全部'}，条件 {how}，删除 {before - len(result)} 行",
                 result)


def _clean_fill_missing(state: AppState) -> None:
    cols = ask_columns(state.df, "请选择要填充的字段：")
    if not cols:
        return
    col = cols[0]
    choice = pick_option("填充方式：", [("均值（数值字段）", "mean"),
                                       ("中位数（数值字段）", "median"),
                                       ("众数", "mode"),
                                       ("自定义值", "custom")])[1]
    method = choice if choice != "custom" else ask_text("请输入自定义填充值：")
    before = int(state.df[col].isna().sum())
    try:
        result = data_processor.handle_missing_values_fill(state.df, col, method)
    except (KeyError, ValueError, TypeError) as exc:
        print_error(str(exc))
        return
    after = int(result[col].isna().sum())
    _finish_data(state, "缺失值填充", f"字段 {col}，方式 {method}，填充 {before - after} 个缺失值", result)


def _clean_iqr_detect(state: AppState) -> None:
    cols = ask_columns(state.df, "请选择要检测异常值的数值字段：", numeric_only=True)
    if not cols:
        return
    col = cols[0]
    try:
        outliers = analysis.detect_outliers_iqr(state.df, col)
        low, high = analysis.get_iqr_bounds(state.df[col])
    except (KeyError, TypeError, ValueError) as exc:
        print_error(str(exc))
        return
    print(f"IQR 判定区间：[{low:.4f}, {high:.4f}]")
    print(f"检测到异常值 {len(outliers)} 条（占比 {len(outliers) / len(state.df):.2%}）：")
    print_df(outliers, max_rows=20)
    state.record("异常值检测(IQR)", f"字段 {col}，异常值 {len(outliers)} 条", outliers)


def _clean_zscore(state: AppState) -> None:
    cols = ask_columns(state.df, "请选择要标准化的数值字段：", numeric_only=True)
    if not cols:
        return
    try:
        result = data_processor.zscore_normalize(state.df, cols[0])
    except (KeyError, TypeError, ValueError) as exc:
        print_error(str(exc))
        return
    _finish_data(state, "Z-score标准化", f"字段 {cols[0]}，新增列 {cols[0]}_zscore", result)


def _clean_outlier_handle(state: AppState) -> None:
    cols = ask_columns(state.df, "请选择要处理异常值的数值字段：", numeric_only=True)
    if not cols:
        return
    col = cols[0]
    method = pick_option("异常值检测方法：", [("IQR（四分位距）", "iqr"),
                                             ("Z-score", "zscore")])[1]
    threshold = None
    if method == "zscore":
        threshold = ask_float("请输入 Z-score 阈值（大于 0，例如 3）：", min_value=0.0001)
    action = pick_option("处理方式：", [("标记异常值（新增标记列）", "mark"),
                                        ("替换为缺失值", "nan"),
                                        ("截断至判定边界", "cap")])[1]
    try:
        mask = analysis.get_outlier_mask(state.df[col].astype(float), method, threshold)
        result = data_processor.handle_outliers(state.df, col, method, action, threshold)
    except (KeyError, TypeError, ValueError) as exc:
        print_error(str(exc))
        return
    _finish_data(state, "异常值处理", f"字段 {col}，检测 {method}，处理 {action}，异常值 {int(mask.sum())} 条",
                 result)


# ---------- 四、统计分析 ----------

def menu_analysis(state: AppState) -> None:
    handlers = {
        1: _analysis_descriptive,
        2: _analysis_distribution,
        3: _analysis_correlation,
    }
    while True:
        choice = _submenu("四、统计分析", [
            (1, "描述性统计"),
            (2, "数值字段频数分布（分箱）"),
            (3, "相关系数矩阵（Pearson / Spearman）"),
        ])
        if choice == 0:
            return
        if not _need_data(state):
            continue
        handlers[choice](state)


def _print_stats(col: str, stats: dict) -> None:
    print(f"\n【{col}】")
    if "mean" in stats:
        rows = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差", stats["std"]),
            ("极差", stats["range"]),
            ("25% 分位数（Q1）", stats["quartiles"]["25%"]),
            ("75% 分位数（Q3）", stats["quartiles"]["75%"]),
        ]
        for name, value in rows:
            print(f"  {name}: {_fmt_num(value)}")
    else:
        print(f"  唯一值数量: {stats['unique_count']}")
        print(f"  众数: {stats['mode']}")
        print("  取值\t频数\t频率")
        items = list(stats["counts"].items())
        for value, count in items[:30]:
            print(f"  {value}\t{count}\t{stats['frequencies'][value]:.2%}")
        if len(items) > 30:
            print(f"  ……（仅显示前 30 项，共 {len(items)} 项）")


def _analysis_descriptive(state: AppState) -> None:
    cols = ask_columns(state.df, "请选择要统计的字段（多选用逗号分隔，直接回车统计全部字段）：",
                       multiple=True, allow_empty=True)
    if not cols:
        cols = list(state.df.columns)
    results = {}
    for col in cols:
        try:
            stats = analysis.get_descriptive_stats(state.df, col)
        except (KeyError, TypeError, ValueError) as exc:
            print_error(f"字段 {col}：{exc}")
            continue
        results[col] = stats
        _print_stats(col, stats)
    if results:
        state.record("描述性统计", f"统计字段 {len(results)} 个", results)


def _analysis_distribution(state: AppState) -> None:
    cols = ask_columns(state.df, "请选择要分析的数值字段：", numeric_only=True)
    if not cols:
        return
    bins = ask_int("请输入分箱数量（2-100，默认 10）：", default=10, min_value=2, max_value=100)
    method = pick_option("分箱方式：", [("等宽分箱", "width"), ("等频分箱", "frequency")])[1]
    try:
        dist = analysis.frequency_distribution(state.df, cols[0], bins, method)
    except (KeyError, TypeError, ValueError) as exc:
        print_error(str(exc))
        return
    print_df(dist, max_rows=200)
    state.record("频数分布", f"字段 {cols[0]}，{bins} 箱，{method}", dist)


def _analysis_correlation(state: AppState) -> None:
    method = pick_option("相关系数方法：", [("Pearson", "pearson"), ("Spearman", "spearman")])[1]
    cols = ask_columns(state.df, "请选择要计算相关系数的数值字段（多选；直接回车使用全部数值字段）：",
                       numeric_only=True, multiple=True, allow_empty=True)
    try:
        corr = analysis.correlation_matrix(state.df, cols or None, method)
    except (KeyError, TypeError, ValueError) as exc:
        print_error(str(exc))
        return
    print_df(corr.round(4), max_rows=200)
    state.record("相关系数", f"方法 {method}，字段 {len(corr.columns)} 个", corr)


# ---------- 五、数据拆分与导出 ----------

def _ask_export_transform(state: AppState) -> Optional[Callable[[pd.DataFrame], pd.DataFrame]]:
    if not state.format_rules:
        return None
    print("当前已配置的格式化规则：")
    for i, (desc, _) in enumerate(state.format_rules, 1):
        print(f"  {i}. {desc}")
    if ask_yes_no("是否在导出时应用以上格式化规则？(y/n，默认 y)：", default=True):
        return _compose_rules(state.format_rules)
    return None


def _build_groups(state: AppState, column: str) -> Optional[dict]:
    try:
        groups = exporter.split_by_column(state.df, column)
    except KeyError as exc:
        print_error(str(exc))
        return None
    print(f"字段 '{column}' 共拆分为 {len(groups)} 组：")
    for key, group in groups.items():
        print(f"  {key}: {len(group)} 行")
    return groups


def menu_export(state: AppState) -> None:
    while True:
        choice = _submenu("五、数据拆分与导出", [
            (1, "按分类字段拆分并导出为独立 Excel 文件（工作表名为分类值）"),
            (2, "按分类字段批量导出 CSV"),
            (3, "导出当前数据为 Excel 文件"),
        ])
        if choice == 0:
            return
        if not _need_data(state):
            continue
        if choice == 1:
            _export_split_excel(state)
        elif choice == 2:
            _export_split_csv(state)
        elif choice == 3:
            _export_current_excel(state)


def _default_base_name(state: AppState) -> str:
    if state.source_path:
        return os.path.splitext(os.path.basename(state.source_path))[0]
    return "数据"


def _export_split_excel(state: AppState) -> None:
    cols = ask_columns(state.df, "请选择用于拆分的分类字段：")
    if not cols:
        return
    groups = _build_groups(state, cols[0])
    if not groups:
        return
    transform_fn = _ask_export_transform(state)
    base_default = _default_base_name(state)
    out_dir = ask_text("请输入输出目录（默认 outputs/split_excel）：",
                       default=os.path.join("outputs", "split_excel"))
    base = ask_text(f"请输入文件名前缀（默认 {base_default}）：", default=base_default)
    try:
        files = exporter.export_split_excel(groups, out_dir, base, transform_fn)
    except Exception as exc:
        print_error(f"导出失败：{exc}")
        return
    for path, sheet, key in files:
        note = "" if sheet == key else "（工作表名已做合法化处理）"
        print(f"  已导出：{path}  工作表：{sheet}  分类值：{key} {note}")
    state.record("拆分导出Excel", f"字段 {cols[0]}，共 {len(files)} 个文件，目录 {out_dir}")
    print_info("导出完成。")


def _export_split_csv(state: AppState) -> None:
    cols = ask_columns(state.df, "请选择用于拆分的分类字段：")
    if not cols:
        return
    groups = _build_groups(state, cols[0])
    if not groups:
        return
    _, delimiter = pick_option("请选择 CSV 分隔符：", exporter.EXPORT_DELIMITERS)
    encoding = ""
    while True:
        encoding = ask_text("请输入文件编码（默认 utf-8-sig）：", default="utf-8-sig")
        try:
            exporter.validate_encoding(encoding)
            break
        except ValueError as exc:
            print_error(str(exc))
    transform_fn = _ask_export_transform(state)
    base_default = _default_base_name(state)
    out_dir = ask_text("请输入输出目录（默认 outputs/split_csv）：",
                       default=os.path.join("outputs", "split_csv"))
    base = ask_text(f"请输入文件名前缀（默认 {base_default}）：", default=base_default)
    try:
        files = exporter.export_split_csv(groups, out_dir, base, delimiter, encoding, transform_fn)
    except Exception as exc:
        print_error(f"导出失败：{exc}")
        return
    for path, key in files:
        print(f"  已导出：{path}  分类值：{key}")
    state.record("批量导出CSV", f"字段 {cols[0]}，共 {len(files)} 个文件，编码 {encoding}，目录 {out_dir}")
    print_info("导出完成。")


def _export_current_excel(state: AppState) -> None:
    default_path = os.path.join("outputs", "当前数据.xlsx")
    path = ask_text(f"请输入导出文件路径（默认 {default_path}）：", default=default_path)
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    transform_fn = _ask_export_transform(state)
    try:
        data = transform_fn(state.df) if transform_fn else state.df
        exporter.export_dataframe_excel(data, path)
    except Exception as exc:
        print_error(f"导出失败：{exc}")
        return
    state.record("导出Excel", f"文件 {path}，{len(data)} 行")
    print_info(f"已导出到：{path}")


# ---------- 六、历史记录 ----------

def menu_history(state: AppState) -> None:
    while True:
        choice = _submenu("六、历史记录", [
            (1, "查看历史记录列表"),
            (2, "查看某条历史结果"),
            (3, "保存某条历史结果到文件"),
            (4, "保存全部历史记录（JSON）"),
            (5, "加载历史记录（JSON）"),
        ])
        if choice == 0:
            return
        if choice == 1:
            _history_list(state)
        elif choice == 2:
            rec = _ask_history_record(state)
            if rec is not None:
                print(f"\n[历史编号 {rec['编号']}] {rec['操作']} - {rec['摘要']}")
                _print_result(rec["结果"])
        elif choice == 3:
            _history_save_result(state)
        elif choice == 4:
            _history_save_all(state)
        elif choice == 5:
            _history_load(state)


def _history_list(state: AppState) -> None:
    if not state.history:
        print_info("暂无历史记录。")
        return
    rows = [{"编号": r["编号"], "时间": r["时间"], "操作": r["操作"],
             "摘要": r["摘要"], "来源": r["来源"]} for r in state.history]
    print_df(pd.DataFrame(rows), max_rows=500)


def _ask_history_record(state: AppState) -> Optional[dict]:
    if not state.history:
        print_error("暂无历史记录。")
        return None
    idx = ask_int(f"请输入历史编号（1-{len(state.history)}）：", min_value=1,
                  max_value=len(state.history))
    return state.get_record(idx)


def _history_save_result(state: AppState) -> None:
    rec = _ask_history_record(state)
    if rec is None:
        return
    result = rec["结果"]
    if result is None:
        print_error("该记录没有可保存的结果。")
        return
    if isinstance(result, pd.DataFrame):
        default_path = os.path.join("outputs", f"结果_{rec['编号']}.xlsx")
        path = ask_text(f"请输入保存路径（默认 {default_path}）：", default=default_path)
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            exporter.export_dataframe_excel(result, path)
        except Exception as exc:
            print_error(f"保存失败：{exc}")
            return
    else:
        default_path = os.path.join("outputs", f"结果_{rec['编号']}.json")
        path = ask_text(f"请输入保存路径（默认 {default_path}）：", default=default_path)
        if not path.lower().endswith(".json"):
            path += ".json"
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(to_jsonable(result), fh, ensure_ascii=False, indent=2)
        except Exception as exc:
            print_error(f"保存失败：{exc}")
            return
    print_info(f"结果已保存到：{path}")


def _history_save_all(state: AppState) -> None:
    default_path = os.path.join("outputs", "history.json")
    path = ask_text(f"请输入保存路径（默认 {default_path}）：", default=default_path)
    try:
        count = state.save_history(path)
    except Exception as exc:
        print_error(f"保存历史记录失败：{exc}")
        return
    print_info(f"已保存 {count} 条历史记录到：{path}")


def _history_load(state: AppState) -> None:
    default_path = os.path.join("outputs", "history.json")
    path = ask_text(f"请输入历史记录文件路径（默认 {default_path}）：", default=default_path)
    try:
        count = state.load_history(path)
    except FileNotFoundError:
        print_error(f"文件不存在：{path}")
        return
    except (json.JSONDecodeError, ValueError) as exc:
        print_error(f"历史记录文件格式错误：{exc}")
        return
    except Exception as exc:
        print_error(f"加载失败：{exc}")
        return
    print_info(f"已加载 {count} 条历史记录。")


HANDLERS.update({
    1: menu_import,
    2: menu_format,
    3: menu_cleaning,
    4: menu_analysis,
    5: menu_export,
    6: menu_history,
})
