"""命令行交互界面：主菜单、功能子菜单与各项操作流程。"""

import os
import re

import pandas as pd

from . import analysis, data_io
from . import data_processor as dp
from . import exporter
from .state import AppState
from .validators import (ExitProgram, NavigationJump, ask_choice, ask_column,
                         ask_columns, ask_int, ask_path, ask_text, ask_yes_no,
                         read_input)

DELIMITER_CHOICES = {
    "逗号(,)": ",",
    "分号(;)": ";",
    "空格( )": " ",
    "换行(\\n)": "\n",
    "竖线(|)": "|",
}
CUSTOM_DELIMITER = "自定义"
TEXT_MARK_CHOICES = {"不加标记": "none", "单引号(')": "single", '双引号(")': "double"}
DATE_FORMAT_CHOICES = {
    "YYYY-MM-DD": "%Y-%m-%d",
    "YYYY/MM/DD": "%Y/%m/%d",
    "YYYY年MM月DD日": "%Y年%m月%d日",
    "YYYYMMDD": "%Y%m%d",
}
STRING_MODE_CHOICES = {
    "大写": "upper",
    "小写": "lower",
    "首字母大写": "title",
    "去除首尾空格": "strip",
    "去除所有空格": "remove_spaces",
    "过滤特殊字符": "remove_special",
}
NUMERIC_MODE_CHOICES = {"小数位数": "decimal", "百分比": "percent", "科学计数法": "scientific"}
FILL_CHOICES = {
    "均值（数值型）": "mean",
    "中位数（数值型）": "median",
    "众数": "mode",
    "0 值（数值型）": "zero",
    "前向填充": "ffill",
    "后向填充": "bfill",
}
OUTLIER_ACTION_CHOICES = {
    "标记异常值（新增标记列）": "mark",
    "截断为 IQR 边界": "clip",
    "替换为缺失值": "nan",
    "替换为中位数": "median",
}
TYPE_NAMES = {"enum": "枚举值替换", "numeric": "数值格式化", "date": "日期标准化", "string": "字符串处理"}
RULE_KIND_CHOICES = {
    "枚举值替换": "enum",
    "数值格式化": "numeric",
    "日期标准化": "date",
    "字符串处理": "string",
}


# ---------------------------------------------------------------- 通用工具

def _show_df(df, max_rows=50):
    if df is None or len(df) == 0:
        print("（无数据）")
        return
    print(df.head(max_rows).to_string(index=False))
    if len(df) > max_rows:
        print(f"... 仅显示前 {max_rows} 行，共 {len(df)} 行")


def _need_data(state):
    if not state.has_data():
        raise ValueError("尚未导入数据，请先执行“数据导入”。")
    return state.df


def _ask_delimiter():
    labels = list(DELIMITER_CHOICES) + [CUSTOM_DELIMITER]
    choice = ask_choice("请选择分隔符（输入编号或名称，回车默认逗号）：", labels, default=labels[0])
    if choice == CUSTOM_DELIMITER:
        return ask_text("请输入自定义分隔符：")
    return DELIMITER_CHOICES[choice]


def _execute(state, func):
    """执行一个功能操作；导航与退出信号继续向上传递，其他错误以中文提示显示。"""
    try:
        func(state)
    except (NavigationJump, ExitProgram):
        raise
    except Exception as exc:  # 所有业务错误统一提示，保证程序不中断
        print(f"操作失败：{exc}")


def run_submenu(state, title, items):
    """通用子菜单循环。items: [(标签, 处理函数), ...]，输入 0 返回主菜单。"""
    while True:
        print(f"\n===== {title} =====")
        for idx, (label, _) in enumerate(items, 1):
            print(f"  {idx}. {label}")
        print("  0. 返回主菜单")
        print("  提示：输入 :编号 可直接跳转功能（:1-6 功能，:m 主菜单，:q 退出）")
        raw = read_input("请选择操作编号：")
        if raw == "0":
            return
        if raw.isdigit() and 1 <= int(raw) <= len(items):
            _execute(state, items[int(raw) - 1][1])
        else:
            print("输入无效：请输入菜单中的编号。")


def _match_name(names, raw):
    if raw.isdigit() and 1 <= int(raw) <= len(names):
        return names[int(raw) - 1]
    if raw in names:
        return raw
    return None


def _ask_sheet_selection(names, prompt, multiple):
    while True:
        raw = read_input(prompt)
        if multiple:
            parts = [p.strip() for p in re.split(r"[,，]", raw) if p.strip()]
        else:
            parts = [raw]
        if not parts or parts == [""]:
            print("输入无效：请输入至少一个工作表。")
            continue
        selected = []
        valid = True
        for part in parts:
            matched = _match_name(names, part)
            if matched is None:
                print(f"输入无效：工作表 “{part}” 不存在。")
                valid = False
                break
            if matched not in selected:
                selected.append(matched)
        if valid:
            return selected


# ---------------------------------------------------------------- 1. 数据导入

def import_menu(state):
    run_submenu(state, "数据导入与元数据", [
        ("导入 Excel 文件（单个/多个/全部工作表）", _import_file),
        ("查看数据元数据", _show_metadata),
        ("数据预览", _preview),
        ("切换工作表", _switch_sheet),
    ])


def _import_file(state):
    path = ask_path("请输入 Excel 文件路径(.xlsx/.xls)：", must_exist=True,
                    extensions=data_io.SUPPORTED_EXTENSIONS)
    names = data_io.list_sheets(path)
    print(f"该文件共包含 {len(names)} 个工作表：")
    for idx, name in enumerate(names, 1):
        print(f"  {idx}. {name}")
    mode = ask_choice("请选择导入方式：", ["单个工作表", "多个工作表", "全部工作表"],
                      default="全部工作表")
    if mode == "单个工作表":
        selected = _ask_sheet_selection(names, "请输入工作表编号或名称：", multiple=False)
    elif mode == "多个工作表":
        selected = _ask_sheet_selection(names, "请输入工作表编号或名称（多个用逗号分隔）：",
                                        multiple=True)
    else:
        selected = list(names)
    sheets = data_io.read_sheets(path, selected)
    state.set_imported(path, sheets)
    print(f"导入成功：共 {len(sheets)} 个工作表，当前工作表：{state.current_sheet}")
    _show_df(data_io.build_metadata(state.df), 200)


def _show_metadata(state):
    df = _need_data(state)
    print(f"当前工作表：{state.current_sheet}  行数：{len(df)}  列数：{df.shape[1]}")
    _show_df(data_io.build_metadata(df), 200)


def _preview(state):
    df = _need_data(state)
    n = ask_int("请输入预览行数(1-1000，默认5)：", 1, 1000, default=5)
    _show_df(data_io.preview_data(df, n), n)


def _switch_sheet(state):
    if not state.sheets:
        raise ValueError("尚未导入数据，请先导入。")
    names = list(state.sheets)
    print("已导入的工作表：")
    for idx, name in enumerate(names, 1):
        print(f"  {idx}. {name}" + ("  (当前)" if name == state.current_sheet else ""))
    raw = read_input("请输入要切换的工作表编号或名称：")
    matched = _match_name(names, raw)
    if matched is None:
        raise ValueError("工作表编号或名称无效。")
    state.switch_sheet(matched)
    print(f"已切换到工作表：{matched}")


# ---------------------------------------------------------------- 2. 数据格式操作

def _ask_enum_rule(df):
    column = ask_column(df, "请选择需要替换的字段编号或名称：")
    path = ask_path("请输入映射表路径(.xlsx/.xls/.csv，第一列原值、第二列新值)：",
                    must_exist=True, extensions=(".xlsx", ".xls", ".csv"))
    mapping = dp.load_mapping_file(path)
    print(f"已加载映射关系 {len(mapping)} 条。")
    return {"type": "enum", "column": column, "mapping": mapping}


def _ask_numeric_rule(df):
    column = ask_column(df, "请选择需要格式化的数值字段：", numeric=True)
    label = ask_choice("请选择格式类型：", list(NUMERIC_MODE_CHOICES), default="小数位数")
    decimals = ask_int("请输入小数位数(0-10，默认2)：", 0, 10, default=2)
    return {"type": "numeric", "column": column,
            "mode": NUMERIC_MODE_CHOICES[label], "decimals": decimals}


def _ask_date_rule(df):
    column = ask_column(df, "请选择日期字段：")
    label = ask_choice("请选择目标日期格式：", list(DATE_FORMAT_CHOICES), default="YYYY-MM-DD")
    return {"type": "date", "column": column, "format": DATE_FORMAT_CHOICES[label]}


def _ask_string_rule(df):
    column = ask_column(df, "请选择字符串字段：")
    label = ask_choice("请选择字符串处理方式：", list(STRING_MODE_CHOICES), default="去除首尾空格")
    return {"type": "string", "column": column, "mode": STRING_MODE_CHOICES[label]}


RULE_BUILDERS = {
    "enum": _ask_enum_rule,
    "numeric": _ask_numeric_rule,
    "date": _ask_date_rule,
    "string": _ask_string_rule,
}


def _rule_text(rule):
    kind = TYPE_NAMES.get(rule["type"], rule["type"])
    extra = ""
    if rule["type"] == "numeric":
        extra = f"模式={rule['mode']}, 小数位={rule['decimals']}"
    elif rule["type"] == "date":
        extra = f"格式={rule['format']}"
    elif rule["type"] == "string":
        extra = f"方式={rule['mode']}"
    elif rule["type"] == "enum":
        extra = f"映射条数={len(rule['mapping'])}"
    return f"{kind} | 字段={rule.get('column')} | {extra}"


def _apply_rule_now(state, kind):
    df = _need_data(state)
    rule = RULE_BUILDERS[kind](df)
    new_df = dp.apply_formatting_rules(df, [rule])
    state.update(new_df, TYPE_NAMES[kind], _rule_text(rule))
    print("格式操作已应用，结果预览：")
    _show_df(new_df, 10)


def _configure_rule(state):
    df = _need_data(state)
    label = ask_choice("请选择要配置的导出格式规则类型：", list(RULE_KIND_CHOICES),
                       default="数值格式化")
    kind = RULE_KIND_CHOICES[label]
    rule = RULE_BUILDERS[kind](df)
    state.formatting_rules.append(rule)
    print(f"已添加导出格式规则：{_rule_text(rule)}（共 {len(state.formatting_rules)} 条）")


def _manage_rules(state):
    if not state.formatting_rules:
        print("当前没有导出格式规则。")
        return
    for idx, rule in enumerate(state.formatting_rules, 1):
        print(f"  {idx}. {_rule_text(rule)}")
    if ask_yes_no("是否清空所有导出格式规则？", default=False):
        state.formatting_rules.clear()
        print("已清空导出格式规则。")


def _row_to_column(state):
    df = _need_data(state)
    keys = ask_columns(df, "请选择聚合关键字段（多个用逗号分隔）：")
    value_col = ask_column(df, "请选择需要合并的值字段：")
    if value_col in keys:
        raise ValueError("值字段不能与关键字段相同。")
    delimiter = _ask_delimiter()
    connector = ask_text("请输入中间连接符(默认 _，多关键字段时生效)：", default="_")
    prefix = ask_text("请输入前缀文本(可留空)：", default="", allow_empty=True)
    suffix = ask_text("请输入后缀文本(可留空)：", default="", allow_empty=True)
    result = dp.transform_row_to_column(df, keys, value_col, delimiter=delimiter,
                                        connector=connector, prefix=prefix, suffix=suffix)
    state.update(result, "行转列", f"关键字段={keys}; 值字段={value_col}")
    print("行转列完成，结果预览：")
    _show_df(result, 10)


def _col_to_row(state):
    df = _need_data(state)
    cols = ask_columns(df, "请选择需要逐行合并的字段（多个用逗号分隔）：")
    delimiter = _ask_delimiter()
    include_header = ask_yes_no("是否在每个值前加入字段名（字段名+连接符+值）？", default=False)
    connector = ask_text("请输入中间连接符(默认 =，仅字段名模式下生效)：", default="=")
    prefix = ask_text("请输入前缀文本(可留空)：", default="", allow_empty=True)
    suffix = ask_text("请输入后缀文本(可留空)：", default="", allow_empty=True)
    mark_label = ask_choice("请选择文本标记方式：", list(TEXT_MARK_CHOICES), default="不加标记")
    out_name = ask_text("请输入输出字段名(默认 合并结果)：", default="合并结果")
    result = dp.transform_column_to_row(
        df, cols, delimiter=delimiter, connector=connector, prefix=prefix, suffix=suffix,
        text_mark=TEXT_MARK_CHOICES[mark_label], include_header=include_header,
        output_column=out_name)
    state.update(result, "列转行", f"字段={cols}; 标记={mark_label}")
    print("列转行完成，结果预览：")
    _show_df(result, 10)


def format_menu(state):
    run_submenu(state, "数据格式操作", [
        ("行转列（聚合合并）", _row_to_column),
        ("列转行（逐行合并）", _col_to_row),
        ("枚举值替换（立即应用）", lambda s: _apply_rule_now(s, "enum")),
        ("数值格式化（立即应用）", lambda s: _apply_rule_now(s, "numeric")),
        ("日期标准化（立即应用）", lambda s: _apply_rule_now(s, "date")),
        ("字符串处理（立即应用）", lambda s: _apply_rule_now(s, "string")),
        ("配置导出格式规则（用于导出时应用）", _configure_rule),
        ("查看 / 清空导出格式规则", _manage_rules),
    ])


# ---------------------------------------------------------------- 3. 数据内容清洗

def _missing_stats(state):
    df = _need_data(state)
    field_df, record_df = dp.missing_value_statistics(df)
    print("按字段统计：")
    _show_df(field_df, 200)
    print("\n按记录统计：")
    _show_df(record_df, 200)


def _missing_handle(state):
    df = _need_data(state)
    if int(df.isna().sum().sum()) == 0:
        print("当前数据不存在缺失值，无需处理。")
        return
    action = ask_choice("请选择处理方式：", ["删除含缺失值的记录", "填充缺失值"])
    if action == "删除含缺失值的记录":
        scoped = ask_yes_no("是否仅针对指定字段判断缺失？（否则针对全部字段）", default=False)
        subset = ask_columns(df, "请选择字段（多个用逗号分隔）：") if scoped else None
        new_df = dp.drop_missing(df, subset)
        state.update(new_df, "删除缺失值", f"删除 {len(df) - len(new_df)} 条记录")
        print(f"已删除 {len(df) - len(new_df)} 条记录，剩余 {len(new_df)} 条。")
    else:
        column = ask_column(df, "请选择需要填充的字段：")
        label = ask_choice("请选择填充方法：", list(FILL_CHOICES), default="众数")
        method = FILL_CHOICES[label]
        new_df = dp.handle_missing_values_fill(df, column, method)
        state.update(new_df, "填充缺失值", f"字段={column}; 方法={method}")
        print(f"字段 {column} 的缺失值已填充，剩余缺失数：{int(new_df[column].isna().sum())}")


def _outlier_detect(state):
    df = _need_data(state)
    column = ask_column(df, "请选择数值字段：", numeric=True)
    lower, upper = analysis.iqr_bounds(df, column)
    outliers = analysis.detect_outliers_iqr(df, column)
    print(f"IQR 边界：下限={lower:.4f}，上限={upper:.4f}")
    ratio = len(outliers) / len(df) * 100 if len(df) else 0.0
    print(f"异常值数量：{len(outliers)}（占比 {ratio:.2f}%）")
    _show_df(outliers, 100)


def _outlier_handle(state):
    df = _need_data(state)
    column = ask_column(df, "请选择数值字段：", numeric=True)
    label = ask_choice("请选择异常值处理方式：", list(OUTLIER_ACTION_CHOICES),
                       default="标记异常值（新增标记列）")
    new_df = analysis.handle_outliers(df, column, OUTLIER_ACTION_CHOICES[label])
    state.update(new_df, "异常值处理", f"字段={column}; 方式={label}")
    print("异常值处理完成，结果预览：")
    _show_df(new_df, 10)


def _zscore(state):
    df = _need_data(state)
    column = ask_column(df, "请选择数值字段：", numeric=True)
    target = ask_text(f"请输入标准化结果字段名(默认 {column}_zscore)：",
                      default=f"{column}_zscore")
    new_df = analysis.zscore_normalize(df, column, target)
    state.update(new_df, "Z-score标准化", f"字段={column}; 结果字段={target}")
    print("Z-score 标准化完成，结果预览：")
    _show_df(new_df, 10)


def clean_menu(state):
    run_submenu(state, "数据内容清洗", [
        ("缺失值统计（按字段/按记录）", _missing_stats),
        ("缺失值处理（删除 / 填充）", _missing_handle),
        ("异常值检测（IQR）", _outlier_detect),
        ("异常值处理（标记 / 替换）", _outlier_handle),
        ("Z-score 标准化", _zscore),
    ])


# ---------------------------------------------------------------- 4. 统计分析

def _descriptive(state):
    df = _need_data(state)
    column = ask_column(df, "请选择需要统计的字段编号或名称：")
    stats = analysis.get_descriptive_stats(df, column)
    print(f"字段：{column}")
    if "quartiles" in stats:
        quartiles = stats["quartiles"]
        print(f"均值：{stats['mean']:.4f}")
        print(f"中位数：{stats['median']:.4f}")
        print(f"标准差：{stats['std']:.4f}")
        print(f"极差：{stats['range']:.4f}")
        print(f"四分位数：25% = {quartiles['25%']:.4f}，75% = {quartiles['75%']:.4f}")
    else:
        print(f"唯一值数量：{stats['unique_count']}")
        print(f"众数：{stats['mode'] if stats['mode'] is not None else '无'}")
        rows = [{"取值": key, "频数": count,
                 "频率(%)": round(stats["frequencies"][key] * 100, 2)}
                for key, count in stats["counts"].items()]
        _show_df(pd.DataFrame(rows, columns=["取值", "频数", "频率(%)"]), 200)


def _distribution(state):
    df = _need_data(state)
    column = ask_column(df, "请选择数值字段：", numeric=True)
    label = ask_choice("请选择分箱方式：", ["等宽分箱", "等频分箱"], default="等宽分箱")
    bins = ask_int("请输入分箱数量(1-100，默认10)：", 1, 100, default=10)
    method = "width" if label == "等宽分箱" else "frequency"
    table = analysis.frequency_distribution(df, column, bins=bins, method=method)
    _show_df(table, 200)


def _correlation(state):
    df = _need_data(state)
    cols = ask_columns(df, "请选择至少两个数值字段（逗号分隔）：", numeric=True, min_count=2)
    method = ask_choice("请选择相关系数方法：", ["pearson", "spearman"], default="pearson")
    corr = analysis.correlation_matrix(df, cols, method)
    print(corr.round(4).to_string())


def stats_menu(state):
    run_submenu(state, "统计分析", [
        ("描述性统计", _descriptive),
        ("数值字段频数分布（分箱）", _distribution),
        ("字段相关系数矩阵", _correlation),
    ])


# ---------------------------------------------------------------- 5. 数据拆分与导出

def _split_preview(state):
    df = _need_data(state)
    column = ask_column(df, "请选择用于拆分的分类字段：")
    preview = exporter.describe_split(df, column)
    print(f"共拆分为 {len(preview)} 个工作表：")
    _show_df(preview, 200)


def _split_export(state):
    df = _need_data(state)
    column = ask_column(df, "请选择用于拆分的分类字段：")
    base = ask_text("请输入输出文件名前缀(默认 拆分结果)：", default="拆分结果")
    out_dir = ask_text(f"请输入输出目录(默认 {state.output_dir})：", default=state.output_dir)
    default_apply = bool(state.formatting_rules)
    print(f"当前已配置导出格式规则 {len(state.formatting_rules)} 条。")
    apply_format = ask_yes_no("是否应用已配置的导出格式规则？", default=default_apply)
    paths = exporter.export_split(df, column, out_dir, base, apply_format=apply_format,
                                  formatting_rules=state.formatting_rules)
    print(f"已导出 {len(paths)} 个文件：")
    for path in paths:
        print(f"  {os.path.abspath(path)}")
    state.add_history("拆分导出", f"字段={column}; 文件数={len(paths)}; 目录={out_dir}")


def export_menu(state):
    run_submenu(state, "数据拆分与导出", [
        ("按分类字段拆分预览（工作表名合法性检查）", _split_preview),
        ("拆分并导出为独立 Excel 文件", _split_export),
    ])


# ---------------------------------------------------------------- 6. 历史记录管理

def _show_history(state):
    print(state.format_history())


def _save_current_result(state):
    _need_data(state)
    path = state.save_current_result()
    print(f"当前结果已保存：{os.path.abspath(path)}")


def _load_history_result(state):
    if not state.history:
        raise ValueError("暂无历史记录。")
    print(state.format_history())
    index = ask_int(f"请输入要加载的历史记录编号(1-{len(state.history)})：",
                    1, len(state.history))
    state.load_result_from_history(index - 1)
    print(f"已加载历史记录 {index} 对应的结果，当前数据规模：{len(state.df)} 行 × {state.df.shape[1]} 列")


def _save_history_file(state):
    default = os.path.join(state.output_dir, "history.json")
    path = ask_text(f"请输入保存路径(默认 {default})：", default=default)
    state.save_history(path)
    print(f"历史记录已保存：{os.path.abspath(path)}")


def _load_history_file(state):
    path = ask_path("请输入历史记录文件路径(.json)：", must_exist=True, extensions=(".json",))
    count = state.load_history(path)
    print(f"已加载历史记录 {count} 条。")


def history_menu(state):
    run_submenu(state, "历史记录管理", [
        ("查看历史记录", _show_history),
        ("保存当前结果到文件", _save_current_result),
        ("加载历史结果", _load_history_result),
        ("保存历史记录到文件（JSON）", _save_history_file),
        ("加载历史记录文件（JSON）", _load_history_file),
    ])


# ---------------------------------------------------------------- 主菜单与主循环

HANDLERS = {
    "1": import_menu,
    "2": format_menu,
    "3": clean_menu,
    "4": stats_menu,
    "5": export_menu,
    "6": history_menu,
}

MAIN_ITEMS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "历史记录管理"),
    ("0", "退出程序"),
]


def _print_main_menu(state):
    print("\n========== 主菜单 ==========")
    for key, label in MAIN_ITEMS:
        print(f"  {key}. {label}")
    if state.has_data():
        print(f"当前工作表：{state.current_sheet}  数据规模：{len(state.df)} 行 × {state.df.shape[1]} 列")
    print("提示：任意菜单中输入 :编号 可直接跳转功能（:m 主菜单，:q 退出）")


def run():
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具")
    pending = None
    try:
        while True:
            try:
                if pending is None:
                    _print_main_menu(state)
                    choice = read_input("请选择功能编号：")
                    if choice == "0":
                        break
                    if choice not in HANDLERS:
                        print("输入无效：请输入主菜单中的编号。")
                        continue
                else:
                    choice = pending
                    pending = None
                _execute(state, HANDLERS[choice])
            except NavigationJump as jump:
                target = jump.target
                if target in ("m", "menu", "0"):
                    pending = None
                elif target in ("q", "exit"):
                    break
                elif target in HANDLERS:
                    pending = target
                else:
                    print("输入无效：跳转指令可用 :1-6 切换功能，:m 返回主菜单，:q 退出。")
                    pending = None
    except ExitProgram:
        pass
    print("程序已退出。")
