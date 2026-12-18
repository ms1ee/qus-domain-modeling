"""Interactive command-line interface."""
from __future__ import annotations

import os

import pandas as pd

from src import analysis, data_io, splitter
from src import data_processor as dp
from src.state import AppState


class BackToMain(Exception):
    """User asked to return to the main menu."""


class QuitApp(Exception):
    """User asked to exit the program."""


class JumpTo(Exception):
    """User asked to jump directly to another top-level function."""

    def __init__(self, key):
        super().__init__(key)
        self.key = key


GLOBAL_HINT = "全局命令：m 返回主菜单 | h 历史记录 | q 退出 | @编号 直接跳转到主菜单功能"


# ----- basic output helpers --------------------------------------------------
def info(message=""):
    print(message)


def error(message):
    print(f"[错误] {message}")


def success(message):
    print(f"[成功] {message}")


# ----- input helpers ----------------------------------------------------------
def read_input(prompt="> "):
    text = input(prompt).strip()
    lowered = text.lower()
    if lowered == "q":
        raise QuitApp()
    if lowered == "m":
        raise BackToMain()
    if lowered == "h":
        raise JumpTo("h")
    if text.startswith("@"):
        raise JumpTo(text[1:].strip())
    return text


def ask_choice(title, options):
    """Show numbered options and return the 0-based index of the choice."""
    info(f"\n===== {title} =====")
    for i, option in enumerate(options, 1):
        info(f"  {i}. {option}")
    info("  0. 返回主菜单")
    while True:
        text = read_input("请输入选项编号: ")
        if text == "0":
            raise BackToMain()
        if text.isdigit() and 1 <= int(text) <= len(options):
            return int(text) - 1
        error(f"无效选项，请输入 0 到 {len(options)} 之间的编号")


def ask_int(message, low, high, default=None):
    suffix = f"（默认 {default}）" if default is not None else ""
    while True:
        text = read_input(f"{message}{suffix}: ")
        if text == "" and default is not None:
            return default
        try:
            value = int(text)
        except ValueError:
            error("请输入整数")
            continue
        if low <= value <= high:
            return value
        error(f"请输入 {low} 到 {high} 之间的整数")


def ask_text(message, default=None, allow_empty=False):
    suffix = f"（默认 {default}）" if default is not None else ""
    while True:
        text = read_input(f"{message}{suffix}: ")
        if text == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            error("输入不能为空，请重新输入")
            continue
        return text


def ask_separator(message, default):
    """Ask for a separator string: blank -> default, '-' -> empty string."""
    text = ask_text(f"{message}（回车使用默认值 '{default}'，输入 - 表示无）",
                    allow_empty=True)
    if text == "":
        return default
    if text == "-":
        return ""
    return text


def ask_yes_no(message):
    while True:
        text = read_input(f"{message} (y/n): ").lower()
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        error("请输入 y 或 n")


def ask_column(df, message, multi=False):
    columns = list(df.columns)
    info("可选字段：")
    for i, col in enumerate(columns, 1):
        info(f"  {i}. {col}")
    hint = "（多个字段用逗号分隔）" if multi else ""
    while True:
        text = read_input(f"{message}{hint}: ")
        parts = [p.strip() for p in text.replace("，", ",").split(",") if p.strip()]
        if not parts:
            error("请输入字段编号或字段名")
            continue
        selected = []
        valid = True
        for part in parts:
            if part.isdigit() and 1 <= int(part) <= len(columns):
                selected.append(columns[int(part) - 1])
            elif part in columns:
                selected.append(part)
            else:
                valid = False
                break
        if not valid:
            error("存在无效的字段编号或字段名，请重新输入")
            continue
        if not multi and len(selected) != 1:
            error("只能选择一个字段")
            continue
        return selected if multi else selected[0]


def ask_excel_path():
    while True:
        text = read_input("请输入Excel文件路径（.xlsx/.xls）: ")
        try:
            return data_io.validate_excel_path(text)
        except (ValueError, FileNotFoundError) as exc:
            error(str(exc))


def ask_multi_sheets(names):
    while True:
        text = read_input("请输入工作表编号（多个用逗号分隔）: ")
        parts = [p.strip() for p in text.replace("，", ",").split(",") if p.strip()]
        if not parts or not all(p.isdigit() for p in parts):
            error("请输入有效的工作表编号")
            continue
        indexes = [int(p) for p in parts]
        if any(not 1 <= i <= len(names) for i in indexes):
            error(f"工作表编号必须在 1 到 {len(names)} 之间")
            continue
        return list(dict.fromkeys(names[i - 1] for i in indexes))


def require_data(state):
    if not state.has_data():
        error("尚未导入数据，请先在【数据导入】中导入Excel文件")
        return False
    return True


def show_head(df, n=10):
    info(df.head(n).to_string())


def show_metadata(df):
    info(f"记录数: {len(df)}    字段数: {df.shape[1]}")
    info(analysis.field_metadata(df).to_string(index=False))


def apply_safely(state, operation, detail, func, *args):
    """Run a DataFrame operation; on success record it into state, else print error."""
    try:
        result = func(*args)
    except (KeyError, ValueError, TypeError, OSError) as exc:
        error(str(exc).strip("'\""))
        return False
    state.apply(result, operation, detail)
    success(f"{operation}完成")
    show_head(state.work)
    return True


def apply_rule_safely(state, rule, operation, detail):
    try:
        state.apply_rule(rule, operation, detail)
    except (KeyError, ValueError, TypeError, OSError) as exc:
        error(str(exc).strip("'\""))
        return False
    success(f"{operation}完成")
    show_head(state.work)
    return True


# ----- 2.1 data import --------------------------------------------------------
def menu_import(state):
    options = ["导入Excel文件", "查看数据元数据", "数据预览",
               "切换当前工作表", "查看已导入工作表列表"]
    while True:
        idx = ask_choice("数据导入", options)
        if idx == 0:
            import_excel(state)
        elif idx == 1:
            if require_data(state):
                show_metadata(state.work)
        elif idx == 2:
            if require_data(state):
                n = ask_int("请输入预览行数", 1, 1000, default=5)
                show_head(state.work, n)
        elif idx == 3:
            switch_sheet(state)
        elif idx == 4:
            if state.datasets:
                for name, frame in state.datasets.items():
                    marker = " (当前)" if name == state.current_name else ""
                    info(f"  {name}: {frame.shape[0]} 行 x {frame.shape[1]} 列{marker}")
            else:
                error("尚未导入任何工作表")


def import_excel(state):
    path = ask_excel_path()
    try:
        names = data_io.list_sheet_names(path)
    except (ImportError, ValueError, OSError) as exc:
        error(str(exc))
        return
    if not names:
        error("该文件不包含任何工作表")
        return
    info("文件包含以下工作表：")
    for i, name in enumerate(names, 1):
        info(f"  {i}. {name}")
    mode = ask_choice("工作表选择方式", ["选择单个工作表", "选择多个工作表", "批量导入全部工作表"])
    if mode == 0:
        info("请选择工作表：")
        selected = [names[ask_choice("请选择工作表", names)]]
    elif mode == 1:
        selected = ask_multi_sheets(names)
    else:
        selected = list(names)
    try:
        sheets = data_io.read_sheets(path, selected)
        state.load_sheets(path, sheets)
    except Exception as exc:  # pandas / openpyxl read errors
        error(f"读取文件失败：{exc}")
        return
    success(f"已导入 {len(selected)} 个工作表，当前工作表：{state.current_name}")
    show_metadata(state.work)


def switch_sheet(state):
    if not require_data(state):
        return
    names = list(state.datasets)
    if len(names) <= 1:
        info("当前只有一个工作表，无需切换")
        return
    idx = ask_choice("切换当前工作表", names)
    state.switch_sheet(names[idx])
    success(f"当前工作表已切换为：{names[idx]}")


# ----- 2.2 format operations ---------------------------------------------------
def menu_format(state):
    if not require_data(state):
        return
    options = ["行转列（按聚合键合并值）", "列转行（逐行模式）", "枚举值替换（映射表）",
               "数值格式化", "日期标准化", "字符串处理"]
    handlers = [format_row_to_column, format_column_to_row, format_enum,
                format_numeric, format_date, format_string]
    while True:
        idx = ask_choice("数据格式操作", options)
        handlers[idx](state)


def format_row_to_column(state):
    df = state.work
    key = ask_column(df, "请选择聚合键字段")
    value = ask_column(df, "请选择需要合并的值字段")
    delimiter = ask_separator("请输入分隔符", ",")
    connector = ask_separator("请输入连接符（键与合并值之间）", ":")
    prefix = ask_text("请输入每个值的前缀文本（回车跳过）", allow_empty=True)
    suffix = ask_text("请输入每个值的后缀文本（回车跳过）", allow_empty=True)
    apply_safely(state, "行转列", f"键={key}, 值={value}",
                 dp.row_to_column, df, key, value, delimiter, connector, prefix, suffix)


def format_column_to_row(state):
    df = state.work
    columns = ask_column(df, "请选择需要转换的字段", multi=True)
    delimiter = ask_separator("请输入分隔符", ",")
    connector = ask_separator("请输入连接符（字段名与值之间）", "=")
    include_names = ask_yes_no("结果中是否包含字段名")
    prefix = ask_text("请输入每个值的前缀文本（回车跳过）", allow_empty=True)
    suffix = ask_text("请输入每个值的后缀文本（回车跳过）", allow_empty=True)
    quote_idx = ask_choice("文本标记方式", ["单引号 '值'", "双引号 \"值\"", "不加标记"])
    quote = ["single", "double", "none"][quote_idx]
    apply_safely(state, "列转行", f"字段={columns}",
                 dp.column_to_row, df, columns, delimiter, connector,
                 prefix, suffix, quote, include_names)


def format_enum(state):
    df = state.work
    column = ask_column(df, "请选择需要替换的字段")
    path = ask_text("请输入映射表文件路径（前两列：原值、新值）")
    try:
        mapping = data_io.read_mapping_table(path.strip('"'))
    except (ValueError, OSError) as exc:
        error(str(exc))
        return
    rule = {"type": "enum", "column": column, "mapping": mapping}
    apply_rule_safely(state, rule, "枚举值替换", f"字段={column}, 映射数={len(mapping)}")


def format_numeric(state):
    df = state.work
    column = ask_column(df, "请选择数值字段")
    mode_idx = ask_choice("数值格式化方式", ["保留指定小数位", "百分比格式", "科学计数法"])
    mode = ["decimal", "percent", "scientific"][mode_idx]
    decimals = ask_int("请输入小数位数", 0, 10, default=2)
    rule = {"type": "numeric", "column": column, "mode": mode, "decimals": decimals}
    apply_rule_safely(state, rule, "数值格式化", f"字段={column}, 方式={mode}, 小数位={decimals}")


def format_date(state):
    df = state.work
    column = ask_column(df, "请选择日期字段")
    formats = ["%Y-%m-%d", "%Y/%m/%d", "%Y年%m月%d日", "%Y%m%d",
               "%d-%m-%Y", "%Y-%m-%d %H:%M:%S", "自定义格式"]
    idx = ask_choice("日期输出格式", formats)
    fmt = formats[idx]
    if fmt == "自定义格式":
        fmt = ask_text("请输入strftime格式（如 %Y-%m-%d）")
    rule = {"type": "date", "column": column, "fmt": fmt}
    apply_rule_safely(state, rule, "日期标准化", f"字段={column}, 格式={fmt}")


def format_string(state):
    df = state.work
    column = ask_column(df, "请选择字符串字段")
    modes = [("转大写", "upper"), ("转小写", "lower"), ("首字母大写", "title"),
             ("去除首尾空格", "strip"), ("删除所有空格", "remove_spaces"),
             ("过滤特殊字符", "filter_special")]
    idx = ask_choice("字符串处理方式", [m[0] for m in modes])
    mode = modes[idx][1]
    rule = {"type": "string", "column": column, "mode": mode}
    apply_rule_safely(state, rule, "字符串处理", f"字段={column}, 方式={modes[idx][0]}")


# ----- 2.3 data cleaning ---------------------------------------------------------
def menu_cleaning(state):
    if not require_data(state):
        return
    options = ["缺失值统计", "删除缺失值", "填充缺失值", "IQR异常值检测",
               "Z-score标准化", "异常值处理"]
    handlers = [clean_missing_stats, clean_delete_missing, clean_fill_missing,
                clean_iqr_detect, clean_zscore, clean_outlier_handle]
    while True:
        idx = ask_choice("数据内容清洗", options)
        handlers[idx](state)


def clean_missing_stats(state):
    fields, records = analysis.missing_summary(state.work)
    display = fields.copy()
    display["缺失比例"] = display["缺失比例"].map(lambda x: f"{x:.2%}")
    info("字段级缺失统计：")
    info(display.to_string(index=False))
    info("记录级缺失统计：")
    for key, value in records.items():
        text = f"{value:.2%}" if "比例" in key else str(value)
        info(f"  {key}: {text}")


def clean_delete_missing(state):
    df = state.work
    choice = ask_choice("删除缺失值", ["删除任意字段含缺失值的记录", "仅针对指定字段删除"])
    columns = None
    if choice == 1:
        columns = ask_column(df, "请选择字段", multi=True)
    try:
        result = dp.delete_missing_rows(df, columns)
    except (KeyError, ValueError) as exc:
        error(str(exc))
        return
    removed = len(df) - len(result)
    state.apply(result, "删除缺失值", f"删除记录数={removed}")
    success(f"已删除 {removed} 条记录，剩余 {len(result)} 条")


def clean_fill_missing(state):
    df = state.work
    column = ask_column(df, "请选择需要填充的字段")
    methods = [("均值（数值型）", "mean"), ("中位数（数值型）", "median"),
               ("众数", "mode"), ("填充0（数值型）", "zero"),
               ("向前填充", "ffill"), ("向后填充", "bfill")]
    idx = ask_choice("填充方式", [m[0] for m in methods])
    method = methods[idx][1]
    before = int(df[column].isna().sum())
    try:
        result = dp.handle_missing_values_fill(df, column, method)
    except (KeyError, ValueError) as exc:
        error(str(exc))
        return
    filled = before - int(result[column].isna().sum())
    state.apply(result, "填充缺失值", f"字段={column}, 方式={method}")
    success(f"已填充 {filled} 个缺失值")


def clean_iqr_detect(state):
    df = state.work
    column = ask_column(df, "请选择数值字段")
    try:
        outliers = analysis.detect_outliers_iqr(df, column)
        lower, upper, q1, q3 = analysis.iqr_bounds(df[column])
    except (KeyError, ValueError) as exc:
        error(str(exc))
        return
    info(f"Q1={q1:.4f}  Q3={q3:.4f}  下界={lower:.4f}  上界={upper:.4f}")
    info(f"检测到异常值 {len(outliers)} 条")
    if len(outliers):
        info(outliers.head(50).to_string())
        if len(outliers) > 50:
            info(f"（仅显示前 50 条，共 {len(outliers)} 条）")


def clean_zscore(state):
    df = state.work
    column = ask_column(df, "请选择数值字段")
    apply_safely(state, "Z-score标准化", f"字段={column}", dp.zscore_normalize, df, column)


def clean_outlier_handle(state):
    df = state.work
    column = ask_column(df, "请选择数值字段")
    methods = [("标记异常值（新增标记列）", "mark"), ("用中位数替换", "median"),
               ("截断至IQR边界", "clip"), ("删除异常值记录", "delete")]
    idx = ask_choice("异常值处理方式", [m[0] for m in methods])
    method = methods[idx][1]
    apply_safely(state, "异常值处理", f"字段={column}, 方式={method}",
                 dp.handle_outliers, df, column, method)


# ----- 2.4 statistical analysis --------------------------------------------------
def menu_analysis(state):
    if not require_data(state):
        return
    options = ["描述性统计", "数值字段频数分布", "字段相关系数"]
    while True:
        idx = ask_choice("统计分析", options)
        if idx == 0:
            analysis_descriptive(state)
        elif idx == 1:
            analysis_distribution(state)
        else:
            analysis_correlation(state)


def analysis_descriptive(state):
    df = state.work
    column = ask_column(df, "请选择字段")
    try:
        stats = analysis.get_descriptive_stats(df, column)
    except (KeyError, ValueError) as exc:
        error(str(exc))
        return
    if "mean" in stats:
        info(f"字段 '{column}' 描述性统计（数值型）：")
        info(f"  均值:     {stats['mean']:.4f}")
        info(f"  中位数:   {stats['median']:.4f}")
        info(f"  标准差:   {stats['std']:.4f}")
        info(f"  极差:     {stats['range']:.4f}")
        info(f"  25%分位数: {stats['quartiles']['25%']:.4f}")
        info(f"  75%分位数: {stats['quartiles']['75%']:.4f}")
    else:
        info(f"字段 '{column}' 描述性统计（分类型）：")
        keys = list(stats["counts"].keys())
        table = pd.DataFrame({
            "值": [str(k) for k in keys],
            "频数": [stats["counts"][k] for k in keys],
            "频率": [f"{stats['frequencies'][k]:.2%}" for k in keys],
        })
        info(table.to_string(index=False))
        info(f"  众数: {stats['mode']}")
        info(f"  唯一值数量: {stats['unique_count']}")


def analysis_distribution(state):
    df = state.work
    column = ask_column(df, "请选择数值字段")
    idx = ask_choice("分箱方式", ["等宽分箱", "等频分箱"])
    method = ["width", "frequency"][idx]
    bins = ask_int("请输入分箱数量", 2, 100, default=10)
    try:
        table = analysis.frequency_distribution(df, column, bins, method)
    except (KeyError, ValueError) as exc:
        error(str(exc))
        return
    info(table.to_string(index=False))


def analysis_correlation(state):
    idx = ask_choice("相关系数方法", ["Pearson", "Spearman"])
    method = ["pearson", "spearman"][idx]
    try:
        corr = analysis.correlation_matrix(state.work, method)
    except ValueError as exc:
        error(str(exc))
        return
    info(corr.to_string())


# ----- 2.5 splitting and export -----------------------------------------------------
def menu_split(state):
    if not require_data(state):
        return
    df = state.work
    column = ask_column(df, "请选择用于拆分的分类字段")
    out_dir = ask_text("请输入输出目录", default="output_split")
    rules = []
    if state.format_rules and ask_yes_no("是否应用当前已配置的格式化规则"):
        rules = list(state.format_rules)
    try:
        paths = splitter.export_split(df, column, out_dir, rules)
    except (KeyError, ValueError, OSError) as exc:
        error(str(exc))
        return
    success(f"共导出 {len(paths)} 个文件到目录：{os.path.abspath(out_dir)}")
    for path in paths:
        info(f"  {path}")
    state.add_history("数据拆分导出", f"字段={column}, 文件数={len(paths)}, 目录={out_dir}")


# ----- 2.6 history and results -----------------------------------------------------
def menu_history(state):
    options = ["查看历史记录", "撤销上一步操作", "保存当前结果到文件",
               "加载历史结果", "查看当前数据预览"]
    while True:
        idx = ask_choice("历史记录与结果", options)
        if idx == 0:
            show_history(state)
        elif idx == 1:
            if not state.undo():
                error("没有可撤销的操作")
            else:
                success("已撤销上一步操作")
        elif idx == 2:
            if require_data(state):
                name = ask_text("请输入结果名称", default="结果")
                try:
                    path = state.save_result(state.work, name)
                except OSError as exc:
                    error(f"保存失败：{exc}")
                    continue
                success(f"结果已保存：{path}")
        elif idx == 3:
            load_history_result(state)
        else:
            if require_data(state):
                show_head(state.work, 10)


def show_history(state):
    if not state.history:
        info("暂无历史记录")
        return
    frame = pd.DataFrame(state.history)
    frame.insert(0, "序号", range(1, len(frame) + 1))
    info(frame.to_string(index=False))


def load_history_result(state):
    records = [r for r in state.history if r.get("结果文件")]
    if not records:
        error("没有可加载的历史结果")
        return
    labels = [f"{r['时间']} {r['说明']} ({os.path.basename(r['结果文件'])})" for r in records]
    idx = ask_choice("选择要加载的结果", labels)
    path = records[idx]["结果文件"]
    try:
        loaded = state.load_result(path)
    except (OSError, ValueError) as exc:
        error(str(exc))
        return
    state.apply(loaded, "加载历史结果", path)
    success("历史结果已加载为当前数据")
    show_head(state.work)


# ----- main loop ---------------------------------------------------------------------
MAIN_OPTIONS = [
    ("数据导入", menu_import),
    ("数据格式操作", menu_format),
    ("数据内容清洗", menu_cleaning),
    ("统计分析", menu_analysis),
    ("数据拆分与导出", menu_split),
]

HANDLERS = {str(i): handler for i, (_, handler) in enumerate(MAIN_OPTIONS, 1)}
HANDLERS["h"] = menu_history


def read_main_choice():
    info("\n========== 数据预处理与分析工具 ==========")
    for i, (name, _) in enumerate(MAIN_OPTIONS, 1):
        info(f"  {i}. {name}")
    info("  h. 历史记录与结果")
    info("  0. 退出程序")
    info(GLOBAL_HINT)
    return read_input("请选择功能: ")


def run():
    state = AppState()
    info("欢迎使用命令行数据预处理与分析工具")
    pending = None
    while True:
        try:
            if pending is not None:
                key, pending = pending, None
            else:
                key = read_main_choice()
            if key == "0":
                info("感谢使用，再见！")
                break
            handler = HANDLERS.get(key.lower())
            if handler is None:
                error("无效的功能编号，请重新选择")
                continue
            handler(state)
        except BackToMain:
            continue
        except JumpTo as jump:
            pending = jump.key
        except QuitApp:
            info("感谢使用，再见！")
            break
        except (EOFError, KeyboardInterrupt):
            info("\n程序已退出")
            break
        except Exception as exc:  # keep the session alive on unexpected errors
            error(f"操作失败：{exc}")
