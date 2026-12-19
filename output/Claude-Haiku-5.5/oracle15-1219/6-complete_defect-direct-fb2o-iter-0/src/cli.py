"""Interactive command-line interface: menus, validated input flows and navigation."""

import os
from datetime import datetime

import pandas as pd

import analysis
import data_processor
import exporter
import formatting
import io_utils
import transform
from state import AppState
from utils import (NavigateTo, print_df, print_title, prompt_choice, prompt_int,
                   prompt_multi_choice, prompt_path, prompt_text, prompt_yes_no)

MAIN_MENU = ["数据导入", "数据格式操作", "数据内容清洗", "统计分析",
             "数据拆分与导出", "历史记录与结果"]

CUSTOM = "__custom__"
DELIMITER_OPTIONS = [("逗号 ,", ","), ("分号 ;", ";"), ("竖线 |", "|"), ("空格", " "),
                     ("制表符", "\t"), ("换行符", "\n"), ("自定义分隔符", CUSTOM)]
MARK_OPTIONS = [("无标记", "none"), ("单引号 '", "single"), ("双引号 \"", "double")]
FILL_OPTIONS = [("均值", "mean"), ("中位数", "median"), ("众数", "mode"),
                ("填充为 0", "zero"), ("前向填充", "ffill"), ("后向填充", "bfill")]
NUMERIC_MODE_OPTIONS = [("保留小数位", "decimal"), ("百分比", "percent"),
                        ("科学计数法", "scientific")]
STRING_MODE_OPTIONS = [("转大写", "upper"), ("转小写", "lower"), ("首字母大写", "title"),
                       ("去除首尾空格", "trim"), ("去除所有空格", "remove_spaces"),
                       ("过滤特殊字符", "filter_special")]
DATE_FORMAT_OPTIONS = [("2024-01-31 (%Y-%m-%d)", "%Y-%m-%d"), ("2024/01/31 (%Y/%m/%d)", "%Y/%m/%d"),
                       ("31/01/2024 (%d/%m/%Y)", "%d/%m/%Y"), ("2024年01月31日", "%Y年%m月%d日"),
                       ("20240131 (%Y%m%d)", "%Y%m%d")]
RULE_KINDS = ["mapping", "numeric", "date", "string"]
RULE_LABELS = ["枚举值替换", "数值格式化", "日期标准化", "字符串处理"]
RULE_TYPE_NAMES = {"mapping": "枚举值替换", "numeric": "数值格式化",
                   "date": "日期标准化", "string": "字符串处理"}


# ---------------------------------------------------------------- helpers

def _require_data(state: AppState) -> bool:
    if not state.has_data():
        print("尚未导入数据，请先在【数据导入】中导入 Excel 文件。")
        return False
    return True


def _pick(title, options, allow_back=True):
    """options: list of (label, value). Returns the value or None when going back."""
    idx = prompt_choice(title, [label for label, _ in options], allow_back=allow_back)
    return None if idx is None else options[idx][1]


def _pick_column(df, title, numeric_only=False):
    columns = list(df.columns)
    if numeric_only:
        columns = [c for c in columns if io_utils.infer_column_type(df[c]) == "numerical"]
        if not columns:
            print("当前数据中没有可用的数值字段。")
            return None
    idx = prompt_choice(title, [str(c) for c in columns])
    return None if idx is None else columns[idx]


def _pick_columns(df, title):
    columns = list(df.columns)
    indices = prompt_multi_choice(title, [str(c) for c in columns])
    return None if indices is None else [columns[i] for i in indices]


def _pick_delimiter(title):
    value = _pick(title, DELIMITER_OPTIONS)
    if value == CUSTOM:
        value = prompt_text("请输入自定义分隔符：")
    return value


def _commit(state, new_df, operation, detail):
    state.df = new_df
    state.record(operation, detail)
    print(f"操作完成，当前数据共 {len(new_df)} 行、{len(new_df.columns)} 列。")


def _review(state, result, operation, detail):
    print("\n转换结果预览：")
    print_df(result, 20)
    if prompt_yes_no("是否用该结果替换当前工作数据", default=True):
        _commit(state, result, operation, detail)
    else:
        state.record(operation, detail + "（未替换工作数据）")
        print("已保留原工作数据。")


def _describe_rule(rule):
    extra = ""
    if rule["type"] == "mapping":
        extra = f"映射条数={len(rule['mapping'])}"
    elif rule["type"] == "numeric":
        extra = f"模式={rule['mode']}, 小数位={rule['decimals']}"
    elif rule["type"] == "date":
        extra = f"格式={rule['format']}"
    elif rule["type"] == "string":
        extra = f"模式={rule['mode']}"
    return f"{RULE_TYPE_NAMES[rule['type']]}: 字段={rule['column']}, {extra}"


# ---------------------------------------------------------------- module 1: data import

def menu_import(state):
    while True:
        idx = prompt_choice("数据导入", ["导入 Excel 文件（单个或批量工作表）",
                                         "显示当前数据元信息", "数据预览", "切换工作表"])
        if idx is None:
            return
        if idx == 0:
            _flow_import(state)
        elif idx == 1:
            if _require_data(state):
                meta = io_utils.get_metadata(state.df)
                print_title("数据元信息")
                print(f"当前工作表: {state.active_sheet}，共 {len(state.df)} 行")
                print_df(meta, len(meta))
                state.record("查看元信息", state.active_sheet or "")
        elif idx == 2:
            if _require_data(state):
                n = prompt_int("请输入预览行数（1-200，直接回车默认 10）：", 1, 200, default=10)
                print_df(io_utils.preview(state.df, n), n)
        elif idx == 3:
            if not _require_data(state):
                continue
            names = list(state.sheets.keys())
            if len(names) < 2:
                print("当前只有一个工作表，无需切换。")
                continue
            choice = prompt_choice("选择工作表", [str(n) for n in names])
            if choice is not None:
                state.set_active_sheet(names[choice])
                state.record("切换工作表", names[choice])
                print(f"已切换到工作表：{names[choice]}")


def _flow_import(state):
    path = prompt_path("请输入 Excel 文件路径（.xlsx/.xls）：", suffixes=(".xlsx", ".xls"))
    try:
        names = io_utils.list_sheet_names(path)
    except ImportError:
        print("读取失败：缺少 Excel 读取引擎（.xls 需要 xlrd 库，本工具仅依赖 "
              "pandas/numpy/openpyxl，请将文件另存为 .xlsx 后再导入）。")
        return
    except Exception as exc:  # noqa: BLE001
        print(f"读取文件失败：{exc}")
        return
    if not names:
        print("该文件中没有工作表。")
        return
    names = [str(n) for n in names]
    print(f"共发现 {len(names)} 个工作表：{', '.join(names)}")
    if len(names) == 1:
        chosen = names
    else:
        mode = prompt_choice("导入方式", ["选择单个工作表", "批量导入全部工作表"])
        if mode is None:
            return
        if mode == 0:
            idx = prompt_choice("选择工作表", names)
            if idx is None:
                return
            chosen = [names[idx]]
        else:
            chosen = names
    try:
        sheets = io_utils.read_sheets(path, chosen)
    except Exception as exc:  # noqa: BLE001
        print(f"读取工作表失败：{exc}")
        return
    state.load_workbook(path, sheets)
    state.record("数据导入", f"文件={path}, 工作表={', '.join(chosen)}")
    print(f"导入成功，当前工作表：{state.active_sheet}，共 {len(state.df)} 行。")


# ---------------------------------------------------------------- module 2: format operations

FORMAT_ITEMS = ["行转列（按键聚合）", "列转行（逐行文本化）", "枚举值替换", "数值格式化",
                "日期标准化", "字符串处理", "添加导出格式规则（不修改当前数据）",
                "查看/清空导出格式规则"]


def menu_format(state):
    while True:
        idx = prompt_choice("数据格式操作", FORMAT_ITEMS)
        if idx is None:
            return
        if idx <= 5 and not _require_data(state):
            continue
        if idx == 0:
            _flow_row_to_column(state)
        elif idx == 1:
            _flow_column_to_row(state)
        elif 2 <= idx <= 5:
            _flow_apply_rule(state, RULE_KINDS[idx - 2])
        elif idx == 6:
            _flow_add_export_rule(state)
        else:
            _flow_manage_rules(state)


def _flow_row_to_column(state):
    df = state.df
    key = _pick_column(df, "选择聚合键字段（相同键的行将合并）")
    if key is None:
        return
    others = [c for c in df.columns if c != key]
    if not others:
        print("没有可用的值字段。")
        return
    picked = prompt_multi_choice("选择值字段（可多选）", [str(c) for c in others])
    if picked is None:
        return
    values = [others[i] for i in picked]
    delimiter = _pick_delimiter("值字段之间的分隔符")
    if delimiter is None:
        return
    connector = prompt_text("请输入组内连接符（直接回车默认 ', '）：", allow_empty=True,
                            default=", ")
    prefix = prompt_text("请输入前缀文本（可直接回车留空）：", allow_empty=True)
    suffix = prompt_text("请输入后缀文本（可直接回车留空）：", allow_empty=True)
    try:
        result = transform.row_to_column(df, key, values, delimiter, connector, prefix, suffix)
    except (KeyError, ValueError) as exc:
        print(f"转换失败：{exc}")
        return
    _review(state, result, "行转列",
            f"键={key}, 值字段={values}, 分隔符={delimiter!r}, 连接符={connector!r}")


def _flow_column_to_row(state):
    columns = _pick_columns(state.df, "选择需要逐行转换的字段（可多选）")
    if not columns:
        return
    mark = _pick("文本标记方式", MARK_OPTIONS)
    if mark is None:
        return
    connector = prompt_text("请输入字段之间的连接符（直接回车默认 ', '）：", allow_empty=True,
                            default=", ")
    prefix = prompt_text("请输入前缀文本（可直接回车留空）：", allow_empty=True)
    suffix = prompt_text("请输入后缀文本（可直接回车留空）：", allow_empty=True)
    try:
        result = transform.column_to_row(state.df, columns, connector, prefix, suffix, mark)
    except (KeyError, ValueError) as exc:
        print(f"转换失败：{exc}")
        return
    _review(state, result, "列转行",
            f"字段={columns}, 标记={mark}, 连接符={connector!r}")


def _build_rule(state, kind):
    """Interactively build a format rule dict. Returns None when the user goes back."""
    df = state.df
    if kind == "mapping":
        column = _pick_column(df, "选择要替换的字段")
        if column is None:
            return None
        path = prompt_path("请输入映射表路径（.csv/.xlsx/.json，前两列为原值与新值）：",
                           suffixes=(".csv", ".xlsx", ".xls", ".json"))
        try:
            mapping = formatting.load_mapping(path)
        except Exception as exc:  # noqa: BLE001
            print(f"映射表读取失败：{exc}")
            return None
        keep = prompt_yes_no("未匹配到映射的值是否保留原值", default=True)
        return {"type": "mapping", "column": column, "mapping": mapping, "keep_unmapped": keep}
    if kind == "numeric":
        column = _pick_column(df, "选择数值字段", numeric_only=True)
        if column is None:
            return None
        mode = _pick("选择数值格式化方式", NUMERIC_MODE_OPTIONS)
        if mode is None:
            return None
        decimals = prompt_int("请输入小数位数（0-15，直接回车默认 2）：", 0, 15, default=2)
        return {"type": "numeric", "column": column, "mode": mode, "decimals": decimals}
    if kind == "date":
        column = _pick_column(df, "选择日期字段")
        if column is None:
            return None
        fmt = _pick("选择统一日期格式", DATE_FORMAT_OPTIONS)
        if fmt is None:
            return None
        return {"type": "date", "column": column, "format": fmt}
    column = _pick_column(df, "选择字符串字段")
    if column is None:
        return None
    mode = _pick("选择字符串处理方式", STRING_MODE_OPTIONS)
    if mode is None:
        return None
    return {"type": "string", "column": column, "mode": mode}


def _flow_apply_rule(state, kind):
    rule = _build_rule(state, kind)
    if rule is None:
        return
    try:
        new_df = formatting.apply_format_rules(state.df, [rule])
    except (KeyError, ValueError) as exc:
        print(f"格式化失败：{exc}")
        return
    if rule["type"] == "date":
        lost = int(state.df[rule["column"]].notna().sum() - new_df[rule["column"]].notna().sum())
        if lost > 0:
            print(f"提示：有 {lost} 个值无法识别为日期，已置为空值。")
    _commit(state, new_df, "数据格式化", _describe_rule(rule))


def _flow_add_export_rule(state):
    idx = prompt_choice("选择要添加的导出格式规则类型", RULE_LABELS)
    if idx is None:
        return
    rule = _build_rule(state, RULE_KINDS[idx])
    if rule is None:
        return
    state.format_rules.append(rule)
    state.record("添加导出格式规则", _describe_rule(rule))
    print(f"已添加导出格式规则：{_describe_rule(rule)}")


def _flow_manage_rules(state):
    if not state.format_rules:
        print("当前没有导出格式规则。")
        return
    print_title("当前导出格式规则")
    for number, rule in enumerate(state.format_rules, start=1):
        print(f"  {number}. {_describe_rule(rule)}")
    if prompt_yes_no("是否清空全部导出格式规则", default=False):
        state.format_rules.clear()
        state.record("清空导出格式规则")
        print("已清空导出格式规则。")


# ---------------------------------------------------------------- module 3: cleaning

CLEAN_ITEMS = ["缺失值统计", "缺失值删除", "缺失值填充", "异常值检测（IQR）",
               "异常值处理（标记/替换）", "Z-score 标准化"]


def menu_clean(state):
    handlers = [_clean_missing_stats, _clean_delete_missing, _clean_fill_missing,
                _clean_detect_outliers, _clean_handle_outliers, _clean_zscore]
    while True:
        idx = prompt_choice("数据内容清洗", CLEAN_ITEMS)
        if idx is None:
            return
        if not _require_data(state):
            continue
        handlers[idx](state)


def _clean_missing_stats(state):
    field_df, record_df = data_processor.missing_statistics(state.df)
    print_title("按字段统计缺失值")
    print_df(field_df, len(field_df))
    print_title("按记录统计缺失值")
    print_df(record_df, len(record_df))
    rows_with_missing = int(state.df.isna().any(axis=1).sum())
    total = len(state.df)
    ratio = f"{rows_with_missing / total:.2%}" if total else "0.00%"
    print(f"含缺失值的记录数：{rows_with_missing}（占比 {ratio}）")
    state.record("缺失值统计", f"含缺失值记录={rows_with_missing}")


def _clean_delete_missing(state):
    idx = prompt_choice("删除范围", ["删除任一字段有缺失的记录",
                                     "删除所有字段均缺失的记录",
                                     "仅依据指定字段判断缺失"])
    if idx is None:
        return
    columns = None
    how = "all" if idx == 1 else "any"
    if idx == 2:
        columns = _pick_columns(state.df, "选择依据字段")
        if not columns:
            return
    try:
        result = data_processor.delete_missing(state.df, columns, how)
    except (KeyError, ValueError) as exc:
        print(f"删除失败：{exc}")
        return
    removed = len(state.df) - len(result)
    _commit(state, result, "缺失值删除", f"删除记录数={removed}, 方式={how}")


def _clean_fill_missing(state):
    column = _pick_column(state.df, "选择需要填充的字段")
    if column is None:
        return
    method = _pick("选择填充方法", FILL_OPTIONS)
    if method is None:
        return
    try:
        result = data_processor.handle_missing_values_fill(state.df, column, method)
    except (KeyError, ValueError) as exc:
        print(f"填充失败：{exc}")
        return
    _commit(state, result, "缺失值填充", f"字段={column}, 方法={method}")


def _clean_detect_outliers(state):
    column = _pick_column(state.df, "选择数值字段", numeric_only=True)
    if column is None:
        return
    values = analysis.numeric_series(state.df, column)
    lower, upper, q1, q3 = analysis.iqr_bounds(values)
    outliers = analysis.detect_outliers_iqr(state.df, column)
    total = len(state.df)
    print(f"Q1={q1:.4f}, Q3={q3:.4f}, IQR={q3 - q1:.4f}")
    print(f"异常值下界={lower:.4f}, 上界={upper:.4f}")
    ratio = f"{len(outliers) / total:.2%}" if total else "0.00%"
    print(f"检测到异常值 {len(outliers)} 条（占比 {ratio}）")
    if len(outliers):
        print_df(outliers, 20)
    state.record("异常值检测", f"字段={column}, 异常值数={len(outliers)}")


def _clean_handle_outliers(state):
    column = _pick_column(state.df, "选择数值字段", numeric_only=True)
    if column is None:
        return
    idx = prompt_choice("异常值处理方式", ["标记异常值（新增标记列）",
                                           "替换为 IQR 边界值",
                                           "替换为中位数"])
    if idx is None:
        return
    if idx == 0:
        action, replace_with = "mark", "clip"
    else:
        action = "replace"
        replace_with = "clip" if idx == 1 else "median"
    try:
        result = data_processor.handle_outliers(state.df, column, action, replace_with)
    except (KeyError, ValueError) as exc:
        print(f"处理失败：{exc}")
        return
    _commit(state, result, "异常值处理", f"字段={column}, 方式={action}/{replace_with}")


def _clean_zscore(state):
    column = _pick_column(state.df, "选择数值字段", numeric_only=True)
    if column is None:
        return
    try:
        result = data_processor.zscore_normalize(state.df, column)
    except (KeyError, ValueError) as exc:
        print(f"标准化失败：{exc}")
        return
    _commit(state, result, "Z-score标准化", f"字段={column}, 新增列={column}_zscore")


# ---------------------------------------------------------------- module 4: statistics

STATS_ITEMS = ["描述性统计", "数据分布分析（频数分布）", "相关系数分析"]


def menu_stats(state):
    handlers = [_stats_descriptive, _stats_distribution, _stats_correlation]
    while True:
        idx = prompt_choice("统计分析", STATS_ITEMS)
        if idx is None:
            return
        if not _require_data(state):
            continue
        handlers[idx](state)


def _print_descriptive(column, stats):
    print_title(f"字段【{column}】描述性统计")
    if "mean" in stats:
        rows = [("均值", stats["mean"]), ("中位数", stats["median"]),
                ("标准差", stats["std"]), ("极差", stats["range"]),
                ("25% 分位数（Q1）", stats["quartiles"]["25%"]),
                ("75% 分位数（Q3）", stats["quartiles"]["75%"])]
        for label, value in rows:
            print(f"  {label}: {value:.4f}")
    else:
        print(f"  唯一值个数: {stats['unique_count']}")
        print(f"  众数: {stats['mode']}")
        table = pd.DataFrame({"频数": pd.Series(stats["counts"]),
                              "频率": pd.Series(stats["frequencies"])})
        table = table.sort_values("频数", ascending=False)
        print_df(table, 30)


def _stats_descriptive(state):
    column = _pick_column(state.df, "选择需要统计的字段")
    if column is None:
        return
    stats = analysis.get_descriptive_stats(state.df, column)
    _print_descriptive(column, stats)
    state.record("描述性统计", f"字段={column}")


def _stats_distribution(state):
    column = _pick_column(state.df, "选择数值字段", numeric_only=True)
    if column is None:
        return
    method = _pick("选择分箱方式", [("等宽分箱", "width"), ("等频分箱", "frequency")])
    if method is None:
        return
    bins = prompt_int("请输入分箱数（2-100，直接回车默认 10）：", 2, 100, default=10)
    try:
        table = analysis.frequency_distribution(state.df, column, bins, method)
    except ValueError as exc:
        print(f"分析失败：{exc}")
        return
    print_title(f"字段【{column}】频数分布")
    print_df(table, len(table))
    state.record("频数分布", f"字段={column}, 方式={method}, 分箱数={bins}")


def _stats_correlation(state):
    method = _pick("选择相关系数方法", [("Pearson", "pearson"), ("Spearman", "spearman")])
    if method is None:
        return
    try:
        corr = analysis.correlation_matrix(state.df, None, method)
    except ValueError as exc:
        print(f"分析失败：{exc}")
        return
    print_title(f"{method} 相关系数矩阵")
    print_df(corr.round(4), len(corr))
    state.record("相关系数分析", f"方法={method}")


# ---------------------------------------------------------------- module 5: split & export

EXPORT_ITEMS = ["按字段拆分并导出独立 Excel 文件", "导出当前数据为 Excel 文件"]


def menu_export(state):
    while True:
        idx = prompt_choice("数据拆分与导出", EXPORT_ITEMS)
        if idx is None:
            return
        if not _require_data(state):
            continue
        if idx == 0:
            _flow_split_export(state)
        else:
            _flow_export_single(state)


def _rules_formatter(state):
    if not state.format_rules:
        return None
    if not prompt_yes_no("是否应用已配置的导出格式规则", default=False):
        return None
    rules = list(state.format_rules)
    return lambda part: formatting.apply_format_rules(part, rules)


def _flow_split_export(state):
    column = _pick_column(state.df, "选择拆分字段（按其取值拆分）")
    if column is None:
        return
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    default_dir = os.path.join(state.results_dir, f"split_{stamp}")
    out_dir = prompt_text(f"请输入输出目录（直接回车默认 {default_dir}）：",
                          allow_empty=True, default=default_dir)
    formatter = _rules_formatter(state)
    try:
        results = exporter.export_split_files(state.df, column, out_dir, formatter)
    except (KeyError, OSError, ValueError) as exc:
        print(f"拆分导出失败：{exc}")
        return
    print_title(f"拆分导出完成，共 {len(results)} 个文件")
    for item in results:
        print(f"  原值【{item['原值']}】 -> 工作表名【{item['工作表名']}】 "
              f"-> {item['文件路径']}")
    state.record("数据拆分导出", f"字段={column}, 文件数={len(results)}, 目录={out_dir}")


def _flow_export_single(state):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    default_path = os.path.join(state.results_dir, f"导出数据_{stamp}.xlsx")
    path = prompt_text(f"请输入导出文件路径（直接回车默认 {default_path}）：",
                       allow_empty=True, default=default_path)
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    formatter = _rules_formatter(state)
    data = formatter(state.df) if formatter else state.df
    try:
        exporter.export_dataframe(data, path, sheet_name="数据")
    except (OSError, ValueError) as exc:
        print(f"导出失败：{exc}")
        return
    print(f"导出成功：{path}")
    state.record("导出数据", f"路径={path}")


# ---------------------------------------------------------------- module 6: history & results

HISTORY_ITEMS = ["查看操作历史", "保存当前数据结果", "加载历史结果文件",
                 "保存历史记录（JSON）", "查看历史记录文件"]


def menu_history(state):
    while True:
        idx = prompt_choice("历史记录与结果", HISTORY_ITEMS)
        if idx is None:
            return
        if idx == 0:
            if not state.history:
                print("暂无操作历史记录。")
            else:
                table = pd.DataFrame(state.history, columns=["时间", "操作", "详情"])
                print_title("操作历史")
                print_df(table, len(table))
        elif idx == 1:
            if _require_data(state):
                name = prompt_text("请输入结果名称（直接回车默认 结果）：",
                                   allow_empty=True, default="结果")
                try:
                    path = state.save_working_data(name)
                    print(f"结果已保存：{path}")
                except (OSError, ValueError) as exc:
                    print(f"保存失败：{exc}")
        elif idx == 2:
            _flow_load_result(state)
        elif idx == 3:
            try:
                path = state.save_history()
                print(f"历史记录已保存：{path}")
            except OSError as exc:
                print(f"保存失败：{exc}")
        else:
            path = prompt_path("请输入历史记录文件路径（.json）：", suffixes=(".json",))
            try:
                records = state.load_history_file(path)
            except (OSError, ValueError) as exc:
                print(f"读取失败：{exc}")
                continue
            table = pd.DataFrame(records)
            print_title("历史记录文件内容")
            if table.empty:
                print("（记录为空）")
            else:
                print_df(table, len(table))


def _flow_load_result(state):
    files = state.list_saved_results()
    options = [os.path.basename(f) for f in files] + ["手动输入文件路径"]
    idx = prompt_choice("选择要加载的历史结果", options)
    if idx is None:
        return
    if idx == len(files):
        path = prompt_path("请输入结果文件路径（.xlsx）：", suffixes=(".xlsx",))
    else:
        path = files[idx]
    try:
        state.load_result(path)
    except Exception as exc:  # noqa: BLE001
        print(f"加载失败：{exc}")
        return
    print(f"已加载历史结果，共 {len(state.df)} 行，作为当前工作数据。")
    print_df(state.df, 10)


# ---------------------------------------------------------------- main loop

MODULE_HANDLERS = {
    "1": menu_import,
    "2": menu_format,
    "3": menu_clean,
    "4": menu_stats,
    "5": menu_export,
    "6": menu_history,
}


def run() -> None:
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具")
    current = None  # None means main menu
    try:
        while True:
            try:
                if current is None:
                    idx = prompt_choice("主菜单", MAIN_MENU, allow_back=True, back_label="退出")
                    if idx is None:
                        break
                    current = str(idx + 1)
                else:
                    MODULE_HANDLERS[current](state)
                    current = None
            except NavigateTo as nav:
                current = None if nav.target == "main" else nav.target
    except (EOFError, KeyboardInterrupt):
        print("\n检测到输入结束，程序退出。")
    finally:
        if state.history:
            try:
                path = state.save_history()
                print(f"操作历史已自动保存至：{path}")
            except OSError:
                pass
        print("再见。")
