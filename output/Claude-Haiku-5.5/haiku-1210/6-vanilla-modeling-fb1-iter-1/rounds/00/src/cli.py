"""命令行交互界面：主菜单、各功能子菜单及输入校验。"""
import os

import pandas as pd

import analysis
import data_processor as dp
import file_io
from history import OperationHistory

MAIN_ITEMS = [
    ("数据导入", "import"),
    ("数据格式操作", "format"),
    ("数据内容清洗", "clean"),
    ("统计分析", "stats"),
    ("数据拆分与导出", "export"),
    ("操作历史", "history"),
]
MAIN_KEYS = {str(i): key for i, (_, key) in enumerate(MAIN_ITEMS, 1)}
MAIN_LABELS = {key: label for label, key in MAIN_ITEMS}
DEFAULT_OUTPUT_DIR = "outputs"


class AppState:
    def __init__(self):
        self.file_path = None
        self.sheet_names = []
        self.sheets = {}
        self.current_sheet = None
        self.df = None
        self.format_rules = []
        self.output_dir = DEFAULT_OUTPUT_DIR
        self.history = OperationHistory(os.path.join(DEFAULT_OUTPUT_DIR, "results"))


# ---------------- 输入工具 ----------------

def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        print()
        raise SystemExit(0)


def ask_int(prompt, default=None, min_value=None, max_value=None):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：数值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt, default=None, min_value=None):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    while True:
        raw = ask(prompt).lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_option(title, options):
    """options: [(标签, 值), ...]，返回所选项的值。"""
    print(f"请选择{title}:")
    for i, (label, _) in enumerate(options, 1):
        print(f"  {i}. {label}")
    while True:
        raw = ask("输入编号: ")
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][1]
        print("输入无效：请输入列表中的编号。")


def ask_column(df, prompt, allow_empty=False):
    columns = list(df.columns)
    names = [str(c) for c in columns]
    print("可用字段:")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    while True:
        raw = ask(prompt)
        if allow_empty and raw == "":
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(columns):
            return columns[int(raw) - 1]
        if raw in names:
            return columns[names.index(raw)]
        print("字段不存在：请输入字段编号或字段名。")


def ask_file_path(prompt):
    while True:
        raw = ask(prompt).strip().strip('"').strip("'")
        if raw:
            return raw
        print("输入无效：路径不能为空。")


def parse_index_list(raw, count):
    result = []
    for part in raw.replace("，", ",").split(","):
        part = part.strip()
        if not part.isdigit() or not 1 <= int(part) <= count:
            raise ValueError(f"工作表编号无效: {part or '(空)'}")
        index = int(part) - 1
        if index not in result:
            result.append(index)
    if not result:
        raise ValueError("未选择任何工作表")
    return result


def require_data(state):
    if state.df is None:
        raise ValueError("尚未加载数据，请先在【数据导入】中读取 Excel 文件。")
    return state.df


def finish_operation(state, result, op_name):
    """展示结果，并询问是否设为当前数据、是否保存。返回是否设为当前数据。"""
    print(f"\n【{op_name}】结果共 {len(result)} 行、{len(result.columns)} 列，预览如下：")
    print(result.head(10).to_string(index=False))
    accepted = False
    if ask_yes_no("是否将该结果设为当前数据？(y/n，默认n): "):
        state.df = result.reset_index(drop=True)
        state.history.record(op_name, "")
        accepted = True
        print("已更新当前数据。")
    if ask_yes_no("是否将该结果保存到输出目录？(y/n，默认n): "):
        path = state.history.save_result(result, op_name)
        print(f"结果已保存: {path}")
    return accepted


def run_menu(state, title, items):
    """通用功能子菜单。返回 None 表示回到主菜单，返回主菜单键表示直接切换功能。"""
    while True:
        print(f"\n====== {title} ======")
        for i, (label, _) in enumerate(items, 1):
            print(f"{i}. {label}")
        print("0. 返回主菜单")
        print("提示：输入 #编号 可直接切换到其他功能（如 #3 切换到数据内容清洗）")
        raw = ask("请选择: ")
        if raw == "0":
            return None
        if raw.startswith("#"):
            key = raw[1:]
            if key in MAIN_KEYS:
                return MAIN_KEYS[key]
            print("主菜单编号无效，请输入 1-6。")
            continue
        if raw.isdigit() and 1 <= int(raw) <= len(items):
            try:
                items[int(raw) - 1][1](state)
            except Exception as exc:  # noqa: BLE001 - 统一向用户展示错误信息
                print(f"操作失败：{exc}")
            continue
        print("输入无效：请输入菜单中的编号。")


# ---------------- 数据导入 ----------------

def action_open(state):
    path = ask_file_path("请输入 Excel 文件路径(.xlsx/.xls): ")
    names = file_io.list_sheets(path)
    print(f"共发现 {len(names)} 个工作表:")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    mode = ask_option("读取方式", [("读取单个工作表", "single"), ("批量读取多个工作表", "multi")])
    if mode == "single":
        idx = ask_int(f"请输入工作表编号(1-{len(names)}): ", min_value=1, max_value=len(names))
        selected = [names[idx - 1]]
    else:
        raw = ask("请输入工作表编号（逗号分隔，如 1,3），或输入 all 读取全部: ")
        selected = names if raw.lower() == "all" else [names[i] for i in parse_index_list(raw, len(names))]
    sheets = file_io.load_sheets(path, selected)
    state.file_path = path
    state.sheet_names = names
    state.sheets = sheets
    state.current_sheet = selected[0]
    state.df = sheets[selected[0]]
    print(f"已读取工作表: {', '.join(selected)}；当前工作表: {state.current_sheet}")
    print(f"当前数据共 {len(state.df)} 行、{len(state.df.columns)} 列")


def action_switch(state):
    if not state.sheets:
        raise ValueError("尚未读取任何工作表")
    options = [(name, name) for name in state.sheets]
    name = ask_option("当前工作表", options)
    state.current_sheet = name
    state.df = state.sheets[name]
    print(f"当前工作表已切换为: {name}")


def action_preview(state):
    df = require_data(state)
    n = ask_int("请输入预览行数（默认10）: ", default=10, min_value=1)
    print(file_io.preview_rows(df, n).to_string(index=False))


def action_metadata(state):
    df = require_data(state)
    print(f"行数: {len(df)}  列数: {len(df.columns)}")
    print(file_io.metadata_table(df).to_string(index=False))


def menu_import(state):
    return run_menu(state, "数据导入", [
        ("读取 Excel 文件（选择工作表）", action_open),
        ("切换当前工作表", action_switch),
        ("数据预览", action_preview),
        ("元数据解析", action_metadata),
    ])


# ---------------- 数据格式操作 ----------------

def action_row_to_column(state):
    df = require_data(state)
    key = ask_column(df, "请选择聚合键字段（编号或字段名）: ")
    value = ask_column(df, "请选择值字段（编号或字段名）: ")
    connector = ask("连接符（直接回车默认为\", \"）: ")
    if connector == "":
        connector = ", "
    prefix = ask("前缀文本（可留空）: ")
    suffix = ask("后缀文本（可留空）: ")
    result = dp.row_to_column(df, key, value, connector, prefix, suffix)
    finish_operation(state, result, "行转列")


def action_column_to_row(state):
    df = require_data(state)
    column = ask_column(df, "请选择需要拆分的字段（编号或字段名）: ")
    auto = dp.detect_delimiter(df[column])
    print(f"自动识别的分隔符: {repr(auto)}")
    choice = ask_option("分隔符", [
        ("自动识别", None),
        ("逗号 ,", ","),
        ("分号 ;", ";"),
        ("空格", " "),
        ("制表符 Tab", "\t"),
    ])
    delimiter = choice if choice is not None else auto
    mark = ask_option("文本标记", [("无标记", "none"), ("单引号 '", "single"), ("双引号 \"", "double")])
    prefix = ask("前缀文本（可留空）: ")
    suffix = ask("后缀文本（可留空）: ")
    result = dp.column_to_row(df, column, delimiter, mark, prefix, suffix)
    finish_operation(state, result, "列转行")


def action_format(state):
    df = require_data(state)
    kind = ask_option("格式化类型", [
        ("枚举值替换（映射表）", "mapping"),
        ("数值格式化", "numeric"),
        ("日期标准化", "date"),
        ("字符串处理", "string"),
    ])
    column = ask_column(df, "请选择字段（编号或字段名）: ")
    if kind == "mapping":
        path = ask_file_path("请输入映射表路径(CSV/Excel，前两列为原值与新值): ")
        rule = {"type": "mapping", "column": column, "mapping": dp.load_mapping_table(path)}
    elif kind == "numeric":
        if not dp._numeric_convertible(df[column]):
            raise ValueError("数值格式化仅适用于数值型字段")
        decimal_places = ask_int("小数位数（默认2）: ", default=2, min_value=0, max_value=10)
        mode = ask_option("数值显示方式", [("普通小数", "decimal"), ("百分比", "percent"), ("科学计数法", "scientific")])
        rule = {"type": "numeric", "column": column, "decimal_places": decimal_places, "display_mode": mode}
    elif kind == "date":
        date_format = ask("日期格式（输入 ISO 为 ISO 8601，或输入自定义格式如 %Y/%m/%d，默认ISO）: ") or "ISO"
        rule = {"type": "date", "column": column, "date_format": date_format}
    else:
        mode = ask_option("字符串处理方式", [
            ("转大写", "upper"),
            ("转小写", "lower"),
            ("首字母大写", "title"),
            ("去除首尾空格", "trim"),
            ("去除所有空格", "remove_spaces"),
            ("过滤特殊字符", "remove_special"),
        ])
        rule = {"type": "string", "column": column, "mode": mode}
    result = dp.apply_formatting_rules(df, [rule])
    if finish_operation(state, result, "数据格式化"):
        state.format_rules.append(rule)


def menu_format(state):
    return run_menu(state, "数据格式操作", [
        ("行转列", action_row_to_column),
        ("列转行", action_column_to_row),
        ("数据格式化", action_format),
    ])


# ---------------- 数据内容清洗 ----------------

def action_missing_stats(state):
    df = require_data(state)
    stats = dp.missing_statistics(df)
    print("\n按字段统计:")
    print(stats["fields"].to_string(index=False))
    print(f"\n缺失值总数: {stats['total_missing']}")
    print(f"存在缺失值的记录数: {stats['record_count_with_missing']}")
    if not stats["records"].empty:
        print("按记录统计（前20条）:")
        print(stats["records"].head(20).to_string(index=False))


def action_missing_handle(state):
    df = require_data(state)
    mode = ask_option("缺失值处理方式", [
        ("删除含缺失值的记录（全部字段）", "drop_all"),
        ("删除指定字段缺失的记录", "drop_col"),
        ("填充缺失值", "fill"),
    ])
    if mode == "drop_all":
        result = dp.delete_missing_values(df)
    elif mode == "drop_col":
        column = ask_column(df, "请选择字段（编号或字段名）: ")
        result = dp.delete_missing_values(df, column)
    else:
        column = ask_column(df, "请选择需要填充的字段（编号或字段名）: ")
        method = ask_option("填充方式", [
            ("均值（数值型）", "mean"),
            ("中位数（数值型）", "median"),
            ("众数", "mode"),
            ("自定义值", "custom"),
        ])
        if method == "custom":
            value = ask("请输入自定义填充值: ")
            while value == "":
                print("输入无效：自定义填充值不能为空。")
                value = ask("请输入自定义填充值: ")
            method = value
        result = dp.handle_missing_values_fill(df, column, method)
    finish_operation(state, result, "缺失值处理")


def action_outlier(state):
    df = require_data(state)
    column = ask_column(df, "请选择数值型字段（编号或字段名）: ")
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError("异常值检测仅适用于数值型字段")
    method = ask_option("异常值检测方法", [("IQR 四分位距法", "iqr"), ("Z-score 方法", "zscore")])
    work = df
    if method == "iqr":
        mask = analysis.iqr_outlier_mask(df, column)
    else:
        threshold = ask_float("请输入 Z-score 阈值（默认3.0）: ", default=3.0, min_value=0.0)
        work = df.copy()
        work[f"{column}_Z分数"] = analysis.zscore_normalize(df, column)
        mask = analysis.zscore_outlier_mask(df, column, threshold)
    outliers = df[mask.values]
    print(f"检测到异常值 {int(mask.sum())} 个")
    if len(outliers):
        print(outliers.head(20).to_string(index=False))
    handling = ask_option("异常值处理方式", [
        ("仅标记（新增标记列）", "mark"),
        ("用非异常值中位数替换", "median"),
        ("删除异常记录", "delete"),
        ("不处理", "none"),
    ])
    if handling == "none":
        print("未做处理。")
        return
    result = analysis.handle_outliers(work, column, mask, handling)
    finish_operation(state, result, "异常值处理")


def menu_clean(state):
    return run_menu(state, "数据内容清洗", [
        ("缺失值统计", action_missing_stats),
        ("缺失值处理", action_missing_handle),
        ("异常值检测与处理", action_outlier),
    ])


# ---------------- 统计分析 ----------------

def action_descriptive(state):
    df = require_data(state)
    column = ask_column(df, "请选择字段（编号或字段名）: ")
    stats = analysis.get_descriptive_stats(df, column)
    if "mean" in stats:
        print(f"均值: {stats['mean']:.4f}")
        print(f"中位数: {stats['median']:.4f}")
        print(f"标准差: {stats['std']:.4f}")
        print(f"极差: {stats['range']:.4f}")
        print(f"25% 分位数(Q1): {stats['quartiles']['25%']:.4f}")
        print(f"75% 分位数(Q3): {stats['quartiles']['75%']:.4f}")
    else:
        keys = list(stats["counts"].keys())
        table = pd.DataFrame({
            "取值": keys,
            "频数": [stats["counts"][k] for k in keys],
            "频率": [f"{stats['frequencies'][k]:.2%}" for k in keys],
        })
        print(table.to_string(index=False))
        print(f"众数: {stats['mode']}")
        print(f"唯一值数量: {stats['unique_count']}")


def action_distribution(state):
    df = require_data(state)
    column = ask_column(df, "请选择数值型字段（编号或字段名）: ")
    method = ask_option("分箱方法", [("等宽分箱", "width"), ("等频分箱", "frequency")])
    bins = ask_int("分箱数量（默认10）: ", default=10, min_value=1, max_value=1000)
    table = analysis.frequency_distribution(df, column, method, bins)
    print(table.to_string(index=False))
    if ask_yes_no("是否保存该结果？(y/n，默认n): "):
        path = state.history.save_result(table, "频数分布")
        print(f"结果已保存: {path}")


def action_correlation(state):
    df = require_data(state)
    method = ask_option("相关系数方法", [("Pearson 皮尔逊", "pearson"), ("Spearman 斯皮尔曼", "spearman")])
    corr = analysis.correlation_matrix(df, method)
    print(corr.to_string())
    if ask_yes_no("是否保存该结果？(y/n，默认n): "):
        table = corr.reset_index().rename(columns={"index": "字段"})
        path = state.history.save_result(table, "相关系数")
        print(f"结果已保存: {path}")


def menu_stats(state):
    return run_menu(state, "统计分析", [
        ("描述性统计", action_descriptive),
        ("频数分布", action_distribution),
        ("相关系数矩阵", action_correlation),
    ])


# ---------------- 数据拆分与导出 ----------------

def _maybe_apply_rules(state, df):
    if state.format_rules and ask_yes_no("是否应用已配置的格式化规则？(y/n，默认n): "):
        print("已应用格式化规则。")
        return dp.apply_formatting_rules(df, state.format_rules)
    return df


def action_export_excel(state):
    df = require_data(state)
    field = ask_column(df, "请选择拆分字段（编号或字段名）: ")
    out_dir = ask("输出目录（默认 outputs/split_excel）: ") or os.path.join(state.output_dir, "split_excel")
    export_df = _maybe_apply_rules(state, df)
    files = file_io.export_split_excel(export_df, field, out_dir)
    state.history.record("拆分导出Excel", out_dir)
    print(f"共导出 {len(files)} 个 Excel 文件:")
    for path in files:
        print(f"  {path}")


def action_export_csv(state):
    df = require_data(state)
    field = ask_column(df, "请选择拆分字段（直接回车表示不拆分，整体导出）: ", allow_empty=True)
    delimiter = ask_option("CSV 分隔符", [("逗号 ,", ","), ("分号 ;", ";"), ("制表符", "\t"), ("竖线 |", "|")])
    encoding = ask_option("文件编码", [("UTF-8", "utf-8"), ("UTF-8 带 BOM", "utf-8-sig"), ("GBK", "gbk")])
    out_dir = ask("输出目录（默认 outputs/csv）: ") or os.path.join(state.output_dir, "csv")
    export_df = _maybe_apply_rules(state, df)
    if field is None:
        path = file_io.export_csv(export_df, os.path.join(out_dir, "export.csv"), delimiter, encoding)
        files = [path]
    else:
        files = file_io.export_split_csv(export_df, field, out_dir, delimiter, encoding)
    state.history.record("批量导出CSV", out_dir)
    print(f"共导出 {len(files)} 个 CSV 文件:")
    for path in files:
        print(f"  {path}")


def menu_export(state):
    return run_menu(state, "数据拆分与导出", [
        ("按字段拆分并导出 Excel", action_export_excel),
        ("批量导出 CSV", action_export_csv),
    ])


# ---------------- 操作历史 ----------------

def action_history_list(state):
    state.history.show()


def action_history_view(state):
    if not state.history.entries:
        raise ValueError("暂无历史记录")
    state.history.show()
    index = ask_int(f"请输入要查看的历史记录编号(1-{len(state.history.entries)}): ",
                    min_value=1, max_value=len(state.history.entries))
    result = state.history.load_result(index)
    print(result.head(10).to_string(index=False))


def action_history_save(state):
    path = ask("请输入保存路径（默认 outputs/history.json）: ") or os.path.join(state.output_dir, "history.json")
    state.history.save_history(path)
    print(f"历史记录已保存: {path}")


def action_history_load(state):
    path = ask_file_path("请输入历史记录文件路径(JSON): ")
    count = state.history.load_history(path)
    print(f"已加载 {count} 条历史记录。")


def menu_history(state):
    return run_menu(state, "操作历史", [
        ("查看历史记录", action_history_list),
        ("查看历史结果", action_history_view),
        ("保存历史记录到文件", action_history_save),
        ("加载历史记录文件", action_history_load),
    ])


# ---------------- 主程序 ----------------

HANDLERS = {
    "import": menu_import,
    "format": menu_format,
    "clean": menu_clean,
    "stats": menu_stats,
    "export": menu_export,
    "history": menu_history,
}


def print_main_menu():
    print("\n==================================")
    print("   数据预处理与分析工具 - 主菜单")
    print("==================================")
    for i, (label, _) in enumerate(MAIN_ITEMS, 1):
        print(f"{i}. {label}")
    print("0. 退出程序")


def main():
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具！")
    target = None
    while True:
        if target is None:
            print_main_menu()
            raw = ask("请选择功能编号: ")
            if raw == "0":
                print("再见！")
                return
            if raw in MAIN_KEYS:
                target = MAIN_KEYS[raw]
            else:
                print("输入无效：请输入主菜单中的编号。")
                continue
        target = HANDLERS[target](state)
